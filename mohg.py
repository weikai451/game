"""
Hidden Sewer Boss — Mohg, Lord of Blood (Elden Ring–inspired)
============================================================
Independent module inheriting BaseBoss:
  - Phase 1 (100% -> 50%): Trident Sweep & Delayed Thrust-Tug, Bloodflame Talons,
    Bloodboon pools, and Blood Curse countdown (TRĒS / DUO / ŪNUS) applying orbiting
    crimson rings onto the player.
  - Phase Transition (<= 50%): NIHIL! 3-chant ritual spaced 1.35s apart (giving
    players fair windows to drink healing flasks or time Perfect Parry for -40% dmg),
    healing Mohg 5% HP per chant, clearing rings, igniting the trident & unfurling wings.
  - Phase 2 (50% -> 0%): Enhanced bloodflame-splashing spear combos, Winged Bloodflame
    Assault (ascend -> blood rain -> glint -> parryable/dashable dive), and Wide Bloodboon Arc.
  - Intro Title Card ("MOHG, LORD OF BLOOD") and Defeat Banner ("DEMIGOD FELLED").
"""

import math
import os
import random
import pygame
from Settings import WIDTH, HEIGHT, GROUND_Y, get_pixel_font
from VFX import Hitbox
from audio_manager import get_audio
from bosses.base_boss import BaseBoss, BossState, AttackPhase
from difficulty import (
    DEFAULT_DIFFICULTY,
    normalize_difficulty,
    get_difficulty_config,
    scale_hp,
    scale_damage,
)

MAX_BLOODFLAME_POOLS = 8

_MOHG_SPRITE_CACHE = {}   # (tag, state_name) -> (right_frames, left_frames)
_MOHG_POOL_CACHE = None

_MOHG_STATE_FRAMES = {
    "intro_emerge": 6,
    "idle": 6,
    "walk": 6,
    "swing": 6,
    "thrust_tug": 6,
    "bloodflame_talons": 5,
    "bloodboon_cast": 5,
    "countdown_raise": 5,
    "nihil_ritual": 6,
    "phase2_hover_dive": 6,
    "hurt": 3,
    "death": 6,
}

# Non-uniform frame durations (seconds) for weighty breathing, marching & ritual cadence
_MOHG_LOOP_DURATIONS = {
    "idle": (0.20, 0.16, 0.22, 0.20, 0.16, 0.18),
    "walk": (0.14, 0.11, 0.15, 0.14, 0.11, 0.15),
    "nihil_ritual": (0.16, 0.11, 0.20, 0.18, 0.14, 0.16),
    "countdown_raise": (0.14, 0.14, 0.24, 0.18, 0.14),
    "hurt": (0.12, 0.16, 0.14),
}

MOHG_INTRO_LINES = [
    "WELCOME, HONORED GUEST.",
    "TO THE BIRTHPLACE OF OUR DYNASTY.",
    "NOW, WITNESS THE LORD OF BLOOD.",
]


def _sample_loop_frame(elapsed, durations):
    total = sum(durations)
    if total <= 1e-6:
        return 0
    t = float(elapsed) % total
    acc = 0.0
    for idx, dur in enumerate(durations):
        acc += dur
        if t < acc:
            return idx
    return len(durations) - 1


def _clamp_byte(v):
    return max(0, min(255, int(round(v))))


def _load_mohg_frames(phase2, state_name):
    tag = "p2" if phase2 else "p1"
    key = (tag, state_name)
    cached = _MOHG_SPRITE_CACHE.get(key)
    if cached is not None:
        return cached
    n_frames = _MOHG_STATE_FRAMES.get(state_name, 4)
    path = os.path.join("assets", "sprites", "mohg", f"mohg_{tag}_{state_name}.png")
    right_frames = []
    left_frames = []
    if os.path.exists(path):
        sheet = pygame.image.load(path).convert_alpha()
        sw, sh = sheet.get_size()
        fw = max(1, sw // max(1, n_frames))
        for i in range(n_frames):
            if i * fw + fw <= sw:
                rf = sheet.subsurface(pygame.Rect(i * fw, 0, fw, sh)).copy()
                right_frames.append(rf)
                left_frames.append(pygame.transform.flip(rf, True, False).convert_alpha())
    if not right_frames:
        fb = pygame.Surface((132, 144), pygame.SRCALPHA)
        pygame.draw.rect(fb, (160, 22, 42), (36, 18, 60, 126))
        right_frames = [fb]
        left_frames = [fb]
    _MOHG_SPRITE_CACHE[key] = (right_frames, left_frames)
    return right_frames, left_frames


def _get_bloodflame_pool_frames():
    global _MOHG_POOL_CACHE
    if _MOHG_POOL_CACHE is not None:
        return _MOHG_POOL_CACHE
    path = os.path.join("assets", "sprites", "mohg", "bloodflame_pool.png")
    frames = []
    if os.path.exists(path):
        sheet = pygame.image.load(path).convert_alpha()
        sw, sh = sheet.get_size()
        fw = max(1, sw // 6)
        for i in range(6):
            if i * fw + fw <= sw:
                frames.append(sheet.subsurface(pygame.Rect(i * fw, 0, fw, sh)).copy())
    _MOHG_POOL_CACHE = frames
    return frames


# ======================================================================
# Mohg Combat & Bloodflame VFX
# ======================================================================
class BloodflamePoolVFX(pygame.sprite.Sprite):
    """
    Burning ground bloodflame puddle spawned by Bloodboon / Phase 2 attacks.
    Managed with a hard cap (MAX_BLOODFLAME_POOLS = 8) for rock-solid 60 FPS.
    Damage & bloodloss are ticked via an independent 0.45s timer in Main.py.
    """

    def __init__(self, cx, floor_y, width=108, duration=4.5, base_damage=5, bleed_per_tick=14.0):
        super().__init__()
        self.cx = float(cx)
        self.floor_y = float(floor_y)
        self.width = int(width)
        self.height = 24
        self.duration = float(duration)
        self.timer = 0.0
        self.base_damage = int(base_damage)
        self.bleed_per_tick = float(bleed_per_tick)
        self.alive_flag = True
        self.rect = pygame.Rect(0, 0, self.width, self.height)
        self.rect.midbottom = (int(round(self.cx)), int(round(self.floor_y)))
        self._seed = random.uniform(0.0, 10.0)

    @property
    def anchor_point(self):
        return (int(round(self.cx)), int(round(self.floor_y - self.height * 0.5)))

    def destroy(self):
        self.alive_flag = False
        self.kill()

    def update(self, dt):
        if not self.alive_flag:
            return
        self.timer += dt
        if self.timer >= self.duration:
            self.destroy()

    def draw(self, surface, camera_x, camera_y):
        if not self.alive_flag:
            return
        sr = self.rect.move(-camera_x, -camera_y)
        sw, sh = surface.get_size()
        if sr.right < -20 or sr.left > sw + 20 or sr.bottom < -20 or sr.top > sh + 20:
            return

        fade_in = min(1.0, self.timer / 0.16)
        fade_out = max(0.0, min(1.0, (self.duration - self.timer) / 0.55))
        alpha_k = max(0.0, min(1.0, fade_in * fade_out))
        if alpha_k <= 0.04:
            return

        frames = _get_bloodflame_pool_frames()
        if frames:
            idx = max(0, min(len(frames) - 1, int((self.timer * 9.5 + self._seed) % len(frames))))
            base_img = frames[idx]
            target_w = max(24, int(self.width))
            target_h = base_img.get_height()
            img = base_img if base_img.get_width() == target_w else pygame.transform.scale(base_img, (target_w, target_h))
            if alpha_k < 0.99:
                img = img.copy()
                img.set_alpha(_clamp_byte(255 * alpha_k))
            surface.blit(img, (sr.centerx - target_w // 2, sr.bottom - target_h))
            # Rising ember pixel bubbles above the flames
            for bi in range(2):
                bp = (self.timer * 1.6 + self._seed + bi * 0.47) % 1.0
                bx = sr.left + 14 + int(((bi * 43 + int(self._seed * 17)) % max(12, sr.width - 28)))
                by = sr.bottom - 14 - int(bp * 28)
                col = (255, 224, 152) if bp < 0.5 else (225, 34, 56)
                pygame.draw.rect(surface, col, (bx, by, 3, 3))
        else:
            pygame.draw.rect(surface, (186, 26, 48), (sr.left, sr.bottom - 8, sr.width, 8))


class BloodflameTalonsVFX(pygame.sprite.Sprite):
    """
    Signature Bloodflame Talons:
    - 0.00s..0.60s: 3 crisp glowing crimson-edged claw marks suspended in midair (telegraph)
    - 0.60s..0.82s: Violent bloodflame detonation with active Hitbox + high bleed buildup
    """

    def __init__(
        self,
        cx,
        cy,
        direction,
        damage,
        bleed_amount,
        owner_entity,
        active_hitboxes,
        delay=0.60,
        on_explode_pool=None,
    ):
        super().__init__()
        self.cx = float(cx)
        self.cy = float(cy)
        self.direction = 1 if direction >= 0 else -1
        self.damage = int(damage)
        self.bleed_amount = float(bleed_amount)
        self.owner_entity = owner_entity
        self.active_hitboxes = active_hitboxes
        self.delay = float(delay)
        self.on_explode_pool = on_explode_pool
        self.timer = 0.0
        self.exploded = False
        self.alive_flag = True
        self.hitbox = None
        self.sparks = []

    @property
    def anchor_point(self):
        return (int(round(self.cx)), int(round(self.cy)))

    def destroy(self):
        self.alive_flag = False
        if self.hitbox is not None:
            self.hitbox.destroy()
            self.hitbox = None
        self.kill()

    def update(self, dt):
        if not self.alive_flag:
            return
        self.timer += dt
        if not self.exploded and self.timer >= self.delay:
            self.exploded = True
            hb_rect = pygame.Rect(0, 0, 134, 112)
            hb_rect.center = (int(round(self.cx)), int(round(self.cy)))
            hb = Hitbox(
                owner="boss",
                rect=hb_rect,
                damage=self.damage,
                knockback_x=self.direction * 220.0,
                lifetime=0.14,
                tag="mohg_talons_blast",
            )
            hb.source_entity = self.owner_entity
            hb.bloodloss_amount = self.bleed_amount
            self.hitbox = hb
            if self.owner_entity is not None:
                self.owner_entity.register_hitbox(hb, self.active_hitboxes)
                self.owner_entity.pending_screen_shake = max(self.owner_entity.pending_screen_shake, 6.0)
            elif self.active_hitboxes is not None:
                self.active_hitboxes.append(hb)
            get_audio().play_sfx("blaster_fire")
            for _ in range(16):
                ang = random.uniform(0.0, math.tau)
                spd = random.uniform(110.0, 290.0)
                self.sparks.append([
                    self.cx, self.cy, math.cos(ang) * spd, math.sin(ang) * spd, random.uniform(0.18, 0.34)
                ])
            if callable(self.on_explode_pool):
                self.on_explode_pool(self.cx, 88)

        alive_sparks = []
        for sp in self.sparks:
            sp[0] += sp[2] * dt
            sp[1] += sp[3] * dt
            sp[4] -= dt
            if sp[4] > 0.0:
                alive_sparks.append(sp)
        self.sparks = alive_sparks

        if self.timer >= self.delay + 0.34:
            self.destroy()

    def draw(self, surface, camera_x, camera_y):
        if not self.alive_flag:
            return
        sx = int(round(self.cx - camera_x))
        sy = int(round(self.cy - camera_y))
        if not self.exploded:
            p = min(1.0, self.timer / max(0.01, self.delay))
            # 3 parallel diagonal glowing crimson claw scars charging up
            flash = p > 0.76
            edge_col = (255, 220, 175) if flash else (255, 74, 94)
            core_col = (230, 32, 56) if not flash else (255, 250, 235)
            for idx, off in enumerate((-26, 0, 26)):
                x1 = sx - 44 * self.direction + off // 2
                y1 = sy - 38 + off
                x2 = sx + 44 * self.direction + off // 2
                y2 = sy + 32 + off
                w_outer = int(5 + 5 * p)
                pygame.draw.line(surface, (90, 10, 20), (x1, y1), (x2, y2), w_outer + 4)
                pygame.draw.line(surface, core_col, (x1, y1), (x2, y2), w_outer)
                pygame.draw.line(surface, edge_col, (x1, y1), (x2, y2), max(2, w_outer // 3))
        else:
            bp = min(1.0, (self.timer - self.delay) / 0.30)
            r = int(26 + 58 * (1.0 - (1.0 - bp) ** 2))
            alpha = max(0, int(230 * (1.0 - bp)))
            if alpha > 8:
                blast = pygame.Surface((r * 2 + 8, r * 2 + 8), pygame.SRCALPHA)
                bc = (r + 4, r + 4)
                pygame.draw.circle(blast, (120, 12, 28, int(alpha * 0.72)), bc, r)
                pygame.draw.circle(blast, (235, 36, 58, alpha), bc, max(4, int(r * 0.72)), 5)
                pygame.draw.circle(blast, (255, 196, 130, alpha), bc, max(2, int(r * 0.36)))
                surface.blit(blast, (sx - r - 4, sy - r - 4))

            for px, py, _, _, life in self.sparks:
                sc = (255, 180, 120) if life > 0.15 else (210, 28, 48)
                pygame.draw.rect(surface, sc, (int(px - camera_x) - 2, int(py - camera_y) - 2, 4, 4))


class BloodboonProjectileVFX(pygame.sprite.Sprite):
    """Arcing bloodflame projectile that deals damage on contact and spawns a BloodflamePool on landing."""

    def __init__(
        self,
        x,
        y,
        vx,
        vy,
        floor_y,
        damage,
        bleed_amount,
        owner_entity,
        active_hitboxes,
        on_land_pool=None,
        arena_left=116.0,
        arena_right=1484.0,
        gravity=820.0,
    ):
        super().__init__()
        self.pos_x = float(x)
        self.pos_y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.floor_y = float(floor_y)
        self.gravity = float(gravity)
        self.arena_left = float(arena_left)
        self.arena_right = float(arena_right)
        self.on_land_pool = on_land_pool
        self.alive_flag = True
        self.timer = 0.0
        self.trail = []

        hb = Hitbox(
            owner="boss",
            rect=pygame.Rect(0, 0, 28, 28),
            damage=int(damage),
            knockback_x=(160.0 if vx >= 0 else -160.0),
            lifetime=None,
            tag="mohg_bloodboon_orb",
        )
        hb.source_entity = owner_entity
        hb.bloodloss_amount = float(bleed_amount)
        hb.vfx_owner = self
        hb.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))
        self.hitbox = hb
        if owner_entity is not None:
            owner_entity.register_hitbox(hb, active_hitboxes)
        elif active_hitboxes is not None:
            active_hitboxes.append(hb)

    @property
    def anchor_point(self):
        return (int(round(self.pos_x)), int(round(self.pos_y)))

    def destroy(self):
        self.alive_flag = False
        if self.hitbox is not None:
            self.hitbox.destroy()
            self.hitbox = None
        self.kill()

    def update(self, dt):
        if not self.alive_flag:
            return
        self.timer += dt
        self.trail.append((self.pos_x, self.pos_y))
        if len(self.trail) > 7:
            self.trail.pop(0)

        self.vy += self.gravity * dt
        self.pos_x += self.vx * dt
        self.pos_y += self.vy * dt

        if self.pos_x <= self.arena_left or self.pos_x >= self.arena_right:
            self.pos_x = max(self.arena_left + 12.0, min(self.arena_right - 12.0, self.pos_x))
            self.vx = 0.0

        if self.hitbox is not None:
            self.hitbox.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))

        if self.pos_y >= self.floor_y - 4.0 or self.timer >= 3.2:
            if callable(self.on_land_pool):
                self.on_land_pool(self.pos_x, 108)
            self.destroy()

    def draw(self, surface, camera_x, camera_y):
        if not self.alive_flag:
            return
        for idx, (tx, ty) in enumerate(self.trail):
            r = max(3, int(3 + idx * 1.4))
            pygame.draw.circle(
                surface,
                (145, 16, 34),
                (int(round(tx - camera_x)), int(round(ty - camera_y))),
                r,
            )
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        pygame.draw.circle(surface, (110, 12, 24), (sx, sy), 13)
        pygame.draw.circle(surface, (225, 32, 54), (sx, sy), 9)
        pygame.draw.circle(surface, (255, 200, 130), (sx, sy), 4)


class MohgSlashArcVFX(pygame.sprite.Sprite):
    """Crisp crimson-gold crescent slash or ground thrust-tug eruption VFX."""

    def __init__(self, x, y, direction, width=150, height=90, duration=0.22, kind="sweep"):
        super().__init__()
        self.x = float(x)
        self.y = float(y)
        self.direction = 1 if direction >= 0 else -1
        self.width = int(width)
        self.height = int(height)
        self.duration = float(duration)
        self.kind = kind
        self.timer = 0.0
        self.alive_flag = True

    @property
    def anchor_point(self):
        return (int(round(self.x)), int(round(self.y)))

    def destroy(self):
        self.alive_flag = False
        self.kill()

    def update(self, dt):
        self.timer += dt
        if self.timer >= self.duration:
            self.destroy()

    def draw(self, surface, camera_x, camera_y):
        if not self.alive_flag:
            return
        p = min(1.0, self.timer / max(0.01, self.duration))
        alpha = max(0, int(240 * (1.0 - p * 0.85)))
        sx = int(round(self.x - camera_x))
        sy = int(round(self.y - camera_y))

        if self.kind == "tug_burst":
            # Violent upward crimson bloodflame pillar burst on delayed trident tug
            bw = int(self.width * (0.75 + 0.35 * p))
            bh = int(self.height * (0.65 + 0.55 * (1.0 - (1.0 - p) ** 2)))
            s = pygame.Surface((bw + 8, bh + 8), pygame.SRCALPHA)
            pygame.draw.rect(s, (125, 14, 30, int(alpha * 0.72)), (4, 4, bw, bh), border_radius=6)
            pygame.draw.rect(s, (235, 36, 58, alpha), (12, 6, max(6, bw - 16), bh), border_radius=4)
            pygame.draw.rect(s, (255, 205, 135, alpha), (bw // 2 - 6, 8, 12, bh - 8))
            surface.blit(s, (sx - bw // 2 - 4, sy - bh))
            return

        # Wide crescent spear sweep arc
        s = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        if self.direction > 0:
            pts = [
                (8, 14),
                (self.width - 18, 22),
                (self.width - 4, self.height // 2),
                (self.width - 22, self.height - 16),
                (10, self.height - 10),
                (self.width // 2 + 12, self.height // 2),
            ]
        else:
            pts = [
                (self.width - 8, 14),
                (18, 22),
                (4, self.height // 2),
                (22, self.height - 16),
                (self.width - 10, self.height - 10),
                (self.width // 2 - 12, self.height // 2),
            ]
        pygame.draw.polygon(s, (140, 14, 32, int(alpha * 0.65)), pts)
        pygame.draw.polygon(s, (235, 38, 62, alpha), pts, 4)
        pygame.draw.polygon(s, (255, 212, 145, alpha), pts, 1)
        surface.blit(s, (sx - self.width // 2, sy - self.height // 2))


class NihilShockwaveVFX(pygame.sprite.Sprite):
    """Expanding full-arena crimson shockwave & vertical blood rite pulse during NIHIL!"""

    _SHARED_WASH = None
    _SHARED_RING = None

    def __init__(self, cx, cy, duration=0.72):
        super().__init__()
        self.cx = float(cx)
        self.cy = float(cy)
        self.duration = max(0.05, float(duration))
        self.timer = 0.0
        self.alive_flag = True

    @property
    def anchor_point(self):
        return (int(round(self.cx)), int(round(self.cy)))

    def destroy(self):
        self.alive_flag = False
        self.kill()

    def update(self, dt):
        self.timer += dt
        if self.timer >= self.duration:
            self.destroy()

    def draw(self, surface, camera_x, camera_y):
        if not self.alive_flag:
            return
        p = max(0.0, min(1.0, self.timer / self.duration))
        ease = 1.0 - (1.0 - p) ** 3
        alpha = _clamp_byte(235 * (1.0 - p))
        if alpha <= 4:
            return
        sx = int(round(self.cx - camera_x))
        sy = int(round(self.cy - camera_y))

        sw, sh = surface.get_size()
        if NihilShockwaveVFX._SHARED_WASH is None or NihilShockwaveVFX._SHARED_WASH.get_size() != (sw, sh):
            NihilShockwaveVFX._SHARED_WASH = pygame.Surface((sw, sh), pygame.SRCALPHA)
            NihilShockwaveVFX._SHARED_RING = pygame.Surface((sw, sh), pygame.SRCALPHA)

        # 1. Full-screen subtle crimson blood-rite wash (reused buffer — zero per-frame alloc!)
        wash = NihilShockwaveVFX._SHARED_WASH
        wash.fill((150, 10, 26, _clamp_byte(72 * (1.0 - p))))
        surface.blit(wash, (0, 0))

        # 2. Vertical crimson pillar + expanding shockwave ring on single reused buffer
        ring_surf = NihilShockwaveVFX._SHARED_RING
        ring_surf.fill((0, 0, 0, 0))
        pw = max(6, int(96 * (1.0 - p * 0.65)))
        inner_w = max(2, pw // 3)
        pygame.draw.rect(ring_surf, (215, 26, 48, _clamp_byte(alpha * 0.52)), (sx - pw // 2, 0, pw, sh))
        pygame.draw.rect(ring_surf, (255, 190, 140, _clamp_byte(alpha * 0.72)), (sx - inner_w // 2, 0, inner_w, sh))

        rad = max(8, int(32 + 760 * ease))
        pygame.draw.circle(ring_surf, (225, 32, 56, alpha), (sx, sy), rad, max(3, int(12 * (1.0 - p * 0.6))))
        pygame.draw.circle(ring_surf, (255, 210, 150, _clamp_byte(alpha * 0.8)), (sx, sy), max(6, rad - 10), 2)
        surface.blit(ring_surf, (0, 0))


# ======================================================================
# Mohg, Lord of Blood — Boss Entity
# ======================================================================
class Mohg(BaseBoss):
    """Hidden Sewer Special Boss: Mohg, Lord of Blood."""

    STATE_CURSE_CAST = "CURSE_CAST"
    STATE_NIHIL = "NIHIL_RITUAL"
    STATE_STAGGER = "STAGGER"

    def __init__(
        self,
        target_player,
        start_x=1160,
        ground_y=656,
        game_map=None,
        difficulty_id=DEFAULT_DIFFICULTY,
        arena_bounds=(116.0, 1484.0, 0.0, 656.0),
    ):
        self.difficulty_id = normalize_difficulty(difficulty_id)
        dcfg = get_difficulty_config(self.difficulty_id)
        self.proj_speed_mult = float(dcfg["boss_speed_mult"])
        self.diff_cooldown_mult = {
            "normal": 1.50,
            "hard": 1.22,
            "hell": 1.00,
        }.get(self.difficulty_id, 1.0)
        scaled_max_hp = scale_hp(260, self.difficulty_id)

        self.arena_left_x = float(arena_bounds[0])
        self.arena_right_x = float(arena_bounds[1])
        self.arena_floor_y = float(arena_bounds[3])

        super().__init__(
            target_player=target_player,
            boss_name="MOHG, LORD OF BLOOD",
            start_x=start_x,
            ground_y=ground_y,
            game_map=game_map,
            max_hp=scaled_max_hp,
            move_speed=170.0,
            collision_size=(58, 126),
            hurtbox_size=(54, 122),
        )

        # Preserve full Phase 1 -> NIHIL! -> Phase 2 experience on all 3 difficulties
        self.phase = 1
        self.phase2_triggered = False
        self.dormant = True
        self.waiting_for_dialogue = False

        # Curse countdown thresholds & player orbiting blood rings (pure ASCII for crisp Pixel Font glyphs!)
        if self.difficulty_id == "normal":
            self.curse_thresholds = [(0.75, "DUO"), (0.55, "UNUS")]
            self.max_blood_rings = 2
        else:
            self.curse_thresholds = [(0.85, "TRES"), (0.70, "DUO"), (0.55, "UNUS")]
            self.max_blood_rings = 3
        self.curse_index = 0
        self.player_blood_rings = 0
        self.active_callout_text = ""
        self.active_callout_timer = 0.0

        # NIHIL! ritual tracking
        self.nihil_chant_index = 0
        self.nihil_chant_timer = 0.0
        self.nihil_interval = 1.35  # > player flask drink duration (0.88s) for fair survival!
        self.pending_nihil_pulse = None  # consumed by Main.py each chant

        # Sub-phase timers & pose state for procedural pixel animation
        self.sub_step = 0
        self.pose = "IDLE"          # IDLE, WALK, RAISE, SWEEP_WINDUP, SWEEP, THRUST, TUG, TALONS, DIVE_UP, DIVE_AIM, DIVE, STAGGER, DYING
        self.glint_active = False   # Bright parry cue flash on weapon tip
        self.stagger_timer = 0.0
        self.wing_anim = 0.0
        self.fly_offset_y = 0.0
        self.dive_vx = 0.0
        self.dive_vy = 0.0
        self.dive_target = (float(start_x), float(ground_y))
        self.rain_dropped = 0
        self.attack_dir = -1

        # Tracked active bloodflame pools (hard cap = 8)
        self.bloodflame_pools = []

        # Intro Cutscene ("emerge" -> "dialogue" -> "title_card" -> "done") & Defeat Banner
        self.title_card_active = False
        self.title_card_timer = 0.0
        self.title_card_style = "mohg"
        self.intro_duration = 1.35
        self.intro_emerge_duration = 2.20
        self.intro_phase = "idle"
        self.intro_dialogue_requested = False
        self.intro_quick_retry = False
        self._intro_ignited = False
        self._emerge_particles = []
        self.demigod_felled_timer = 0.0
        self._death_alpha = 255.0
        self._death_particles = []

        # Skill cooldowns
        self.skill_cooldowns = {
            BossState.ATTACK_1: 0.6,
            BossState.ATTACK_2: 1.4,
            BossState.ATTACK_3: 2.0,
            BossState.ATTACK_4: 2.4,
            BossState.ATTACK_5: 2.6,
        }
        self._last_vfx_group = None
        self._last_active_hitboxes = None

        # Pre-baked sprite canvas (feet anchored at midbottom)
        self._canvas_w = 260
        self._canvas_h = 220
        self.image = pygame.Surface((self._canvas_w, self._canvas_h), pygame.SRCALPHA)
        self.rect = self.image.get_rect()
        self._title_font_big = get_pixel_font(44)
        self._title_font_sub = get_pixel_font(20)
        self._callout_font = get_pixel_font(48)
        self._felled_font = get_pixel_font(54)
        self._render_sprite()
        self.sync_boxes()

    def _dmg(self, base):
        return scale_damage(base, self.difficulty_id)

    def _bleed(self, base):
        mult = float(get_difficulty_config(self.difficulty_id)["enemy_damage_mult"])
        return max(4.0, round(float(base) * (0.70 + 0.30 * mult), 1))

    def get_nihil_pulse_damage(self):
        """
        Difficulty-calibrated mandatory damage per NIHIL! chant (scaled by active blood rings).
        At max rings: NORMAL = 11 (33 total), HARD = 17 (51 total), HELL = 22 (66 total).
        """
        rings = max(0, min(self.max_blood_rings, int(self.player_blood_rings)))
        if self.difficulty_id == "normal":
            table = {0: 4, 1: 6, 2: 11}
            return table.get(rings, 11)
        if self.difficulty_id == "hard":
            table = {0: 5, 1: 7, 2: 12, 3: 17}
            return table.get(rings, 17)
        table = {0: 6, 1: 9, 2: 15, 3: 22}
        return table.get(rings, 22)

    def spawn_bloodflame_pool(self, cx, width=108, duration=4.5):
        """Spawn a ground BloodflamePoolVFX while enforcing MAX_BLOODFLAME_POOLS = 8."""
        self.bloodflame_pools = [p for p in self.bloodflame_pools if p.alive_flag]
        while len(self.bloodflame_pools) >= MAX_BLOODFLAME_POOLS:
            oldest = self.bloodflame_pools.pop(0)
            oldest.destroy()

        clamped_x = max(self.arena_left_x + width * 0.5, min(self.arena_right_x - width * 0.5, float(cx)))
        pool = BloodflamePoolVFX(
            cx=clamped_x,
            floor_y=self.arena_floor_y,
            width=width,
            duration=duration,
            base_damage=self._dmg(5),
            bleed_per_tick=self._bleed(14.0),
        )
        self.bloodflame_pools.append(pool)
        self.register_vfx(pool, self._last_vfx_group)
        return pool

    def begin_intro_cutscene(self, quick_retry=False):
        self.dormant = False
        self.state = BossState.INTRO
        self.attack_phase = AttackPhase.NONE
        self.state_timer = 0.0
        self.intro_progress = 0.0
        self.intro_quick_retry = bool(quick_retry)
        self.intro_emerge_duration = 0.65 if self.intro_quick_retry else 2.20
        self.intro_phase = "emerge"
        self.intro_dialogue_requested = False
        self.waiting_for_dialogue = False
        self.title_card_active = False
        self.title_card_timer = 0.0
        self._intro_ignited = False
        self._emerge_particles = []
        self.pose = "EMERGE"
        self.face_target()
        get_audio().play_sfx("encounter")

    def on_intro_dialogue_done(self):
        """Advance cleanly from pre-battle Dialogue into the MOHG, LORD OF BLOOD Title Card."""
        if self.state != BossState.INTRO:
            return
        self.waiting_for_dialogue = False
        self.intro_dialogue_requested = False
        self.intro_phase = "title_card"
        self.state_timer = 0.0
        self.title_card_active = True
        self.title_card_timer = 0.0
        self.pose = "RAISE"
        self.glint_active = True
        get_audio().play_sfx("encounter")

    def skip_intro_to_fight(self):
        """Instant skip (used on retries via ESC) directly into active combat."""
        self.dormant = False
        self.waiting_for_dialogue = False
        self.intro_dialogue_requested = False
        self.title_card_active = False
        self.title_card_timer = 0.0
        self.intro_phase = "done"
        self.intro_progress = 1.0
        self.glint_active = False
        self._emerge_particles.clear()
        self.state = BossState.CHASE
        self.state_timer = 0.0
        self.pose = "IDLE"

    def on_parried(self):
        """Reward Perfect Parry on Mohg's melee sweep or winged dive with a clean stagger window."""
        if self.state in (BossState.DYING, self.STATE_NIHIL, BossState.INTRO):
            return
        self._clear_melee_hitbox()
        self.glint_active = False
        self.fly_offset_y = 0.0
        self.pos_y = self.arena_floor_y
        self.velocity_y = 0.0
        self.state = self.STATE_STAGGER
        self.attack_phase = AttackPhase.NONE
        self.state_timer = 0.0
        self.stagger_timer = 1.35
        self.pose = "STAGGER"
        self.hit_flash_timer = 0.20

    def take_damage(self, amount, force_kill=False):
        if self.is_dead or self.state == BossState.DYING or self.dormant:
            return False
        if not force_kill and self.state == BossState.INTRO:
            return False
        if not force_kill and self.hit_invuln_timer > 0.0:
            return False

        dmg = float(amount)
        if not force_kill and self.state == self.STATE_NIHIL:
            # 70% damage reduction during NIHIL! ritual so the 3 chants cannot be skipped prematurely
            dmg = max(1.0, round(dmg * 0.30, 1))
            self.hp = max(1.0, self.hp - dmg)
            self.hit_flash_timer = 0.08
            self.hit_invuln_timer = 0.08
            return True

        self.hp = max(0.0, self.hp - dmg)
        self.hit_flash_timer = 0.12
        self.hit_invuln_timer = 0.08

        if self.hp <= 0.0:
            self._enter_dying_state()
        return True

    def be_attacked(self, damage=10):
        return self.take_damage(damage, force_kill=False)

    def force_debug_kill(self):
        """Used by DEBUG_MODE [K] Kill Boss to trigger Mohg's full death & drop cleanly."""
        self.dormant = False
        self.title_card_active = False
        self.player_blood_rings = 0
        self.take_damage(self.max_hp * 10.0, force_kill=True)

    def _enter_dying_state(self):
        self._clear_melee_hitbox()
        self.clear_owned_attacks()
        self.bloodflame_pools.clear()
        self.player_blood_rings = 0
        self.pending_nihil_pulse = None
        self.glint_active = False
        self.fly_offset_y = 0.0
        self.pos_y = self.arena_floor_y
        self.velocity_y = 0.0
        self.state = BossState.DYING
        self.attack_phase = AttackPhase.NONE
        self.state_timer = 0.0
        self.pose = "DYING"
        self.invincible = True
        self.demigod_felled_timer = 2.45
        self._death_alpha = 255.0
        self._death_particles = []
        self.pending_death_hitstop = 0.16
        self.pending_screen_shake = 10.0
        get_audio().play_sfx("jce_shatter")
        get_audio().play_sfx("level_clear")

    def sync_boxes(self):
        px = int(round(self.pos_x))
        py = int(round(self.pos_y - self.fly_offset_y))
        self.collision_rect.midbottom = (px, py)
        self.hurtbox.midbottom = (px, py)
        self.hitbox = self.hurtbox
        self.rect = self.image.get_rect()
        # Exact 0px grounding: generated 264x216 frames anchor Mohg's robe hem at bottom row!
        self.rect.midbottom = (px, py)

    def _clamp_arena_x(self):
        half_w = self.collision_rect.width * 0.5 + 8.0
        self.pos_x = max(self.arena_left_x + half_w, min(self.arena_right_x - half_w, self.pos_x))

    # ------------------------------------------------------------------
    # Main Per-Frame Update
    # ------------------------------------------------------------------
    def update(self, dt=1 / 60, active_hitboxes=None, vfx_group=None, map_width=1600):
        self._last_vfx_group = vfx_group
        self._last_active_hitboxes = active_hitboxes
        self.bloodflame_pools = [p for p in self.bloodflame_pools if p.alive_flag]
        self.wing_anim += dt

        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        if self.hit_invuln_timer > 0.0:
            self.hit_invuln_timer = max(0.0, self.hit_invuln_timer - dt)
        if self.active_callout_timer > 0.0:
            self.active_callout_timer = max(0.0, self.active_callout_timer - dt)
            if self.active_callout_timer <= 0.0:
                self.active_callout_text = ""

        # Dormant wait before player enters trigger line
        if self.dormant:
            self.pose = "IDLE"
            self.pos_y = self.arena_floor_y
            self.face_target()
            self._render_sprite()
            self.sync_boxes()
            return

        # Tick cooldowns
        for k in list(self.skill_cooldowns.keys()):
            if self.skill_cooldowns[k] > 0.0:
                self.skill_cooldowns[k] = max(0.0, self.skill_cooldowns[k] - dt)

        # Gravity when grounded / not in winged flight
        if self.state != BossState.ATTACK_4:
            self.fly_offset_y = max(0.0, self.fly_offset_y - 420.0 * dt)
            self.pos_y = self.arena_floor_y
            self.on_ground = True

        # State Dispatch
        if self.state == BossState.DYING:
            self._update_dying(dt)
        elif self.state == BossState.INTRO:
            self._update_intro(dt)
        elif self.state == self.STATE_STAGGER:
            self._update_stagger(dt)
        elif self.state == self.STATE_NIHIL:
            self._update_nihil_ritual(dt, vfx_group)
        elif self.state == self.STATE_CURSE_CAST:
            self._update_curse_cast(dt, active_hitboxes, vfx_group)
        elif self.state == BossState.ATTACK_1:
            self._update_attack_1_spear_tug(dt, active_hitboxes, vfx_group)
        elif self.state == BossState.ATTACK_2:
            self._update_attack_2_bloodflame_talons(dt, active_hitboxes, vfx_group)
        elif self.state == BossState.ATTACK_3:
            self._update_attack_3_bloodboon(dt, active_hitboxes, vfx_group)
        elif self.state == BossState.ATTACK_4:
            self._update_attack_4_winged_assault(dt, active_hitboxes, vfx_group)
        elif self.state == BossState.ATTACK_5:
            self._update_attack_5_wide_bloodboon(dt, active_hitboxes, vfx_group)
        elif self.state == BossState.COOLDOWN:
            self._update_cooldown(dt)
        else:
            self._update_chase_and_decide(dt)

        self._clamp_arena_x()
        self._render_sprite()
        self.sync_boxes()

    def _update_intro(self, dt):
        self.face_target()
        # Update rising blood-mist & ember emergence particles
        alive_ep = []
        for p in self._emerge_particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
            if p[4] > 0.0:
                alive_ep.append(p)
        self._emerge_particles = alive_ep

        if self.intro_phase == "emerge":
            self.state_timer += dt
            em_p = min(1.0, self.state_timer / max(0.1, self.intro_emerge_duration))
            self.intro_progress = em_p * 0.55
            self.pose = "EMERGE"
            self.glint_active = (0.68 <= em_p <= 0.90)
            if not self._intro_ignited and em_p >= 0.72:
                self._intro_ignited = True
                self.pending_screen_shake = max(self.pending_screen_shake, 5.5)
                get_audio().play_sfx("blaster_fire")
            if random.random() < min(1.0, dt * 40.0):
                self._emerge_particles.append([
                    self.pos_x + random.uniform(-44.0, 44.0),
                    self.pos_y - random.uniform(4.0, 118.0),
                    random.uniform(-22.0, 22.0),
                    random.uniform(-115.0, -45.0),
                    random.uniform(0.35, 0.75),
                    random.choice(((225, 34, 58), (150, 16, 36), (255, 198, 122), (96, 12, 26))),
                ])
            if self.state_timer >= self.intro_emerge_duration:
                self.intro_phase = "dialogue"
                self.waiting_for_dialogue = True
                self.intro_dialogue_requested = True
                self.state_timer = 0.0
                self.glint_active = False
                self.pose = "IDLE"
            return

        if self.intro_phase == "dialogue":
            self.intro_progress = 0.58
            self.pose = "IDLE"
            # Subtle ominous ember drift while Mohg speaks
            if random.random() < min(1.0, dt * 10.0):
                self._emerge_particles.append([
                    self.pos_x + random.uniform(-34.0, 34.0),
                    self.pos_y - random.uniform(10.0, 96.0),
                    random.uniform(-12.0, 12.0),
                    random.uniform(-65.0, -28.0),
                    random.uniform(0.4, 0.8),
                    random.choice(((200, 30, 52), (200, 168, 107))),
                ])
            return

        # Phase 3: "title_card" -> ease camera back out & begin combat
        self.state_timer += dt
        self.title_card_timer = self.state_timer
        tc_p = min(1.0, self.state_timer / max(0.1, self.intro_duration))
        self.intro_progress = 0.60 + 0.40 * tc_p
        self.pose = "RAISE"
        self.glint_active = (tc_p < 0.35)
        if self.state_timer >= self.intro_duration:
            self.title_card_active = False
            self.glint_active = False
            self.intro_phase = "done"
            self.intro_progress = 1.0
            self.state = BossState.CHASE
            self.state_timer = 0.0
            self.pose = "IDLE"

    def _update_stagger(self, dt):
        self.stagger_timer -= dt
        self.pose = "STAGGER"
        if self.stagger_timer <= 0.0:
            self.state = BossState.COOLDOWN
            self.state_timer = 0.0
            self.cooldown_duration = 0.35 * self.diff_cooldown_mult

    def _update_dying(self, dt):
        self.state_timer += dt
        if self.demigod_felled_timer > 0.0:
            self.demigod_felled_timer = max(0.0, self.demigod_felled_timer - dt)
        self.pose = "DYING"
        # Spawn rising crimson embers & ash dissolving Mohg's silhouette
        if self.state_timer < 1.9 and random.random() < min(1.0, dt * 36.0):
            self._death_particles.append([
                self.pos_x + random.uniform(-38, 38),
                self.pos_y - random.uniform(12, 128),
                random.uniform(-28, 28),
                random.uniform(-110, -45),
                random.uniform(0.45, 0.85),
                random.choice(((220, 32, 54), (160, 20, 38), (200, 168, 107), (95, 85, 95))),
            ])
        alive_p = []
        for p in self._death_particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
            if p[4] > 0.0:
                alive_p.append(p)
        self._death_particles = alive_p

        if self.state_timer > 0.45:
            fade_t = min(1.0, (self.state_timer - 0.45) / 1.45)
            self._death_alpha = max(0.0, 255.0 * (1.0 - fade_t))

        if self.state_timer >= 2.45:
            self.is_dead = True
            self.kill()

    def _check_threshold_triggers(self):
        """Check Phase 1 TRĒS/DUO/ŪNUS curses & 50% NIHIL! transition."""
        hp_ratio = self.hp / max(1.0, self.max_hp)
        if not self.phase2_triggered and hp_ratio <= 0.50:
            # Ensure player has at least 1 ring if burst straight through Phase 1 (e.g. DEBUG 3x)
            if self.player_blood_rings == 0 and self.curse_index == 0:
                self.player_blood_rings = min(self.max_blood_rings, 1)
            self._start_nihil_ritual()
            return True

        if not self.phase2_triggered and self.curse_index < len(self.curse_thresholds):
            thresh, word = self.curse_thresholds[self.curse_index]
            if hp_ratio <= thresh:
                self.curse_index += 1
                self._start_curse_cast(word)
                return True
        return False

    def _start_curse_cast(self, word):
        self._clear_melee_hitbox()
        self.state = self.STATE_CURSE_CAST
        self.attack_phase = AttackPhase.WINDUP
        self.state_timer = 0.0
        self.sub_step = 0
        self.face_target()
        self.attack_dir = self.facing_dir
        self.pose = "RAISE"
        self.active_callout_text = word
        self.active_callout_timer = 1.15
        self.player_blood_rings = min(self.max_blood_rings, self.player_blood_rings + 1)
        self.pending_screen_shake = 5.5
        get_audio().play_sfx("encounter")

    def _update_curse_cast(self, dt, active_hitboxes, vfx_group):
        self.state_timer += dt
        if self.sub_step == 0:
            # 0.00s..0.52s: Raise trident, chant TRĒS/DUO/ŪNUS, ring locks onto player
            self.pose = "RAISE"
            self.glint_active = self.state_timer >= 0.32
            if self.state_timer >= 0.52:
                self.sub_step = 1
                self.state_timer = 0.0
                self.glint_active = False
                self.pose = "SWEEP"
                # Forward-only wide sweep (standing behind Mohg is safe punish/heal window!)
                hb_rect = pygame.Rect(0, 0, 165, 92)
                hb_rect.midbottom = (int(round(self.pos_x + self.attack_dir * 92)), int(round(self.pos_y - 10)))
                hb = Hitbox(
                    owner="boss",
                    rect=hb_rect,
                    damage=self._dmg(15),
                    knockback_x=self.attack_dir * 260.0,
                    lifetime=0.16,
                    tag="mohg_curse_sweep",
                )
                hb.source_entity = self
                hb.parryable = True
                hb.bloodloss_amount = self._bleed(18.0)
                self.current_melee_hitbox = hb
                self.register_hitbox(hb, active_hitboxes)
                self.register_vfx(
                    MohgSlashArcVFX(hb_rect.centerx, hb_rect.centery, self.attack_dir, 175, 92, 0.22),
                    vfx_group,
                )
                get_audio().play_sfx("yamato_slash")
        else:
            if self.state_timer >= 0.16:
                self._clear_melee_hitbox()
                self.pose = "IDLE"
            if self.state_timer >= 0.52:
                self.state = BossState.COOLDOWN
                self.state_timer = 0.0
                self.cooldown_duration = 0.45 * self.diff_cooldown_mult

    def _start_nihil_ritual(self):
        self._clear_melee_hitbox()
        self.phase2_triggered = True
        self.state = self.STATE_NIHIL
        self.attack_phase = AttackPhase.ACTIVE
        self.state_timer = 0.0
        self.nihil_chant_index = 0
        self.nihil_chant_timer = 0.55  # brief 0.55s warning before 1st NIHIL!
        self.pose = "RAISE"
        self.glint_active = False
        self.face_target()
        self.active_callout_text = "NIHIL!"
        self.active_callout_timer = 0.65
        get_audio().play_sfx("blaster_charge")

    def _update_nihil_ritual(self, dt, vfx_group):
        self.state_timer += dt
        self.nihil_chant_timer -= dt
        self.pose = "RAISE"

        if self.nihil_chant_index < 3 and self.nihil_chant_timer <= 0.0:
            self.nihil_chant_index += 1
            self.nihil_chant_timer = self.nihil_interval
            self.active_callout_text = "NIHIL!"
            self.active_callout_timer = 0.85
            self.pending_screen_shake = 9.0
            # Heal Mohg 5% max HP per chant (15% total across 3 chants)
            heal_amt = max(1.0, round(self.max_hp * 0.05, 1))
            self.hp = min(self.max_hp, self.hp + heal_amt)
            # Emit full-arena crimson shockwave & queue ritual hit for Main.py
            self.register_vfx(
                NihilShockwaveVFX(self.pos_x, self.pos_y - 110.0, duration=0.72),
                vfx_group,
            )
            self.pending_nihil_pulse = {
                "chant": self.nihil_chant_index,
                "damage": self.get_nihil_pulse_damage(),
                "bleed": self._bleed(18.0),
            }
            get_audio().play_sfx("blue_soul_slam")
            get_audio().play_sfx("jce_shatter")

        # After 3rd NIHIL! + 0.65s settle -> clear blood rings & awaken Phase 2 winged form!
        if self.nihil_chant_index >= 3 and self.nihil_chant_timer <= (self.nihil_interval - 0.65):
            self.phase = 2
            self.player_blood_rings = 0
            self.boss_speed = 200.0
            self.state = BossState.COOLDOWN
            self.state_timer = 0.0
            self.cooldown_duration = 0.55 * self.diff_cooldown_mult
            self.pose = "IDLE"
            # Splash two flanking ritual bloodflame pools as Phase 2 starts
            self.spawn_bloodflame_pool(self.pos_x - 140.0, width=96, duration=4.2)
            self.spawn_bloodflame_pool(self.pos_x + 140.0, width=96, duration=4.2)

    def _update_cooldown(self, dt):
        self.state_timer += dt
        self.pose = "IDLE"
        self.face_target()
        if self._check_threshold_triggers():
            return
        if self.state_timer >= self.cooldown_duration:
            self.state = BossState.CHASE
            self.state_timer = 0.0

    def _update_chase_and_decide(self, dt):
        self.state_timer += dt
        if self._check_threshold_triggers():
            return

        self.face_target()
        dx = float(self.target.pos_x - self.pos_x) if self.target is not None else 0.0
        dist = abs(dx)

        # Smooth stalk toward medium melee range
        if dist > 148.0:
            move_dir = 1.0 if dx > 0 else -1.0
            self.pos_x += move_dir * self.boss_speed * dt
            self.pose = "WALK"
        else:
            self.pose = "IDLE"

        if self.state_timer < 0.25:
            return

        # Select ready skill based on Phase & distance
        candidates = []
        if dist <= 290.0 and self.skill_cooldowns.get(BossState.ATTACK_1, 0.0) <= 0.0:
            candidates.append(BossState.ATTACK_1)
            candidates.append(BossState.ATTACK_1)
        if dist <= 460.0 and self.skill_cooldowns.get(BossState.ATTACK_2, 0.0) <= 0.0:
            candidates.append(BossState.ATTACK_2)
        if dist >= 165.0 and self.skill_cooldowns.get(BossState.ATTACK_3, 0.0) <= 0.0:
            candidates.append(BossState.ATTACK_3)
        if self.phase >= 2:
            if self.skill_cooldowns.get(BossState.ATTACK_4, 0.0) <= 0.0:
                candidates.append(BossState.ATTACK_4)
                candidates.append(BossState.ATTACK_4)
            if self.skill_cooldowns.get(BossState.ATTACK_5, 0.0) <= 0.0:
                candidates.append(BossState.ATTACK_5)

        if not candidates:
            return

        chosen = random.choice(candidates)
        self._begin_attack(chosen)

    def _begin_attack(self, state_id):
        self._clear_melee_hitbox()
        self.state = state_id
        self.attack_phase = AttackPhase.WINDUP
        self.state_timer = 0.0
        self.sub_step = 0
        self.glint_active = False
        self.face_target()
        self.attack_dir = self.facing_dir

    # ------------------------------------------------------------------
    # ATTACK_1: Trident Wide Sweep -> Ground Thrust -> Delayed Tug Burst
    # ------------------------------------------------------------------
    def _update_attack_1_spear_tug(self, dt, active_hitboxes, vfx_group):
        self.state_timer += dt
        # Step 0: 0.48s slow sweep windup with bright parry glint
        if self.sub_step == 0:
            self.pose = "SWEEP_WINDUP"
            self.glint_active = self.state_timer >= 0.22
            if self.state_timer >= 0.48:
                self.sub_step = 1
                self.state_timer = 0.0
                self.glint_active = False
                self.pose = "SWEEP"
                self.pos_x += self.attack_dir * 38.0
                hb_rect = pygame.Rect(0, 0, 176, 94)
                hb_rect.midbottom = (int(round(self.pos_x + self.attack_dir * 96)), int(round(self.pos_y - 12)))
                hb = Hitbox(
                    owner="boss",
                    rect=hb_rect,
                    damage=self._dmg(16),
                    knockback_x=self.attack_dir * 260.0,
                    lifetime=0.14,
                    tag="mohg_spear_sweep",
                )
                hb.source_entity = self
                hb.parryable = True
                hb.bloodloss_amount = self._bleed(22.0)
                self.current_melee_hitbox = hb
                self.register_hitbox(hb, active_hitboxes)
                self.register_vfx(
                    MohgSlashArcVFX(hb_rect.centerx, hb_rect.centery, self.attack_dir, 184, 96, 0.22),
                    vfx_group,
                )
                get_audio().play_sfx("yamato_slash")
                if self.phase >= 2:
                    self.spawn_bloodflame_pool(self.pos_x + self.attack_dir * 130.0, width=92, duration=4.2)

        # Step 1: Sweep active -> short prep into forward ground thrust
        elif self.sub_step == 1:
            if self.state_timer >= 0.14:
                self._clear_melee_hitbox()
            if self.state_timer >= 0.30:
                self.sub_step = 2
                self.state_timer = 0.0
                self.face_target()
                self.attack_dir = self.facing_dir
                self.pose = "THRUST"
                self.pos_x += self.attack_dir * 66.0
                hb_rect = pygame.Rect(0, 0, 140, 74)
                hb_rect.midbottom = (int(round(self.pos_x + self.attack_dir * 86)), int(round(self.pos_y)))
                hb = Hitbox(
                    owner="boss",
                    rect=hb_rect,
                    damage=self._dmg(14),
                    knockback_x=self.attack_dir * 190.0,
                    lifetime=0.12,
                    tag="mohg_spear_thrust",
                )
                hb.source_entity = self
                hb.parryable = True
                hb.bloodloss_amount = self._bleed(18.0)
                self.current_melee_hitbox = hb
                self.register_hitbox(hb, active_hitboxes)
                get_audio().play_sfx("slash")

        # Step 2: Embedded trident delayed hold (0.38s) -> violent wrench tug 2nd hitbox!
        elif self.sub_step == 2:
            if self.state_timer >= 0.12:
                self._clear_melee_hitbox()
            self.glint_active = self.state_timer >= 0.24
            if self.state_timer >= 0.38:
                self.sub_step = 3
                self.state_timer = 0.0
                self.glint_active = False
                self.pose = "TUG"
                tug_x = self.pos_x + self.attack_dir * 102.0
                hb_rect = pygame.Rect(0, 0, 126, 118)
                hb_rect.midbottom = (int(round(tug_x)), int(round(self.pos_y)))
                hb = Hitbox(
                    owner="boss",
                    rect=hb_rect,
                    damage=self._dmg(18),
                    knockback_x=self.attack_dir * 290.0,
                    lifetime=0.15,
                    tag="mohg_spear_tug",
                )
                hb.source_entity = self
                hb.parryable = True
                hb.bloodloss_amount = self._bleed(26.0)
                self.current_melee_hitbox = hb
                self.register_hitbox(hb, active_hitboxes)
                self.register_vfx(
                    MohgSlashArcVFX(tug_x, self.pos_y, self.attack_dir, 122, 124, 0.24, kind="tug_burst"),
                    vfx_group,
                )
                self.pending_screen_shake = 6.5
                get_audio().play_sfx("blue_soul_slam")
                if self.phase >= 2:
                    self.spawn_bloodflame_pool(tug_x, width=102, duration=4.4)

        # Step 3: Recovery
        else:
            if self.state_timer >= 0.15:
                self._clear_melee_hitbox()
                self.pose = "IDLE"
            if self.state_timer >= 0.40:
                cd = (1.5 if self.phase >= 2 else 1.8) * self.diff_cooldown_mult
                self.skill_cooldowns[BossState.ATTACK_1] = cd
                self.state = BossState.COOLDOWN
                self.state_timer = 0.0
                self.cooldown_duration = 0.42 * self.diff_cooldown_mult

    # ------------------------------------------------------------------
    # ATTACK_2: Bloodflame Talons (3 midair crimson claws -> 0.60s blast)
    # ------------------------------------------------------------------
    def _update_attack_2_bloodflame_talons(self, dt, active_hitboxes, vfx_group):
        self.state_timer += dt
        if self.sub_step == 0:
            self.pose = "TALONS"
            if self.state_timer >= 0.28:
                self.sub_step = 1
                self.state_timer = 0.0
                tx = self.pos_x + self.attack_dir * 135.0
                if self.target is not None:
                    # Bias slightly toward player within reach
                    delta = max(-240.0, min(240.0, self.target.pos_x - self.pos_x))
                    tx = self.pos_x + delta
                tx = max(self.arena_left_x + 70.0, min(self.arena_right_x - 70.0, tx))
                ty = self.arena_floor_y - 54.0
                talons = BloodflameTalonsVFX(
                    cx=tx,
                    cy=ty,
                    direction=self.attack_dir,
                    damage=self._dmg(17),
                    bleed_amount=self._bleed(32.0),
                    owner_entity=self,
                    active_hitboxes=active_hitboxes,
                    delay=0.60,
                    on_explode_pool=(lambda x, w: self.spawn_bloodflame_pool(x, width=w, duration=3.6)),
                )
                self.register_vfx(talons, vfx_group)
                get_audio().play_sfx("slash")
        else:
            self.pose = "IDLE"
            if self.state_timer >= 0.38:
                self.skill_cooldowns[BossState.ATTACK_2] = 2.4 * self.diff_cooldown_mult
                self.state = BossState.COOLDOWN
                self.state_timer = 0.0
                self.cooldown_duration = 0.40 * self.diff_cooldown_mult

    # ------------------------------------------------------------------
    # ATTACK_3: Bloodboon (Low/High bloodflame arc spawning ground pools)
    # ------------------------------------------------------------------
    def _update_attack_3_bloodboon(self, dt, active_hitboxes, vfx_group):
        self.state_timer += dt
        if self.sub_step == 0:
            self.pose = "TALONS"
            if self.state_timer >= 0.34:
                self.sub_step = 1
                self.state_timer = 0.0
                high_arc = random.random() < 0.45
                count = 4 if high_arc else 3
                spd_k = max(0.72, self.proj_speed_mult)
                for i in range(count):
                    spread = 0.55 + i * 0.34
                    vx = self.attack_dir * (250.0 * spread) * spd_k
                    vy = (-470.0 if high_arc else -265.0) - i * 32.0
                    orb = BloodboonProjectileVFX(
                        x=self.pos_x + self.attack_dir * 34.0,
                        y=self.pos_y - 96.0,
                        vx=vx,
                        vy=vy,
                        floor_y=self.arena_floor_y,
                        damage=self._dmg(12),
                        bleed_amount=self._bleed(20.0),
                        owner_entity=self,
                        active_hitboxes=active_hitboxes,
                        on_land_pool=self.spawn_bloodflame_pool,
                        arena_left=self.arena_left_x,
                        arena_right=self.arena_right_x,
                    )
                    self.register_vfx(orb, vfx_group)
                get_audio().play_sfx("bone_shoot")
        else:
            self.pose = "IDLE"
            if self.state_timer >= 0.40:
                self.skill_cooldowns[BossState.ATTACK_3] = 2.8 * self.diff_cooldown_mult
                self.state = BossState.COOLDOWN
                self.state_timer = 0.0
                self.cooldown_duration = 0.42 * self.diff_cooldown_mult

    # ------------------------------------------------------------------
    # ATTACK_4 (Phase 2): Winged Bloodflame Assault (Ascend -> Rain -> Dive)
    # ------------------------------------------------------------------
    def _update_attack_4_winged_assault(self, dt, active_hitboxes, vfx_group):
        self.state_timer += dt
        # Step 0: Ascend 220px into the air beating giant black wings
        if self.sub_step == 0:
            self.pose = "DIVE_UP"
            p = min(1.0, self.state_timer / 0.42)
            self.fly_offset_y = 220.0 * (1.0 - (1.0 - p) ** 2)
            if self.state_timer >= 0.42:
                self.sub_step = 1
                self.state_timer = 0.0
                self.rain_dropped = 0
                get_audio().play_sfx("jump")

        # Step 1: Scatter 4 bloodflame droplets downward
        elif self.sub_step == 1:
            self.pose = "DIVE_UP"
            self.face_target()
            self.fly_offset_y = 220.0 + math.sin(self.state_timer * 10.0) * 6.0
            while self.rain_dropped < 4 and self.state_timer >= self.rain_dropped * 0.10:
                i = self.rain_dropped
                self.rain_dropped += 1
                vx = self.facing_dir * (90.0 + i * 75.0) + random.uniform(-45.0, 45.0)
                orb = BloodboonProjectileVFX(
                    x=self.pos_x + random.uniform(-24.0, 24.0),
                    y=self.pos_y - self.fly_offset_y - 30.0,
                    vx=vx,
                    vy=-90.0,
                    floor_y=self.arena_floor_y,
                    damage=self._dmg(11),
                    bleed_amount=self._bleed(18.0),
                    owner_entity=self,
                    active_hitboxes=active_hitboxes,
                    on_land_pool=self.spawn_bloodflame_pool,
                    arena_left=self.arena_left_x,
                    arena_right=self.arena_right_x,
                )
                self.register_vfx(orb, vfx_group)
            if self.state_timer >= 0.45:
                self.sub_step = 2
                self.state_timer = 0.0
                self.face_target()
                self.attack_dir = self.facing_dir
                tx = float(self.target.pos_x) if self.target is not None else (self.pos_x + self.attack_dir * 260.0)
                tx = max(self.arena_left_x + 80.0, min(self.arena_right_x - 80.0, tx))
                self.dive_target = (tx, self.arena_floor_y)
                self.pose = "DIVE_AIM"
                self.glint_active = True
                get_audio().play_sfx("sheathe")

        # Step 2: Brief 0.36s midair glint telegraph (parry / dash cue)
        elif self.sub_step == 2:
            self.pose = "DIVE_AIM"
            self.glint_active = True
            if self.state_timer >= 0.36:
                self.sub_step = 3
                self.state_timer = 0.0
                self.glint_active = False
                self.pose = "DIVE"
                dive_time = 0.30
                self.dive_vx = (self.dive_target[0] - self.pos_x) / dive_time
                self.dive_vy = self.fly_offset_y / dive_time
                hb_rect = pygame.Rect(0, 0, 126, 98)
                hb_rect.center = (int(round(self.pos_x + self.attack_dir * 38)), int(round(self.pos_y - self.fly_offset_y - 44)))
                hb = Hitbox(
                    owner="boss",
                    rect=hb_rect,
                    damage=self._dmg(20),
                    knockback_x=self.attack_dir * 310.0,
                    lifetime=0.34,
                    tag="mohg_winged_dive",
                )
                hb.source_entity = self
                hb.parryable = True
                hb.bloodloss_amount = self._bleed(28.0)
                self.current_melee_hitbox = hb
                self.register_hitbox(hb, active_hitboxes)
                get_audio().play_sfx("vergil_teleport")

        # Step 3: Diagonal high-speed trident dive thrust
        elif self.sub_step == 3:
            self.pose = "DIVE"
            self.pos_x += self.dive_vx * dt
            self.fly_offset_y = max(0.0, self.fly_offset_y - self.dive_vy * dt)
            if self.current_melee_hitbox is not None and self.current_melee_hitbox.active:
                self.current_melee_hitbox.rect.center = (
                    int(round(self.pos_x + self.attack_dir * 42)),
                    int(round(self.pos_y - self.fly_offset_y - 44)),
                )
            if self.fly_offset_y <= 0.0 or self.state_timer >= 0.34:
                self.fly_offset_y = 0.0
                self._clear_melee_hitbox()
                self.sub_step = 4
                self.state_timer = 0.0
                self.pose = "THRUST"
                self.pending_screen_shake = 7.5
                get_audio().play_sfx("blue_soul_slam")
                self.spawn_bloodflame_pool(self.pos_x + self.attack_dir * 52.0, width=116, duration=4.5)

        # Step 4: Landing recovery
        else:
            self.pose = "IDLE"
            if self.state_timer >= 0.44:
                self.skill_cooldowns[BossState.ATTACK_4] = 3.2 * self.diff_cooldown_mult
                self.state = BossState.COOLDOWN
                self.state_timer = 0.0
                self.cooldown_duration = 0.48 * self.diff_cooldown_mult

    # ------------------------------------------------------------------
    # ATTACK_5 (Phase 2): Wide Bloodboon Arc (5-orb sweeping flame fan)
    # ------------------------------------------------------------------
    def _update_attack_5_wide_bloodboon(self, dt, active_hitboxes, vfx_group):
        self.state_timer += dt
        if self.sub_step == 0:
            self.pose = "RAISE"
            if self.state_timer >= 0.36:
                self.sub_step = 1
                self.state_timer = 0.0
                spd_k = max(0.74, self.proj_speed_mult)
                for i in range(5):
                    vx = self.attack_dir * (160.0 + i * 115.0) * spd_k
                    vy = -420.0 + i * 34.0
                    orb = BloodboonProjectileVFX(
                        x=self.pos_x + self.attack_dir * 28.0,
                        y=self.pos_y - 102.0,
                        vx=vx,
                        vy=vy,
                        floor_y=self.arena_floor_y,
                        damage=self._dmg(12),
                        bleed_amount=self._bleed(20.0),
                        owner_entity=self,
                        active_hitboxes=active_hitboxes,
                        on_land_pool=self.spawn_bloodflame_pool,
                        arena_left=self.arena_left_x,
                        arena_right=self.arena_right_x,
                    )
                    self.register_vfx(orb, vfx_group)
                get_audio().play_sfx("blaster_fire")
        else:
            self.pose = "IDLE"
            if self.state_timer >= 0.46:
                self.skill_cooldowns[BossState.ATTACK_5] = 3.0 * self.diff_cooldown_mult
                self.state = BossState.COOLDOWN
                self.state_timer = 0.0
                self.cooldown_duration = 0.44 * self.diff_cooldown_mult

    # ------------------------------------------------------------------
    # Cached 1x->3x NEAREST Pixel Sprite Sheet Renderer (Zero per-frame pixel loops!)
    # ------------------------------------------------------------------
    def _select_anim_and_frame(self):
        """Map FSM state, phase progress & non-uniform frame durations to (sheet_state_name, exact_frame_index)."""
        t = self.wing_anim
        st = self.state_timer
        if self.state == BossState.DYING:
            idx = max(0, min(5, int(st / 0.38)))
            return "death", idx
        if self.state == BossState.INTRO:
            if self.intro_phase == "emerge":
                p = min(0.999, st / max(0.1, self.intro_emerge_duration))
                # Non-uniform emergence: linger on mist reveal -> snap to trident ignition!
                if p < 0.22:
                    return "intro_emerge", 0
                if p < 0.42:
                    return "intro_emerge", 1
                if p < 0.60:
                    return "intro_emerge", 2
                if p < 0.74:
                    return "intro_emerge", 3
                if p < 0.88:
                    return "intro_emerge", 4
                return "intro_emerge", 5
            if self.intro_phase == "dialogue":
                return "idle", _sample_loop_frame(t, _MOHG_LOOP_DURATIONS["idle"])
            return "countdown_raise", (2 if self.glint_active else 3)
        if self.state == self.STATE_STAGGER or self.pose == "STAGGER":
            return "hurt", _sample_loop_frame(st, _MOHG_LOOP_DURATIONS["hurt"])
        if self.state == self.STATE_NIHIL:
            return "nihil_ritual", _sample_loop_frame(t, _MOHG_LOOP_DURATIONS["nihil_ritual"])
        if self.state == self.STATE_CURSE_CAST:
            if self.glint_active:
                return "countdown_raise", 2
            return "countdown_raise", _sample_loop_frame(t, _MOHG_LOOP_DURATIONS["countdown_raise"])
        if self.state == BossState.ATTACK_1:
            if self.pose == "SWEEP_WINDUP":
                return "swing", (1 if (self.glint_active or st >= 0.20) else 0)
            if self.pose == "SWEEP":
                return "swing", (2 if st < 0.09 else 3)
            if self.pose == "THRUST":
                if st < 0.08:
                    return "thrust_tug", 0
                return "thrust_tug", (2 if self.glint_active else 1)
            if self.pose == "TUG":
                if st < 0.12:
                    return "thrust_tug", 3
                if st < 0.26:
                    return "thrust_tug", 4
                return "thrust_tug", 5
            return "swing", (4 if st < 0.20 else 5)
        if self.state == BossState.ATTACK_2:
            if self.sub_step == 0:
                return "bloodflame_talons", (0 if st < 0.18 else 1)
            if st < 0.10:
                return "bloodflame_talons", 2
            if st < 0.24:
                return "bloodflame_talons", 3
            return "bloodflame_talons", 4
        if self.state in (BossState.ATTACK_3, BossState.ATTACK_5):
            if self.sub_step == 0:
                return "bloodboon_cast", (0 if st < 0.18 else 1)
            if st < 0.12:
                return "bloodboon_cast", 2
            if st < 0.28:
                return "bloodboon_cast", 3
            return "bloodboon_cast", 4
        if self.state == BossState.ATTACK_4:
            if self.pose == "DIVE_UP":
                return "phase2_hover_dive", (0 if int(t * 7.5) % 2 == 0 else 1)
            if self.pose == "DIVE_AIM":
                return "phase2_hover_dive", 2
            if self.pose == "DIVE":
                return "phase2_hover_dive", 3
            return "phase2_hover_dive", (4 if st < 0.22 else 5)
        if self.pose == "WALK":
            return "walk", _sample_loop_frame(t, _MOHG_LOOP_DURATIONS["walk"])
        return "idle", _sample_loop_frame(t, _MOHG_LOOP_DURATIONS["idle"])

    def _render_sprite(self):
        st_name, raw_idx = self._select_anim_and_frame()
        right_frames, left_frames = _load_mohg_frames(self.phase >= 2, st_name)
        frames = left_frames if self.facing_dir < 0 else right_frames
        idx = max(0, min(len(frames) - 1, int(raw_idx)))
        base_img = frames[idx]

        needs_copy = (self.hit_flash_timer > 0.0) or (self.state == BossState.DYING and self._death_alpha < 254.0)
        if not needs_copy:
            self.image = base_img
            return

        surf = base_img.copy()
        if self.hit_flash_timer > 0.0:
            surf.fill((190, 95, 105), special_flags=pygame.BLEND_RGB_ADD)
        if self.state == BossState.DYING:
            surf.set_alpha(_clamp_byte(self._death_alpha))
        self.image = surf

    # ------------------------------------------------------------------
    # World & Screen Overlays (Player Blood Rings, Callouts, Title Card, DEMIGOD FELLED)
    # ------------------------------------------------------------------
    def draw_world_effects(self, surface, camera_x, camera_y):
        """Draw crisp multi-tone rotating pixel blood rings around Player & Mohg death ash particles."""
        if self.player_blood_rings > 0 and self.target is not None and self.target.alive():
            px = int(round(self.target.hurtbox.centerx - camera_x))
            py = int(round(self.target.hurtbox.centery - camera_y))
            t = self.wing_anim
            for r_idx in range(self.player_blood_rings):
                rx = 32 + r_idx * 9
                ry = 13 + r_idx * 4
                y_off = -16 + r_idx * 14
                ring_rect = pygame.Rect(px - rx, py + y_off - ry, rx * 2, ry * 2)
                # Dark crimson outer aura + bright crimson inner ring
                pygame.draw.ellipse(surface, (112, 12, 26), ring_rect.inflate(4, 2), 3)
                pygame.draw.ellipse(surface, (235, 38, 62), ring_rect, 2)
                # Twin orbiting pixel rune sigil sparks per ring
                for s_i in range(2):
                    ang = t * (3.6 + r_idx * 0.9) + r_idx * 2.1 + s_i * math.pi
                    bx = int(px + math.cos(ang) * rx)
                    by = int(py + y_off + math.sin(ang) * ry)
                    pygame.draw.rect(surface, (255, 205, 130), (bx - 2, by - 2, 5, 5))
                    pygame.draw.rect(surface, (255, 86, 104), (bx - 1, by - 1, 3, 3))

        # 2. Mohg intro emergence blood-mist & dying ash particles
        for px, py, _, _, life, col in self._emerge_particles:
            sz = 5 if life > 0.35 else 3
            pygame.draw.rect(surface, col, (int(px - camera_x), int(py - camera_y), sz, sz))
        for px, py, _, _, life, col in self._death_particles:
            sz = 4 if life > 0.3 else 3
            pygame.draw.rect(surface, col, (int(px - camera_x), int(py - camera_y), sz, sz))

    def draw_screen_overlay(self, screen):
        """
        Draw top-level screen banners (antialias=False pixel font):
          - Pre-battle Title Card: MOHG, LORD OF BLOOD
          - Latin curse / ritual callouts: TRĒS / DUO / ŪNUS / NIHIL!
          - Victory banner: DEMIGOD FELLED
        """
        # 1. Intro Retry Quick-Skip hint during blood-mist emergence
        if self.state == BossState.INTRO and self.intro_phase == "emerge" and self.intro_quick_retry:
            skip_surf = self._title_font_sub.render("[ESC] SKIP", False, (210, 180, 140))
            screen.blit(skip_surf, (WIDTH - skip_surf.get_width() - 28, HEIGHT - 44))

        # 2. Intro Title Card ("MOHG, LORD OF BLOOD")
        if self.title_card_active and self.state == BossState.INTRO:
            p = min(1.0, self.title_card_timer / max(0.1, self.intro_duration))
            alpha = 255
            if p < 0.16:
                alpha = int(255 * (p / 0.16))
            elif p > 0.80:
                alpha = int(255 * max(0.0, (1.0 - p) / 0.20))

            strip_h = 148
            sy = HEIGHT // 2 - strip_h // 2
            strip = pygame.Surface((WIDTH, strip_h), pygame.SRCALPHA)
            strip.fill((10, 4, 8, int(218 * (alpha / 255.0))))
            screen.blit(strip, (0, sy))

            gold = (200, 168, 107)
            crimson = (225, 34, 58)
            pygame.draw.line(screen, gold, (0, sy), (WIDTH, sy), 2)
            pygame.draw.line(screen, gold, (0, sy + strip_h), (WIDTH, sy + strip_h), 2)
            pygame.draw.line(screen, crimson, (120, sy + 6), (WIDTH - 120, sy + 6), 1)
            pygame.draw.line(screen, crimson, (120, sy + strip_h - 6), (WIDTH - 120, sy + strip_h - 6), 1)

            sub = self._title_font_sub.render("LORD OF BLOOD", False, gold)
            main_t = self._title_font_big.render("MOHG, LORD OF BLOOD", False, (250, 238, 224))
            shadow = self._title_font_big.render("MOHG, LORD OF BLOOD", False, (120, 14, 28))
            alpha = _clamp_byte(alpha)
            sub.set_alpha(alpha)
            main_t.set_alpha(alpha)
            shadow.set_alpha(alpha)
            screen.blit(shadow, shadow.get_rect(center=(WIDTH // 2 + 3, HEIGHT // 2 - 12 + 3)))
            screen.blit(main_t, main_t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 12)))
            screen.blit(sub, sub.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 34)))
            return

        # 2. Latin Countdown / NIHIL! Callout
        if self.active_callout_timer > 0.0 and self.active_callout_text:
            is_nihil = "NIHIL" in self.active_callout_text
            col = (255, 68, 86) if is_nihil else (238, 198, 122)
            sh_col = (60, 6, 14)
            cy = 132 if not is_nihil else 148
            sh = self._callout_font.render(self.active_callout_text, False, sh_col)
            fg = self._callout_font.render(self.active_callout_text, False, col)
            screen.blit(sh, sh.get_rect(center=(WIDTH // 2 + 3, cy + 3)))
            screen.blit(fg, fg.get_rect(center=(WIDTH // 2, cy)))

        # 3. Defeat Banner ("DEMIGOD FELLED") is owned by Main.py's TimedBannerManager
        # so it plays a full uninterrupted 4.0s fade even after Mohg.kill().
