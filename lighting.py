import math
import random
import pygame
from Settings import WIDTH, HEIGHT

# ---- 可調參數 ----
FLASHLIGHT_DARKNESS = 235        # 黑幕不透明度 (0~255)
FLASHLIGHT_RADIUS = 90           # 玩家周圍小圓半徑 (px)
FLASHLIGHT_BEAM_SIZE = (320, 200)  # 前方光錐 (寬, 高)
FLASHLIGHT_BEAM_OFFSET = 120     # 光錐中心往前偏移 (px)
SMALL_LIGHT_RADIUS = 70          # 存檔點 / 傳送門小光半徑


def _build_radial(w, h, darkness):
    """預先畫好一張橢圓放射漸層：中心 alpha=0 (亮) -> 外圈 alpha=darkness (暗)"""
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((0, 0, 0, darkness))
    steps = max(8, min(w, h) // 3)
    for i in range(steps, 0, -1):
        f = i / steps                      # 1.0 = 最外圈
        a = int(darkness * (f ** 1.6))
        rw, rh = max(1, int(w * f)), max(1, int(h * f))
        pygame.draw.ellipse(
            surf, (0, 0, 0, a), ((w - rw) // 2, (h - rh) // 2, rw, rh)
        )
    return surf


class FlashlightOverlay:
    def __init__(self, darkness=FLASHLIGHT_DARKNESS, radius=FLASHLIGHT_RADIUS):
        self.darkness = darkness
        self.radius = radius
        self.dark = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.circle_base = _build_radial(radius * 2, radius * 2, darkness)
        bw, bh = FLASHLIGHT_BEAM_SIZE
        self.beam_base = _build_radial(bw, bh, darkness)
        self.small_base = _build_radial(
            SMALL_LIGHT_RADIUS * 2, SMALL_LIGHT_RADIUS * 2, darkness
        )
        self._cache = {}   # (kind, w, h, flip) -> scaled surface
        self.lights = []
        self.open_progress = 1.0
        self.t = 0.0

    def set_open_progress(self, p):
        self.open_progress = max(0.0, min(1.0, float(p)))

    def add_light(self, screen_x, screen_y, radius=SMALL_LIGHT_RADIUS):
        self.lights.append((int(screen_x), int(screen_y), int(radius)))

    def _scaled(self, kind, base, w, h, flip=False):
        w, h = max(2, int(w)), max(2, int(h))
        key = (kind, w, h, flip)
        surf = self._cache.get(key)
        if surf is None:
            surf = pygame.transform.scale(base, (w, h))
            if flip:
                surf = pygame.transform.flip(surf, True, False)
            if len(self._cache) > 400:
                self._cache.clear()
            self._cache[key] = surf
        return surf

    def _cut(self, surf, cx, cy):
        self.dark.blit(
            surf,
            (cx - surf.get_width() // 2, cy - surf.get_height() // 2),
            special_flags=pygame.BLEND_RGBA_MIN,
        )

    def draw(self, target, player, camera_x, camera_y, dt=1 / 60):
        self.t += dt
        self.dark.fill((0, 0, 0, self.darkness))

        p = self.open_progress
        flicker = 1.0 + 0.03 * math.sin(self.t * 9.0) + random.uniform(-0.015, 0.015)
        scale = p * flicker

        if scale > 0.02:
            cx = int(player.hurtbox.centerx - camera_x)
            cy = int(player.hurtbox.centery - camera_y)
            # 玩家周圍小圓
            d = self.radius * 2 * scale
            self._cut(self._scaled("c", self.circle_base, d, d), cx, cy)
            # 面向方向的光錐
            facing = 1 if getattr(player, "facing_right", True) else -1
            bw, bh = FLASHLIGHT_BEAM_SIZE
            beam = self._scaled("b", self.beam_base, bw * scale, bh * scale, flip=facing < 0)
            self._cut(beam, cx + int(FLASHLIGHT_BEAM_OFFSET * scale) * facing, cy)

        # 其他小光源 (存檔點、傳送門...)
        for lx, ly, r in self.lights:
            d = r * 2 * (0.97 + 0.03 * math.sin(self.t * 3.0))
            self._cut(self._scaled("s", self.small_base, d, d), lx, ly)
        self.lights.clear()

        target.blit(self.dark, (0, 0))
