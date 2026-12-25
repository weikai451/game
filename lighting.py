import math
import random
import pygame
from Settings import WIDTH, HEIGHT

# ---- Sewer Darkness & TORCH Charm Lighting Parameters ----
DARK_COLOR = (5, 7, 12)            # Deep midnight blue-black #05070C
DARKNESS_NO_TORCH = 242            # ~95% opaque veil without TORCH
DARKNESS_WITH_TORCH = 230          # Rich dark veil around the TORCH light radius
NO_TORCH_RADIUS = 68               # Tiny survival circle around player without TORCH
NO_TORCH_MIN_ALPHA = 52            # Still dim even right at player's feet without TORCH
TORCH_RADIUS = 275                 # Expansive warm torchlight radius when TORCH is equipped
TORCH_CORE = 0.42                  # Bright inner core ratio of torchlight
ACID_GLOW_RADIUS = 66              # Faint ambient acid surface glow cutout radius
ACID_GLOW_MIN_ALPHA = 115          # Partial cutout so acid dimly glows without lighting the whole room
CRIMSON_GLOW_RADIUS = 115          # Blood Waygate eerie crimson self-illumination radius
CRIMSON_GLOW_MIN_ALPHA = 42        # Clearly cuts through darkness even without TORCH
SMALL_LIGHT_RADIUS = 74            # Checkpoints / Portals / NPCs small cutout radius


def _smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / max(1e-5, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _build_stepped_circle(r, darkness, core, min_alpha=0, bands=8):
    """
    Pre-baked retro stepped concentric circle cutout (alpha 0 = bright, darkness = dark).
    Zero per-pixel loops; drawn once at init and scaled via cache.
    """
    s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    s.fill((*DARK_COLOR, darkness))
    for i in range(bands, 0, -1):
        frac = i / bands
        rr = max(1, int(round(r * frac)))
        t = _smoothstep(core, 1.0, frac)
        a = int(round(min_alpha + (darkness - min_alpha) * t))
        pygame.draw.circle(s, (*DARK_COLOR, a), (r, r), rr)
    inner_r = max(1, int(round(r * core)))
    pygame.draw.circle(s, (*DARK_COLOR, int(min_alpha)), (r, r), inner_r)
    return s


def _build_acid_band(w, h, darkness, min_alpha=125, bands=5):
    """Pre-baked seamless horizontal rounded glow cutout for an acid pit surface."""
    pad = 44
    sw, sh = int(w) + pad * 2, int(h) + pad * 2
    s = pygame.Surface((sw, sh), pygame.SRCALPHA)
    s.fill((*DARK_COLOR, darkness))
    for i in range(bands, 0, -1):
        frac = i / bands
        ex = int(round(pad * frac))
        ey = int(round(pad * 0.72 * frac))
        rect = pygame.Rect(pad - ex, pad - ey, int(w) + ex * 2, int(h) + ey * 2)
        t = _smoothstep(0.18, 1.0, frac)
        a = int(round(min_alpha + (darkness - min_alpha) * t))
        pygame.draw.rect(s, (*DARK_COLOR, a), rect, border_radius=max(6, rect.height // 2))
    inner = pygame.Rect(pad, pad, int(w), int(h))
    pygame.draw.rect(s, (*DARK_COLOR, int(min_alpha)), inner, border_radius=max(4, inner.height // 2))
    return s, pad


def _build_acid_band_glow(w, h, rgb=(108, 255, 59), max_alpha=24, bands=4):
    """Pre-baked seamless soft green atmospheric halo around an acid pit surface."""
    pad = 40
    sw, sh = int(w) + pad * 2, int(h) + pad * 2
    s = pygame.Surface((sw, sh), pygame.SRCALPHA)
    for i in range(bands, 0, -1):
        frac = i / bands
        ex = int(round(pad * frac))
        ey = int(round(pad * 0.65 * frac))
        rect = pygame.Rect(pad - ex, pad - ey, int(w) + ex * 2, int(h) + ey * 2)
        a = max(1, int(round(max_alpha * (1.0 - frac * 0.85))))
        pygame.draw.rect(s, (*rgb, a), rect, border_radius=max(6, rect.height // 2))
    return s, pad


def _build_tint_glow(r, rgb, max_alpha, bands=6):
    """Pre-baked soft stepped radial color glow (warm orange for TORCH, eerie green for Acid)."""
    s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    for i in range(bands, 0, -1):
        frac = i / bands
        rr = max(1, int(round(r * frac)))
        a = int(round(max_alpha * (1.0 - frac * 0.88)))
        pygame.draw.circle(s, (*rgb, max(1, a)), (r, r), rr)
    return s


class FlashlightOverlay:
    """
    Sewer-only Darkness & TORCH Charm Illumination System:
    - Smoothly fades in/out when entering/exiting the sewer (zero effect on other maps).
    - Without TORCH equipped: oppressive #05070C darkness with a tiny 68px dim circle.
    - With TORCH equipped: expansive 275px stepped concentric warm-orange torchlight
      with subtle organic flame breathing.
    - Acid Pits emit subtle green ambient glow cutouts so hazards remain faintly visible in the dark.
    """

    def __init__(self):
        self.dark = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.no_torch_base = _build_stepped_circle(
            NO_TORCH_RADIUS, DARKNESS_NO_TORCH, core=0.22, min_alpha=NO_TORCH_MIN_ALPHA, bands=6
        )
        self.torch_base = _build_stepped_circle(
            TORCH_RADIUS, DARKNESS_WITH_TORCH, core=TORCH_CORE, min_alpha=0, bands=9
        )
        self.torch_warm_glow = _build_tint_glow(
            int(TORCH_RADIUS * 0.78), (255, 158, 44), max_alpha=34, bands=6
        )
        self.acid_cut_base = _build_stepped_circle(
            ACID_GLOW_RADIUS, DARKNESS_NO_TORCH, core=0.28, min_alpha=ACID_GLOW_MIN_ALPHA, bands=5
        )
        self.acid_green_glow = _build_tint_glow(
            ACID_GLOW_RADIUS, (108, 255, 59), max_alpha=28, bands=4
        )
        self.crimson_cut_base = _build_stepped_circle(
            CRIMSON_GLOW_RADIUS, DARKNESS_NO_TORCH, core=0.34, min_alpha=CRIMSON_GLOW_MIN_ALPHA, bands=7
        )
        self.crimson_halo_glow = _build_tint_glow(
            CRIMSON_GLOW_RADIUS, (200, 29, 50), max_alpha=68, bands=6
        )
        self.small_base = _build_stepped_circle(
            SMALL_LIGHT_RADIUS, DARKNESS_NO_TORCH, core=0.25, min_alpha=24, bands=6
        )

        self._cache = {}
        self._acid_band_cache = {}
        self.lights = []
        self.acid_lights = []
        self.acid_rects = []
        self.crimson_lights = []
        self.open_progress = 1.0
        self.fade_alpha = 0.0
        self.t = 0.0

    def set_open_progress(self, p):
        self.open_progress = max(0.0, min(1.0, float(p)))

    def set_fade(self, alpha):
        self.fade_alpha = max(0.0, min(1.0, float(alpha)))

    def add_light(self, screen_x, screen_y, radius=SMALL_LIGHT_RADIUS):
        self.lights.append((int(screen_x), int(screen_y), int(radius)))

    def add_acid_light(self, screen_x, screen_y, radius=ACID_GLOW_RADIUS):
        self.acid_lights.append((int(screen_x), int(screen_y), int(radius)))

    def add_acid_rect(self, screen_rect):
        self.acid_rects.append(pygame.Rect(screen_rect))

    def add_crimson_light(self, screen_x, screen_y, radius=CRIMSON_GLOW_RADIUS):
        self.crimson_lights.append((int(screen_x), int(screen_y), int(radius)))

    def _get_acid_bands(self, w, h):
        key = (int(w), int(h))
        entry = self._acid_band_cache.get(key)
        if entry is None:
            cut, cpad = _build_acid_band(w, h, DARKNESS_NO_TORCH, min_alpha=ACID_GLOW_MIN_ALPHA, bands=5)
            glow, gpad = _build_acid_band_glow(w, h, (108, 255, 59), max_alpha=24, bands=4)
            if len(self._acid_band_cache) > 32:
                self._acid_band_cache.clear()
            entry = (cut, cpad, glow, gpad)
            self._acid_band_cache[key] = entry
        return entry

    def _scaled(self, kind, base, w, h):
        # Quantize dimensions to multiples of 4px so cache hit rate stays ~99% at 60 FPS!
        qw = max(4, (int(w) // 4) * 4)
        qh = max(4, (int(h) // 4) * 4)
        key = (kind, qw, qh)
        surf = self._cache.get(key)
        if surf is None:
            surf = pygame.transform.scale(base, (qw, qh))
            if len(self._cache) > 256:
                self._cache.clear()
            self._cache[key] = surf
        return surf

    def _cut(self, surf, x, y):
        self.dark.blit(surf, (x, y), special_flags=pygame.BLEND_RGBA_MIN)

    def update_fade(self, active, dt):
        target = 1.0 if active else 0.0
        step = 3.2 * max(0.0, float(dt))
        if self.fade_alpha < target:
            self.fade_alpha = min(target, self.fade_alpha + step)
        elif self.fade_alpha > target:
            self.fade_alpha = max(target, self.fade_alpha - step)

    def draw(self, target, player, camera_x, camera_y, shake_dx=0, shake_dy=0, dt=1 / 60):
        self.t += dt
        if self.fade_alpha <= 0.01:
            self.lights.clear()
            self.acid_lights.clear()
            self.acid_rects.clear()
            self.crimson_lights.clear()
            return

        has_torch = bool(getattr(player, "has_charm", lambda c: False)("torch"))
        base_dark = DARKNESS_WITH_TORCH if has_torch else DARKNESS_NO_TORCH
        eff_dark = int(round(base_dark * self.fade_alpha))
        self.dark.fill((*DARK_COLOR, eff_dark))

        cx = int(player.hurtbox.centerx - camera_x)
        cy = int(player.hurtbox.centery - camera_y)

        # 1. Player Vision Circle (68px dim survival circle vs. 275px breathing warm TORCH)
        if has_torch:
            breath = 1.0 + 0.036 * math.sin(self.t * 6.5) + 0.014 * math.sin(self.t * 15.3)
            scale = max(0.15, self.open_progress * breath)
            d = TORCH_RADIUS * 2 * scale
            circle = self._scaled("torch", self.torch_base, d, d)
            self._cut(circle, cx - circle.get_width() // 2, cy - circle.get_height() // 2)
        else:
            pulse = 1.0 + 0.02 * math.sin(self.t * 4.0)
            scale = max(0.20, self.open_progress * pulse)
            d = NO_TORCH_RADIUS * 2 * scale
            circle = self._scaled("notorch", self.no_torch_base, d, d)
            self._cut(circle, cx - circle.get_width() // 2, cy - circle.get_height() // 2)

        # 2. Seamless ambient acid glow bands along sunken acid troughs
        acid_pulse = 0.94 + 0.06 * math.sin(self.t * 4.8)
        for ar in self.acid_rects:
            band_h = min(30, max(16, ar.height // 3))
            cut, cpad, _, _ = self._get_acid_bands(ar.width, band_h)
            self._cut(cut, ar.left - cpad, ar.top - cpad)
        for ax, ay, ar in self.acid_lights:
            d = ar * 2 * acid_pulse
            acut = self._scaled("acid", self.acid_cut_base, d, d)
            self._cut(acut, ax - acut.get_width() // 2, ay - acut.get_height() // 2)

        # 2b. Blood Waygate eerie crimson self-illumination cutouts (visible even without TORCH!)
        crimson_pulse = 0.94 + 0.06 * math.sin(self.t * 3.8)
        for cx_l, cy_l, cr in self.crimson_lights:
            d = cr * 2 * crimson_pulse
            ccut = self._scaled("crimson_cut", self.crimson_cut_base, d, d)
            self._cut(ccut, cx_l - ccut.get_width() // 2, cy_l - ccut.get_height() // 2)

        # 3. Checkpoints, Portals & NPCs small cutouts so prompts remain readable
        small_pulse = 0.97 + 0.03 * math.sin(self.t * 3.2)
        for lx, ly, r in self.lights:
            d = r * 2 * small_pulse
            small = self._scaled("small", self.small_base, d, d)
            self._cut(small, lx - small.get_width() // 2, ly - small.get_height() // 2)

        # Blit darkness veil onto world_surface (BELOW top-layer HUD, Inventory, Prompts & Debug!)
        target.blit(self.dark, (0, 0))

        # 4. Subtle colored atmospheric tints on top of darkness edges
        if has_torch and self.open_progress > 0.2:
            gd = int(TORCH_RADIUS * 1.56 * (0.98 + 0.02 * math.sin(self.t * 6.5)))
            warm = self._scaled("warm", self.torch_warm_glow, gd, gd)
            target.blit(warm, (cx - warm.get_width() // 2, cy - warm.get_height() // 2))

        for ar in self.acid_rects:
            band_h = min(30, max(16, ar.height // 3))
            _, _, glow, gpad = self._get_acid_bands(ar.width, band_h)
            target.blit(glow, (ar.left - gpad, ar.top - gpad))

        for ax, ay, ar in self.acid_lights:
            gd = int(ar * 2.0 * acid_pulse)
            aglow = self._scaled("aglow", self.acid_green_glow, gd, gd)
            target.blit(aglow, (ax - aglow.get_width() // 2, ay - aglow.get_height() // 2))

        for cx_l, cy_l, cr in self.crimson_lights:
            gd = int(cr * 2.15 * crimson_pulse)
            cglow = self._scaled("cglow", self.crimson_halo_glow, gd, gd)
            target.blit(cglow, (cx_l - cglow.get_width() // 2, cy_l - cglow.get_height() // 2))

        self.lights.clear()
        self.acid_lights.clear()
        self.acid_rects.clear()
        self.crimson_lights.clear()
