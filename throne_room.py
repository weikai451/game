"""
四樓「王座房間」：門沒開之前看不到裡面，開門時有一段演出，進去後像換了一個空間。

- 範圍：zones 的 zone=hidden_room 矩形（門的左邊）；沒畫就用門左邊到地圖左邊界。
- 門上方補石牆到天花板（也是碰撞，跳不過去）。
- 沒開門：房間全黑、鏡頭停在門附近、小地圖也遮住。
- 開門演出（約 4 秒，鎖操作）：鎖發光掉下來 → 門打開、透紅光、揚灰塵 →
  鏡頭移向王座，黑暗往裡面退開 → 顯示 THRONE ROOM → 鏡頭回到玩家。
- 開門後：人在房間裡，外面走廊變暗；人在外面，房間變暗。

Main.py 負責呼叫；這裡不直接改玩家和鏡頭，只提供「現在應該怎樣」。
"""
import random
import pygame

from Settings import WIDTH
from throne import _glow

# ---- 可調參數 ----
DOOR_MARGIN = 160            # 鏡頭在門外 / 門內時，門後面最多露出多少 px
SHADOW = (7, 4, 11)          # 看不到的地方的顏色
ROOM_DIM = 0.62              # 門開了、人在外面時，房間有多暗（0～1）
HALL_DIM = 0.88              # 人在房間裡時，走廊有多暗
DIM_SPEED = 3.5              # 明暗切換的速度（每秒）
EDGE_W = 128                 # 黑暗退開時邊緣漸層的寬度
FLOOR_DEPTH = 176            # 黑暗往地板下延伸多少（蓋住那一段地磚）

# 演出時間點（秒）
T_UNLOCK = 0.6               # 鎖孔發光，鎖在這時掉下來、門開始開
T_OPENED = 1.8               # 門全開
T_PAN = 1.5                  # 鏡頭開始往王座移
T_PAN_END = 2.5
T_BACK = 3.3                 # 鏡頭開始回到玩家
T_END = 4.0
TITLE = "THRONE ROOM"
TITLE_COLOR = (255, 214, 120)

BRICK = (54, 36, 44)
BRICK_LIGHT = (72, 48, 56)
BRICK_LINE = (26, 16, 24)
TRIM = (184, 130, 52)
TRIM_LIGHT = (236, 186, 84)
LOCK_GOLD = (255, 224, 120)
LIGHT_RED = (170, 40, 45)
DUST = (150, 126, 120)


def _smooth(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


class ThroneRoom:
    def __init__(self):
        self.load(None, None)

    # ---------- 載入 ----------
    def load(self, room_rect, door):
        """door 是 world_objects.Zone（kind=door）；沒有門就整個功能關掉。"""
        self.door = door
        self.room = pygame.Rect(room_rect) if room_rect and door is not None else None
        self.cutscene = False
        self.t = 0.0
        self.inside = None           # None＝下次更新時直接照玩家位置決定，不做淡入淡出
        self.room_dark = 1.0
        self.hall_dark = 0.0
        self.particles = []          # [x, y, vx, vy, life, max_life, size]
        self.lock = None             # 掉下來的鎖 [x, y, vy]
        self._on_floor_level = False
        self._cam_from = (0.0, 0.0)
        self._shade = pygame.Surface((1, 1))
        self._edge = None
        self._wall_surf = None
        self.header = None           # 門上方的石牆（碰撞用）
        if self.room is not None and door.rect.top > self.room.top:
            self.header = pygame.Rect(door.rect.left, self.room.top,
                                      door.rect.width, door.rect.top - self.room.top)

    @property
    def active(self):
        return self.room is not None

    @property
    def sealed(self):
        """門還關著、人也不在裡面：房間要完全看不到。"""
        return self.active and not self.door.opened and not self.inside

    def hidden_rects(self):
        """小地圖要遮住的範圍。"""
        return (self.room,) if self.sealed else ()

    # ---------- 玩家在裡面還是外面 ----------
    def _track(self, player):
        x, y = player.pos_x, player.pos_y
        self._on_floor_level = self.room.top <= y <= self.room.bottom + 10
        mid = self.door.rect.centerx
        if not self._on_floor_level:
            now = False
        elif self.inside:
            now = x < mid + 10       # 前後差 10px，站在門中間不會一直切換
        else:
            now = x < mid - 10
        snap = self.inside is None
        self.inside = now
        return snap

    def _dark_targets(self):
        if self.inside:
            return 0.0, HALL_DIM
        return (ROOM_DIM if self.door.opened else 1.0), 0.0

    def clamp_camera(self, cam_x, player, max_cam_x):
        """門外：鏡頭不往房間裡照；門內：鏡頭不往走廊照。"""
        if not self.active:
            return cam_x
        if self._track(player):
            self.room_dark, self.hall_dark = self._dark_targets()
        if not self._on_floor_level:
            return cam_x
        if self.inside:
            cam_x = min(cam_x, self.door.rect.right + DOOR_MARGIN - WIDTH)
        else:
            cam_x = max(cam_x, self.door.rect.left - DOOR_MARGIN)
        return max(0, min(cam_x, max_cam_x))

    # ---------- 更新 ----------
    def update(self, dt):
        """平常每幀呼叫：明暗慢慢切換、灰塵。"""
        if not self.active:
            return
        if self.inside is not None:
            room_to, hall_to = self._dark_targets()
            step = DIM_SPEED * dt
            self.room_dark += max(-step, min(step, room_to - self.room_dark))
            self.hall_dark += max(-step, min(step, hall_to - self.hall_dark))
        self._update_particles(dt)

    def _update_particles(self, dt):
        for p in self.particles:
            p[2] *= max(0.0, 1.0 - 2.0 * dt)
            p[3] += 60.0 * dt
            p[0] += p[2] * dt
            p[1] = min(p[1] + p[3] * dt, self.door.rect.bottom - 1)
            p[4] += dt
        self.particles = [p for p in self.particles if p[4] < p[5]]

    # ---------- 開門演出 ----------
    def start_cutscene(self, camera_x, camera_y):
        self.cutscene = True
        self.t = 0.0
        self._cam_from = (float(camera_x), float(camera_y))
        self.door.open_k = 0.0
        self.room_dark = 1.0

    def update_cutscene(self, dt, fx, audio):
        """推進演出；結束時回傳 True。"""
        old, self.t = self.t, self.t + dt
        door = self.door.rect

        def passed(when):
            return old < when <= self.t

        if old == 0.0:
            audio.play_sfx("sheathe")
        if passed(T_UNLOCK):
            self.lock = [float(door.centerx), float(door.centery), -120.0]
            audio.play_sfx("blue_soul_slam")
            fx.shake(4.0, T_OPENED - T_UNLOCK)
            for _ in range(26):          # 天花板和門縫震下來的灰
                self._dust(random.uniform(door.left - 20, door.right + 20),
                           random.uniform(door.top - 10, door.top + 30), 30, 40)
        if passed(T_OPENED):
            audio.play_sfx("land")
            fx.shake(6.0, 0.25)
            for _ in range(30):          # 門撞到底，地上揚起灰塵
                self._dust(random.uniform(door.left, door.right), door.bottom - 4, 130, -60)
        if passed(T_PAN_END - 0.2):
            audio.play_sfx("level_clear")

        self.door.open_k = _smooth((self.t - T_UNLOCK) / (T_OPENED - T_UNLOCK))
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
        self.door.open_k = 1.0
        self.room_dark = 0.0             # 之後由 update 慢慢變成 ROOM_DIM
        return True

    def _dust(self, x, y, spread, vy):
        self.particles.append([x, y, random.uniform(-spread, spread), vy * random.uniform(0.3, 1.2),
                               0.0, random.uniform(0.6, 1.4), random.choice((2, 2, 3, 4))])

    def cutscene_camera(self, back_x, back_y):
        """演出中的鏡頭位置；back 是演出結束後鏡頭該在的地方。"""
        room_x = max(0.0, float(self.door.rect.right + DOOR_MARGIN - WIDTH))
        x0, y0 = self._cam_from
        k = _smooth((self.t - T_PAN) / (T_PAN_END - T_PAN))
        x, y = x0 + (room_x - x0) * k, y0 + (back_y - y0) * k
        b = _smooth((self.t - T_BACK) / (T_END - T_BACK))
        return x + (back_x - x) * b, y

    def letterbox(self):
        """上下黑邊 0～1。"""
        return min(_smooth(self.t / 0.5), _smooth((T_END - self.t) / 0.5))

    def title_alpha(self):
        if not self.cutscene:
            return 0
        k = min((self.t - (T_PAN_END - 0.2)) / 0.3, (T_BACK + 0.2 - self.t) / 0.3)
        return int(255 * max(0.0, min(1.0, k)))

    # ---------- 畫 ----------
    def draw_wall(self, surface, camera_x, camera_y):
        """門上方的石牆（畫在門和角色後面）。"""
        if self.header is None:
            return
        r = self.header.move(-camera_x, -camera_y)
        if not r.colliderect(surface.get_rect()):
            return
        if self._wall_surf is None:
            self._wall_surf = self._make_wall(*self.header.size)
        surface.blit(self._wall_surf, r)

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
        for x in (0, w - 6):                                  # 左右金邊
            s.fill(TRIM, (x, 0, 6, h))
            pygame.draw.line(s, BRICK_LINE, (x if x else 5, 0), (x if x else 5, h))
        s.fill(TRIM, (0, h - 14, w, 14))                      # 門楣
        s.fill(TRIM_LIGHT, (0, h - 14, w, 3))
        s.fill(BRICK_LINE, (0, h - 1, w, 1))
        return s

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
        self._shade.set_alpha(int(255 * k))
        surface.blit(self._shade, rect)

    def draw_shadow(self, surface, camera_x, camera_y):
        """看不到的地方蓋黑。要畫在角色、特效、王座廳氣氛之後。"""
        if not self.active:
            return
        door = self.door.rect
        # 人不在四樓時不蓋地板下面，免得三樓抬頭看到一塊黑
        depth = FLOOR_DEPTH if self._on_floor_level else 0
        top, height = self.room.top - camera_y, self.room.height + depth
        left, right = self.room.left - camera_x, self.room.right - camera_x

        if self.cutscene:
            k = _smooth((self.t - T_PAN) / (T_PAN_END + 0.1 - T_PAN))
            front = int(right - (right - left + EDGE_W) * k)   # 黑暗的邊界，由門口往左退
            if k <= 0.0:
                self._fill_dark(surface, pygame.Rect(left, top, right - left, height), 1.0)
            else:
                self._fill_dark(surface, pygame.Rect(left, top, front - left, height), 1.0)
                if self._edge is None or self._edge.get_height() != height:
                    self._edge = pygame.Surface((EDGE_W, height), pygame.SRCALPHA)
                    for x in range(EDGE_W):
                        a = int(255 * _smooth(1.0 - x / EDGE_W))
                        self._edge.fill((*SHADOW, a), (x, 0, 1, height))
                clip = surface.get_clip()
                surface.set_clip(pygame.Rect(left, top, right - left, height).clip(surface.get_rect()))
                surface.blit(self._edge, (front, top))
                surface.set_clip(clip)
        else:
            self._fill_dark(surface, pygame.Rect(left, top, right - left, height), self.room_dark)
        if self._on_floor_level:
            hall_x = door.right - camera_x
            self._fill_dark(surface, pygame.Rect(hall_x, top, surface.get_width() - hall_x, height),
                            self.hall_dark)
        self._draw_effects(surface, camera_x, camera_y)

    def _draw_effects(self, surface, camera_x, camera_y):
        cx, cy = self.door.rect.centerx - camera_x, self.door.rect.centery - camera_y
        for x, y, _vx, _vy, age, life, size in self.particles:
            fade = 1.0 - age / life
            color = tuple(int(c * (0.35 + 0.65 * fade)) for c in DUST)
            n = max(1, int(size * (0.5 + 0.5 * fade)))
            surface.fill(color, (int(x - camera_x), int(y - camera_y), n, n))
        if not self.cutscene:
            return
        if self.t < T_UNLOCK + 0.2:                           # 鎖孔的金光，越來越亮
            lvl = max(1, min(8, int(8 * self.t / T_UNLOCK)))
            g = _glow(60, (190, 140, 40), lvl)
            surface.blit(g, (cx - 60, cy - 60), special_flags=pygame.BLEND_RGB_ADD)
        k = self.door.open_k
        if k > 0.0:                                           # 門縫透出來的紅光，全開後慢慢退掉
            fade = 1.0 - _smooth((self.t - T_BACK) / (T_END - T_BACK))
            lvl = int(8 * min(1.0, k * 1.6) * fade)
            if lvl > 0:
                g = _glow(150, LIGHT_RED, min(8, lvl))
                surface.blit(g, (cx - 150, cy - 150), special_flags=pygame.BLEND_RGB_ADD)
        if self.lock is not None:
            r = pygame.Rect(0, 0, 10, 12)
            r.center = (int(self.lock[0] - camera_x), int(self.lock[1] - camera_y))
            pygame.draw.rect(surface, LOCK_GOLD, r)
            pygame.draw.rect(surface, BRICK_LINE, r, 1)

    def draw_title(self, screen, font):
        a = self.title_alpha()
        if a <= 0:
            return
        img = font.render(TITLE, False, TITLE_COLOR)
        shadow = font.render(TITLE, False, (20, 6, 12))
        img.set_alpha(a)
        shadow.set_alpha(a)
        r = img.get_rect(center=(screen.get_width() // 2, 170))
        screen.blit(shadow, r.move(4, 4))
        screen.blit(img, r)
        w = int((r.width // 2 + 40) * a / 255)                # 標題下的金線由中間往外長
        pygame.draw.line(screen, TRIM_LIGHT, (r.centerx - w, r.bottom + 10), (r.centerx + w, r.bottom + 10), 2)
