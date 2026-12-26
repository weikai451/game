"""
4F Throne Hall Atmosphere, Corruption Gradient, Storm & Landmark Glows
(Ported cleanly from GitHub origin/map `throne.py` and aligned with INDIE CROSS):
  - Progressive crimson-violet corruption gradient (`BLEND_RGB_MULT`) deepening westward toward
    the 4F Throne Room / Vergil Rift (`x=720`).
  - Pre-baked smooth dark Vignette (`SRCALPHA`) fading smoothly in on 4F and to 0 immediately outside 4F.
  - Rising glowing crimson/violet ash embers (`BLEND_RGB_ADD`, pre-baked glow cache).
  - 4F East Storm (`zone=storm`): slanted rain, splashes & periodic cold-white lightning.
  - Landmark self-glows: 4F Chandelier warm amber candle flames, Old King cool ghost-blue glow,
    and subtle Vergil Rift orbital violet-cyan aura (drawn BEFORE `throne_room.draw_shadow()` so
    sealed Throne Room stays dark until unlocked).
"""

import math
import random
import pygame

# ---- Tunable Constants ----
CORRUPT_TINT = (222, 160, 196)
CORRUPT_NEAR = 150.0
CORRUPT_FALLOFF = 3300.0
STRIP_W = 32
VIGNETTE_ALPHA = 150
VIGNETTE_ALPHA_TORCH = 115

EMBER_MAX = 70
EMBER_COLORS = ((150, 25, 40), (110, 30, 140), (170, 60, 30))
KING_GLOW = (70, 120, 190)
KING_GLOW_RADIUS = 80
PORTAL_COLOR = (120, 48, 175)
PORTAL_PARTICLES = 24

RAIN_PER_PX = 1.0 / 14.0
RAIN_COLOR = (150, 165, 200)
RAIN_SPEED = (700.0, 950.0)
RAIN_SLANT = -0.22
LIGHTNING_EVERY = (5.0, 11.0)
LIGHTNING_TIME = 0.45
LIGHTNING_COLOR = (60, 70, 95)

CANDLE_GLOW = (110, 60, 15)
CANDLE_GLOW_RADIUS = 30

_GLOW_CACHE = {}


def _clamp_byte(val):
    return max(0, min(255, int(round(val))))


def _smoothstep(k):
    k = max(0.0, min(1.0, float(k)))
    return k * k * (3.0 - 2.0 * k)


def _glow(radius, color, level):
    key = (max(2, int(radius)), tuple(color), max(1, min(8, int(level))))
    surf = _GLOW_CACHE.get(key)
    if surf is None:
        rad, col, lvl = key
        surf = pygame.Surface((rad * 2, rad * 2))
        surf.fill((0, 0, 0))
        k0 = lvl / 8.0
        for r in range(rad, 0, -2):
            k = ((1.0 - r / float(rad)) ** 1.6) * k0
            pygame.draw.circle(
                surf,
                (_clamp_byte(col[0] * k), _clamp_byte(col[1] * k), _clamp_byte(col[2] * k)),
                (rad, rad),
                r,
            )
        _GLOW_CACHE[key] = surf
    return surf


def _make_vignette(size, color=(14, 4, 18)):
    w, h = max(16, int(size[0])), max(16, int(size[1]))
    small = pygame.Surface((160, 90), pygame.SRCALPHA)
    for yy in range(90):
        for xx in range(160):
            dx = (xx - 80) / 80.0
            dy = (yy - 45) / 45.0
            d = math.sqrt(dx * dx * 0.9 + dy * dy * 1.1)
            a = max(0.0, min(1.0, (d - 0.55) / 0.6))
            small.set_at((xx, yy), (color[0], color[1], color[2], _clamp_byte(255 * a * a)))
    return pygame.transform.smoothscale(small, (w, h))


class ThroneAmbience:
    """4F progressive crimson-violet corruption lighting, vignette, embers, storm & landmark glows."""

    def __init__(self):
        self.areas = []
        self.focus = None
        self.storms = []
        self.embers = []
        self.portal_orbit = []
        self.rain = []
        self.rain_splash = []
        self.t = 0.0
        self._vig_dark = None
        self._vig_size = (0, 0)
        self._player_k = 0.0
        self._visible = []
        self._storm_visible = []
        self._lightning_timer = random.uniform(*LIGHTNING_EVERY)
        self._lightning = 0.0
        self._bolt = []

    @property
    def active(self):
        return bool(self.areas or self.storms)

    def reset(self):
        self.embers.clear()
        self.rain.clear()
        self.rain_splash.clear()
        self._visible = []
        self._storm_visible = []
        self._player_k = 0.0
        self._lightning = 0.0
        self._bolt = []

    def load(self, corrupt_areas, focus, storms=()):
        self.areas = [pygame.Rect(r) for r in (corrupt_areas or ())]
        self.focus = tuple(focus) if focus is not None else None
        self.storms = [pygame.Rect(r) for r in (storms or ())]
        self.reset()
        rng = random.Random(3)
        self.portal_orbit = [
            [rng.uniform(0.0, math.tau), rng.uniform(0.6, 1.0), rng.uniform(0.8, 1.8)]
            for _ in range(PORTAL_PARTICLES)
        ]

    def strength_at(self, world_x):
        if self.focus is None:
            return 0.0
        d = max(0.0, abs(float(world_x) - float(self.focus[0])) - CORRUPT_NEAR)
        return _smoothstep(1.0 - d / CORRUPT_FALLOFF)

    def _lightning_level(self):
        if self._lightning <= 0.0:
            return 0.0
        p = 1.0 - self._lightning / LIGHTNING_TIME
        if p < 0.12:
            return 1.0
        if p < 0.22:
            return 0.15
        if p < 0.34:
            return 0.80
        return max(0.0, 1.0 - (p - 0.34) / 0.66) * 0.50

    def _update_storm(self, dt, view, on_shake=None):
        self._storm_visible = [
            (i, s.clip(view)) for i, s in enumerate(self.storms) if s.colliderect(view)
        ]
        if not self._storm_visible:
            self.rain.clear()
            self.rain_splash.clear()
            self._lightning = 0.0
            return

        want = max(8, int(sum(v.width for _, v in self._storm_visible) * RAIN_PER_PX))
        while len(self.rain) < want:
            i, v = random.choice(self._storm_visible)
            s = self.storms[i]
            self.rain.append([
                random.uniform(v.left, v.right + 120),
                random.uniform(s.top, s.bottom),
                random.uniform(*RAIN_SPEED),
                random.randint(10, 18),
                i,
            ])
        del self.rain[want:]

        for r in self.rain:
            s = self.storms[r[4]]
            r[1] += r[2] * dt
            r[0] += r[2] * RAIN_SLANT * dt
            if r[1] >= s.bottom:
                if random.random() < 0.5:
                    self.rain_splash.append([
                        r[0],
                        s.bottom - 1,
                        random.uniform(-40, 40),
                        random.uniform(-90, -40),
                        0.18,
                    ])
                vis = [v for j, v in self._storm_visible if j == r[4]] or [s]
                r[0] = random.uniform(vis[0].left, vis[0].right + 120)
                r[1] = s.top - random.uniform(0, 60)

        for p in self.rain_splash:
            p[3] += 900.0 * dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
        self.rain_splash = [p for p in self.rain_splash if p[4] > 0.0][-80:]

        self._lightning = max(0.0, self._lightning - dt)
        self._lightning_timer -= dt
        if self._lightning_timer <= 0.0:
            self._lightning_timer = random.uniform(*LIGHTNING_EVERY)
            self._lightning = LIGHTNING_TIME
            i, v = random.choice(self._storm_visible)
            s = self.storms[i]
            x = random.uniform(v.left + 40, max(v.left + 41, v.right - 40))
            y = float(s.top)
            self._bolt = [(x, y)]
            end = s.top + s.height * random.uniform(0.35, 0.60)
            while y < end:
                y += random.uniform(18, 40)
                x += random.uniform(-26, 26)
                self._bolt.append((x, y))
            if on_shake is not None:
                on_shake(2.0, 0.30)

    def update(self, dt, camera_x, camera_y, view_w, view_h, player, on_shake=None):
        if not self.active:
            return
        dt = max(0.0, min(0.05, float(dt)))
        self.t += dt
        view = pygame.Rect(int(camera_x), int(camera_y), max(1, int(view_w)), max(1, int(view_h)))
        self._visible = [a.clip(view) for a in self.areas if a.colliderect(view)]
        self._update_storm(dt, view, on_shake=on_shake)

        # Smoothly transition 4F vignette intensity based on whether player is inside 4F
        in_4f = False
        if player is not None:
            px, py = float(player.pos_x), float(player.pos_y)
            in_4f = any(a.collidepoint(px, py - 10) for a in self.areas)
        target_k = self.strength_at(player.pos_x) if (in_4f and player is not None) else 0.0
        step = min(1.0, dt * 4.5)
        self._player_k += (target_k - self._player_k) * step
        if not in_4f and self._player_k < 0.01:
            self._player_k = 0.0

        for orb in self.portal_orbit:
            orb[0] = (orb[0] + orb[2] * dt) % math.tau

        # Rising ash embers inside visible 4F corruption area
        if self._visible:
            cap = int(EMBER_MAX * (0.15 + 0.85 * self.strength_at(view.centerx)))
            tries = 3
            while tries > 0 and len(self.embers) < cap:
                tries -= 1
                v = random.choice(self._visible)
                self.embers.append([
                    random.uniform(v.left, v.right),
                    random.uniform(v.top, v.bottom),
                    random.uniform(-14, 14),
                    random.uniform(-42, -16),
                    0.0,
                    random.uniform(1.4, 3.0),
                    random.choice(EMBER_COLORS),
                ])

        alive_embers = []
        for e in self.embers:
            e[4] += dt
            e[0] += (e[2] + math.sin(self.t * 2.2 + e[1] * 0.02) * 12.0) * dt
            e[1] += e[3] * dt
            if e[4] < e[5]:
                alive_embers.append(e)
        self.embers = alive_embers

    def draw(
        self,
        surface,
        camera_x,
        camera_y,
        player=None,
        triggers=(),
        npcs=(),
        rockfalls=(),
        throne_room_sealed=False,
    ):
        if not self.active:
            return
        self._draw_corrupt(surface, camera_x, camera_y, triggers, npcs, rockfalls, throne_room_sealed)
        self._draw_storm(surface, camera_x, camera_y)
        self._draw_vignette(surface, player)

    def _draw_corrupt(self, surface, camera_x, camera_y, triggers, npcs, rockfalls, throne_room_sealed):
        if not self._visible:
            return
        cx, cy = int(camera_x), int(camera_y)
        sw, sh = surface.get_size()
        sr = surface.get_rect()

        # 1. Progressive crimson-violet corruption gradient (32px vertical strips, BLEND_RGB_MULT)
        for a in self._visible:
            r = a.move(-cx, -cy).clip(sr)
            if r.width <= 0 or r.height <= 0:
                continue
            x = r.left
            while x < r.right:
                w = min(STRIP_W, r.right - x)
                k = self.strength_at(x + w * 0.5 + cx)
                if k > 0.02:
                    tint = tuple(_clamp_byte(255 - (255 - c) * k) for c in CORRUPT_TINT)
                    surface.fill(tint, (x, r.top, w, r.height), special_flags=pygame.BLEND_RGB_MULT)
                x += w

        # 2. Vergil Rift subtle orbital aura (only when Throne Room is unlocked / not sealed)
        if not throne_room_sealed:
            for trig in triggers:
                if getattr(trig, "portal_style", "") == "vergil_rift":
                    pcx = trig.rect.centerx - cx
                    pcy = trig.rect.centery - cy
                    if -200 < pcx < sw + 200 and -200 < pcy < sh + 200:
                        pulse = 0.78 + 0.22 * math.sin(self.t * 2.4)
                        lvl = max(1, min(8, int(6 * pulse)))
                        g = _glow(96, PORTAL_COLOR, lvl)
                        surface.blit(g, (pcx - 96, pcy - 96), special_flags=pygame.BLEND_RGB_ADD)
                        rx = trig.rect.width * 0.72
                        ry = trig.rect.height * 0.55
                        for ang, rk, _spd in self.portal_orbit:
                            px = int(pcx + math.cos(ang) * rx * rk)
                            py = int(pcy + math.sin(ang) * ry * rk)
                            dot = _glow(5, (140, 110, 255), 5)
                            surface.blit(dot, (px - 5, py - 5), special_flags=pygame.BLEND_RGB_ADD)

        # 3. Old King ghost cool-blue glow
        for npc in npcs:
            if getattr(npc, "npc_id", "") == "old_king" and getattr(npc, "visible", True):
                kx = npc.rect.centerx - cx
                ky = npc.rect.centery - cy - 6
                if -120 < kx < sw + 120 and -120 < ky < sh + 120:
                    lvl = max(1, min(8, int(6 + 2 * math.sin(self.t * 1.7))))
                    g = _glow(KING_GLOW_RADIUS, KING_GLOW, lvl)
                    surface.blit(
                        g,
                        (kx - KING_GLOW_RADIUS, ky - KING_GLOW_RADIUS),
                        special_flags=pygame.BLEND_RGB_ADD,
                    )

        # 4. Rising glowing ash embers
        for x, y, _vx, _vy, age, life, color in self.embers:
            fade = min(1.0, age / 0.4, (life - age) / 0.6)
            if fade <= 0.0:
                continue
            sx, sy = int(x - cx), int(y - cy)
            if not (-8 < sx < sw + 8 and -8 < sy < sh + 8):
                continue
            g = _glow(5, color, max(1, min(8, int(8 * fade))))
            surface.blit(g, (sx - 5, sy - 5), special_flags=pygame.BLEND_RGB_ADD)
            surface.fill(tuple(_clamp_byte(c + 90) for c in color), (sx, sy, 1, 1))

        # 5. 4F Chandelier warm amber candle flame glows
        for rf in rockfalls:
            flame_fn = getattr(rf, "flame_points", None)
            if flame_fn is None:
                continue
            for fx_, fy in flame_fn():
                sx, sy = int(fx_ - cx), int(fy - cy)
                if -40 < sx < sw + 40 and -40 < sy < sh + 40:
                    lvl = max(1, min(8, int(6 + 2 * math.sin(self.t * 11.0 + fx_))))
                    g = _glow(CANDLE_GLOW_RADIUS, CANDLE_GLOW, lvl)
                    surface.blit(
                        g,
                        (sx - CANDLE_GLOW_RADIUS, sy - CANDLE_GLOW_RADIUS),
                        special_flags=pygame.BLEND_RGB_ADD,
                    )

    def _draw_storm(self, surface, camera_x, camera_y):
        if not self._storm_visible:
            return
        cx, cy = int(camera_x), int(camera_y)
        sr = surface.get_rect()
        old_clip = surface.get_clip()

        # Clip rain strictly to storm zones
        for idx, vis in self._storm_visible:
            vr = vis.move(-cx, -cy).clip(sr)
            if vr.width <= 0 or vr.height <= 0:
                continue
            surface.set_clip(vr)
            lvl = self._lightning_level()
            if lvl > 0.01:
                flash_col = tuple(_clamp_byte(c * lvl) for c in LIGHTNING_COLOR)
                surface.fill(flash_col, vr, special_flags=pygame.BLEND_RGB_ADD)
                if len(self._bolt) >= 2 and lvl > 0.4:
                    pts = [(int(bx - cx), int(by - cy)) for bx, by in self._bolt]
                    pygame.draw.lines(surface, (220, 232, 255), False, pts, 2)
            for rx, ry, _vy, length, si in self.rain:
                if si != idx:
                    continue
                x1, y1 = int(rx - cx), int(ry - cy)
                x2 = int(x1 + length * RAIN_SLANT)
                y2 = int(y1 + length)
                pygame.draw.line(surface, RAIN_COLOR, (x1, y1), (x2, y2), 1)
            for sx, sy, _vx, _vy, _life in self.rain_splash:
                surface.fill(RAIN_COLOR, (int(sx - cx), int(sy - cy), 2, 2))

        surface.set_clip(old_clip)

    def _draw_vignette(self, surface, player=None):
        if self._player_k <= 0.01:
            return
        size = surface.get_size()
        if self._vig_dark is None or self._vig_size != size:
            self._vig_dark = _make_vignette(size, (14, 4, 18))
            self._vig_size = size
        has_torch = bool(
            player is not None
            and hasattr(player, "has_charm_equipped")
            and player.has_charm_equipped("torch")
        )
        max_a = VIGNETTE_ALPHA_TORCH if has_torch else VIGNETTE_ALPHA
        alpha = _clamp_byte(max_a * self._player_k)
        if alpha > 0:
            self._vig_dark.set_alpha(alpha)
            surface.blit(self._vig_dark, (0, 0))
