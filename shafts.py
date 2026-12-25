"""
樓層豎井（純裝飾，不影響碰撞）：把 main_world 地板的缺口畫成通往下一層的豎井。

- 後面：石磚牆，越往下越暗；顏色取自上一層背景圖的底部，所以每層色調不同。
- 兩側：地板斷面包上石框，上緣金色蓋頭、下緣托石。
- 裡面：壁燈，暖光輕輕閃爍。

缺口自動從 collisions 找（跟接縫重疊的地板之間的空隙），移動地板不用改程式。
Map.py 的 GameMap.draw 呼叫：draw_back 在地板磚之前，draw_front 在地板磚之後。
"""
import math
import random
import pygame

# ---- 可調參數 ----
MIN_GAP = 48                 # 比這個窄的縫不畫
MIN_SLAB = 120               # 夠寬的才算地板（跟 Map.py 畫地磚的條件一樣）
WALL_BRIGHT = 74             # 磚牆最亮的地方有多亮
TOP_FADE = 44                # 磚牆從地板高度往下幾 px 慢慢出現
BOTTOM_FADE = 80             # 地板底下還露出幾 px，慢慢消失
JAMB_W = 18                  # 兩側石框寬度
TWO_LAMPS = 130              # 缺口至少這麼寬才掛兩盞燈
LAMP_DROP = 62               # 燈在地板下方幾 px
LAMP_GLOW = (120, 68, 22)
LAMP_RADIUS = 84

GOLD = (196, 142, 58)
GOLD_LIGHT = (250, 214, 122)
GOLD_DARK = (112, 74, 30)
OUTLINE = (22, 16, 20)
IRON = (52, 46, 54)


def _shade(color, k):
    return tuple(max(0, min(255, int(c * k))) for c in color)


def _glow(radius, color, level):
    surf = pygame.Surface((radius * 2, radius * 2))
    for r in range(radius, 0, -2):
        k = (1.0 - r / radius) ** 1.8 * level
        pygame.draw.circle(surf, _shade(color, k), (radius, radius), r)
    return surf


class Shaft:
    def __init__(self, left, right, top, bottom, stone, has_left, has_right):
        self.rect = pygame.Rect(left, top, right - left, bottom - top)
        self.stone = stone
        self.has_left, self.has_right = has_left, has_right      # 地圖邊緣那一側沒有地板
        self.wall = self._make_wall()
        self.jamb = self._make_jamb()
        self.jamb_flip = pygame.transform.flip(self.jamb, True, False)
        y = top + LAMP_DROP
        sides = [(left + 20, 1)] if has_left else []
        if has_right and (not sides or self.rect.width >= TWO_LAMPS):
            sides.append((right - 20, -1))
        self.lamps = [(x, y, d) for x, d in sides]               # d：燈架從哪邊伸出來

    def _make_wall(self):
        w, h = self.rect.width, self.rect.height + BOTTOM_FADE
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        rng = random.Random(self.rect.x * 31 + self.rect.y)
        mortar = _shade(self.stone, 0.42)
        s.fill(mortar)
        for row, y in enumerate(range(0, h, 16)):
            for x in range(-16 if row % 2 else 0, w, 32):
                k = rng.uniform(0.78, 1.05)
                brick = pygame.Rect(x + 1, y + 1, 30, 14)
                s.fill(_shade(self.stone, k), brick)
                s.fill(_shade(self.stone, k * 1.22), (x + 1, y + 1, 30, 2))
                s.fill(_shade(self.stone, k * 0.7), (x + 1, y + 13, 30, 2))
                if rng.random() < 0.12:                          # 裂掉的磚
                    cx = x + rng.randint(8, 22)
                    pygame.draw.lines(s, mortar, False, [(cx, y + 2), (cx - 3, y + 7), (cx + 2, y + 13)], 1)
        # 越往下越暗；靠兩側有陰影，看起來是凹進去的
        dark = pygame.Surface((w, h))
        for y in range(h):
            k = 1.0 - 0.72 * min(1.0, y / self.rect.height)
            dark.fill((int(255 * k),) * 3, (0, y, w, 1))
        s.blit(dark, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        for i in range(22):
            v = int(255 * (0.35 + 0.65 * i / 22))
            if self.has_left:
                s.fill((v, v, v, 255), (i, 0, 1, h), special_flags=pygame.BLEND_RGBA_MULT)
            if self.has_right:
                s.fill((v, v, v, 255), (w - 1 - i, 0, 1, h), special_flags=pygame.BLEND_RGBA_MULT)
        for y in range(h):                                       # 上下兩端淡出
            a = min(1.0, y / TOP_FADE, (h - y) / BOTTOM_FADE)
            if a < 1.0:
                a = a * a * (3 - 2 * a)
                s.fill((255, 255, 255, int(255 * a)), (0, y, w, 1), special_flags=pygame.BLEND_RGBA_MULT)
        return s

    def _make_jamb(self):
        """左側石框（貼在缺口左邊那塊地板的右端）；右側用鏡像。"""
        h = self.rect.height
        s = pygame.Surface((JAMB_W + 4, h + 12), pygame.SRCALPHA)
        light = _shade(self.stone, 1.55)
        for i, y in enumerate(range(8, h, 20)):                  # 一長一短交錯的角石
            w = JAMB_W if i % 2 == 0 else JAMB_W - 6
            block = pygame.Rect(JAMB_W - w, y, w, min(20, h - y))
            s.fill(light, block)
            s.fill(_shade(light, 1.22), (block.x, block.y, w, 2))
            s.fill(_shade(light, 0.62), (block.right - 3, block.y, 3, block.height))
            pygame.draw.rect(s, OUTLINE, block, 1)
        # 上緣金色蓋頭：頂端跟地板齊平
        s.fill(GOLD, (0, 0, JAMB_W + 4, 8))
        s.fill(GOLD_LIGHT, (0, 0, JAMB_W + 4, 2))
        s.fill(GOLD_DARK, (0, 6, JAMB_W + 4, 2))
        # 下緣托石
        for i, (w, c) in enumerate(((JAMB_W + 4, GOLD), (JAMB_W, light), (JAMB_W - 7, _shade(light, 0.7)))):
            s.fill(c, (JAMB_W + 4 - w if i == 0 else JAMB_W - w, h - 4 + i * 5, w, 5))
        s.fill(GOLD_LIGHT, (0, h - 4, JAMB_W + 4, 1))
        return s

    def visible(self, view):
        return self.rect.inflate(LAMP_RADIUS * 2, BOTTOM_FADE * 2 + 20).colliderect(view)


class FloorShafts:
    def __init__(self, seams, collisions, map_width, stone_at):
        """seams：接縫 y；stone_at(seam) 回傳那一層石頭的顏色。"""
        self.shafts = []
        for seam in seams:
            slabs = sorted((r for r in collisions if r.width >= MIN_SLAB and r.top < seam < r.bottom),
                           key=lambda r: r.left)
            if not slabs:
                continue
            stone = stone_at(seam)
            x, prev = 0, None
            for slab in slabs + [None]:
                left_edge = slab.left if slab else map_width
                if left_edge - x >= MIN_GAP:
                    near = [r for r in (prev, slab) if r]
                    self.shafts.append(Shaft(x, left_edge, min(r.top for r in near),
                                             max(r.bottom for r in near), stone,
                                             prev is not None, slab is not None))
                if slab and slab.right > x:
                    x, prev = slab.right, slab
        self._glows = [_glow(LAMP_RADIUS, LAMP_GLOW, 0.6 + 0.4 * i / 7) for i in range(8)] if self.shafts else []

    def draw_back(self, screen, cx, cy):
        view = screen.get_rect().move(cx, cy)
        for s in self.shafts:
            if s.visible(view):
                screen.blit(s.wall, (s.rect.x - cx, s.rect.y - cy))

    def draw_front(self, screen, cx, cy):
        view = screen.get_rect().move(cx, cy)
        t = pygame.time.get_ticks() / 1000.0
        for s in self.shafts:
            if not s.visible(view):
                continue
            y = s.rect.y - cy
            if s.has_left:
                screen.blit(s.jamb, (s.rect.left - JAMB_W - cx, y))
            if s.has_right:
                screen.blit(s.jamb_flip, (s.rect.right - 4 - cx, y))
            for x, ly, d in s.lamps:
                self._draw_lamp(screen, x - cx, ly - cy, d, t + x * 0.37)

    def _draw_lamp(self, screen, x, y, d, t):
        flick = 0.6 + 0.25 * math.sin(t * 7.3) + 0.15 * math.sin(t * 17.1)      # 約 0.2～1
        glow = self._glows[max(0, min(7, int(flick * 7)))]
        screen.blit(glow, (x - LAMP_RADIUS, y - LAMP_RADIUS), special_flags=pygame.BLEND_RGB_ADD)
        wall_x = x - d * 20                                                     # 燈架
        pygame.draw.line(screen, IRON, (wall_x, y - 13), (x, y - 13), 3)
        pygame.draw.line(screen, IRON, (wall_x, y - 4), (x - d * 9, y - 12), 2)
        pygame.draw.line(screen, IRON, (x, y - 13), (x, y - 8), 1)
        pygame.draw.rect(screen, OUTLINE, (x - 6, y - 8, 12, 17))               # 燈籠
        pygame.draw.rect(screen, GOLD, (x - 6, y - 8, 12, 3))
        pygame.draw.rect(screen, GOLD_DARK, (x - 6, y + 6, 12, 3))
        pygame.draw.rect(screen, (255, 176, 66), (x - 4, y - 4, 8, 9))
        h = 4 + int(flick * 4)
        pygame.draw.rect(screen, (255, 240, 170), (x - 2, y + 4 - h, 4, h))
