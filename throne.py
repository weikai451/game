"""
四樓「被奪走的王座廳」的氣氛效果（純裝飾，不影響玩法）：
- 越走越紅：zones 的 zone=corrupt 範圍裡，越靠近通往最終 Boss（boss5_arena）的傳送門，
  畫面越偏暗紅紫、四周越暗。
- 灰燼火星：暗紅 / 紫色的小光點從下往上飄，越靠近王座越多。
- 國王鬼魂：npc_id=old_king 身上一圈淡藍光（半透明、飄浮在 npc.py 處理）。
- 王座後的牆：離傳送門最近的 zone=breakable，裂縫透出紅光、像心跳一亮一暗；
  玩家靠近時畫面邊緣跟著心跳泛紅。打破時噴出一陣火星、閃一下紅光。
- 傳送門氣場：紫黑色光點繞著傳送門轉；牆還沒打破時很淡（從牆後透出來），
  打破後、而且門已經能用（打倒 boss3）時最亮。
- 暴風雨：zones 的 zone=storm 範圍裡斜斜下雨，每 5～11 秒打一次閃電（整區閃兩下、畫面輕晃）。
- 吊燈燭光：落石 style=chandelier 的三根蠟燭有暖橘色光暈（吊燈本身畫在 world_objects.Rockfall）。
"""
import math
import random
import pygame

# ---- 可調參數 ----
CORRUPT_TINT = (222, 160, 196)    # 最靠近王座時的乘法混色（越小越紅紫越暗）
CORRUPT_NEAR = 150.0              # 離傳送門這麼近就是最濃
CORRUPT_FALLOFF = 3300.0          # 從最濃到完全沒有的距離（px）
STRIP_W = 32                      # 色調漸層每一條的寬度
VIGNETTE_ALPHA = 150              # 最靠近王座時四周暗角的濃度
EMBER_MAX = 70
EMBER_COLORS = ((150, 25, 40), (110, 30, 140), (170, 60, 30))
KING_GLOW = (70, 120, 190)        # 國王鬼魂的冷藍光（疊加）
KING_GLOW_RADIUS = 80
PORTAL_HIDDEN_POWER = 0.45        # 牆還沒打破時，從牆後透出來的氣場強度
WALL_SEARCH = 500                 # 傳送門附近多遠內的 breakable 算「王座後的牆」
WALL_CRACK_COLOR = (255, 60, 50)
HEART_PERIOD = 1.15               # 心跳週期（秒）
HEART_NEAR = 420                  # 玩家離牆多近，畫面開始跟著心跳泛紅
HEART_EDGE_ALPHA = 90
PORTAL_COLOR = (120, 40, 170)
PORTAL_PARTICLES = 26
# 暴風雨（zones 的 zone=storm）
RAIN_PER_PX = 1 / 14              # 每 14px 寬一條雨絲
RAIN_COLOR = (150, 165, 200)
RAIN_SPEED = (700, 950)
RAIN_SLANT = -0.22                # 雨往左斜（vx = vy × 這個）
LIGHTNING_EVERY = (5.0, 11.0)     # 閃電間隔（秒）
LIGHTNING_TIME = 0.45
LIGHTNING_COLOR = (60, 70, 95)    # 閃電時整區疊加的冷白光
# 吊燈燭光
CANDLE_GLOW = (110, 60, 15)
CANDLE_GLOW_RADIUS = 30


def _smoothstep(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def heartbeat(t):
    """0～1 的心跳亮度：「咚、咚」兩下，然後停一下。"""
    p = (t % HEART_PERIOD)
    return min(1.0, math.exp(-((p - 0.05) / 0.06) ** 2) + 0.7 * math.exp(-((p - 0.30) / 0.07) ** 2))


_GLOW_CACHE = {}


def _glow(radius, color, level):
    """黑底的圓形光暈（拿來 BLEND_RGB_ADD）；level 0～8 是亮度，先算好存起來。"""
    key = (radius, color, level)
    surf = _GLOW_CACHE.get(key)
    if surf is None:
        surf = pygame.Surface((radius * 2, radius * 2))
        surf.fill((0, 0, 0))
        k0 = level / 8
        for r in range(radius, 0, -2):
            k = (1.0 - r / radius) ** 1.6 * k0
            pygame.draw.circle(surf, tuple(int(c * k) for c in color), (radius, radius), r)
        _GLOW_CACHE[key] = surf
    return surf


def _make_vignette(size, color):
    """四周有顏色、中間透明的暗角（SRCALPHA），之後用 set_alpha 調濃淡。"""
    small = pygame.Surface((160, 90), pygame.SRCALPHA)
    for yy in range(90):
        for xx in range(160):
            dx = (xx - 80) / 80
            dy = (yy - 45) / 45
            d = math.sqrt(dx * dx * 0.9 + dy * dy * 1.1)
            a = max(0.0, min(1.0, (d - 0.55) / 0.6))
            small.set_at((xx, yy), (*color, int(255 * a * a)))
    return pygame.transform.smoothscale(small, size)


def _make_cracks(w, h, seed):
    """王座牆上的裂縫（黑底紅線，拿來疊加）。"""
    rng = random.Random(seed)
    surf = pygame.Surface((w, h))
    surf.fill((0, 0, 0))
    for _ in range(6):
        x, y = w / 2 + rng.uniform(-w * 0.2, w * 0.2), h * rng.uniform(0.25, 0.85)
        ang = rng.uniform(0, math.tau)
        for _ in range(rng.randint(5, 9)):
            ang += rng.uniform(-0.9, 0.9)
            step = rng.uniform(6, 14)
            nx = max(1, min(w - 2, x + math.cos(ang) * step))
            ny = max(1, min(h - 2, y + math.sin(ang) * step))
            pygame.draw.line(surf, WALL_CRACK_COLOR, (x, y), (nx, ny), 2)
            x, y = nx, ny
    return surf


class ThroneAmbience:
    def __init__(self):
        self.areas = []          # [Rect]：zone=corrupt
        self.focus = None        # (x, y)：最終 Boss 傳送門中心
        self.embers = []         # [x, y, vx, vy, life, max_life, color]
        self.burst = []          # 牆打破時噴出的火星（同格式）
        self.portal_orbit = []   # [angle, radius_k, speed]
        self.t = 0.0
        self._vig_dark = None
        self._vig_red = None
        self._cracks = {}
        self._wall_was_open = None
        self._player_k = 0.0
        self._heart_near = 0.0
        self._visible = []
        self.storms = []         # [Rect]：zone=storm
        self.rain = []           # [x, y, vy, length, storm_index]
        self.rain_splash = []    # [x, y, vx, vy, life]
        self._storm_visible = []
        self._lightning_timer = random.uniform(*LIGHTNING_EVERY)
        self._lightning = 0.0    # 閃電剩下的時間
        self._bolt = []          # 閃電的折線（世界座標）

    # ---------- 載入 ----------
    def load(self, corrupt_areas, focus, storms=()):
        self.areas = [pygame.Rect(r) for r in corrupt_areas]
        self.focus = focus
        self.storms = [pygame.Rect(r) for r in storms]
        self.rain.clear()
        self.rain_splash.clear()
        self._lightning = 0.0
        self.embers.clear()
        self.burst.clear()
        rng = random.Random(3)
        self.portal_orbit = [[rng.uniform(0, math.tau), rng.uniform(0.6, 1.0), rng.uniform(0.8, 1.8)]
                             for _ in range(PORTAL_PARTICLES)]
        self._wall_was_open = None

    @property
    def active(self):
        return bool(self.areas or self.storms)

    # ---------- 暴風雨 ----------
    def _update_storm(self, dt, view, fx):
        self._storm_visible = [(i, s.clip(view)) for i, s in enumerate(self.storms) if s.colliderect(view)]
        if not self._storm_visible:
            self.rain.clear()
            self.rain_splash.clear()
            return
        want = int(sum(v.width for _, v in self._storm_visible) * RAIN_PER_PX)
        while len(self.rain) < want:
            i, v = random.choice(self._storm_visible)
            s = self.storms[i]
            self.rain.append([random.uniform(v.left, v.right + 120), random.uniform(s.top, s.bottom),
                              random.uniform(*RAIN_SPEED), random.randint(10, 18), i])
        del self.rain[want:]
        for r in self.rain:
            s = self.storms[r[4]]
            r[1] += r[2] * dt
            r[0] += r[2] * RAIN_SLANT * dt
            if r[1] >= s.bottom:
                if random.random() < 0.5:
                    self.rain_splash.append([r[0], s.bottom - 1, random.uniform(-40, 40), random.uniform(-90, -40), 0.18])
                vis = [v for j, v in self._storm_visible if j == r[4]] or [s]
                r[0] = random.uniform(vis[0].left, vis[0].right + 120)
                r[1] = s.top - random.uniform(0, 60)
        for p in self.rain_splash:
            p[3] += 900 * dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
        self.rain_splash = [p for p in self.rain_splash if p[4] > 0][-80:]

        # 閃電：整區閃兩下（冷白光），畫面閃一下、遠處的雷讓畫面輕晃
        self._lightning = max(0.0, self._lightning - dt)
        self._lightning_timer -= dt
        if self._lightning_timer <= 0:
            self._lightning_timer = random.uniform(*LIGHTNING_EVERY)
            self._lightning = LIGHTNING_TIME
            i, v = random.choice(self._storm_visible)
            s = self.storms[i]
            x = random.uniform(v.left + 40, max(v.left + 41, v.right - 40))
            y = s.top
            self._bolt = [(x, y)]
            end = s.top + s.height * random.uniform(0.35, 0.6)
            while y < end:
                y += random.uniform(18, 40)
                x += random.uniform(-26, 26)
                self._bolt.append((x, y))
            if fx is not None:
                fx.flash((215, 225, 255), 0.15, 40)
                fx.shake(2.0, 0.35)

    def _lightning_level(self):
        """閃電亮度 0～1：先亮一下、暗一下、再亮一下。"""
        if self._lightning <= 0:
            return 0.0
        p = 1.0 - self._lightning / LIGHTNING_TIME
        if p < 0.12:
            return 1.0
        if p < 0.22:
            return 0.15
        if p < 0.34:
            return 0.8
        return max(0.0, 1.0 - (p - 0.34) / 0.66) * 0.5

    def strength_at(self, x, y=None):
        """這個位置有多「紅」（0～1）。"""
        if not self.areas:
            return 0.0
        if y is not None and not any(a.collidepoint(x, y) for a in self.areas):
            return 0.0
        if self.focus is None:
            return 0.5
        d = abs(x - self.focus[0])
        return _smoothstep(1.0 - (d - CORRUPT_NEAR) / CORRUPT_FALLOFF)

    # ---------- 找王座的牆、傳送門、國王 ----------
    def _throne_wall(self, zones):
        if self.focus is None:
            return None
        best, best_d = None, WALL_SEARCH
        for z in zones:
            if z.kind != "breakable":
                continue
            d = math.hypot(z.rect.centerx - self.focus[0], z.rect.centery - self.focus[1])
            if d < best_d and any(a.colliderect(z.rect) for a in self.areas):
                best, best_d = z, d
        return best

    def _final_portal(self, triggers):
        if self.focus is None:
            return None
        for t in triggers:
            if "boss5" in str(getattr(t, "target_map", "")) and t.rect.collidepoint(self.focus):
                return t
        return None

    # ---------- 更新 ----------
    def update(self, dt, camera_x, camera_y, view_w, view_h, player, zones, triggers, fx=None):
        if not self.active:
            return
        self.t += dt
        view = pygame.Rect(int(camera_x), int(camera_y), int(view_w), int(view_h))
        self._visible = [a.clip(view) for a in self.areas if a.colliderect(view)]
        self._player_k = self.strength_at(player.pos_x, player.pos_y - 10)
        if self.storms:
            self._update_storm(dt, view, fx)

        # 王座牆：打破的那一刻噴火星、閃紅光
        wall = self._throne_wall(zones)
        self._heart_near = 0.0
        if wall is not None:
            if self._wall_was_open is False and wall.opened:
                for _ in range(45):
                    self.burst.append([wall.rect.centerx + random.uniform(-10, 10),
                                       wall.rect.centery + random.uniform(-60, 60),
                                       random.uniform(-260, 260), random.uniform(-320, -60),
                                       0.0, random.uniform(0.6, 1.2), random.choice(EMBER_COLORS)])
                if fx is not None:
                    fx.flash((255, 70, 60), 0.3, 110)
                    fx.shake(8.0, 0.4)
            self._wall_was_open = wall.opened
            if not wall.opened:
                d = abs(player.pos_x - wall.rect.centerx)
                if abs(player.pos_y - wall.rect.bottom) < 200:
                    self._heart_near = max(0.0, 1.0 - d / HEART_NEAR)

        # 灰燼火星：越紅的地方生越多
        if self._visible:
            tries = 3
            cap = int(EMBER_MAX * (0.15 + 0.85 * self.strength_at(view.centerx)))   # 入口少、王座多
            while tries > 0 and len(self.embers) < cap:
                tries -= 1
                a = random.choice(self._visible)
                x = random.uniform(a.left, a.right)
                k = self.strength_at(x)
                if random.random() > 0.08 + 0.92 * k:
                    continue
                life = random.uniform(2.0, 4.0)
                self.embers.append([x, random.uniform(a.top + a.height * 0.3, a.bottom),
                                    random.uniform(-8, 8), random.uniform(-45, -18),
                                    0.0, life, random.choice(EMBER_COLORS)])
        for e in self.embers:
            e[0] += (e[2] + math.sin(self.t * 1.3 + e[5] * 7) * 10) * dt
            e[1] += e[3] * dt
            e[4] += dt
        self.embers = [e for e in self.embers if e[4] < e[5]
                       and any(a.inflate(80, 80).collidepoint(e[0], e[1]) for a in self.areas)]
        for b in self.burst:
            b[3] += 500 * dt
            b[2] *= max(0.0, 1 - 1.5 * dt)
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[4] += dt
        self.burst = [b for b in self.burst if b[4] < b[5]]
        for p in self.portal_orbit:
            p[0] += p[2] * dt

    # ---------- 畫 ----------
    def draw(self, surface, camera_x, camera_y, player, zones, triggers, npcs, rockfalls=()):
        if not self.active:
            return
        self._draw_corrupt(surface, camera_x, camera_y, zones, triggers, npcs, rockfalls)
        self._draw_storm(surface, camera_x, camera_y)
        self._draw_vignettes(surface)

    def _draw_storm(self, surface, camera_x, camera_y):
        if not self._storm_visible:
            return
        cx, cy = int(camera_x), int(camera_y)
        sr = surface.get_rect()
        clip = surface.get_clip()
        for _i, v in self._storm_visible:
            # 閃電時整區亮一下
            lvl = self._lightning_level()
            r = v.move(-cx, -cy).clip(sr)
            if lvl > 0.01 and r.width > 0:
                surface.fill(tuple(int(c * lvl) for c in LIGHTNING_COLOR), r, special_flags=pygame.BLEND_RGB_ADD)
        for x, y, vy, length, i in self.rain:
            s = self.storms[i]
            sx, sy = int(x - cx), int(y - cy)
            surface.set_clip(s.move(-cx, -cy).clip(sr))
            pygame.draw.line(surface, RAIN_COLOR, (sx, sy), (sx + int(length * RAIN_SLANT), sy + length), 1)
        surface.set_clip(clip)
        for x, y, _vx, _vy, _life in self.rain_splash:
            surface.fill(RAIN_COLOR, (int(x - cx), int(y - cy), 1, 1))
        # 閃電本體（只有最亮的那兩下畫出來）
        if self._bolt and self._lightning_level() >= 0.8:
            pts = [(int(x - cx), int(y - cy)) for x, y in self._bolt]
            if len(pts) >= 2:
                pygame.draw.lines(surface, (120, 140, 220), False, pts, 5)
                pygame.draw.lines(surface, (235, 240, 255), False, pts, 2)

    def _draw_vignettes(self, surface):
        sw, sh = surface.get_size()
        # 暗角：越靠近王座越暗；靠近王座牆時跟著心跳泛紅
        if self._player_k > 0.05:
            if self._vig_dark is None or self._vig_dark.get_size() != (sw, sh):
                self._vig_dark = _make_vignette((sw, sh), (12, 0, 18))
            self._vig_dark.set_alpha(int(VIGNETTE_ALPHA * self._player_k))
            surface.blit(self._vig_dark, (0, 0))
        if self._heart_near > 0.01:
            if self._vig_red is None or self._vig_red.get_size() != (sw, sh):
                self._vig_red = _make_vignette((sw, sh), (150, 0, 10))
            self._vig_red.set_alpha(int(HEART_EDGE_ALPHA * self._heart_near * heartbeat(self.t)))
            surface.blit(self._vig_red, (0, 0))

    def _draw_corrupt(self, surface, camera_x, camera_y, zones, triggers, npcs, rockfalls):
        if not self.areas:
            return
        cx, cy = int(camera_x), int(camera_y)
        sw, sh = surface.get_size()
        sr = surface.get_rect()

        # 1. 色調：一條一條往王座越來越紅（連角色一起）
        for a in self._visible:
            r = a.move(-cx, -cy).clip(sr)
            x = r.left
            while x < r.right:
                w = min(STRIP_W, r.right - x)
                k = self.strength_at(x + w / 2 + cx)
                if k > 0.02:
                    tint = tuple(int(255 - (255 - c) * k) for c in CORRUPT_TINT)
                    surface.fill(tint, (x, r.top, w, r.height), special_flags=pygame.BLEND_RGB_MULT)
                x += w

        # 2. 傳送門氣場（從牆後透出來）
        portal = self._final_portal(triggers)
        wall = self._throne_wall(zones)
        if portal is not None:
            power = PORTAL_HIDDEN_POWER
            if wall is None or wall.opened:
                power = 1.0 if portal.is_open() else 0.55
            pulse = 0.75 + 0.25 * math.sin(self.t * 2.4)
            pcx, pcy = portal.rect.centerx - cx, portal.rect.centery - cy
            if -200 < pcx < sw + 200 and -200 < pcy < sh + 200:
                lvl = max(1, min(8, int(8 * power * pulse)))
                g = _glow(110, PORTAL_COLOR, lvl)
                surface.blit(g, (pcx - 110, pcy - 110), special_flags=pygame.BLEND_RGB_ADD)
                rx, ry = portal.rect.width * 0.75, portal.rect.height * 0.6
                for ang, rk, _s in self.portal_orbit:
                    px = pcx + math.cos(ang) * rx * rk
                    py = pcy + math.sin(ang) * ry * rk
                    dot = _glow(6, (170, 90, 255), max(1, min(8, int(8 * power))))
                    surface.blit(dot, (int(px) - 6, int(py) - 6), special_flags=pygame.BLEND_RGB_ADD)
                    if power > 0.5:
                        surface.fill((40, 10, 60), (int(px), int(py), 2, 2))

        # 3. 王座牆：裂縫跟著心跳發紅光
        if wall is not None and not wall.opened:
            wr = wall.rect.move(-cx, -cy)
            if wr.colliderect(sr.inflate(200, 200)):
                beat = heartbeat(self.t)
                key = (wall.rect.size, id(wall))
                cracks = self._cracks.get(key)
                if cracks is None:
                    cracks = self._cracks[key] = _make_cracks(wall.rect.width, wall.rect.height,
                                                              wall.rect.x * 7 + wall.rect.y)
                lvl = max(1, int(3 + 5 * beat))
                lit = cracks.copy()
                lit.fill((int(255 * lvl / 8),) * 3, special_flags=pygame.BLEND_RGB_MULT)
                surface.blit(lit, wr, special_flags=pygame.BLEND_RGB_ADD)
                g = _glow(90, (120, 20, 20), max(1, int(2 + 5 * beat)))
                surface.blit(g, (wr.centerx - 90, wr.centery - 90), special_flags=pygame.BLEND_RGB_ADD)

        # 4. 國王鬼魂的冷藍光
        for npc in npcs:
            if getattr(npc, "npc_id", "") == "old_king" and npc.visible:
                kx, ky = npc.rect.centerx - cx, npc.rect.bottom - npc.image.get_height() // 2 - cy - 6
                lvl = max(1, min(8, int(6 + 2 * math.sin(self.t * 1.7))))
                g = _glow(KING_GLOW_RADIUS, KING_GLOW, lvl)
                surface.blit(g, (kx - KING_GLOW_RADIUS, ky - KING_GLOW_RADIUS), special_flags=pygame.BLEND_RGB_ADD)

        # 5. 灰燼火星（疊加，自己會發光）
        for x, y, _vx, _vy, age, life, color in self.embers + self.burst:
            fade = min(1.0, age / 0.4, (life - age) / 0.6)
            if fade <= 0:
                continue
            sx, sy = int(x - cx), int(y - cy)
            if not (-8 < sx < sw + 8 and -8 < sy < sh + 8):
                continue
            g = _glow(5, color, max(1, min(8, int(8 * fade))))
            surface.blit(g, (sx - 5, sy - 5), special_flags=pygame.BLEND_RGB_ADD)
            surface.fill(tuple(min(255, c + 90) for c in color), (sx, sy, 1, 1))

        # 6. 吊燈（落石 style=chandelier）的燭光：暖橘色，在紅紫色裡很顯眼
        for rf in rockfalls:
            for fx_, fy in getattr(rf, "flame_points", lambda: [])():
                sx, sy = int(fx_ - cx), int(fy - cy)
                if -40 < sx < sw + 40 and -40 < sy < sh + 40:
                    lvl = max(1, min(8, int(6 + 2 * math.sin(self.t * 11 + fx_))))
                    g = _glow(CANDLE_GLOW_RADIUS, CANDLE_GLOW, lvl)
                    surface.blit(g, (sx - CANDLE_GLOW_RADIUS, sy - CANDLE_GLOW_RADIUS),
                                 special_flags=pygame.BLEND_RGB_ADD)
