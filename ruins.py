"""
三樓「破舊大殿」的氣氛效果（純裝飾，不影響玩法、不會扣血）：
- 冷色調：zones 的 zone=cold 範圍裡，連角色、怪物一起蓋一層淡淡的藍（乘法混色，不會變暗太多）。
- 灰塵：在冷色區裡慢慢往下飄。
- 碎屑：天花板偶爾掉下灰泥碎片，落到地板彈一下、揚起一點灰，再慢慢消失。
  畫面震動（重落地、Boss 攻擊）時會一次多掉幾片。
- 冷霧：貼著冷色區底邊（＝地板）的半透明霧，固定在地圖上（不跟鏡頭跑），原地慢慢來回飄、忽濃忽淡。
- 漏水：zones 的 zone=leak，上緣＝天花板漏水點、下緣＝地板。水滴在天花板慢慢長大、掉下來，
  落地濺起水花、積水泛起漣漪，每 interval 秒一滴。
  下緣的地板上有一攤積水（寬 140；矩形寬 >= 64 就用矩形寬）：玩家踩上去會濕滑
  （Player.slippery：起步慢、放開會滑、轉向要先煞車並往後仰），跑過去會濺水。
會傷人的落石還是用 zone=rockfall（world_objects.Rockfall），這裡不處理。
"""
import math
import random
import pygame

# ---- 可調參數 ----
COLD_TINT = (208, 222, 245)       # 乘法混色：越接近 255 越不明顯
DUST_COUNT = 36
DUST_COLOR = (170, 185, 205)
DEBRIS_INTERVAL = (0.5, 1.4)      # 平常掉碎屑的間隔（秒）
DEBRIS_COLORS = ((120, 128, 140), (150, 158, 170), (95, 102, 115), (175, 180, 188))
DEBRIS_GRAVITY = 900.0
DEBRIS_REST_TIME = 1.2            # 落地後停留多久開始淡出
DEBRIS_FADE = 0.8
DEBRIS_MAX = 60
SHAKE_DEBRIS_MIN = 3.0            # 震動幅度超過這個值，天花板就多掉一陣碎屑
SHAKE_DEBRIS_COOLDOWN = 0.6
MIST_HEIGHT = 70
MIST_ALPHA = 60
MIST_COLOR = (190, 210, 235)
# 兩層霧各自飄：(左右飄幾 px, 飄的快慢, 起始相位)；數字越大飄越遠 / 越快
MIST_LAYERS = ((30, 0.35, 0.0), (22, 0.5, 2.1))
MIST_SINK = 5                     # 上下起伏幾 px
DRIP_GROW = 0.6                   # 水滴在天花板長大的秒數
DRIP_GRAVITY = 1100.0
DRIP_COLOR = (170, 210, 245)
STAIN_COLOR = (20, 30, 45)        # 天花板水痕（半透明深色）
PUDDLE_WIDTH = 140                # 積水寬度（zone=leak 矩形寬 >= 64 時改用矩形寬）
PUDDLE_MIN_RECT_W = 64
PUDDLE_COLOR = (95, 140, 185)
PUDDLE_EDGE = (175, 210, 240)
PUDDLE_SHINE = (230, 245, 255)
PUDDLE_HEIGHT = 8                 # 畫出來的厚度：一半在地板線上、一半蓋住地板最上面那條邊
PUDDLE_SINK = 4                   # 積水圖往地板裡沉幾 px
PUDDLE_FOOT_TOLERANCE = 4         # 腳底離積水表面多近算「踩在上面」
MARGIN = 120


def _make_mist_strip(width=512, height=MIST_HEIGHT, seed=7):
    """一條可以左右無縫接起來的霧：幾團柔軟的橢圓，越往上越淡。"""
    strip = pygame.Surface((width, height), pygame.SRCALPHA)
    rng = random.Random(seed)
    for _ in range(14):
        w = rng.randint(90, 200)
        h = rng.randint(24, 46)
        x = rng.randint(0, width)
        y = height - h + rng.randint(0, 12)
        blob = pygame.Surface((w, h), pygame.SRCALPHA)
        for i in range(6, 0, -1):
            k = i / 6
            a = int(MIST_ALPHA * (1 - k) * 0.6) + 4
            pygame.draw.ellipse(blob, (*MIST_COLOR, a),
                                (w * (1 - k) / 2, h * (1 - k) / 2, w * k, h * k))
        for dx in (-width, 0, width):          # 跨邊界的部分也畫，接起來才無縫
            strip.blit(blob, (x - w // 2 + dx, y))
    # 底部再加一層均勻的薄霧
    base = pygame.Surface((width, height), pygame.SRCALPHA)
    for yy in range(height):
        a = int(MIST_ALPHA * 0.5 * (yy / height) ** 2)
        base.fill((*MIST_COLOR, a), (0, yy, width, 1))
    strip.blit(base, (0, 0))
    return strip


_STAIN = None


def _stain():
    global _STAIN
    if _STAIN is None:
        _STAIN = pygame.Surface((10, 28), pygame.SRCALPHA)
        for i in range(28):
            w = max(1, int(8 * (1 - i / 28)))
            _STAIN.fill((*STAIN_COLOR, int(110 * (1 - i / 28))), ((10 - w) // 2, i, w, 1))
    return _STAIN


def _make_puddle(width, seed):
    """一攤不規則的積水：幾個扁橢圓疊起來，外圈一條淡淡的亮邊。"""
    h = PUDDLE_HEIGHT
    surf = pygame.Surface((width, h), pygame.SRCALPHA)
    rng = random.Random(seed)
    blobs = [(0, 1, width, h - 1)]
    for _ in range(4):
        w = rng.randint(width // 4, width // 2)
        x = rng.randint(0, width - w)
        blobs.append((x, 0, w, rng.randint(h - 2, h)))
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
    """一個漏水點：天花板 (x, top) 滴到地板 (x, bottom)，地板上有一攤積水（踩上去會滑）。"""

    def __init__(self, data):
        r = data["rect"]
        self.x = float(r.centerx)
        self.top = float(r.top)
        self.bottom = float(r.bottom)
        self.interval = max(0.2, float(data.get("interval", 1.5)))
        self.timer = -float(data.get("offset", 0.0) or 0.0)   # 負的＝先等 offset 秒
        self.state = "grow"
        self.y = self.top
        self.vy = 0.0
        self.splash = []      # [x, y, vx, vy, life]
        self.ripples = []     # [age, x]
        self.t = random.uniform(0, 6.3)
        w = r.width if r.width >= PUDDLE_MIN_RECT_W else PUDDLE_WIDTH
        self.puddle_rect = pygame.Rect(0, 0, w, 6)
        self.puddle_rect.midbottom = (r.centerx, r.bottom + 2)
        self._puddle = _make_puddle(w, int(self.x))
        rng = random.Random(int(self.x) + 1)
        self._shines = [(rng.uniform(0.1, 0.8), rng.randint(6, 16), rng.uniform(0, 6.3)) for _ in range(3)]
        self._step_timer = 0.0

    def stands_on(self, x, foot_y):
        return (self.puddle_rect.left <= x <= self.puddle_rect.right
                and abs(foot_y - self.bottom) <= PUDDLE_FOOT_TOLERANCE)

    def stir(self, x, vx, skidding, dt):
        """玩家在積水上跑 / 打滑：腳邊濺水、起漣漪。"""
        speed = abs(vx)
        if speed < 20 and not skidding:
            return
        self._step_timer -= dt
        if self._step_timer > 0:
            return
        self._step_timer = 0.06 if skidding else max(0.08, 0.22 - speed / 2000)
        self.ripples.append([0.0, x])
        n = random.randint(3, 5) if skidding else random.randint(1, 3)
        back = -1 if vx > 0 else 1          # 水往後濺
        for _ in range(n):
            self.splash.append([x + random.uniform(-6, 6), self.bottom - 1,
                                back * random.uniform(20, 90) + vx * 0.3,
                                random.uniform(-200, -90) if skidding else random.uniform(-140, -60),
                                random.uniform(0.25, 0.4)])

    def update(self, dt):
        self.t += dt
        self.timer += dt
        if self.state == "grow":
            if self.timer >= DRIP_GROW:
                self.state = "fall"
                self.y = self.top + 4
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
                    self.splash.append([self.x, self.bottom - 1,
                                        random.uniform(-70, 70), random.uniform(-170, -80),
                                        random.uniform(0.25, 0.4)])
        elif self.state == "wait":
            if self.timer >= self.interval:
                self.state = "grow"
                self.timer = 0.0
        for s in self.splash:
            s[3] += DRIP_GRAVITY * 0.7 * dt
            s[0] += s[2] * dt
            s[1] = min(self.bottom - 1, s[1] + s[3] * dt)
            s[4] -= dt
        self.splash = [s for s in self.splash if s[4] > 0]
        self.ripples = [[a + dt, rx] for a, rx in self.ripples if a + dt < 0.8][-12:]

    def draw(self, surface, cam_x, cam_y):
        x = int(self.x - cam_x)
        top = int(self.top - cam_y)
        bottom = int(self.bottom - cam_y)
        # 天花板的水痕（深色、往下變細）
        surface.blit(_stain(), (x - 5, top))
        # 地上的積水：不規則的一攤，上面有幾道會閃的反光
        pr = self.puddle_rect.move(-cam_x, -cam_y)
        ptop = bottom + PUDDLE_SINK - PUDDLE_HEIGHT
        surface.blit(self._puddle, (pr.left, ptop))
        for fx, w, phase in self._shines:
            a = int(60 + 140 * (0.5 + 0.5 * math.sin(self.t * 2.0 + phase)))
            shine = pygame.Surface((w, 1), pygame.SRCALPHA)
            shine.fill((*PUDDLE_SHINE, a))
            surface.blit(shine, (pr.left + int(fx * pr.width), ptop + 2))
        # 漣漪
        for age, rx in self.ripples:
            k = age / 0.8
            w = int(10 + 40 * k)
            ring = pygame.Surface((w, max(3, w // 5)), pygame.SRCALPHA)
            pygame.draw.ellipse(ring, (220, 240, 255, int(170 * (1 - k))), ring.get_rect(), 1)
            surface.blit(ring, (int(rx - cam_x) - w // 2, bottom - ring.get_height() // 2 - 1))
        # 水滴
        if self.state == "grow":
            k = max(0.0, min(1.0, self.timer / DRIP_GROW))
            r = 1 + int(2 * k)
            pygame.draw.circle(surface, DRIP_COLOR, (x, top + r), r)
        elif self.state == "fall":
            y = int(self.y - cam_y)
            surface.fill(DRIP_COLOR, (x - 1, y - 6, 2, 6))
            surface.fill((235, 248, 255), (x - 1, y - 1, 2, 2))
        for sx, sy, _vx, _vy, _life in self.splash:
            surface.fill(DRIP_COLOR, (int(sx - cam_x), int(sy - cam_y), 2, 2))


class RuinsAmbience:
    def __init__(self):
        self.areas = []        # [Rect]：zone=cold
        self.leaks = []        # [_Leak]：zone=leak
        self.dust = []         # [x, y, vy, phase]
        self.debris = []       # [x, y, vx, vy, size, color, floor_y, rest_time, bounced]
        self.puffs = []        # [x, y, vx, vy, life]
        self.t = 0.0
        self._debris_timer = 1.0
        self._shake_cooldown = 0.0
        self._visible = []     # 這一幀看得到的冷色區（世界座標，已經跟畫面取交集）
        self._mists = (_make_mist_strip(), _make_mist_strip(width=704, seed=19))   # 寬度不同，重複的花紋才不明顯
        self._tint = None
        self.collisions = ()
        self.platforms = ()

    # ---------- 載入 ----------
    def load(self, cold_areas, leak_datas, game_map):
        self.areas = [pygame.Rect(r) for r in cold_areas]
        self.leaks = [_Leak(d) for d in leak_datas]
        self.collisions = getattr(game_map, "collisions", ()) or ()
        self.platforms = getattr(game_map, "platforms", ()) or ()
        self.reset()

    def reset(self):
        self.dust.clear()
        self.debris.clear()
        self.puffs.clear()
        self._visible = []

    @property
    def active(self):
        return bool(self.areas or self.leaks)

    def puddle_at(self, x, foot_y):
        """腳底 (x, foot_y) 踩在哪一攤積水上；沒有就回傳 None。"""
        for leak in self.leaks:
            if leak.stands_on(x, foot_y):
                return leak
        return None

    # ---------- 找天花板 / 地板 ----------
    def _ceiling_above(self, x, y, area):
        best = area.top
        for r in self.collisions:
            if r.left <= x < r.right and r.bottom <= y and r.bottom > best:
                best = r.bottom
        return best

    def _floor_below(self, x, y, area):
        best = area.bottom
        for group in (self.collisions, self.platforms):
            for r in group:
                if r.left <= x < r.right and r.top >= y and r.top < best:
                    best = r.top
        return best

    # ---------- 更新 ----------
    def _spawn_debris(self, view, ref_y, count=1):
        for _ in range(count):
            if len(self.debris) >= DEBRIS_MAX:
                return
            area = random.choice(self._visible)
            x = random.uniform(area.left, area.right)
            ref = max(area.top + 1, min(area.bottom - 1, ref_y))
            top = self._ceiling_above(x, ref, area)
            floor = self._floor_below(x, top + 1, area)
            if floor - top < 24:
                continue
            size = random.choice((2, 2, 3, 3, 4))
            self.debris.append([x, float(top), random.uniform(-25, 25), random.uniform(0, 60),
                                size, random.choice(DEBRIS_COLORS), float(floor), 0.0, False])
            # 掉下來時天花板冒一點灰
            for _ in range(2):
                self.puffs.append([x, top + 2, random.uniform(-15, 15), random.uniform(10, 30), 0.6])

    def update(self, dt, camera_x, camera_y, view_w, view_h, ref_y, shake=0.0):
        """ref_y：用來找「哪一層天花板」的參考高度（玩家腳底）。shake：目前畫面震動幅度。"""
        if not self.active:
            return
        self.t += dt
        view = pygame.Rect(int(camera_x), int(camera_y), int(view_w), int(view_h))
        near = view.inflate(MARGIN * 2, MARGIN * 2)
        self._visible = [a.clip(view) for a in self.areas if a.colliderect(view)]
        self._visible = [a for a in self._visible if a.width > 0 and a.height > 0]

        for leak in self.leaks:
            if near.collidepoint(leak.x, (leak.top + leak.bottom) / 2) or \
                    near.colliderect(pygame.Rect(leak.x - 1, leak.top, 2, leak.bottom - leak.top)):
                leak.update(dt)

        if not self._visible:
            self.dust.clear()
            self.debris.clear()
            self.puffs.clear()
            return

        # 灰塵
        while len(self.dust) < DUST_COUNT:
            a = random.choice(self._visible)
            self.dust.append([random.uniform(a.left, a.right), random.uniform(a.top, a.bottom),
                              random.uniform(8, 22), random.uniform(0, 6.3)])
        for d in self.dust:
            d[1] += d[2] * dt
            d[0] += math.sin(self.t * 0.8 + d[3]) * 8 * dt
            if not any(a.collidepoint(d[0], d[1]) for a in self._visible):
                a = random.choice(self._visible)
                d[0] = random.uniform(a.left, a.right)
                d[1] = a.top + random.uniform(0, 20)

        # 碎屑：平常偶爾掉，畫面震動時多掉幾片
        self._debris_timer -= dt
        if self._debris_timer <= 0:
            self._debris_timer = random.uniform(*DEBRIS_INTERVAL)
            self._spawn_debris(view, ref_y, random.choice((1, 1, 2, 3)))
        self._shake_cooldown = max(0.0, self._shake_cooldown - dt)
        if shake >= SHAKE_DEBRIS_MIN and self._shake_cooldown <= 0:
            self._shake_cooldown = SHAKE_DEBRIS_COOLDOWN
            self._spawn_debris(view, ref_y, random.randint(6, 10))

        for d in self.debris:
            x, y, vx, vy, size, _c, floor, rest, bounced = d
            if rest > 0:
                d[7] = rest + dt
                continue
            vy += DEBRIS_GRAVITY * dt
            x += vx * dt
            y += vy * dt
            if y + size >= floor:
                y = floor - size
                if not bounced:
                    vy = -vy * 0.25
                    vx *= 0.5
                    d[8] = True
                    for _ in range(3):
                        self.puffs.append([x, floor - 2, random.uniform(-30, 30),
                                           random.uniform(-25, -8), 0.5])
                else:
                    vy = 0.0
                    vx = 0.0
                    d[7] = dt
            d[0], d[1], d[2], d[3] = x, y, vx, vy
        self.debris = [d for d in self.debris if d[7] < DEBRIS_REST_TIME + DEBRIS_FADE]

        for p in self.puffs:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
        self.puffs = [p for p in self.puffs if p[4] > 0]

    # ---------- 畫 ----------
    def draw(self, surface, camera_x, camera_y):
        """畫在角色之後、黑暗之前：漏水、碎屑、灰塵、冷霧，最後整區蓋冷色。"""
        if not self.active:
            return
        cx, cy = int(camera_x), int(camera_y)
        for leak in self.leaks:
            if -leak.puddle_rect.width < leak.x - cx < surface.get_width() + leak.puddle_rect.width:
                leak.draw(surface, cx, cy)
        if not self._visible:
            return
        for x, y, size, color, rest in ((d[0], d[1], d[4], d[5], d[7]) for d in self.debris):
            if rest > DEBRIS_REST_TIME:
                k = 1 - (rest - DEBRIS_REST_TIME) / DEBRIS_FADE
                color = tuple(int(c * k + 60 * (1 - k)) for c in color)
            surface.fill(color, (int(x - cx), int(y - cy), size, size))
        for x, y, _vx, _vy, life in self.puffs:
            a = max(0, min(255, int(150 * life / 0.6)))
            r = 2 + int((0.6 - life) * 6)
            puff = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(puff, (180, 188, 200, a), (r, r), r)
            surface.blit(puff, (int(x - cx) - r, int(y - cy) - r))
        for x, y, _vy, _p in self.dust:
            surface.fill(DUST_COLOR, (int(x - cx), int(y - cy), 2, 2))

        sw, sh = surface.get_size()
        for area in self.areas:
            bottom = area.bottom - cy
            if bottom < 0 or bottom - MIST_HEIGHT > sh:
                continue
            left = max(0, area.left - cx)
            right = min(sw, area.right - cx)
            if right <= left:
                continue
            clip = surface.get_clip()
            surface.set_clip(pygame.Rect(left, bottom - MIST_HEIGHT, right - left, MIST_HEIGHT))
            for mist, (sway, speed, phase) in zip(self._mists, MIST_LAYERS):
                mw = mist.get_width()
                wave = self.t * speed + phase
                # 位置只看地圖座標（完整扣掉鏡頭），再加一點來回飄動
                drift = round(sway * (math.sin(wave) + 0.3 * math.sin(wave * 2.3)))
                sink = round(MIST_SINK * (0.5 + 0.5 * math.sin(wave * 1.4)))
                mist.set_alpha(int(215 + 40 * math.sin(wave * 0.9)))
                x = -((cx - drift) % mw)
                while x < sw:
                    surface.blit(mist, (x, bottom - MIST_HEIGHT + sink))
                    x += mw
            surface.set_clip(clip)

        for a in self._visible:
            r = a.move(-cx, -cy).clip(surface.get_rect())
            if r.width > 0 and r.height > 0:
                surface.fill(COLD_TINT, r, special_flags=pygame.BLEND_RGB_MULT)
