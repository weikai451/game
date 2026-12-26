"""
3F Ruined Hall Atmosphere & Cold Mist (Ported cleanly from GitHub origin/map `ruins.py`):
  - Two-layer pre-baked drifting floor Cold Mist (`#BED2EB`) strictly anchored to 3F floor (`zone=cold`).
  - Subtle cold blue-slate multiplicative atmospheric tint (`#D0DEF5`, `BLEND_RGB_MULT`) strictly clipped to 3F.
  - Gentle drifting dust motes & falling ceiling plaster debris (purely decorative, 0 damage).
  - Ceiling water drips (`zone=leak`), reflective floor puddles & footstep water ripples/splashes
    (purely visual — no slippery movement penalty so 3F platforming stays crisp).
  - Pre-baked Surface caches, strict 0..255 RGB/Alpha clamping & >=1 Surface size guards.
"""

import math
import random
import pygame

# ---- Tunable Constants ----
COLD_TINT = (208, 222, 245)       # BLEND_RGB_MULT subtle cold slate tint
DUST_COUNT = 36
DUST_COLOR = (170, 185, 205)
DEBRIS_INTERVAL = (0.5, 1.4)
DEBRIS_COLORS = (
    (120, 128, 140),
    (150, 158, 170),
    (95, 102, 115),
    (175, 180, 188),
)
DEBRIS_GRAVITY = 900.0
DEBRIS_REST_TIME = 1.2
DEBRIS_FADE = 0.8
DEBRIS_MAX = 60
SHAKE_DEBRIS_MIN = 3.0
SHAKE_DEBRIS_COOLDOWN = 0.6

MIST_HEIGHT = 70
MIST_ALPHA = 60
MIST_COLOR = (190, 210, 235)
MIST_LAYERS = ((30, 0.35, 0.0), (22, 0.50, 2.1))
MIST_SINK = 5

DRIP_GROW = 0.6
DRIP_GRAVITY = 1100.0
DRIP_COLOR = (170, 210, 245)
STAIN_COLOR = (20, 30, 45)
PUDDLE_WIDTH = 140
PUDDLE_MIN_RECT_W = 64
PUDDLE_COLOR = (95, 140, 185)
PUDDLE_EDGE = (175, 210, 240)
PUDDLE_SHINE = (230, 245, 255)
PUDDLE_HEIGHT = 8
PUDDLE_SINK = 4
PUDDLE_FOOT_TOLERANCE = 6
MARGIN = 120


def _clamp_byte(val):
    return max(0, min(255, int(round(val))))


def _make_mist_strip(width=512, height=MIST_HEIGHT, seed=7):
    """Pre-bake a horizontally tileable cold mist strip (zero per-frame pixel loops)."""
    width = max(32, int(width))
    height = max(8, int(height))
    strip = pygame.Surface((width, height), pygame.SRCALPHA)
    rng = random.Random(seed)
    for _ in range(14):
        w = rng.randint(90, 200)
        h = rng.randint(24, 46)
        x = rng.randint(0, width)
        y = height - h + rng.randint(0, 12)
        blob = pygame.Surface((w, h), pygame.SRCALPHA)
        for i in range(6, 0, -1):
            k = i / 6.0
            a = _clamp_byte(MIST_ALPHA * (1.0 - k) * 0.6 + 4)
            pygame.draw.ellipse(
                blob,
                (*MIST_COLOR, a),
                (int(w * (1.0 - k) / 2), int(h * (1.0 - k) / 2), max(1, int(w * k)), max(1, int(h * k))),
            )
        for dx in (-width, 0, width):
            strip.blit(blob, (x - w // 2 + dx, y))
    base = pygame.Surface((width, height), pygame.SRCALPHA)
    for yy in range(height):
        a = _clamp_byte(MIST_ALPHA * 0.5 * ((yy / float(height)) ** 2))
        base.fill((*MIST_COLOR, a), (0, yy, width, 1))
    strip.blit(base, (0, 0))
    return strip


_STAIN = None


def _get_stain():
    global _STAIN
    if _STAIN is None:
        _STAIN = pygame.Surface((10, 28), pygame.SRCALPHA)
        for i in range(28):
            w = max(1, int(8 * (1.0 - i / 28.0)))
            a = _clamp_byte(110 * (1.0 - i / 28.0))
            _STAIN.fill((*STAIN_COLOR, a), ((10 - w) // 2, i, w, 1))
    return _STAIN


def _make_puddle(width, seed):
    width = max(16, int(width))
    h = PUDDLE_HEIGHT
    surf = pygame.Surface((width, h), pygame.SRCALPHA)
    rng = random.Random(seed)
    blobs = [(0, 1, width, h - 1)]
    for _ in range(4):
        w = max(8, rng.randint(width // 4, max(width // 4 + 1, width // 2)))
        x = rng.randint(0, max(0, width - w))
        blobs.append((x, 0, w, rng.randint(max(2, h - 2), h)))
    edge = pygame.Surface((width, h), pygame.SRCALPHA)
    for b in blobs:
        pygame.draw.ellipse(edge, (*PUDDLE_EDGE, 200), b)
    surf.blit(edge, (0, 0))
    body = pygame.Surface((width, h), pygame.SRCALPHA)
    for x, y, w, bh in blobs:
        pygame.draw.ellipse(body, (*PUDDLE_COLOR, 215), (x + 2, y + 1, max(2, w - 4), max(2, bh - 2)))
    surf.blit(body, (0, 0), special_flags=pygame.BLEND_RGBA_MAX)
    return surf


class _Leak:
    """Single 3F ceiling water drip & shimmering floor puddle (purely visual)."""

    def __init__(self, data):
        r = pygame.Rect(data["rect"])
        self.x = float(r.centerx)
        self.top = float(r.top)
        self.bottom = float(r.bottom)
        self.interval = max(0.2, float(data.get("interval", 1.5) or 1.5))
        self.timer = -float(data.get("offset", 0.0) or 0.0)
        self.state = "grow"
        self.y = self.top
        self.vy = 0.0
        self.splash = []      # [x, y, vx, vy, life]
        self.ripples = []     # [age, x]
        self.t = random.uniform(0.0, 6.3)
        w = r.width if r.width >= PUDDLE_MIN_RECT_W else PUDDLE_WIDTH
        self.puddle_rect = pygame.Rect(0, 0, w, 6)
        self.puddle_rect.midbottom = (r.centerx, r.bottom + 2)
        self._puddle = _make_puddle(w, int(self.x))
        rng = random.Random(int(self.x) + 1)
        self._shines = [
            (rng.uniform(0.1, 0.8), rng.randint(6, 16), rng.uniform(0.0, 6.3))
            for _ in range(3)
        ]
        self._step_timer = 0.0

    def stands_on(self, x, foot_y):
        return (
            self.puddle_rect.left <= x <= self.puddle_rect.right
            and abs(foot_y - self.bottom) <= PUDDLE_FOOT_TOLERANCE
        )

    def stir(self, x, vx, dt):
        speed = abs(vx)
        if speed < 24.0:
            return
        self._step_timer -= dt
        if self._step_timer > 0.0:
            return
        self._step_timer = max(0.09, 0.22 - speed / 2000.0)
        self.ripples.append([0.0, float(x)])
        back = -1 if vx > 0 else 1
        for _ in range(random.randint(1, 3)):
            self.splash.append([
                float(x) + random.uniform(-6, 6),
                self.bottom - 1,
                back * random.uniform(20, 85) + vx * 0.25,
                random.uniform(-130, -55),
                random.uniform(0.24, 0.38),
            ])

    def update(self, dt):
        self.t += dt
        self.timer += dt
        if self.state == "grow":
            if self.timer >= DRIP_GROW:
                self.state = "fall"
                self.y = self.top + 4.0
                self.vy = 0.0
        elif self.state == "fall":
            self.vy += DRIP_GRAVITY * dt
            self.y += self.vy * dt
            if self.y >= self.bottom:
                self.y = self.bottom
                self.state = "wait"
                self.timer = 0.0
                self.ripples.append([0.0, self.x])
                for _ in range(random.randint(4, 6)):
                    self.splash.append([
                        self.x,
                        self.bottom - 1,
                        random.uniform(-70, 70),
                        random.uniform(-170, -80),
                        random.uniform(0.25, 0.40),
                    ])
        elif self.state == "wait":
            if self.timer >= self.interval:
                self.state = "grow"
                self.timer = 0.0

        for s in self.splash:
            s[3] += DRIP_GRAVITY * 0.7 * dt
            s[0] += s[2] * dt
            s[1] = min(self.bottom - 1, s[1] + s[3] * dt)
            s[4] -= dt
        self.splash = [s for s in self.splash if s[4] > 0.0]
        self.ripples = [[a + dt, rx] for a, rx in self.ripples if a + dt < 0.8][-12:]

    def draw(self, surface, cam_x, cam_y):
        x = int(self.x - cam_x)
        top = int(self.top - cam_y)
        bottom = int(self.bottom - cam_y)
        surface.blit(_get_stain(), (x - 5, top))

        pr = self.puddle_rect.move(-cam_x, -cam_y)
        ptop = bottom + PUDDLE_SINK - PUDDLE_HEIGHT
        surface.blit(self._puddle, (pr.left, ptop))

        for fx, w, phase in self._shines:
            a = _clamp_byte(60 + 140 * (0.5 + 0.5 * math.sin(self.t * 2.0 + phase)))
            shine = pygame.Surface((max(1, w), 1), pygame.SRCALPHA)
            shine.fill((*PUDDLE_SHINE, a))
            surface.blit(shine, (pr.left + int(fx * pr.width), ptop + 2))

        for age, rx in self.ripples:
            k = max(0.0, min(1.0, age / 0.8))
            rw = max(4, int(10 + 40 * k))
            rh = max(3, rw // 5)
            ring = pygame.Surface((rw, rh), pygame.SRCALPHA)
            pygame.draw.ellipse(ring, (220, 240, 255, _clamp_byte(170 * (1.0 - k))), ring.get_rect(), 1)
            surface.blit(ring, (int(rx - cam_x) - rw // 2, bottom - rh // 2 - 1))

        if self.state == "grow":
            k = max(0.0, min(1.0, self.timer / DRIP_GROW))
            rad = 1 + int(2 * k)
            pygame.draw.circle(surface, DRIP_COLOR, (x, top + rad), rad)
        elif self.state == "fall":
            y = int(self.y - cam_y)
            surface.fill(DRIP_COLOR, (x - 1, y - 6, 2, 6))
            surface.fill((235, 248, 255), (x - 1, y - 1, 2, 2))

        for sx, sy, _vx, _vy, _life in self.splash:
            surface.fill(DRIP_COLOR, (int(sx - cam_x), int(sy - cam_y), 2, 2))


class RuinsAmbience:
    """3F Ruins cold mist, cold blue tint, dust, falling plaster debris & water drips."""

    def __init__(self):
        self.areas = []
        self.leaks = []
        self.dust = []
        self.debris = []
        self.puffs = []
        self.t = 0.0
        self._debris_timer = 1.0
        self._shake_cooldown = 0.0
        self._visible = []
        self._mists = (_make_mist_strip(512, MIST_HEIGHT, seed=7), _make_mist_strip(704, MIST_HEIGHT, seed=19))
        self.collisions = ()
        self.platforms = ()

    @property
    def active(self):
        return bool(self.areas or self.leaks)

    def reset(self):
        self.dust.clear()
        self.debris.clear()
        self.puffs.clear()
        self._visible = []

    def load(self, cold_areas, leak_datas, game_map):
        self.areas = [pygame.Rect(r) for r in (cold_areas or ())]
        self.leaks = [_Leak(d) for d in (leak_datas or ())]
        self.collisions = getattr(game_map, "collisions", ()) or ()
        self.platforms = getattr(game_map, "platforms", ()) or ()
        self.reset()

    def _floor_below(self, x, y, fallback):
        best = fallback
        for r in self.collisions:
            if r.left <= x <= r.right and y <= r.top < best:
                best = float(r.top)
        for r in self.platforms:
            if r.left <= x <= r.right and y <= r.top < best:
                best = float(r.top)
        return best

    def _spawn_debris(self, area, count=1):
        for _ in range(count):
            if len(self.debris) >= DEBRIS_MAX:
                return
            x = random.uniform(area.left, area.right)
            y = float(area.top) + random.uniform(0.0, 12.0)
            fy = self._floor_below(x, y, float(area.bottom))
            self.debris.append([
                x,
                y,
                random.uniform(-22, 22),
                random.uniform(0, 35),
                random.choice((2, 2, 3, 4)),
                random.choice(DEBRIS_COLORS),
                fy,
                0.0,
                False,
            ])

    def update(self, dt, camera_x, camera_y, view_w, view_h, player=None, shake=0.0):
        if not self.active:
            return
        dt = max(0.0, min(0.05, float(dt)))
        self.t += dt
        view = pygame.Rect(int(camera_x), int(camera_y), max(1, int(view_w)), max(1, int(view_h)))
        self._visible = [a.clip(view) for a in self.areas if a.colliderect(view)]

        # Update ceiling drips & purely visual footstep splashes
        for leak in self.leaks:
            if view.inflate(MARGIN * 2, MARGIN * 2).collidepoint(leak.x, leak.bottom):
                leak.update(dt)
                if player is not None and getattr(player, "on_ground", False) and not getattr(player, "is_flying", False):
                    if leak.stands_on(player.pos_x, player.pos_y):
                        leak.stir(player.pos_x, getattr(player, "velocity_x", 0.0), dt)

        if not self._visible:
            self.dust.clear()
            return

        # Drifting cold dust motes
        while len(self.dust) < DUST_COUNT:
            v = random.choice(self._visible)
            self.dust.append([
                random.uniform(v.left, v.right),
                random.uniform(v.top, v.bottom),
                random.uniform(8, 20),
                random.uniform(0.0, 6.28),
            ])
        area_bounds = view.inflate(MARGIN, MARGIN)
        for d in self.dust:
            d[0] += math.sin(self.t * 0.7 + d[3]) * 10.0 * dt
            d[1] += d[2] * dt
            if not area_bounds.collidepoint(d[0], d[1]) or not any(a.collidepoint(d[0], d[1]) for a in self.areas):
                v = random.choice(self._visible)
                d[0] = random.uniform(v.left, v.right)
                d[1] = float(v.top)

        # Occasional ceiling plaster debris
        self._debris_timer -= dt
        self._shake_cooldown = max(0.0, self._shake_cooldown - dt)
        if shake >= SHAKE_DEBRIS_MIN and self._shake_cooldown <= 0.0:
            self._shake_cooldown = SHAKE_DEBRIS_COOLDOWN
            self._spawn_debris(random.choice(self._visible), count=random.randint(3, 6))
        elif self._debris_timer <= 0.0:
            self._debris_timer = random.uniform(*DEBRIS_INTERVAL)
            self._spawn_debris(random.choice(self._visible), count=1)

        alive_debris = []
        for p in self.debris:
            if not p[8]:
                p[3] += DEBRIS_GRAVITY * dt
                p[0] += p[2] * dt
                p[1] += p[3] * dt
                if p[1] >= p[6]:
                    p[1] = p[6]
                    p[8] = True
                    p[2] *= 0.35
                    p[3] = -abs(p[3]) * 0.22
                    for _ in range(3):
                        self.puffs.append([
                            p[0],
                            p[6] - 1,
                            random.uniform(-24, 24),
                            random.uniform(-35, -10),
                            0.35,
                        ])
            else:
                p[7] += dt
                p[3] += DEBRIS_GRAVITY * dt
                p[0] += p[2] * dt
                p[1] = min(p[6], p[1] + p[3] * dt)
            if p[7] < DEBRIS_REST_TIME + DEBRIS_FADE:
                alive_debris.append(p)
        self.debris = alive_debris

        alive_puffs = []
        for pf in self.puffs:
            pf[0] += pf[2] * dt
            pf[1] += pf[3] * dt
            pf[4] -= dt
            if pf[4] > 0.0:
                alive_puffs.append(pf)
        self.puffs = alive_puffs[-48:]

    def draw(self, surface, camera_x, camera_y):
        if not self.active:
            return
        cx, cy = int(camera_x), int(camera_y)
        sw, sh = surface.get_size()
        sr = surface.get_rect()

        # 1. Ceiling drips & shimmering puddles
        for leak in self.leaks:
            lx = int(leak.x - cx)
            if -160 < lx < sw + 160 and -160 < int(leak.bottom - cy) < sh + 160:
                leak.draw(surface, cx, cy)

        # 2. Dust & falling plaster debris
        for x, y, _vy, phase in self.dust:
            sx, sy = int(x - cx), int(y - cy)
            if 0 <= sx < sw and 0 <= sy < sh:
                surface.fill(DUST_COLOR, (sx, sy, 2, 2))

        for x, y, _vx, _vy, size, col, _fy, rest, _bounced in self.debris:
            sx, sy = int(x - cx), int(y - cy)
            if not (-8 < sx < sw + 8 and -8 < sy < sh + 8):
                continue
            if rest > DEBRIS_REST_TIME:
                fade = max(0.0, 1.0 - (rest - DEBRIS_REST_TIME) / DEBRIS_FADE)
                c = tuple(_clamp_byte(v * fade) for v in col)
            else:
                c = col
            surface.fill(c, (sx, sy - size, size, size))

        for x, y, _vx, _vy, life in self.puffs:
            sx, sy = int(x - cx), int(y - cy)
            if 0 <= sx < sw and 0 <= sy < sh:
                surface.fill(DUST_COLOR, (sx, sy, 2, 2))

        # 3. Two-layer drifting floor Cold Mist (strictly clipped to 3F cold area)
        for area in self.areas:
            bottom = area.bottom - cy
            if bottom < 0 or bottom - MIST_HEIGHT > sh:
                continue
            left = max(0, area.left - cx)
            right = min(sw, area.right - cx)
            if right <= left:
                continue
            clip_rect = pygame.Rect(left, bottom - MIST_HEIGHT, right - left, MIST_HEIGHT).clip(sr)
            if clip_rect.width <= 0 or clip_rect.height <= 0:
                continue
            old_clip = surface.get_clip()
            surface.set_clip(clip_rect)
            for mist, (sway, speed, phase) in zip(self._mists, MIST_LAYERS):
                mw = mist.get_width()
                wave = self.t * speed + phase
                drift = round(sway * (math.sin(wave) + 0.3 * math.sin(wave * 2.3)))
                sink = round(MIST_SINK * (0.5 + 0.5 * math.sin(wave * 1.4)))
                mist.set_alpha(_clamp_byte(215 + 40 * math.sin(wave * 0.9)))
                x = -((cx - drift) % mw)
                while x < sw:
                    surface.blit(mist, (x, bottom - MIST_HEIGHT + sink))
                    x += mw
            surface.set_clip(old_clip)

        # 4. Subtle cold blue-slate atmospheric tint strictly over visible 3F cold areas
        for a in self._visible:
            r = a.move(-cx, -cy).clip(sr)
            if r.width > 0 and r.height > 0:
                surface.fill(COLD_TINT, r, special_flags=pygame.BLEND_RGB_MULT)
