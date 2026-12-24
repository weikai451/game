import math
import random
import pygame
from Settings import WIDTH, HEIGHT

# ---- 可調參數 ----
FLASHLIGHT_DARKNESS = 190          # 黑幕不透明度 (0~255)，越大越暗
FLASHLIGHT_RADIUS = 80             # 玩家周圍小光圈半徑 (px)
FLASHLIGHT_CORE = 0.55             # 小光圈「全亮核心」佔半徑比例，其餘為柔邊
FLASHLIGHT_BEAM_LENGTH = 360       # 前方光束長度 (px)
FLASHLIGHT_BEAM_HALF_WIDTH = 110   # 光束末端半寬 (px)
FLASHLIGHT_BEAM_BRIGHTNESS = 0.85  # 光束亮度 (0~1)
FLASHLIGHT_BEAM_GAP = 8            # 光束起點距離玩家中心 (px)
SMALL_LIGHT_RADIUS = 75            # 存檔點 / 傳送門 / NPC 小光半徑
SMALL_LIGHT_CORE = 0.2
TORCH_GLOW_COLOR = (90, 45, 10)     # 火把的暖色光暈（疊加在畫面上，越大越橘）
GLOW_BASE_RADIUS = 96


def _build_glow(r, color):
    """彩色光暈：中心最亮，往外淡掉；用 BLEND_RGB_ADD 疊上去。"""
    s = pygame.Surface((r * 2, r * 2))
    s.fill((0, 0, 0))
    for rr in range(r, 0, -2):
        k = 1.0 - _smoothstep(0.0, 1.0, rr / r)
        pygame.draw.circle(s, tuple(int(c * k) for c in color), (r, r), rr)
    return s


def _smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _build_circle(r, darkness, core):
    """圓形光：半徑 core 以內全亮，外圈快速柔和變暗 (alpha 0 = 亮)"""
    s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    s.fill((0, 0, 0, darkness))
    for rr in range(r, 0, -1):
        a = int(darkness * _smoothstep(core, 1.0, rr / r))
        pygame.draw.circle(s, (0, 0, 0, a), (r, r), rr)
    return s


def _build_beam(length, half_w, darkness, brightness):
    """朝右的扇形光束：從左側中點往右張開，兩側柔邊、越遠越淡"""
    s = pygame.Surface((length, half_w * 2), pygame.SRCALPHA)
    s.fill((0, 0, 0, darkness))
    layers = 24
    for x in range(length):
        fx = x / length
        spread = 14 + (half_w - 16) * fx
        fade = 1.0 - _smoothstep(0.45, 1.0, fx)
        for j in range(layers + 1):            # 外 -> 內覆寫
            u = 1.0 - j / layers               # |dy| / spread
            b = brightness * fade * (1.0 - _smoothstep(0.5, 1.0, u))
            dy = int(spread * u)
            pygame.draw.line(
                s, (0, 0, 0, int(darkness * (1.0 - b))), (x, half_w - dy), (x, half_w + dy)
            )
    return s


class FlashlightOverlay:
    def __init__(self, darkness=FLASHLIGHT_DARKNESS, radius=FLASHLIGHT_RADIUS):
        self.darkness = darkness
        self.radius = radius
        self.dark = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.circle_base = _build_circle(radius, darkness, FLASHLIGHT_CORE)
        self.beam_base = _build_beam(
            FLASHLIGHT_BEAM_LENGTH, FLASHLIGHT_BEAM_HALF_WIDTH, darkness, FLASHLIGHT_BEAM_BRIGHTNESS
        )
        self.small_base = _build_circle(SMALL_LIGHT_RADIUS, darkness, SMALL_LIGHT_CORE)
        self._cache = {}   # (kind, w, h, flip) -> scaled surface
        self.lights = []
        self.glows = []
        self._glow_bases = {}   # color -> 光暈底圖
        self.open_progress = 1.0
        self.t = 0.0

    def set_open_progress(self, p):
        self.open_progress = max(0.0, min(1.0, float(p)))

    def add_light(self, screen_x, screen_y, radius=SMALL_LIGHT_RADIUS):
        self.lights.append((int(screen_x), int(screen_y), int(radius)))

    def add_glow(self, screen_x, screen_y, radius, color=TORCH_GLOW_COLOR, cut=True):
        """彩色光源：cut=True 時先照開黑暗，再疊一層彩色光暈（火把、水晶、蘑菇…）。"""
        if cut:
            self.lights.append((int(screen_x), int(screen_y), int(radius)))
        self.glows.append((int(screen_x), int(screen_y), int(radius), tuple(color)))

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

    def _cut(self, surf, x, y):
        self.dark.blit(surf, (x, y), special_flags=pygame.BLEND_RGBA_MIN)

    def draw(self, target, player, camera_x, camera_y, shake_dx=0, shake_dy=0, dt=1 / 60):
        # shake_dx / shake_dy are accepted for interface parity but NOT applied:
        # the player sprite is drawn without screen shake, so shifting the light
        # would make it drift off the player while the screen shakes.
        self.t += dt
        self.dark.fill((0, 0, 0, self.darkness))

        flicker = 1.0 + 0.03 * math.sin(self.t * 9.0) + random.uniform(-0.015, 0.015)
        scale = self.open_progress * flicker

        if self.radius * scale >= 2.0:
            cx = int(player.hurtbox.centerx - camera_x)
            cy = int(player.hurtbox.centery - camera_y)
            # 玩家周圍小光圈
            d = self.radius * 2 * scale
            circle = self._scaled("c", self.circle_base, d, d)
            self._cut(circle, cx - circle.get_width() // 2, cy - circle.get_height() // 2)
            # 面向方向的光束 (player.flip=True 代表朝左)
            facing_left = bool(getattr(player, "flip", False))
            beam = self._scaled(
                "b",
                self.beam_base,
                FLASHLIGHT_BEAM_LENGTH * scale,
                FLASHLIGHT_BEAM_HALF_WIDTH * 2 * scale,
                flip=facing_left,
            )
            gap = int(FLASHLIGHT_BEAM_GAP * scale)
            bx = cx - gap - beam.get_width() if facing_left else cx + gap
            self._cut(beam, bx, cy - beam.get_height() // 2)

        # 其他小光源 (存檔點、傳送門、NPC)
        for lx, ly, r in self.lights:
            d = r * 2 * (0.97 + 0.03 * math.sin(self.t * 3.0))
            small = self._scaled("s", self.small_base, d, d)
            self._cut(small, lx - small.get_width() // 2, ly - small.get_height() // 2)
        self.lights.clear()

        target.blit(self.dark, (0, 0))
        for gx, gy, r, color in self.glows:         # 彩色光暈疊在黑幕上面
            base = self._glow_bases.get(color)
            if base is None:
                base = self._glow_bases[color] = _build_glow(GLOW_BASE_RADIUS, color)
            d = r * 2 * (0.94 + 0.06 * math.sin(self.t * 7.0 + gx * 0.01))
            glow = self._scaled(("g", color), base, d, d)
            target.blit(glow, (gx - glow.get_width() // 2, gy - glow.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
        self.glows.clear()


# ---- 局部變暗（zones 的 zone=dark，例如 main_world 二樓）----
DARK_PLAYER_RADIUS = 120           # 玩家身邊的光（不用手電筒也有）
DARK_PLAYER_CORE = 0.45


class DarkAreaOverlay:
    """
    只把指定的區域變暗（不像地下室整個畫面都黑）。區域裡用光圈照開：
    點亮的火把（另外疊一層暖色光暈）；拿到手電筒之後，玩家身邊的光圈和手電筒光束。
    還沒拿到手電筒時，玩家身邊沒有光。
    """

    def __init__(self):
        self.dark = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._bases = {}        # (kind, darkness) -> 底圖
        self._cache = {}        # (kind, darkness, w, h, flip) -> 縮放後
        self._glow_bases = {}
        self.lights = []        # (x, y, radius) 螢幕座標
        self.glows = []         # (x, y, radius, color)
        self.t = 0.0

    def add_light(self, screen_x, screen_y, radius):
        self.lights.append((int(screen_x), int(screen_y), int(radius)))

    def add_glow(self, screen_x, screen_y, radius, color=TORCH_GLOW_COLOR):
        self.lights.append((int(screen_x), int(screen_y), int(radius)))
        self.glows.append((int(screen_x), int(screen_y), int(radius), tuple(color)))

    def _base(self, kind, darkness):
        key = (kind, darkness)
        b = self._bases.get(key)
        if b is None:
            if kind == "player":
                b = _build_circle(DARK_PLAYER_RADIUS, darkness, DARK_PLAYER_CORE)
            elif kind == "beam":
                b = _build_beam(FLASHLIGHT_BEAM_LENGTH, FLASHLIGHT_BEAM_HALF_WIDTH, darkness,
                                FLASHLIGHT_BEAM_BRIGHTNESS)
            else:
                b = _build_circle(SMALL_LIGHT_RADIUS, darkness, SMALL_LIGHT_CORE)
            self._bases[key] = b
        return b

    def _scaled(self, kind, darkness, w, h, flip=False):
        w, h = max(2, int(w)), max(2, int(h))
        key = (kind, darkness, w, h, flip)
        s = self._cache.get(key)
        if s is None:
            s = pygame.transform.scale(self._base(kind, darkness), (w, h))
            if flip:
                s = pygame.transform.flip(s, True, False)
            if len(self._cache) > 400:
                self._cache.clear()
            self._cache[key] = s
        return s

    def _cut(self, surf, cx, cy):
        self.dark.blit(surf, (cx - surf.get_width() // 2, cy - surf.get_height() // 2),
                       special_flags=pygame.BLEND_RGBA_MIN)

    def draw(self, target, areas, player, camera_x, camera_y, has_flashlight=False, dt=1 / 60):
        """areas: [(世界座標 Rect, darkness)]。畫面上看不到任何區域時什麼都不做。"""
        self.t += dt
        screen = pygame.Rect(0, 0, WIDTH, HEIGHT)
        visible = []
        for rect, darkness in areas:
            r = rect.move(-camera_x, -camera_y).clip(screen)
            if r.width > 0 and r.height > 0 and darkness > 0:
                visible.append((r, int(darkness)))
        if not visible:
            self.lights.clear()
            self.glows.clear()
            return
        # 光圈的外圈要跟最暗的區域一樣暗，才不會在暗區裡畫出一圈比較亮的框
        darkness = max(d for _, d in visible)

        self.dark.fill((0, 0, 0, 0))
        for r, d in visible:
            self.dark.fill((0, 0, 0, d), r)

        if has_flashlight:
            # 拿到手電筒之後才有：玩家身邊光圈 + 前方光束（跟地下室一樣）
            cx = int(player.hurtbox.centerx - camera_x)
            cy = int(player.hurtbox.centery - camera_y)
            flicker = 1.0 + 0.03 * math.sin(self.t * 9.0)
            d = DARK_PLAYER_RADIUS * 2 * flicker
            self._cut(self._scaled("player", darkness, d, d), cx, cy)
            facing_left = bool(getattr(player, "flip", False))
            beam = self._scaled("beam", darkness, FLASHLIGHT_BEAM_LENGTH,
                                FLASHLIGHT_BEAM_HALF_WIDTH * 2, flip=facing_left)
            bx = cx - FLASHLIGHT_BEAM_GAP - beam.get_width() if facing_left else cx + FLASHLIGHT_BEAM_GAP
            self.dark.blit(beam, (bx, cy - beam.get_height() // 2), special_flags=pygame.BLEND_RGBA_MIN)

        for lx, ly, r in self.lights:
            dd = r * 2 * (0.95 + 0.05 * math.sin(self.t * 7.0 + lx * 0.01))
            self._cut(self._scaled("small", darkness, dd, dd), lx, ly)
        self.lights.clear()

        target.blit(self.dark, (0, 0))
        for gx, gy, r, color in self.glows:
            base = self._glow_bases.get(color)
            if base is None:
                base = self._glow_bases[color] = _build_glow(GLOW_BASE_RADIUS, color)
            dd = max(4, int(r * 2 * (0.94 + 0.06 * math.sin(self.t * 7.0 + gx * 0.01))) // 4 * 4)
            key = ("glow", color, dd)
            glow = self._cache.get(key)
            if glow is None:
                glow = self._cache[key] = pygame.transform.scale(base, (dd, dd))
            target.blit(glow, (gx - dd // 2, gy - dd // 2), special_flags=pygame.BLEND_RGB_ADD)
        self.glows.clear()
