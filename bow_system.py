"""
INDIE CROSS — Right-Click (RMB) Bow Aiming, Pixel Art & Swept Arrow System.

Design highlights:
  - Pre-baked 1x -> 2x NEAREST pixel recurve bow (4 draw stages + 1 release recoil) &
    angle-quantized rotated sprite cache (zero per-frame pixel loops).
  - Q2 4-Arrow Auto-Regen Quiver (max=4, regen=1.10s per arrow; minimalist pips shown
    only when not full or actively drawing).
  - Bow Base Damage = 8 (tap/uncharged: 0.5x = 4 DMG -> 1.0x = 8 DMG; full charge at
    0.75s: 1.5x = 12 DMG, flat high-speed trajectory, holds without forced misfire).
  - Swept segment-vs-rect collision (`clipline`) preventing high-speed tunneling and
    ensuring walls / locked 4F Throne Room gate always block arrows before enemies behind.
  - Dedicated above-darkness overlay pass for crosshair, dashed trajectory preview,
    full-charge 4-point Cross-Star glint, arrow tips, and quiver pips in the dark sewer.
"""

import math
import random
import pygame
from Settings import WIDTH, HEIGHT

# ----------------------------------------------------------------------
# Core Bow & Quiver Balance Constants
# ----------------------------------------------------------------------
BOW_BASE_DAMAGE = 8.0
BOW_MIN_CHARGE_MULT = 0.50      # Quick tap = 8 * 0.50 = 4 DMG
BOW_PARTIAL_MAX_MULT = 1.00     # Just before full charge = 8 * 1.00 = 8 DMG
BOW_FULL_CHARGE_MULT = 1.50     # Full charge (>= 0.75s) = 8 * 1.50 = 12 DMG

BOW_FULL_CHARGE_TIME = 0.75     # Seconds to reach full charge
BOW_SHOT_COOLDOWN = 0.18        # Short release cadence cooldown
BOW_RELEASE_ANIM_TIME = 0.14    # Bow string recoil visual duration
BOW_DRAW_MOVE_MULT = 0.55       # 55% horizontal ground speed while drawing

QUIVER_MAX_ARROWS = 4           # Q2: 4-arrow auto-regenerating quiver
QUIVER_REGEN_INTERVAL = 1.10    # Seconds to regenerate 1 arrow
MAX_ACTIVE_ARROWS = 20          # Hard safety cap on simultaneous arrows

# Ballistics (px/s and px/s^2)
ARROW_SPEED_MIN = 580.0
ARROW_SPEED_PARTIAL_MAX = 840.0
ARROW_SPEED_FULL = 1120.0

ARROW_GRAV_MIN_CHARGE = 680.0
ARROW_GRAV_PARTIAL_END = 380.0
ARROW_GRAV_FULL = 140.0

ARROW_LIFETIME = 2.40


def compute_bow_ballistics(charge_ratio):
    """Return (speed, gravity, charge_mult, is_full_charge) for charge_ratio in [0.0, 1.0]."""
    c = max(0.0, min(1.0, float(charge_ratio)))
    if c >= 1.0 - 1e-4:
        return ARROW_SPEED_FULL, ARROW_GRAV_FULL, BOW_FULL_CHARGE_MULT, True
    speed = ARROW_SPEED_MIN + (ARROW_SPEED_PARTIAL_MAX - ARROW_SPEED_MIN) * c
    grav = ARROW_GRAV_MIN_CHARGE + (ARROW_GRAV_PARTIAL_END - ARROW_GRAV_MIN_CHARGE) * c
    mult = BOW_MIN_CHARGE_MULT + (BOW_PARTIAL_MAX_MULT - BOW_MIN_CHARGE_MULT) * c
    return speed, grav, mult, False


def get_bow_charm_tint(player, is_full_charge=False):
    """Pick subtle full-charge arrow accent color based on equipped charms."""
    if not is_full_charge or player is None:
        return "default"
    equipped = getattr(player, "equipped_charms", ())
    if "lords_exultation" in equipped:
        return "lords_exultation"
    if "yamato_shard" in equipped:
        return "yamato_shard"
    if "blue_soul" in equipped:
        return "blue_soul"
    return "default"


TINT_PALETTES = {
    "default": ((0, 216, 255), (232, 248, 255)),
    "blue_soul": ((48, 238, 255), (238, 254, 255)),
    "yamato_shard": ((168, 120, 255), (150, 240, 255)),
    "lords_exultation": ((230, 46, 77), (255, 168, 178)),
}


def get_player_bow_pivot(player):
    """World-space shoulder/hand pivot for aiming & spawning arrows."""
    facing = 1 if not getattr(player, "flip", False) else -1
    px = float(player.pos_x) + facing * 6.0
    py = float(player.pos_y) - 30.0
    return px, py


def _star_points(cx, cy, outer_r, inner_r, rot_rad=0.0):
    pts = []
    for i in range(8):
        ang = rot_rad + i * (math.pi * 0.25)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
    return pts


# ----------------------------------------------------------------------
# Pre-Baked 1x -> 2x NEAREST Pixel Art Cache (Zero Per-Frame Pixel Loops)
# ----------------------------------------------------------------------
class _BowAssetCache:
    def __init__(self):
        self._bow_base = {}    # (stage, tint_key) -> Surface
        self._bow_rot = {}     # (stage, q_deg, tint_key) -> Surface
        self._arrow_base = {}  # tint_key -> Surface
        self._arrow_rot = {}   # (q_deg, tint_key) -> Surface

    def _build_bow_base(self, stage, tint_key):
        # Native 1x pixel canvas (16 x 20) -> 2x NEAREST (32 x 40), pointing right (+X)
        low = pygame.Surface((16, 20), pygame.SRCALPHA)
        accent, hi = TINT_PALETTES.get(tint_key, TINT_PALETTES["default"])
        out = (14, 16, 26)
        steel_d = (34, 42, 62)
        steel_m = (72, 86, 114)
        wood = (118, 78, 46)
        wood_h = (156, 108, 66)

        # Pull-back offset across stages 0..3; stage 4 = release recoil (straight string)
        is_release = (stage == 4)
        pull = 0 if is_release else min(3, max(0, int(stage)))
        tip_x = 8 - (1 if pull >= 2 else 0)
        grip_x = 11

        # Recurve bow limbs (dark obsidian steel tips + dark wood mid-limbs)
        limb_pts = [
            (tip_x, 2),
            (tip_x + 2, 4),
            (grip_x, 7),
            (grip_x, 12),
            (tip_x + 2, 15),
            (tip_x, 17),
        ]
        # 1px dark outline behind limbs for crisp silhouette
        pygame.draw.lines(low, out, False, [(x - 1, y) for x, y in limb_pts], 3)
        pygame.draw.lines(low, steel_d, False, limb_pts, 2)
        # Wood mid-sections & steel riser highlight
        pygame.draw.line(low, wood, (tip_x + 2, 5), (grip_x, 8), 1)
        pygame.draw.line(low, wood, (grip_x, 11), (tip_x + 2, 14), 1)
        pygame.draw.rect(low, wood_h, (grip_x, 8, 1, 4))
        pygame.draw.rect(low, steel_m, (tip_x, 2, 2, 2))
        pygame.draw.rect(low, steel_m, (tip_x, 16, 2, 2))

        # Glowing cyan energy bowstring (#00D8FF / #E8F8FF)
        string_mid_x = max(1, tip_x - pull * 2)
        string_col = hi if (pull >= 3 or is_release) else accent
        pygame.draw.line(low, string_col, (tip_x, 3), (string_mid_x, 10), 1)
        pygame.draw.line(low, string_col, (tip_x, 16), (string_mid_x, 10), 1)

        if not is_release:
            # Nocked arrow shaft resting on bow
            shaft_x0 = string_mid_x
            shaft_x1 = min(15, shaft_x0 + 9)
            pygame.draw.line(low, (54, 62, 82), (shaft_x0, 10), (shaft_x1 - 2, 10), 1)
            pygame.draw.rect(low, hi, (shaft_x0, 9, 2, 3))  # fletching
            # Glowing energy arrowhead
            pygame.draw.rect(low, accent, (shaft_x1 - 2, 9, 2, 3))
            pygame.draw.rect(low, hi, (shaft_x1, 10, 1, 1))
        else:
            # Tiny release recoil spark along string center
            pygame.draw.rect(low, hi, (tip_x, 9, 2, 2))

        surf = pygame.transform.scale(low, (32, 40))
        return surf

    def get_bow_surface(self, stage, angle_rad, tint_key="default"):
        q_deg = int(round(math.degrees(-angle_rad) / 5.0) * 5) % 360
        key = (int(stage), q_deg, str(tint_key))
        cached = self._bow_rot.get(key)
        if cached is not None:
            return cached
        if len(self._bow_rot) > 640:
            self._bow_rot.clear()
        bkey = (int(stage), str(tint_key))
        base = self._bow_base.get(bkey)
        if base is None:
            base = self._build_bow_base(int(stage), str(tint_key))
            self._bow_base[bkey] = base
        rot = pygame.transform.rotate(base, q_deg)
        self._bow_rot[key] = rot
        return rot

    def _build_arrow_base(self, tint_key):
        # Native 1x pixel arrow (12 x 5) -> 2x NEAREST (24 x 10), pointing right (+X)
        low = pygame.Surface((12, 5), pygame.SRCALPHA)
        accent, hi = TINT_PALETTES.get(tint_key, TINT_PALETTES["default"])
        out = (12, 14, 24)
        shaft = (64, 74, 98)

        # Outline behind shaft/head
        pygame.draw.rect(low, out, (1, 1, 10, 3))
        # Fletching
        pygame.draw.rect(low, accent, (0, 1, 2, 1))
        pygame.draw.rect(low, accent, (0, 3, 2, 1))
        pygame.draw.rect(low, hi, (1, 2, 1, 1))
        # Shaft
        pygame.draw.rect(low, shaft, (2, 2, 6, 1))
        # Glowing diamond energy arrowhead
        pygame.draw.rect(low, accent, (8, 1, 2, 3))
        pygame.draw.rect(low, hi, (9, 2, 3, 1))
        return pygame.transform.scale(low, (24, 10))

    def get_arrow_surface(self, angle_rad, tint_key="default"):
        q_deg = int(round(math.degrees(-angle_rad) / 5.0) * 5) % 360
        key = (q_deg, str(tint_key))
        cached = self._arrow_rot.get(key)
        if cached is not None:
            return cached
        if len(self._arrow_rot) > 512:
            self._arrow_rot.clear()
        base = self._arrow_base.get(str(tint_key))
        if base is None:
            base = self._build_arrow_base(str(tint_key))
            self._arrow_base[str(tint_key)] = base
        rot = pygame.transform.rotate(base, q_deg)
        self._arrow_rot[key] = rot
        return rot


_ASSET_CACHE = _BowAssetCache()


# ----------------------------------------------------------------------
# Swept Segment Collision Arrow Entity & Impact Particles
# ----------------------------------------------------------------------
class PlayerArrow:
    """
    High-speed pixel arrow with swept segment-vs-rect collision (`clipline`) so it
    never tunnels through thin enemies or shoots through walls / locked 4F gate.
    """

    def __init__(
        self,
        x,
        y,
        vx,
        vy,
        gravity,
        damage,
        is_full_charge=False,
        tint_key="default",
        lifetime=ARROW_LIFETIME,
    ):
        self.pos_x = float(x)
        self.pos_y = float(y)
        self.prev_x = float(x)
        self.prev_y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.gravity = float(gravity)
        self.damage = float(damage)
        self.is_full_charge = bool(is_full_charge)
        self.tint_key = str(tint_key)
        self.lifetime = float(lifetime)
        self.alive = True
        self.trail = [(self.pos_x, self.pos_y)]

    @property
    def angle(self):
        return math.atan2(self.vy, self.vx)

    @staticmethod
    def _segment_hit_t(rect, p0, p1):
        clipped = rect.clipline(p0, p1)
        if not clipped:
            return None
        ix, iy = clipped[0]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        seg_len2 = dx * dx + dy * dy
        if seg_len2 <= 1e-6:
            return 0.0, (float(ix), float(iy))
        t = ((ix - p0[0]) * dx + (iy - p0[1]) * dy) / seg_len2
        return max(0.0, min(1.0, t)), (float(ix), float(iy))

    def step_and_collide(self, dt, game_map, enemies):
        """
        Advance arrow by clamped dt and run swept segment collision against walls and enemies.
        Returns:
          - None if still flying or expired out-of-bounds
          - ("wall", None, (ix, iy)) if blocked by solid geometry / sealed door barrier
          - ("enemy", enemy_obj, (ix, iy)) if an enemy was hit before any wall
        """
        if not self.alive:
            return None
        self.lifetime -= dt
        if self.lifetime <= 0.0:
            self.alive = False
            return None

        self.prev_x = self.pos_x
        self.prev_y = self.pos_y
        self.vy = min(1400.0, self.vy + self.gravity * dt)
        self.pos_x += self.vx * dt
        self.pos_y += self.vy * dt

        self.trail.append((self.pos_x, self.pos_y))
        if len(self.trail) > (6 if self.is_full_charge else 4):
            self.trail.pop(0)

        p0 = (self.prev_x, self.prev_y)
        p1 = (self.pos_x, self.pos_y)

        # 1. Check solid walls & locked arena/door barriers FIRST (prevents shooting through walls!)
        best_wall_t = None
        best_wall_pos = None
        if game_map is not None:
            for col_rect in getattr(game_map, "collisions", ()):
                hit = self._segment_hit_t(col_rect, p0, p1)
                if hit is not None:
                    ht, hpos = hit
                    if best_wall_t is None or ht < best_wall_t:
                        best_wall_t = ht
                        best_wall_pos = hpos

        # 2. Check all living, active, combat-ready enemies via swept hurtbox
        best_enemy_t = None
        best_enemy = None
        best_enemy_pos = None
        for enemy in list(enemies):
            if (
                not enemy.alive()
                or getattr(enemy, "waiting_for_dialogue", False)
                or getattr(enemy, "dormant", False)
                or getattr(enemy, "is_dead", False)
                or getattr(enemy, "state", "") == "DYING"
            ):
                continue
            ehb = getattr(enemy, "hurtbox", getattr(enemy, "rect", None))
            if ehb is None:
                continue
            # Inflate slightly by arrowhead half-size (4px) so grazed thin sprites register reliably
            hit = self._segment_hit_t(ehb.inflate(8, 8), p0, p1)
            if hit is not None:
                ht, hpos = hit
                if best_enemy_t is None or ht < best_enemy_t:
                    best_enemy_t = ht
                    best_enemy = enemy
                    best_enemy_pos = hpos

        # 3. Resolve whichever intersection occurs FIRST along the segment
        if best_wall_t is not None and (best_enemy_t is None or best_wall_t <= best_enemy_t):
            self.pos_x, self.pos_y = best_wall_pos
            self.alive = False
            return ("wall", None, best_wall_pos)

        if best_enemy is not None:
            self.pos_x, self.pos_y = best_enemy_pos
            self.alive = False
            return ("enemy", best_enemy, best_enemy_pos)

        # 4. World bounds check (never screen bounds!)
        if game_map is not None:
            mw = getattr(game_map, "width", 4000)
            mh = getattr(game_map, "height", 3000)
            if self.pos_x < -120 or self.pos_x > mw + 120 or self.pos_y < -200 or self.pos_y > mh + 200:
                self.alive = False
                return None

        return None

    def draw(self, surface, camera_x, camera_y):
        if not self.alive:
            return
        accent, hi = TINT_PALETTES.get(self.tint_key, TINT_PALETTES["default"])
        # Minimalist pixel trail
        n = len(self.trail)
        for idx, (tx, ty) in enumerate(self.trail[:-1]):
            sz = 2 if idx < n // 2 else 3
            sx = int(round(tx - camera_x))
            sy = int(round(ty - camera_y))
            pygame.draw.rect(surface, accent, (sx - sz // 2, sy - sz // 2, sz, sz))

        spr = _ASSET_CACHE.get_arrow_surface(self.angle, self.tint_key)
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        surface.blit(spr, spr.get_rect(center=(sx, sy)))

    def draw_tip_glow(self, surface, camera_x, camera_y):
        """Compact glow tip drawn above sewer darkness so arrows stay visible without TORCH."""
        if not self.alive:
            return
        accent, hi = TINT_PALETTES.get(self.tint_key, TINT_PALETTES["default"])
        ang = self.angle
        tip_x = int(round(self.pos_x + math.cos(ang) * 9.0 - camera_x))
        tip_y = int(round(self.pos_y + math.sin(ang) * 9.0 - camera_y))
        if tip_x < -16 or tip_x > WIDTH + 16 or tip_y < -16 or tip_y > HEIGHT + 16:
            return
        pygame.draw.rect(surface, accent, (tip_x - 3, tip_y - 3, 6, 6))
        pygame.draw.rect(surface, hi, (tip_x - 1, tip_y - 1, 2, 2))


class BowParticlePool:
    """Lightweight pooled pixel particles for arrow impact sparks, wall debris & bow release glints."""

    def __init__(self, cap=96):
        self.cap = int(cap)
        self.particles = []  # [wx, wy, vx, vy, sz, col, life, max_life, grav]

    def clear(self):
        self.particles.clear()

    def spawn_hit_sparks(self, wx, wy, tint_key="default", count=10):
        accent, hi = TINT_PALETTES.get(tint_key, TINT_PALETTES["default"])
        for _ in range(count):
            ang = random.uniform(0.0, math.tau)
            spd = random.uniform(90.0, 260.0)
            life = random.uniform(0.18, 0.36)
            self.particles.append([
                float(wx),
                float(wy),
                math.cos(ang) * spd,
                math.sin(ang) * spd - 35.0,
                random.choice((3, 4)),
                random.choice((accent, hi, (255, 255, 255))),
                life,
                life,
                420.0,
            ])
        if len(self.particles) > self.cap:
            self.particles = self.particles[-self.cap:]

    def spawn_wall_debris(self, wx, wy, arrow_vx, arrow_vy, tint_key="default", count=8):
        accent, _ = TINT_PALETTES.get(tint_key, TINT_PALETTES["default"])
        back_ang = math.atan2(-arrow_vy, -arrow_vx)
        for _ in range(count):
            ang = back_ang + random.uniform(-0.85, 0.85)
            spd = random.uniform(65.0, 190.0)
            life = random.uniform(0.20, 0.42)
            col = random.choice((accent, (150, 160, 182), (96, 104, 124)))
            self.particles.append([
                float(wx),
                float(wy),
                math.cos(ang) * spd,
                math.sin(ang) * spd - 45.0,
                random.choice((2, 3, 4)),
                col,
                life,
                life,
                620.0,
            ])
        if len(self.particles) > self.cap:
            self.particles = self.particles[-self.cap:]

    def update(self, dt):
        if not self.particles:
            return
        alive = []
        for p in self.particles:
            p[6] -= dt
            if p[6] <= 0.0:
                continue
            p[3] += p[8] * dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            alive.append(p)
        self.particles = alive

    def draw(self, surface, camera_x, camera_y):
        for wx, wy, _, _, sz, col, life, max_life, _ in self.particles:
            sx = int(round(wx - camera_x))
            sy = int(round(wy - camera_y))
            if sx < -8 or sx > WIDTH + 8 or sy < -8 or sy > HEIGHT + 8:
                continue
            cur_sz = sz if life > max_life * 0.4 else max(2, sz - 1)
            pygame.draw.rect(surface, col, (sx - cur_sz // 2, sy - cur_sz // 2, cur_sz, cur_sz))


# ----------------------------------------------------------------------
# World & Above-Darkness Rendering Helpers
# ----------------------------------------------------------------------
def draw_player_bow_in_world(surface, player, camera_x, camera_y):
    """Draw the pixel recurve bow anchored to the player while drawing or recoiling."""
    if player is None or not player.alive():
        return
    is_drawing = bool(getattr(player, "is_drawing_bow", False))
    rel_timer = float(getattr(player, "bow_release_timer", 0.0))
    if not is_drawing and rel_timer <= 0.0:
        return

    px, py = get_player_bow_pivot(player)
    ang = float(getattr(player, "bow_aim_angle", 0.0))
    charge = float(getattr(player, "bow_charge_ratio", 0.0))
    is_full = charge >= 1.0 - 1e-4
    tint = get_bow_charm_tint(player, is_full_charge=is_full)

    if is_drawing:
        stage = max(0, min(3, int(charge * 3.0 + 0.05)))
    else:
        stage = 4  # Release recoil frame

    bow_surf = _ASSET_CACHE.get_bow_surface(stage, ang, tint)
    # Offset bow slightly forward along aim direction for natural held posture
    bx = px + math.cos(ang) * 10.0 - camera_x
    by = py + math.sin(ang) * 10.0 - camera_y
    surface.blit(bow_surf, bow_surf.get_rect(center=(int(round(bx)), int(round(by)))))


def draw_bow_overlay_above_darkness(
    surface,
    player,
    arrows,
    camera_x,
    camera_y,
    aim_world_pos,
    elapsed=0.0,
):
    """
    Drawn AFTER sewer darkness overlay (world_surface) so bow aiming, full-charge star
    glint, flying arrow tips, and Q2 quiver pips remain crisp even without TORCH!
    """
    # 1. Flying arrow glowing tips
    for arr in arrows:
        arr.draw_tip_glow(surface, camera_x, camera_y)

    if player is None or not player.alive():
        return

    # 2. Q2 Minimalist 4-Arrow Quiver Pips (ONLY shown when < max_arrows or actively drawing)
    max_arr = int(getattr(player, "max_arrows", QUIVER_MAX_ARROWS))
    cur_arr = int(getattr(player, "arrows", max_arr))
    is_drawing = bool(getattr(player, "is_drawing_bow", False))
    if cur_arr < max_arr or is_drawing:
        from charms import get_quiver_regen_mult

        regen_interval = max(0.25, QUIVER_REGEN_INTERVAL * get_quiver_regen_mult(player))
        regen_timer = float(getattr(player, "arrow_regen_timer", 0.0))
        regen_prog = max(0.0, min(1.0, regen_timer / regen_interval))
        pip_w, pip_h, gap = 6, 4, 4
        total_w = max_arr * pip_w + (max_arr - 1) * gap
        start_x = int(round(player.pos_x - camera_x - total_w * 0.5))
        pip_y = int(round(player.pos_y - camera_y + 8))
        for i in range(max_arr):
            rx = start_x + i * (pip_w + gap)
            pygame.draw.rect(surface, (12, 16, 28), (rx - 1, pip_y - 1, pip_w + 2, pip_h + 2))
            if i < cur_arr:
                pygame.draw.rect(surface, (0, 216, 255), (rx, pip_y, pip_w, pip_h))
                pygame.draw.rect(surface, (232, 248, 255), (rx, pip_y, pip_w, 1))
            elif i == cur_arr and regen_prog > 0.05:
                fill_w = max(1, int(round(pip_w * regen_prog)))
                pygame.draw.rect(surface, (46, 86, 118), (rx, pip_y, pip_w, pip_h))
                pygame.draw.rect(surface, (110, 215, 245), (rx, pip_y, fill_w, pip_h))
            else:
                pygame.draw.rect(surface, (42, 48, 66), (rx, pip_y, pip_w, pip_h))

    if not is_drawing:
        return

    # 3. Minimalist dashed trajectory preview & pixel crosshair (ONLY while holding RMB)
    px, py = get_player_bow_pivot(player)
    ang = float(getattr(player, "bow_aim_angle", 0.0))
    charge = float(getattr(player, "bow_charge_ratio", 0.0))
    spd, grav, _, is_full = compute_bow_ballistics(charge)
    tint = get_bow_charm_tint(player, is_full_charge=is_full)
    accent, hi = TINT_PALETTES.get(tint, TINT_PALETTES["default"])

    vx = math.cos(ang) * spd
    vy = math.sin(ang) * spd
    muzzle_x = px + math.cos(ang) * 18.0
    muzzle_y = py + math.sin(ang) * 18.0

    # Short dashed ballistic preview (7 crisp pixel dots brightening as charge approaches 100%)
    num_dots = 7
    step_t = 0.036 if is_full else 0.044
    for i in range(1, num_dots + 1):
        t = i * step_t
        dx = muzzle_x + vx * t - camera_x
        dy = muzzle_y + vy * t + 0.5 * grav * (t * t) - camera_y
        if dx < -8 or dx > WIDTH + 8 or dy < -8 or dy > HEIGHT + 8:
            break
        fade = (1.0 - (i / (num_dots + 2))) * (0.55 + 0.45 * charge)
        col = (
            int(accent[0] * fade + (40 if is_full else 0)),
            int(accent[1] * fade + (40 if is_full else 0)),
            int(accent[2] * fade + (40 if is_full else 0)),
        )
        col = tuple(max(0, min(255, c)) for c in col)
        sz = 4 if (is_full and i <= 3) else 3
        pygame.draw.rect(surface, col, (int(round(dx)) - sz // 2, int(round(dy)) - sz // 2, sz, sz))

    # 4. Full-charge 4-point Cross-Star glint at the arrow tip!
    if is_full:
        glint_flash = float(getattr(player, "bow_full_flash_timer", 0.0))
        pulse = 0.85 + 0.15 * math.sin(elapsed * 9.0)
        outer_r = (14.0 if glint_flash > 0.0 else 9.0) * pulse
        inner_r = max(2.0, outer_r * 0.24)
        gx = int(round(muzzle_x - camera_x))
        gy = int(round(muzzle_y - camera_y))
        pts = _star_points(gx, gy, outer_r, inner_r, rot_rad=elapsed * 1.8)
        pygame.draw.polygon(surface, accent, pts)
        pygame.draw.rect(surface, hi, (gx - 1, gy - 1, 3, 3))

    # 5. Crisp pixel reticle at mouse world coordinate
    if aim_world_pos is not None:
        mx = int(round(aim_world_pos[0] - camera_x))
        my = int(round(aim_world_pos[1] - camera_y))
        gap = int(round(10 - 5 * charge))
        arm = 5
        col = hi if is_full else accent
        # 4 sharp pixel cross ticks + tiny center pixel
        pygame.draw.rect(surface, col, (mx - gap - arm, my - 1, arm, 2))
        pygame.draw.rect(surface, col, (mx + gap + 1, my - 1, arm, 2))
        pygame.draw.rect(surface, col, (mx - 1, my - gap - arm, 2, arm))
        pygame.draw.rect(surface, col, (mx - 1, my + gap + 1, 2, arm))
        pygame.draw.rect(surface, (255, 255, 255), (mx - 1, my - 1, 2, 2))
