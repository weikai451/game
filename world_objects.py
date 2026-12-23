import random
import pygame
from VFX import draw_floating_prompt_box

REWARD_SHOW_TIME = 1.2   # 打開後 "+N G" 顯示幾秒
ITEM_LABELS = {"flashlight": "FLASHLIGHT", "throne_key": "THRONE KEY"}

OUTLINE = (30, 18, 12)
WOOD = (140, 86, 44)
WOOD_LIGHT = (176, 114, 62)
WOOD_DARK = (98, 58, 30)
GOLD = (236, 186, 60)
GOLD_LIGHT = (255, 228, 130)
INSIDE = (38, 24, 20)


class Chest:
    """
    Treasure chest from the Tiled 'chests' layer:
    - rect: world rect whose bottom sits on the ground (normally 32x32).
    - opened: already opened chests are drawn open and can not be used again.
    - item: '' (coins only) / 'flashlight' / 'throne_key' (throne_key is drawn as a key on the floor)
    - victory: True = hidden until the map's Boss is defeated (hidden)
    """

    def __init__(self, chest_id, coins, rect, opened=False, item="", victory=False, hidden=False):
        self.chest_id = chest_id
        self.coins = int(coins)
        self.rect = pygame.Rect(rect)
        self.interaction_rect = self.rect.inflate(48, 24)
        self.opened = bool(opened)
        self.item = item or ""
        self.victory = bool(victory)
        self.hidden = bool(hidden)
        self.can_interact = False
        self.reward_timer = 0.0

    def open(self):
        """打開寶箱，回傳金幣數；已經開過就回傳 0。"""
        if self.opened:
            return 0
        self.opened = True
        self.can_interact = False
        self.reward_timer = REWARD_SHOW_TIME
        return self.coins

    def update(self, raw_dt, player_rect):
        self.reward_timer = max(0.0, self.reward_timer - raw_dt)
        self.can_interact = not self.opened and not self.hidden and bool(
            self.interaction_rect.colliderect(player_rect)
        )

    def draw(self, screen, camera_x, camera_y, font):
        if self.hidden:
            return
        r = self.rect.move(-camera_x, -camera_y)
        if self.item == "throne_key":
            if not self.opened:          # 撿走後地上就沒有鑰匙了
                self._draw_key(screen, r)
        elif self.opened:
            self._draw_open(screen, r)
        else:
            self._draw_closed(screen, r)

        if self.reward_timer > 0.0:
            text = ITEM_LABELS.get(self.item, f"+{self.coins} G")
        elif self.can_interact:
            text = "[E]"
        else:
            return
        draw_floating_prompt_box(
            screen,
            self.rect.centerx,
            self.rect.top - 10,
            camera_x,
            camera_y,
            text,
            font,
            border_color=(255, 215, 90),
        )

    @staticmethod
    def _draw_key(screen, r):
        """地上的金鑰匙：左邊圓環 + 往右的鑰匙柄 + 兩個齒，貼著地面。"""
        y = r.bottom - 8
        ring = pygame.Rect(0, 0, 12, 12)
        ring.midleft = (r.centerx - 14, y)
        shaft = pygame.Rect(ring.right - 2, y - 2, 18, 4)
        teeth = [
            pygame.Rect(shaft.right - 8, shaft.bottom, 3, 4),
            pygame.Rect(shaft.right - 3, shaft.bottom, 3, 5),
        ]
        for part in [shaft] + teeth:
            pygame.draw.rect(screen, GOLD, part)
            pygame.draw.rect(screen, OUTLINE, part, 1)
        pygame.draw.ellipse(screen, GOLD_LIGHT, ring)
        pygame.draw.ellipse(screen, OUTLINE, ring, 2)
        pygame.draw.rect(screen, OUTLINE, (ring.centerx - 1, ring.centery - 1, 3, 3))

    @staticmethod
    def _draw_body(screen, body):
        """下半部箱身：木板 + 左右金邊。"""
        pygame.draw.rect(screen, WOOD, body)
        pygame.draw.rect(screen, WOOD_DARK, (body.x, body.bottom - 6, body.width, 6))
        pygame.draw.rect(screen, GOLD, (body.x + 4, body.y, 4, body.height))
        pygame.draw.rect(screen, GOLD, (body.right - 8, body.y, 4, body.height))
        pygame.draw.rect(screen, OUTLINE, body, 2)

    def _draw_closed(self, screen, r):
        top = r.y + r.height // 5          # 箱子上方留一點空間，打開時蓋子才有地方掀
        split = r.y + r.height // 2
        lid = pygame.Rect(r.x, top, r.width, split - top + 2)
        body = pygame.Rect(r.x, split, r.width, r.bottom - split)
        self._draw_body(screen, body)

        pygame.draw.rect(screen, WOOD_LIGHT, lid)
        pygame.draw.rect(screen, GOLD, (lid.x + 4, lid.y, 4, lid.height))
        pygame.draw.rect(screen, GOLD, (lid.right - 8, lid.y, 4, lid.height))
        pygame.draw.rect(screen, OUTLINE, lid, 2)

        lock = pygame.Rect(0, 0, 8, 10)
        lock.center = (r.centerx, split + 2)
        pygame.draw.rect(screen, GOLD_LIGHT, lock)
        pygame.draw.rect(screen, OUTLINE, lock, 1)
        pygame.draw.rect(screen, OUTLINE, (lock.centerx - 1, lock.centery - 1, 2, 4))

    def _draw_open(self, screen, r):
        split = r.y + r.height // 2
        lid = pygame.Rect(r.x, r.y, r.width, r.height // 4 + 2)
        inside = pygame.Rect(r.x + 2, lid.bottom - 2, r.width - 4, split - lid.bottom + 4)
        body = pygame.Rect(r.x, split, r.width, r.bottom - split)

        pygame.draw.rect(screen, INSIDE, inside)
        pygame.draw.rect(screen, OUTLINE, inside, 2)
        pygame.draw.rect(screen, WOOD_DARK, lid)     # 掀開後看到的是蓋子內側，顏色較深
        pygame.draw.rect(screen, GOLD, (lid.x + 4, lid.y, 4, lid.height))
        pygame.draw.rect(screen, GOLD, (lid.right - 8, lid.y, 4, lid.height))
        pygame.draw.rect(screen, OUTLINE, lid, 2)
        self._draw_body(screen, body)


ZONE_DEBUG_COLORS = {
    "flag": (255, 255, 90),
    "dark_wall": (255, 80, 80),
    "door": (255, 170, 60),
    "switch": (90, 255, 160),
    "elevator": (120, 200, 255),
    "spike": (255, 60, 160),
    "breakable": (200, 140, 255),
}
CRACK = (40, 34, 44)
BREAK_SHAKE_TIME = 0.15
DEBRIS_TIME = 0.7
SPIKE_METAL = (196, 200, 214)
SPIKE_DARK = (92, 96, 112)
ELEVATOR_LIT = (255, 215, 90)
ELEVATOR_DIM = (110, 104, 120)
SWITCH_OFF = (205, 62, 52)
SWITCH_ON = (80, 220, 110)
STONE = (84, 80, 96)


class Zone:
    """
    Object from the Tiled 'zones' layer:
    - flag: sets a story flag when the player walks in (not drawn)
    - dark_wall: invisible wall until the 'requires' flag is True (not drawn)
    - door: solid until opened with [E] while the 'requires' flag is True
    - switch: [E] sets a story flag
    - elevator: [E] moves the player to 'spawn' while the 'requires' flag is True
    """

    def __init__(self, data, zone_key, opened=False):
        self.zone_key = zone_key          # 全遊戲唯一，用來記住開過的門
        self.kind = data["zone"]
        self.rect = pygame.Rect(data["rect"])
        self.flag = data["flag"]
        self.requires = data["requires"]
        self.locked_text = data["locked_text"]
        self.text = data["text"]
        self.name = data["name"]
        self.spawn = data.get("spawn")    # 電梯抵達點 (x, 腳底 y)
        self.damage = data.get("damage", 10)   # 尖刺傷害
        self.max_hits = data.get("hits", 3)    # 可破壞牆要打幾下
        self.hits_left = self.max_hits
        self.shake_timer = 0.0
        self.debris = []                   # 碎石 [x, y, vx, vy, size]
        self.debris_timer = 0.0
        self.interaction_rect = self.rect.inflate(48, 24)
        self.opened = bool(opened)        # 門：已打開
        self.is_on = False                # 開關：旗標已經是 True
        self.can_interact = False
        self.wall_rect = None             # 目前放在 game_map.collisions 裡的牆，沒有就是 None

    def blocks(self, flags):
        """這個 zone 現在要不要擋路。"""
        if self.kind == "dark_wall":
            return not flags.get(self.requires, False)
        return self.kind in ("door", "breakable") and not self.opened

    def update(self, player_rect, flags, dt=0.0):
        near = bool(self.interaction_rect.colliderect(player_rect))
        if self.kind == "door":
            self.can_interact = near and not self.opened
        elif self.kind == "switch":
            self.is_on = bool(flags.get(self.flag, False))
            self.can_interact = near and not self.is_on
        elif self.kind == "elevator":
            self.is_on = bool(flags.get(self.requires, False))
            self.can_interact = near
        elif self.kind == "breakable":
            self.shake_timer = max(0.0, self.shake_timer - dt)
            if self.debris_timer > 0.0:
                self.debris_timer -= dt
                for d in self.debris:
                    d[3] += 900.0 * dt          # 重力
                    d[0] += d[2] * dt
                    d[1] += d[3] * dt

    def hit(self):
        """被玩家攻擊一下；打碎時回傳 True。"""
        if self.kind != "breakable" or self.opened:
            return False
        self.hits_left -= 1
        self.shake_timer = BREAK_SHAKE_TIME
        if self.hits_left > 0:
            return False
        self.opened = True
        self.debris_timer = DEBRIS_TIME
        self.debris = [
            [random.uniform(self.rect.left, self.rect.right),
             random.uniform(self.rect.top, self.rect.bottom),
             random.uniform(-160, 160), random.uniform(-320, -60),
             random.choice((4, 6, 8))]
            for _ in range(18)
        ]
        return True

    def draw(self, screen, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if self.kind == "door":
            self._draw_door(screen, r)
        elif self.kind == "switch":
            self._draw_switch(screen, r)
        elif self.kind == "elevator":
            self._draw_elevator(screen, r)
        elif self.kind == "spike":
            self._draw_spikes(screen, r)
            return            # 尖刺不顯示 [E]
        elif self.kind == "breakable":
            self._draw_breakable(screen, r, camera_x, camera_y)
            return
        else:
            return
        if self.can_interact:
            draw_floating_prompt_box(
                screen,
                self.rect.centerx,
                self.rect.top - 10,
                camera_x,
                camera_y,
                "[E]",
                font,
                border_color=(255, 215, 90),
            )

    def _draw_door(self, screen, r):
        if self.opened:
            pygame.draw.rect(screen, INSIDE, r)
            pygame.draw.rect(screen, WOOD_DARK, r, 4)
            pygame.draw.rect(screen, OUTLINE, r, 2)
            return
        pygame.draw.rect(screen, WOOD, r)
        for x in range(r.x + 12, r.right - 4, 12):          # 直的木板縫
            pygame.draw.line(screen, WOOD_DARK, (x, r.y), (x, r.bottom - 1), 2)
        for y in (r.y + r.height // 6, r.bottom - r.height // 6 - 6):   # 兩條金色橫條
            pygame.draw.rect(screen, GOLD, (r.x, y, r.width, 6))
        pygame.draw.rect(screen, OUTLINE, r, 2)
        lock = pygame.Rect(0, 0, 10, 12)
        lock.center = r.center
        pygame.draw.rect(screen, GOLD_LIGHT, lock)
        pygame.draw.rect(screen, OUTLINE, lock, 1)
        pygame.draw.rect(screen, OUTLINE, (lock.centerx - 1, lock.centery - 2, 2, 5))

    def _draw_switch(self, screen, r):
        color = SWITCH_ON if self.is_on else SWITCH_OFF
        base = pygame.Rect(0, 0, 28, 10)
        base.midbottom = r.midbottom
        lean = 10 if self.is_on else -10                     # 關：拉桿向左，開：向右
        tip = (base.centerx + lean, base.top - 20)
        pygame.draw.line(screen, OUTLINE, (base.centerx, base.top), tip, 6)
        pygame.draw.line(screen, (170, 170, 184), (base.centerx, base.top), tip, 2)
        knob = pygame.Rect(0, 0, 10, 10)
        knob.center = tip
        pygame.draw.rect(screen, color, knob)
        pygame.draw.rect(screen, OUTLINE, knob, 2)
        pygame.draw.rect(screen, STONE, base)
        pygame.draw.rect(screen, color, (base.centerx - 3, base.y + 3, 6, 4))
        pygame.draw.rect(screen, OUTLINE, base, 2)

    def _draw_breakable(self, screen, r, camera_x, camera_y):
        """石牆＋磚縫；被打越多下裂痕越多；打碎後畫掉落的碎石。"""
        if not self.opened:
            if self.shake_timer > 0.0:
                r = r.move(random.choice((-2, 2)), 0)
            pygame.draw.rect(screen, STONE, r)
            for y in range(r.top + 16, r.bottom, 16):            # 橫磚縫
                pygame.draw.line(screen, OUTLINE, (r.left, y), (r.right - 1, y), 1)
            pygame.draw.rect(screen, OUTLINE, r, 2)
            taken = self.max_hits - self.hits_left
            for i in range(taken):                              # 每挨一下多一條裂痕
                x = r.left + (i + 1) * r.width // (self.max_hits + 1)
                pts = [(x, r.top + 4), (x - 6, r.centery - 10), (x + 4, r.centery + 8), (x - 3, r.bottom - 4)]
                pygame.draw.lines(screen, CRACK, False, pts, 2)
        elif self.debris_timer > 0.0:
            for x, y, _vx, _vy, size in self.debris:
                piece = pygame.Rect(int(x - camera_x), int(y - camera_y), size, size)
                pygame.draw.rect(screen, STONE, piece)
                pygame.draw.rect(screen, OUTLINE, piece, 1)

    def _draw_spikes(self, screen, r):
        """一排像素三角尖刺，底邊貼著矩形底部，每根寬 16。"""
        for x in range(r.left, r.right - 1, 16):
            w = min(16, r.right - x)
            tip = (x + w // 2, r.top)
            pygame.draw.polygon(screen, SPIKE_METAL, [(x, r.bottom), (x + w, r.bottom), tip])
            pygame.draw.line(screen, SPIKE_DARK, (x + w // 2, r.top + 3), (x + w - 1, r.bottom - 1), 2)
            pygame.draw.polygon(screen, OUTLINE, [(x, r.bottom), (x + w, r.bottom), tip], 1)

    def _draw_elevator(self, screen, r):
        """石框電梯門 + 中間一條門縫 + 上方 ▼ 燈（運轉中變亮）。"""
        pygame.draw.rect(screen, STONE, r)
        inner = r.inflate(-10, -18)
        inner.bottom = r.bottom
        pygame.draw.rect(screen, INSIDE, inner)
        pygame.draw.line(screen, STONE, (inner.centerx, inner.top), (inner.centerx, inner.bottom - 1), 2)
        pygame.draw.rect(screen, OUTLINE, inner, 2)
        pygame.draw.rect(screen, OUTLINE, r, 2)
        lamp = ELEVATOR_LIT if self.is_on else ELEVATOR_DIM
        cx, top = r.centerx, r.top + 3
        pygame.draw.polygon(screen, lamp, [(cx - 5, top), (cx + 5, top), (cx, top + 6)])

    def draw_debug(self, screen, camera_x, camera_y):
        color = ZONE_DEBUG_COLORS[self.kind]
        pygame.draw.rect(screen, color, self.rect.move(-camera_x, -camera_y), 2)
        if self.kind in ("door", "switch", "elevator"):
            pygame.draw.rect(
                screen, color, self.interaction_rect.move(-camera_x, -camera_y), 1
            )


class Lift:
    """
    Moving one-way platform from Tiled (collisions rect with lift=true):
    - rect: the same Rect object that sits in game_map.platforms (moving it moves the collision)
    - stops: platform-top y of every floor it stops at, in order (goes back and forth)
    """

    def __init__(self, rect, stops, speed=200.0, wait=1.5):
        self.rect = rect
        self.stops = list(stops)
        self.speed = float(speed)
        self.wait = float(wait)
        # 從最接近目前高度的那一站開始
        self.index = min(range(len(self.stops)), key=lambda i: abs(self.stops[i] - rect.top))
        self.y = float(self.stops[self.index])
        self.rect.top = round(self.y)
        self.direction = 1 if self.index < len(self.stops) - 1 else -1
        self.wait_timer = self.wait

    @property
    def moving(self):
        return self.wait_timer <= 0.0

    def update(self, dt):
        """移動一幀，回傳平台頂端這幀移動了幾 px（上負下正）。"""
        if self.wait_timer > 0.0:
            self.wait_timer -= dt
            return 0
        nxt = self.index + self.direction
        if not 0 <= nxt < len(self.stops):
            self.direction = -self.direction
            nxt = self.index + self.direction
        target = self.stops[nxt]
        step = self.speed * dt
        diff = target - self.y
        if abs(diff) <= step:
            self.y = float(target)
            self.index = nxt
            self.wait_timer = self.wait      # 到站，停一下
        else:
            self.y += step if diff > 0 else -step
        old_top = self.rect.top
        self.rect.top = round(self.y)
        return self.rect.top - old_top
