"""
教堂場景效果，用在有 zone=light_shaft 的地圖（例如 boss2_arena）（純裝飾，不影響玩法）：
A1 彩繪玻璃光束：zones 的 zone=light_shaft，矩形左上＝窗戶、斜斜照到右下的地板。
   顏色自動取背景圖窗戶的顏色。
A2 光束裡的灰塵：只有光束照到的地方看得到。
B1 第 2 階段：房間慢慢偏冷藍紫，空中飄藍紫色光點。
B2 大招蓄力（PHASE_2_TRANSITION、JUDGEMENT_CUT_END 前 1.15 秒）：畫面壓暗、光束一道一道熄滅。
B3 大招最後爆炸：窗戶上剩下的彩繪玻璃全部碎掉，彩色碎片灑下來落在地上，畫面閃白光。（只有第一次）
B4 碎掉之後：光束變成冷白的月光，房間維持暗色。
B5 打倒 Boss：房間恢復，離掉落獎勵（護符）最近的窗打下一道金光照在上面（撿走後光慢慢消失）。
"""
import math
import random
import pygame

# ---- 可調參數 ----
SHAFT_INTENSITY = 0.38            # 平常光束亮度（疊加）
SHAFT_SLANT = 0.45                # 光束底部往右偏多少（矩形寬的比例）
SHAFT_TOP_W = 0.55                # 光束上緣寬（矩形寬的比例）
DUST_PER_SHAFT = 16
PHASE2_TINT = (205, 210, 255)     # 第 2 階段之後的乘法混色
BROKEN_TINT = (170, 178, 220)     # 窗戶碎掉之後
TINT_SPEED = 0.6                  # 色調變化速度（每秒）
MOON_COLOR = (150, 175, 230)      # 碎掉之後的月光顏色
MOON_INTENSITY = 0.30
GOLD_COLOR = (255, 196, 100)      # 勝利後照寶箱的金光
GOLD_INTENSITY = 0.55
MOTE_COUNT = 34                   # 第 2 階段的藍紫光點
MOTE_COLORS = ((70, 60, 150), (50, 80, 160), (90, 50, 140))
SHARDS_PER_WINDOW = 38
SHARD_GRAVITY = 900.0
SHARD_LIFE = 9.0                  # 碎片落地後多久淡掉
CHARGE_OFF_STEP = 0.22            # 蓄力時每隔幾秒熄一道光
JCE_WINDUP = 1.15                 # 跟 bosses/vergil.py 的 Judgement Cut End 時間一致
JCE_SHATTER = 2.35


def _beam_polygon(rect):
    """光束的四個角（本地座標，矩形左上＝0,0）：上緣窄、在左邊；下緣寬、往右偏。"""
    w, h = rect.width, rect.height
    top_w = w * SHAFT_TOP_W
    shift = w * SHAFT_SLANT
    return [(0, 0), (top_w, 0), (min(w, top_w + shift + w * 0.1), h), (shift * 0.5, h)]


BEAM_PAD = 28          # 光束圖四邊多留的黑邊，模糊後才不會被矩形切出硬邊
BEAM_TOP_FADE = 0.14   # 光束上端（窗戶處）淡入的比例


def _make_beam(w, h, poly):
    """白色的柔邊光束（黑底），由上往下變淡；之後乘上顏色再疊加。
    回傳的圖比矩形四邊各大 BEAM_PAD，畫的時候要往左上退 BEAM_PAD。"""
    w, h = max(1, w), max(1, h)
    P = BEAM_PAD
    W, H = w + P * 2, h + P * 2
    surf = pygame.Surface((W, H))
    surf.fill((0, 0, 0))
    pygame.draw.polygon(surf, (255, 255, 255), [(x + P, y + P) for x, y in poly])
    small = pygame.transform.smoothscale(surf, (max(1, W // 8), max(1, H // 8)))
    surf = pygame.transform.smoothscale(small, (W, H))
    grad = pygame.Surface((W, H))
    for y in range(H):
        f = (y - P) / h
        fall = 0.25 + 0.75 * (1 - min(1.0, max(0.0, f))) ** 0.8
        rise = min(1.0, max(0.0, f / BEAM_TOP_FADE))
        rise = rise * rise * (3 - 2 * rise)
        g = int(255 * fall * rise)
        grad.fill((g, g, g), (0, y, W, 1))
    surf.blit(grad, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    return surf


_GLOW = {}


def _glow(radius, color):
    key = (radius, color)
    if key not in _GLOW:
        s = pygame.Surface((radius * 2, radius * 2))
        s.fill((0, 0, 0))
        for r in range(radius, 0, -1):
            k = (1 - r / radius) ** 1.5
            pygame.draw.circle(s, tuple(int(c * k) for c in color), (radius, radius), r)
        _GLOW[key] = s
    return _GLOW[key]


def _lerp(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))


class ChapelReward:
    """把 Boss 掉落的護符（CharmDrop）包成金光要照的目標，下緣貼地板。"""
    victory = True
    hidden = False

    def __init__(self, drop):
        self.opened = bool(drop.collected)
        self.rect = pygame.Rect(0, 0, 32, 32)
        self.rect.midbottom = (int(drop.base_x), int(drop.base_y) + 34)


class _Shaft:
    def __init__(self, rect, color):
        self.rect = pygame.Rect(rect)
        self.poly = _beam_polygon(self.rect)
        self.base = _make_beam(self.rect.width, self.rect.height, self.poly)
        self.color = color
        self.intensity = SHAFT_INTENSITY
        self.dust = []      # [x, y, vx, vy, phase]（世界座標）
        self.phase = random.uniform(0, 6.3)

    def edges_at(self, y):
        """這個高度光束的左右邊（世界座標）。"""
        k = (y - self.rect.top) / max(1, self.rect.height)
        (x0, _), (x1, _), (x2, _), (x3, _) = self.poly
        left = x0 + (x3 - x0) * k
        right = x1 + (x2 - x1) * k
        return self.rect.left + left, self.rect.left + right


class ChapelAmbience:
    def __init__(self):
        self.shafts = []
        self.t = 0.0
        self.tint = (255, 255, 255)
        self.motes = []        # [x, y, vx, vy, phase]
        self.shards = []       # [x, y, vx, vy, color, size, floor_y, rest_time]
        self.shattered = False
        self.charging = False
        self._charge_t = 0.0
        self.victory = False
        self._gold = None      # (beam surface, world rect) 照寶箱的金光
        self._gold_level = 0.0
        self._bg = None        # (image, offset)：取窗戶顏色用
        self.collisions = ()
        self.platforms = ()
        self.bounds = pygame.Rect(0, 0, 0, 0)

    # ---------- 載入 ----------
    def load(self, shaft_rects, game_map):
        self.collisions = getattr(game_map, "collisions", ()) or ()
        self.platforms = getattr(game_map, "platforms", ()) or ()
        self.bounds = pygame.Rect(0, 0, getattr(game_map, "width", 0), getattr(game_map, "height", 0))
        self._bg = self._find_bg(game_map)
        self.shafts = [_Shaft(r, self._sample_color(r)) for r in shaft_rects]
        self.reset()

    def reset(self):
        self.t = 0.0
        self.tint = (255, 255, 255)
        self.motes.clear()
        self.shards.clear()
        self.shattered = False
        self.charging = False
        self.victory = False
        self._gold = None
        self._gold_level = 0.0
        for s in self.shafts:
            s.intensity = SHAFT_INTENSITY
            s.dust.clear()

    @property
    def active(self):
        return bool(self.shafts)

    @staticmethod
    def _find_bg(game_map):
        tmx = getattr(game_map, "tmx_data", None)
        if tmx is None:
            return None
        try:
            import pytmx
            for layer in tmx.visible_layers:
                if isinstance(layer, pytmx.TiledImageLayer) and layer.image:
                    ox = getattr(layer, "offsetx", 0) or 0
                    oy = getattr(layer, "offsety", 0) or 0
                    return layer.image, (ox, oy)
        except Exception:
            return None
        return None

    def _bg_pixel(self, x, y):
        if self._bg is None:
            return None
        img, (ox, oy) = self._bg
        px, py = int(x - ox), int(y - oy)
        if 0 <= px < img.get_width() and 0 <= py < img.get_height():
            return img.get_at((px, py))[:3]
        return None

    def _sample_color(self, rect):
        """取光束上緣附近（窗戶）比較亮、比較鮮豔的顏色平均，調亮當光束顏色。"""
        rs = gs = bs = n = 0
        top_w = int(rect.width * SHAFT_TOP_W)
        for y in range(rect.top - 60, rect.top + 80, 4):
            for x in range(rect.left, rect.left + top_w, 4):
                c = self._bg_pixel(x, y)
                if c is None:
                    continue
                if max(c) > 110 and max(c) - min(c) > 30:
                    rs += c[0]; gs += c[1]; bs += c[2]; n += 1
        if n == 0:
            return (255, 225, 170)
        c = (rs / n, gs / n, bs / n)
        k = 230 / max(1, max(c))
        return tuple(min(255, int(v * k)) for v in c)

    # ---------- 更新 ----------
    def _floor_below(self, x, y):
        best = self.bounds.bottom
        for group in (self.collisions, self.platforms):
            for r in group:
                if r.left <= x < r.right and r.top >= y and r.top < best:
                    best = r.top
        return best

    def _shatter(self, fx):
        self.shattered = True
        for s in self.shafts:
            top_w = s.rect.width * SHAFT_TOP_W
            for _ in range(SHARDS_PER_WINDOW):
                x = s.rect.left + random.uniform(0, top_w)
                y = s.rect.top + random.uniform(-100, 30)
                c = self._bg_pixel(x, y)
                if c is None or max(c) < 90:
                    c = random.choice(((220, 60, 70), (70, 120, 230), (240, 200, 80), (120, 200, 120), s.color))
                self.shards.append([x, y, random.uniform(-90, 90), random.uniform(-160, 20), tuple(c),
                                    random.choice((2, 3, 3, 4)), float(self._floor_below(x, y + 1)), 0.0])
        if fx is not None:
            fx.flash((255, 255, 255), 0.3, 150)

    def update(self, dt, boss, chests, fx=None, player=None):
        if not self.active:
            return
        self.t += dt
        state = str(getattr(boss, "state", "")) if boss is not None else ""
        timer = float(getattr(boss, "state_timer", 0.0) or 0.0) if boss is not None else 0.0
        phase = int(getattr(boss, "phase", 1) or 1) if boss is not None else 1
        defeated = (boss is None or state == "DYING" or bool(getattr(boss, "is_dead", False))
                    or not boss.alive())

        # 玩家死掉重來：Boss 回到第 1 階段滿血 → 場景也恢復
        if (self.shattered or self.victory) and boss is not None and not defeated and phase == 1 \
                and getattr(boss, "hp", 0) >= getattr(boss, "max_hp", 1):
            self.reset()

        # B2 蓄力：壓暗、光束一道一道熄
        charging = (not defeated) and (state == "PHASE_2_TRANSITION"
                                       or (state == "JUDGEMENT_CUT_END" and timer < JCE_WINDUP))
        if charging and not self.charging:
            self._charge_t = 0.0
            if fx is not None:
                hold = 1.8 if state == "PHASE_2_TRANSITION" else 0.8
                fx.dim(120, 0.35, hold, 0.6, (5, 5, 20))
        self.charging = charging
        if charging:
            self._charge_t += dt

        # B3 大招爆炸：窗戶碎掉（只有第一次）
        if not self.shattered and not defeated and state == "JUDGEMENT_CUT_END" and timer >= JCE_SHATTER:
            self._shatter(fx)

        self.victory = defeated

        # 色調
        if self.victory:
            target_tint = (255, 255, 255)
        elif self.shattered:
            target_tint = BROKEN_TINT
        elif phase >= 2:
            target_tint = PHASE2_TINT
        else:
            target_tint = (255, 255, 255)
        self.tint = _lerp(self.tint, target_tint, min(1.0, TINT_SPEED * dt * 2))

        # 每道光束的亮度
        for i, s in enumerate(self.shafts):
            if self.charging and self._charge_t >= CHARGE_OFF_STEP * (i + 1):
                goal = 0.0
            elif self.shattered and not self.victory:
                goal = MOON_INTENSITY
            else:
                goal = SHAFT_INTENSITY
            speed = 4.0 if goal < s.intensity else 0.8
            s.intensity += (goal - s.intensity) * min(1.0, speed * dt)
            # A2 灰塵
            while len(s.dust) < DUST_PER_SHAFT:
                y = random.uniform(s.rect.top, s.rect.bottom)
                l, r = s.edges_at(y)
                s.dust.append([random.uniform(l, r), y, random.uniform(-6, 6), random.uniform(-4, 8),
                               random.uniform(0, 6.3)])
            settle = 2.5 if self.victory else 1.0          # 打完灰塵慢慢落定
            for d in s.dust:
                d[0] += (d[2] + math.sin(self.t * 0.7 + d[4]) * 5) * dt
                d[1] += d[3] * settle * dt
                l, r = s.edges_at(d[1])
                if not (s.rect.top <= d[1] <= s.rect.bottom) or not (l - 6 <= d[0] <= r + 6):
                    y = random.uniform(s.rect.top, s.rect.top + s.rect.height * 0.3)
                    l, r = s.edges_at(y)
                    d[0], d[1] = random.uniform(l, r), y

        # B1 第 2 階段的藍紫光點（打完就慢慢散掉）
        want = MOTE_COUNT if (phase >= 2 and not self.victory) else 0
        while len(self.motes) < want:
            self.motes.append([random.uniform(self.bounds.left, self.bounds.right),
                               random.uniform(self.bounds.top + 80, self.bounds.bottom - 60),
                               random.uniform(-10, 10), random.uniform(-25, -8), random.uniform(0, 6.3),
                               random.choice(MOTE_COLORS)])
        for m in self.motes:
            m[0] += (m[2] + math.sin(self.t + m[4]) * 8) * dt
            m[1] += m[3] * dt
            if m[1] < self.bounds.top + 40:
                if len(self.motes) > want:
                    m[1] = -9999
                else:
                    m[1] = self.bounds.bottom - random.uniform(40, 120)
        self.motes = [m for m in self.motes if m[1] > -9000]

        # B3 碎片
        for sh in self.shards:
            if sh[7] > 0:
                sh[7] += dt
                continue
            sh[3] += SHARD_GRAVITY * dt
            sh[0] += sh[2] * dt
            sh[1] += sh[3] * dt
            if sh[1] + sh[5] >= sh[6]:
                sh[1] = sh[6] - sh[5]
                if sh[3] > 250:
                    sh[3] *= -0.2
                    sh[2] *= 0.4
                else:
                    sh[7] = dt
        self.shards = [sh for sh in self.shards if sh[7] < SHARD_LIFE]

        # B5 勝利：金光照寶箱
        chest = None
        for c in chests or ():
            if getattr(c, "victory", False) and not getattr(c, "hidden", False):
                chest = c
                break
        goal = 1.0 if (self.victory and chest is not None and not chest.opened) else 0.0
        self._gold_level += (goal - self._gold_level) * min(1.0, (0.7 if goal else 1.5) * dt)
        if chest is not None and self._gold is None and self.shafts:
            src = min(self.shafts, key=lambda s: abs(s.rect.centerx - chest.rect.centerx))
            top_x = src.rect.left + src.rect.width * SHAFT_TOP_W / 2
            top_y = src.rect.top
            bx, by = chest.rect.centerx, chest.rect.bottom
            left = int(min(top_x, bx) - 50)
            right = int(max(top_x, bx) + 50)
            rect = pygame.Rect(left, int(top_y), right - left, int(by - top_y))
            poly = [(top_x - 26 - left, 0), (top_x + 26 - left, 0), (bx + 40 - left, rect.height), (bx - 40 - left, rect.height)]
            self._gold = (_make_beam(rect.width, rect.height, poly), rect)

    # ---------- 畫 ----------
    def draw(self, surface, camera_x, camera_y):
        if not self.active:
            return
        cx, cy = int(camera_x), int(camera_y)
        sr = surface.get_rect()
        # 色調（連角色一起）
        if self.tint != (255, 255, 255):
            area = self.bounds.move(-cx, -cy).clip(sr)
            if area.width > 0:
                surface.fill(self.tint, area, special_flags=pygame.BLEND_RGB_MULT)

        # 光束（疊加）
        for s in self.shafts:
            if s.intensity < 0.01:
                continue
            flicker = 0.92 + 0.08 * math.sin(self.t * 1.3 + s.phase)
            color = MOON_COLOR if (self.shattered and not self.victory) else s.color
            k = s.intensity * flicker
            lit = s.base.copy()
            lit.fill(tuple(int(c * k) for c in color), special_flags=pygame.BLEND_RGB_MULT)
            surface.blit(lit, s.rect.move(-cx - BEAM_PAD, -cy - BEAM_PAD), special_flags=pygame.BLEND_RGB_ADD)
            # 灰塵：被光照到才看得到
            dk = min(1.0, s.intensity / SHAFT_INTENSITY)
            if dk > 0.05:
                for x, y, _vx, _vy, ph in s.dust:
                    tw = 0.5 + 0.5 * math.sin(self.t * 2 + ph)
                    v = int(120 * dk * tw)
                    if v > 8:
                        surface.fill((v, v, int(v * 0.9)), (int(x - cx), int(y - cy), 2, 2),
                                     special_flags=pygame.BLEND_RGB_ADD)

        # 勝利的金光
        if self._gold is not None and self._gold_level > 0.01:
            beam, rect = self._gold
            k = GOLD_INTENSITY * self._gold_level * (0.85 + 0.15 * math.sin(self.t * 2.2))
            lit = beam.copy()
            lit.fill(tuple(int(c * k) for c in GOLD_COLOR), special_flags=pygame.BLEND_RGB_MULT)
            surface.blit(lit, rect.move(-cx - BEAM_PAD, -cy - BEAM_PAD), special_flags=pygame.BLEND_RGB_ADD)
            g = _glow(46, (90, 65, 25))
            surface.blit(g, (rect.left + rect.width // 2 - cx - 46, rect.bottom - cy - 46 - 10),
                         special_flags=pygame.BLEND_RGB_ADD)

        # 第 2 階段光點
        for x, y, _vx, _vy, ph, col in self.motes:
            sx, sy = int(x - cx), int(y - cy)
            if sr.collidepoint(sx, sy):
                surface.blit(_glow(5, col), (sx - 5, sy - 5), special_flags=pygame.BLEND_RGB_ADD)

        # 彩繪玻璃碎片
        for x, y, _vx, _vy, color, size, _f, rest in self.shards:
            if rest > SHARD_LIFE - 1.5:
                k = max(0.0, (SHARD_LIFE - rest) / 1.5)
                color = tuple(int(c * k) for c in color)
            sx, sy = int(x - cx), int(y - cy)
            surface.fill(color, (sx, sy, size, max(1, size - 1)))
            if rest <= 0 and int(self.t * 20 + x) % 3 == 0:    # 掉落中會閃
                surface.fill((255, 255, 255), (sx, sy, 1, 1))
