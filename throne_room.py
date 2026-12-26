"""
4F Throne Room Architecture — Adapted cleanly from GitHub origin/map (`throne_room.py` + door id=108).

Features:
  - Permanent solid masonry brick header wall above the 4F Throne Room doorway (`Rect(1056, 0, 96, 480)`)
    with royal antique-gold side trim & lintel (pre-baked Surface cache, crisp pixel style).
  - Ornate double wooden-gold Throne Doors (`Rect(1056, 480, 96, 144)`):
      * Solid while locked; shakes when pushed without the right key.
      * Preserves INDIE CROSS dual-key lore: `THRONE KEY` (gold light) & `FLESH KEY` (crimson light).
      * Smoothly parts open (`open_k: 0 -> 1`) during the reveal cutscene.
  - Sealed Chamber Shadow & Camera Framing (`Rect(0, 0, 1056, 624)`):
      * Hidden in darkness & masked on the minimap while locked (automatically lifted when
        `DEBUG_MODE` `[G]` Fly enters the chamber so debugging is never blinded).
      * Smooth inside/outside dimming once unlocked.
      * Drawn with strict Z-order: wall/door behind characters, shadow after characters,
        `[E] LOCKED / UNLOCK` prompt above shadow, `THRONE ROOM` title on Pass 3 HUD.
"""

import math
import random
import pygame
from Settings import WIDTH

# ---- Tunable Parameters ----
DOOR_MARGIN = 160
SHADOW = (7, 4, 11)
ROOM_DIM = 0.62
HALL_DIM = 0.88
DIM_SPEED = 3.5
EDGE_W = 128
FLOOR_DEPTH = 176

# Cutscene timestamps (seconds)
T_UNLOCK = 0.50
T_OPENED = 1.55
T_PAN = 1.25
T_PAN_END = 2.15
T_BACK = 2.70
T_END = 3.30

TITLE = "THRONE ROOM"
TITLE_COLOR = (255, 214, 120)
TITLE_COLOR_BLOOD = (240, 82, 104)

# Brick header wall palette (origin/map exact colors)
BRICK = (54, 36, 44)
BRICK_LIGHT = (72, 48, 56)
BRICK_LINE = (26, 16, 24)
TRIM = (184, 130, 52)
TRIM_LIGHT = (236, 186, 84)

# Double wooden-gold door palette (origin/map exact colors)
OUTLINE = (24, 18, 24)
WOOD = (140, 86, 44)
WOOD_DARK = (98, 58, 30)
GOLD = (236, 186, 60)
GOLD_LIGHT = (255, 224, 120)
BLOOD_LIGHT = (245, 78, 102)
INSIDE = (22, 12, 18)
LIGHT_RED = (170, 40, 45)
LIGHT_GOLD = (210, 165, 62)
DUST = (150, 126, 120)

_GLOW_CACHE = {}


def _smooth(k):
    k = max(0.0, min(1.0, float(k)))
    return k * k * (3.0 - 2.0 * k)


def _clamp_byte(v):
    return max(0, min(255, int(round(v))))


def _glow(radius, color, level):
    key = (int(radius), tuple(color), max(1, min(8, int(level))))
    surf = _GLOW_CACHE.get(key)
    if surf is None:
        r_int, col, lvl = key
        surf = pygame.Surface((r_int * 2, r_int * 2))
        surf.fill((0, 0, 0))
        k0 = lvl / 8.0
        for r in range(r_int, 0, -2):
            k = ((1.0 - r / r_int) ** 1.6) * k0
            pygame.draw.circle(
                surf,
                (_clamp_byte(col[0] * k), _clamp_byte(col[1] * k), _clamp_byte(col[2] * k)),
                (r_int, r_int),
                r,
            )
        _GLOW_CACHE[key] = surf
    return surf


class ThroneRoom:
    """Manages the 4F Throne Room masonry wall, double doors, chamber shadow & unlock reveal."""

    def __init__(self):
        self.room = None
        self.door_rect = None
        self.header = None
        self.interact_rect = None
        self.opened = False
        self.open_k = 0.0
        self.unlock_style = "gold"  # "gold" (throne_key) | "crimson" (flesh_key)
        self.shake_timer = 0.0
        self.cutscene = False
        self.t = 0.0
        self.inside = None
        self.room_dark = 1.0
        self.hall_dark = 0.0
        self.particles = []
        self.lock = None
        self._on_floor_level = False
        self._cam_from = (0.0, 0.0)
        self._shade = pygame.Surface((1, 1))
        self._edge = None
        self._wall_surf = None

    def load(self, room_rect, door_rect, opened=False, unlock_style="gold"):
        if room_rect is None or door_rect is None:
            self.room = None
            self.door_rect = None
            self.header = None
            self.interact_rect = None
            self.cutscene = False
            self.particles = []
            self.lock = None
            return

        self.room = pygame.Rect(room_rect)
        self.door_rect = pygame.Rect(door_rect)
        self.interact_rect = pygame.Rect(
            self.door_rect.left - 24,
            self.door_rect.top - 16,
            self.door_rect.width + 48,
            self.door_rect.height + 16,
        )
        self.header = (
            pygame.Rect(
                self.door_rect.left,
                self.room.top,
                self.door_rect.width,
                self.door_rect.top - self.room.top,
            )
            if self.door_rect.top > self.room.top
            else None
        )
        self.opened = bool(opened)
        self.open_k = 1.0 if self.opened else 0.0
        self.unlock_style = unlock_style if unlock_style in ("gold", "crimson") else "gold"
        self.shake_timer = 0.0
        self.cutscene = False
        self.t = 0.0
        self.inside = None
        self.room_dark = ROOM_DIM if self.opened else 1.0
        self.hall_dark = 0.0
        self.particles = []
        self.lock = None
        self._on_floor_level = False
        self._wall_surf = None  # rebuilt lazily once at header size

    @property
    def active(self):
        return self.room is not None and self.door_rect is not None

    @property
    def sealed(self):
        return self.active and (not self.opened) and (not self.inside)

    def hidden_rects(self):
        return (self.room,) if self.sealed else ()

    def trigger_locked_shake(self):
        self.shake_timer = 0.26

    # ---------- Inside / Outside Tracking & Camera Clamp ----------
    def _track(self, player):
        x, y = float(player.pos_x), float(player.pos_y)
        self._on_floor_level = (self.room.top - 24) <= y <= (self.room.bottom + 18)
        mid = self.door_rect.centerx
        if not self._on_floor_level:
            now = False
        elif self.inside:
            now = x < mid + 10
        else:
            now = x < mid - 10
        snap = self.inside is None
        self.inside = now
        return snap

    def _dark_targets(self):
        if self.inside:
            return 0.0, HALL_DIM
        return (ROOM_DIM if self.opened else 1.0), 0.0

    def clamp_camera(self, cam_x, player, max_cam_x):
        if not self.active:
            return cam_x
        if self._track(player):
            self.room_dark, self.hall_dark = self._dark_targets()
        if not self._on_floor_level:
            return cam_x
        # Allow free inspection when DEBUG_MODE [G] Fly is active
        if getattr(player, "is_flying", False):
            return max(0, min(cam_x, max_cam_x))
        if self.inside:
            cam_x = min(cam_x, self.door_rect.right + DOOR_MARGIN - WIDTH)
        else:
            cam_x = max(cam_x, self.door_rect.left - DOOR_MARGIN)
        return max(0, min(cam_x, max_cam_x))

    # ---------- Normal Update ----------
    def update(self, dt):
        if not self.active:
            return
        if self.shake_timer > 0.0:
            self.shake_timer = max(0.0, self.shake_timer - dt)
        if self.inside is not None:
            room_to, hall_to = self._dark_targets()
            step = DIM_SPEED * dt
            self.room_dark += max(-step, min(step, room_to - self.room_dark))
            self.hall_dark += max(-step, min(step, hall_to - self.hall_dark))
        self._update_particles(dt)

    def _update_particles(self, dt):
        floor_y = self.door_rect.bottom - 1
        for p in self.particles:
            p[2] *= max(0.0, 1.0 - 2.0 * dt)
            p[3] += 60.0 * dt
            p[0] += p[2] * dt
            p[1] = min(p[1] + p[3] * dt, floor_y)
            p[4] += dt
        self.particles = [p for p in self.particles if p[4] < p[5]]

    def _dust(self, x, y, spread, vy):
        self.particles.append([
            float(x),
            float(y),
            random.uniform(-spread, spread),
            vy * random.uniform(0.3, 1.2),
            0.0,
            random.uniform(0.6, 1.35),
            random.choice((2, 2, 3, 4)),
        ])

    # ---------- Unlock Cutscene ----------
    def start_cutscene(self, camera_x, camera_y, unlock_style="gold"):
        if not self.active:
            return
        self.opened = True
        self.unlock_style = unlock_style if unlock_style in ("gold", "crimson") else "gold"
        self.cutscene = True
        self.t = 0.0
        self._cam_from = (float(camera_x), float(camera_y))
        self.open_k = 0.0
        self.room_dark = 1.0
        self.lock = None

    def update_cutscene(self, dt, audio, on_shake=None):
        """Advance door-opening reveal; returns True when completed."""
        if not self.cutscene or not self.active:
            return True
        old, self.t = self.t, self.t + dt
        door = self.door_rect

        def passed(when):
            return old < when <= self.t

        if old == 0.0 and audio is not None:
            audio.play_sfx("sheathe")
        if passed(T_UNLOCK):
            self.lock = [float(door.centerx), float(door.centery), -120.0]
            if audio is not None:
                audio.play_sfx("encounter" if self.unlock_style == "crimson" else "blue_soul_slam")
            if on_shake is not None:
                on_shake(4.5, T_OPENED - T_UNLOCK)
            for _ in range(24):
                self._dust(
                    random.uniform(door.left - 18, door.right + 18),
                    random.uniform(door.top - 8, door.top + 28),
                    32,
                    40,
                )
        if passed(T_OPENED):
            if audio is not None:
                audio.play_sfx("land")
            if on_shake is not None:
                on_shake(6.5, 0.25)
            for _ in range(28):
                self._dust(random.uniform(door.left, door.right), door.bottom - 4, 130, -60)
        if passed(T_PAN_END - 0.15) and audio is not None:
            audio.play_sfx("level_clear")

        self.open_k = _smooth((self.t - T_UNLOCK) / max(0.01, T_OPENED - T_UNLOCK))
        if self.lock is not None:
            self.lock[2] += 900.0 * dt
            self.lock[1] += self.lock[2] * dt
            if self.lock[1] > door.bottom - 6:
                self.lock[1] = door.bottom - 6
                self.lock[2] *= -0.35
        self._update_particles(dt)

        if self.t < T_END:
            return False
        self.cutscene = False
        self.lock = None
        self.open_k = 1.0
        self.room_dark = 0.0
        return True

    def cutscene_camera(self, back_x, back_y):
        room_x = max(0.0, float(self.door_rect.right + DOOR_MARGIN - WIDTH))
        x0, y0 = self._cam_from
        k = _smooth((self.t - T_PAN) / max(0.01, T_PAN_END - T_PAN))
        x = x0 + (room_x - x0) * k
        y = y0 + (back_y - y0) * k
        b = _smooth((self.t - T_BACK) / max(0.01, T_END - T_BACK))
        return x + (back_x - x) * b, y

    def letterbox(self):
        if not self.cutscene:
            return 0.0
        return min(_smooth(self.t / 0.45), _smooth((T_END - self.t) / 0.45))

    def title_alpha(self):
        if not self.cutscene:
            return 0
        k = min((self.t - (T_PAN_END - 0.2)) / 0.28, (T_BACK + 0.18 - self.t) / 0.28)
        return _clamp_byte(255 * max(0.0, min(1.0, k)))

    # ---------- Pre-baked Wall & Double Door Rendering ----------
    @staticmethod
    def _make_wall(w, h):
        s = pygame.Surface((w, h))
        s.fill(BRICK)
        rng = random.Random(4)
        for row, y in enumerate(range(h - 16, -16, -16)):
            for x in range(-16 if row % 2 else 0, w, 32):
                if rng.random() < 0.3:
                    s.fill(BRICK_LIGHT, (x, y, 32, 16))
                pygame.draw.rect(s, BRICK_LINE, (x, y, 33, 17), 1)
        # Left & right royal gold vertical trim
        for x in (0, w - 6):
            s.fill(TRIM, (x, 0, 6, h))
            pygame.draw.line(s, BRICK_LINE, (x if x else 5, 0), (x if x else 5, h))
        # Bottom gold doorway lintel
        s.fill(TRIM, (0, h - 14, w, 14))
        s.fill(TRIM_LIGHT, (0, h - 14, w, 3))
        s.fill(BRICK_LINE, (0, h - 1, w, 1))
        return s

    def draw_wall_and_door(self, surface, camera_x, camera_y, key_state="none"):
        """Draw the brick header wall & double wooden-gold doors BEHIND characters/portals."""
        if not self.active:
            return
        screen_rect = surface.get_rect()

        # 1. Pre-baked masonry stone header wall (x=1056, y=0..480)
        if self.header is not None:
            hr = self.header.move(-camera_x, -camera_y)
            if hr.colliderect(screen_rect):
                if self._wall_surf is None or self._wall_surf.get_size() != self.header.size:
                    self._wall_surf = self._make_wall(*self.header.size)
                surface.blit(self._wall_surf, hr)

        # 2. Double wooden-gold royal door (x=1056, y=480..624)
        dr = self.door_rect.move(-camera_x, -camera_y)
        if not dr.colliderect(screen_rect):
            return
        if self.shake_timer > 0.0 and not self.opened:
            dr = dr.move(random.choice((-2, 2)), 0)

        k = self.open_k if self.opened else 0.0
        if k > 0.0:
            pygame.draw.rect(surface, INSIDE, dr)

        half = dr.width // 2
        leaf_w = max(12, round(half * (1.0 - 0.75 * k)))
        for leaf in (
            pygame.Rect(dr.x, dr.y, leaf_w, dr.height),
            pygame.Rect(dr.right - leaf_w, dr.y, leaf_w, dr.height),
        ):
            pygame.draw.rect(surface, WOOD_DARK if k >= 1.0 else WOOD, leaf)
            for i in range(1, 4):
                px = leaf.x + leaf.width * i // 4
                pygame.draw.line(surface, WOOD_DARK, (px, dr.y), (px, dr.bottom - 1), 2 if k < 0.5 else 1)
            for py in (dr.y + dr.height // 6, dr.bottom - dr.height // 6 - 6):
                pygame.draw.rect(surface, GOLD, (leaf.x, py, leaf.width, 6))
            pygame.draw.rect(surface, OUTLINE, leaf, 2)
        pygame.draw.rect(surface, OUTLINE, dr, 2)

        # Center lock emblem (pulses gold for THRONE KEY, crimson for FLESH KEY, dim brass otherwise)
        if not self.opened:
            pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() * 0.005)
            lock = pygame.Rect(0, 0, 12, 16)
            lock.center = dr.center
            if key_state == "flesh_key":
                lock_col = (
                    _clamp_byte(215 + 40 * pulse),
                    _clamp_byte(44 + 34 * pulse),
                    _clamp_byte(68 + 34 * pulse),
                )
            elif key_state == "throne_key":
                lock_col = (
                    255,
                    _clamp_byte(210 + 36 * pulse),
                    _clamp_byte(105 + 45 * pulse),
                )
            else:
                lock_col = GOLD_LIGHT
            pygame.draw.rect(surface, lock_col, lock)
            pygame.draw.rect(surface, OUTLINE, lock, 1)
            pygame.draw.rect(surface, OUTLINE, (lock.centerx - 1, lock.centery - 2, 2, 6))

    # ---------- Chamber Darkness & Cutscene FX ----------
    def _fill_dark(self, surface, rect, k):
        rect = rect.clip(surface.get_rect())
        if k <= 0.01 or rect.width <= 0 or rect.height <= 0:
            return
        if k >= 0.99:
            surface.fill(SHADOW, rect)
            return
        if self._shade.get_size() != rect.size:
            self._shade = pygame.Surface(rect.size)
            self._shade.fill(SHADOW)
        self._shade.set_alpha(_clamp_byte(255 * k))
        surface.blit(self._shade, rect)

    def draw_shadow(self, surface, camera_x, camera_y):
        """Draw interior/exterior chamber shadow AFTER world sprites and BEFORE locked door prompt."""
        if not self.active:
            return
        door = self.door_rect
        depth = FLOOR_DEPTH if self._on_floor_level else 0
        top = self.room.top - camera_y
        height = self.room.height + depth
        left = self.room.left - camera_x
        right = self.room.right - camera_x

        if self.cutscene:
            k = _smooth((self.t - T_PAN) / max(0.01, T_PAN_END + 0.1 - T_PAN))
            front = int(right - (right - left + EDGE_W) * k)
            if k <= 0.0:
                self._fill_dark(surface, pygame.Rect(left, top, right - left, height), 1.0)
            else:
                self._fill_dark(surface, pygame.Rect(left, top, front - left, height), 1.0)
                if self._edge is None or self._edge.get_height() != height:
                    self._edge = pygame.Surface((EDGE_W, max(1, height)), pygame.SRCALPHA)
                    for x in range(EDGE_W):
                        a = _clamp_byte(255 * _smooth(1.0 - x / EDGE_W))
                        self._edge.fill((*SHADOW, a), (x, 0, 1, max(1, height)))
                clip = surface.get_clip()
                surface.set_clip(
                    pygame.Rect(left, top, right - left, height).clip(surface.get_rect())
                )
                surface.blit(self._edge, (front, top))
                surface.set_clip(clip)
        else:
            self._fill_dark(surface, pygame.Rect(left, top, right - left, height), self.room_dark)

        if self._on_floor_level:
            hall_x = door.right - camera_x
            self._fill_dark(
                surface,
                pygame.Rect(hall_x, top, surface.get_width() - hall_x, height),
                self.hall_dark,
            )

        self._draw_effects(surface, camera_x, camera_y)

    def _draw_effects(self, surface, camera_x, camera_y):
        cx = self.door_rect.centerx - camera_x
        cy = self.door_rect.centery - camera_y

        for x, y, _vx, _vy, age, life, size in self.particles:
            fade = max(0.0, 1.0 - age / max(0.01, life))
            color = tuple(_clamp_byte(c * (0.35 + 0.65 * fade)) for c in DUST)
            n = max(1, int(size * (0.5 + 0.5 * fade)))
            surface.fill(color, (int(x - camera_x), int(y - camera_y), n, n))

        if not self.cutscene:
            return

        glow_col = LIGHT_RED if self.unlock_style == "crimson" else LIGHT_GOLD
        if self.t < T_UNLOCK + 0.2:
            lvl = max(1, min(8, int(8 * self.t / max(0.01, T_UNLOCK))))
            g = _glow(60, glow_col, lvl)
            surface.blit(g, (cx - 60, cy - 60), special_flags=pygame.BLEND_RGB_ADD)

        if self.open_k > 0.0:
            fade = 1.0 - _smooth((self.t - T_BACK) / max(0.01, T_END - T_BACK))
            lvl = int(8 * min(1.0, self.open_k * 1.6) * fade)
            if lvl > 0:
                g = _glow(150, glow_col, min(8, lvl))
                surface.blit(g, (cx - 150, cy - 150), special_flags=pygame.BLEND_RGB_ADD)

        if self.lock is not None:
            r = pygame.Rect(0, 0, 12, 16)
            r.center = (int(self.lock[0] - camera_x), int(self.lock[1] - camera_y))
            pygame.draw.rect(
                surface,
                BLOOD_LIGHT if self.unlock_style == "crimson" else GOLD_LIGHT,
                r,
            )
            pygame.draw.rect(surface, BRICK_LINE, r, 1)

    def draw_title(self, screen, font):
        a = self.title_alpha()
        if a <= 0:
            return
        col = TITLE_COLOR_BLOOD if self.unlock_style == "crimson" else TITLE_COLOR
        img = font.render(TITLE, False, col)
        shadow = font.render(TITLE, False, (20, 6, 12))
        img.set_alpha(a)
        shadow.set_alpha(a)
        r = img.get_rect(center=(screen.get_width() // 2, 170))
        screen.blit(shadow, r.move(4, 4))
        screen.blit(img, r)
        w = int((r.width // 2 + 40) * a / 255)
        line_col = BLOOD_LIGHT if self.unlock_style == "crimson" else TRIM_LIGHT
        pygame.draw.line(
            screen,
            line_col,
            (r.centerx - w, r.bottom + 10),
            (r.centerx + w, r.bottom + 10),
            2,
        )
