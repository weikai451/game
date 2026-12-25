import math
import random
import pygame

# ---- 可調參數 ----
FIREFLY_COUNT = 22          # 畫面裡的螢火蟲數量
DUST_COUNT = 40             # 畫面裡的灰塵粒子數量
FIREFLY_COLOR = (120, 140, 40)   # 光暈顏色（疊加）
FIREFLY_CORE = (230, 255, 150)
DUST_COLOR = (150, 140, 120)
MARGIN = 120                # 粒子離開畫面多遠就重新生成


def _firefly_glow(r=7):
    s = pygame.Surface((r * 2, r * 2))
    s.fill((0, 0, 0))
    for rr in range(r, 0, -1):
        k = 1.0 - rr / r
        pygame.draw.circle(s, tuple(int(c * k) for c in FIREFLY_COLOR), (r, r), rr)
    return s


class CaveAmbience:
    """
    地下室的氣氛粒子（純裝飾，不影響玩法）：
    - 灰塵：從上往下慢慢飄，畫在黑幕「下面」，只有光照到的地方看得到。
    - 螢火蟲：在黑暗中閃爍，畫在黑幕「上面」，自己會發光。
    粒子用世界座標，跟著鏡頭在畫面附近重新生成。
    """

    def __init__(self):
        self.fireflies = []   # [x, y, phase, speed]
        self.dust = []        # [x, y, vy, phase]
        self.t = 0.0
        self._glow = _firefly_glow()
        self._view = None

    def reset(self):
        self.fireflies.clear()
        self.dust.clear()

    def _random_point(self, view):
        return random.uniform(view.left, view.right), random.uniform(view.top, view.bottom)

    def update(self, dt, camera_x, camera_y, view_w, view_h):
        self.t += dt
        view = pygame.Rect(int(camera_x), int(camera_y), int(view_w), int(view_h))
        area = view.inflate(MARGIN * 2, MARGIN * 2)
        self._view = view
        while len(self.fireflies) < FIREFLY_COUNT:
            x, y = self._random_point(view)
            self.fireflies.append([x, y, random.uniform(0, 6.3), random.uniform(0.6, 1.4)])
        while len(self.dust) < DUST_COUNT:
            x, y = self._random_point(view)
            self.dust.append([x, y, random.uniform(10, 25), random.uniform(0, 6.3)])
        for f in self.fireflies:
            f[0] += math.sin(self.t * f[3] + f[2]) * 18 * dt
            f[1] += math.cos(self.t * f[3] * 0.7 + f[2]) * 12 * dt
            if not area.collidepoint(f[0], f[1]):
                f[0], f[1] = self._random_point(view)
        for d in self.dust:
            d[1] += d[2] * dt
            d[0] += math.sin(self.t + d[3]) * 6 * dt
            if not area.collidepoint(d[0], d[1]):
                d[0] = random.uniform(view.left, view.right)
                d[1] = view.top - random.uniform(0, MARGIN)

    def draw_dust(self, surface, camera_x, camera_y):
        for x, y, _vy, _p in self.dust:
            surface.fill(DUST_COLOR, (int(x - camera_x), int(y - camera_y), 2, 2))

    def draw_fireflies(self, surface, camera_x, camera_y):
        for x, y, phase, speed in self.fireflies:
            blink = 0.5 + 0.5 * math.sin(self.t * 2.5 * speed + phase)
            if blink < 0.25:
                continue
            sx, sy = int(x - camera_x), int(y - camera_y)
            surface.blit(self._glow, (sx - 7, sy - 7), special_flags=pygame.BLEND_RGB_ADD)
            surface.fill(FIREFLY_CORE, (sx - 1, sy - 1, 2, 2))
