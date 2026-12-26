import math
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
    "crystal": (90, 230, 255),      # 水晶礦：青色框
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
        self.max_hits = data.get("hits", 3)    # 可破壞牆 / 水晶礦要打幾下
        self.coins = data.get("coins", 6)      # 水晶礦打碎掉幾枚金幣
        self.hits_left = self.max_hits
        self.locked = False                # 可破壞牆：True＝現在還打不壞（教學關最後的牆）
        self.shake_timer = 0.0
        self.debris = []                   # 碎石 [x, y, vx, vy, size]
        self.debris_timer = 0.0
        self.interaction_rect = self.rect.inflate(48, 24)
        self.opened = bool(opened)        # 門：已打開
        self.open_k = 1.0                 # 門打開的程度 0～1（開門演出時由 throne_room.py 推進）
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
            self.shake_timer = max(0.0, self.shake_timer - dt)
        elif self.kind == "switch":
            self.is_on = bool(flags.get(self.flag, False))
            self.can_interact = near and not self.is_on
        elif self.kind == "elevator":
            self.is_on = bool(flags.get(self.requires, False))
            self.can_interact = near
        elif self.kind in ("breakable", "crystal"):
            self.shake_timer = max(0.0, self.shake_timer - dt)
            if self.debris_timer > 0.0:
                self.debris_timer -= dt
                for d in self.debris:
                    d[3] += 900.0 * dt          # 重力
                    d[0] += d[2] * dt
                    d[1] += d[3] * dt

    def hit(self):
        """被玩家攻擊一下；打碎時回傳 True。"""
        if self.kind not in ("breakable", "crystal") or self.opened:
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
        elif self.kind == "crystal":
            self._draw_crystal(screen, r, camera_x, camera_y)
            return
        else:
            return
        self.draw_prompt(screen, camera_x, camera_y, font)

    def draw_prompt(self, screen, camera_x, camera_y, font):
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
        """兩扇對開的木門；open_k 越大門扇越往兩邊收，露出後面的黑暗。"""
        if self.shake_timer > 0.0:                          # 沒鑰匙硬推：晃一下
            r = r.move(random.choice((-2, 2)), 0)
        k = self.open_k if self.opened else 0.0
        if k > 0.0:
            pygame.draw.rect(screen, INSIDE, r)
        half = r.width // 2
        leaf_w = max(12, round(half * (1.0 - 0.75 * k)))
        for leaf in (pygame.Rect(r.x, r.y, leaf_w, r.height),
                     pygame.Rect(r.right - leaf_w, r.y, leaf_w, r.height)):
            pygame.draw.rect(screen, WOOD_DARK if k >= 1.0 else WOOD, leaf)
            for i in range(1, 4):                           # 直的木板縫
                x = leaf.x + leaf.width * i // 4
                pygame.draw.line(screen, WOOD_DARK, (x, r.y), (x, r.bottom - 1), 2 if k < 0.5 else 1)
            for y in (r.y + r.height // 6, r.bottom - r.height // 6 - 6):   # 兩條金色橫條
                pygame.draw.rect(screen, GOLD, (leaf.x, y, leaf.width, 6))
            pygame.draw.rect(screen, OUTLINE, leaf, 2)
        pygame.draw.rect(screen, OUTLINE, r, 2)
        if self.opened:                                     # 鎖已經掉了
            return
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

    def _draw_crystal(self, screen, r, camera_x, camera_y):
        """水晶礦：幾根發光的水晶柱；被打會搖、出現裂痕，打碎後碎片落下。"""
        if not self.opened:
            if self.shake_timer > 0.0:
                r = r.move(random.choice((-2, 2)), 0)
            base = r.bottom
            for fx, fh, fw in ((0.2, 0.6, 0.35), (0.5, 1.0, 0.42), (0.8, 0.7, 0.35)):
                cx = r.x + int(r.width * fx)
                w = max(4, int(r.width * fw / 2))
                top = base - int(r.height * fh)
                pts = [(cx - w, base), (cx - w, top + w), (cx, top), (cx + w, top + w), (cx + w, base)]
                pygame.draw.polygon(screen, CRYSTAL, pts)
                pygame.draw.line(screen, CRYSTAL_LIGHT, (cx - w + 2, base - 2), (cx - w + 2, top + w), 1)
                pygame.draw.polygon(screen, CRYSTAL_DARK, pts, 1)
            taken = self.max_hits - self.hits_left
            for i in range(taken):
                x = r.left + (i + 1) * r.width // (self.max_hits + 1)
                pygame.draw.lines(screen, OUTLINE, False, [(x, r.top + 6), (x - 3, r.centery), (x + 2, r.bottom - 4)], 1)
        elif self.debris_timer > 0.0:
            for x, y, _vx, _vy, size in self.debris:
                pygame.draw.rect(screen, CRYSTAL, (int(x - camera_x), int(y - camera_y), size, size))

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
        color = ZONE_DEBUG_COLORS.get(self.kind, (255, 255, 255))   # 新種類忘了加顏色也不會當掉，用白框
        pygame.draw.rect(screen, color, self.rect.move(-camera_x, -camera_y), 2)
        if self.kind in ("door", "switch", "elevator"):
            pygame.draw.rect(
                screen, color, self.interaction_rect.move(-camera_x, -camera_y), 1
            )


CRUMBLE_WOOD = (128, 92, 58)
CRUMBLE_DARK = (80, 56, 36)


class CrumblePlatform:
    """
    zones 的 zone=crumble：單向平台。玩家站上去 crumble_time 秒後碎掉，
    respawn_time 秒後長回來（玩家擋在那裡就等他離開）。
    rect 會放進 game_map.platforms；碎掉時由 Main 拿掉、長回來再放回去。
    """

    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.crumble_time = data.get("crumble_time", 0.5)
        self.respawn_time = data.get("respawn_time", 3.0)
        self.state = "solid"          # solid / shaking / broken
        self.timer = 0.0
        self.debris = []              # [x, y, vx, vy, size]

    def update(self, dt, player_rect, on_ground):
        """回傳 'shake'（開始搖）、'broke'（碎了）、'back'（長回來）或 None。"""
        if self.debris:
            for d in self.debris:
                d[3] += 900.0 * dt
                d[0] += d[2] * dt
                d[1] += d[3] * dt
            self.debris = [d for d in self.debris if d[1] < self.rect.bottom + 400]
        if self.state == "solid":
            standing = (
                on_ground
                and abs(player_rect.bottom - self.rect.top) <= 2
                and player_rect.right > self.rect.left
                and player_rect.left < self.rect.right
            )
            if standing:
                self.state = "shaking"
                self.timer = self.crumble_time
                return "shake"
        elif self.state == "shaking":
            self.timer -= dt
            if self.timer <= 0.0:
                self.state = "broken"
                self.timer = self.respawn_time
                self.debris = [
                    [random.uniform(self.rect.left, self.rect.right), float(self.rect.top),
                     random.uniform(-60, 60), random.uniform(-120, 0), random.choice((4, 6, 8))]
                    for _ in range(max(6, self.rect.width // 12))
                ]
                return "broke"
        else:
            self.timer -= dt
            if self.timer <= 0.0 and not self.rect.colliderect(player_rect):
                self.state = "solid"
                return "back"
        return None

    def draw(self, screen, camera_x, camera_y):
        for x, y, _vx, _vy, size in self.debris:
            pygame.draw.rect(screen, CRUMBLE_WOOD, (int(x - camera_x), int(y - camera_y), size, size))
        r = self.rect.move(-camera_x, -camera_y)
        if self.state == "broken":
            for x in range(r.left, r.right, 12):          # 淡淡的虛線：之後會長回來
                pygame.draw.line(screen, CRUMBLE_DARK, (x, r.top), (min(x + 5, r.right), r.top), 1)
            return
        if self.state == "shaking":
            r = r.move(random.choice((-2, 0, 2)), random.choice((0, 1)))
        pygame.draw.rect(screen, CRUMBLE_WOOD, r)
        for x in range(r.left + 16, r.right, 16):          # 木板縫
            pygame.draw.line(screen, CRUMBLE_DARK, (x, r.top), (x, r.bottom - 1), 1)
        if self.state == "shaking":                         # 搖晃時出現裂痕
            for x in range(r.left + 8, r.right - 4, 24):
                pygame.draw.lines(screen, OUTLINE, False, [(x, r.top), (x + 4, r.centery), (x - 2, r.bottom - 1)], 1)
        pygame.draw.rect(screen, OUTLINE, r, 1)


PENDULUM_ROD = (64, 60, 72)


class Pendulum:
    """
    zones 的 zone=pendulum：矩形就是擺錘掃過的範圍。
    吊點在矩形上緣中央，擺長＝矩形高，左右擺幅＝矩形寬（最多 80 度）。
    """

    BLADE_R = 18

    def __init__(self, data):
        r = pygame.Rect(data["rect"])
        self.rect = r
        self.pivot = (r.centerx, r.top)
        self.length = max(24, r.height - self.BLADE_R)
        reach = max(0.0, r.width / 2 - self.BLADE_R)
        self.max_angle = min(math.asin(min(1.0, reach / self.length)), math.radians(80))
        self.period = data.get("swing_time", 2.0)
        self.damage = data.get("damage", 10)
        self.t = data.get("offset", 0.0)
        self.hit_rect = pygame.Rect(0, 0, self.BLADE_R * 2 - 6, self.BLADE_R * 2 - 6)
        self._place()

    def _place(self):
        phase = 2.0 * math.pi * self.t / self.period
        self.angle = self.max_angle * math.sin(phase)
        self.swing_dir = 1 if math.cos(phase) >= 0 else -1     # 現在往右(1)還是往左(-1)擺
        self.blade = (
            self.pivot[0] + self.length * math.sin(self.angle),
            self.pivot[1] + self.length * math.cos(self.angle),
        )
        self.hit_rect.center = (round(self.blade[0]), round(self.blade[1]))

    def update(self, dt):
        self.t += dt
        self._place()

    def draw(self, screen, camera_x, camera_y):
        px, py = self.pivot[0] - camera_x, self.pivot[1] - camera_y
        bx, by = round(self.blade[0] - camera_x), round(self.blade[1] - camera_y)
        pygame.draw.line(screen, OUTLINE, (px, py), (bx, by), 5)
        pygame.draw.line(screen, PENDULUM_ROD, (px, py), (bx, by), 3)
        pygame.draw.circle(screen, OUTLINE, (px, py), 5)
        for i in range(8):                                   # 刀刃上的尖齒
            a = i * math.pi / 4 + self.angle
            tip = (bx + math.cos(a) * (self.BLADE_R + 6), by + math.sin(a) * (self.BLADE_R + 6))
            side1 = (bx + math.cos(a - 0.3) * self.BLADE_R, by + math.sin(a - 0.3) * self.BLADE_R)
            side2 = (bx + math.cos(a + 0.3) * self.BLADE_R, by + math.sin(a + 0.3) * self.BLADE_R)
            pygame.draw.polygon(screen, SPIKE_METAL, [tip, side1, side2])
        pygame.draw.circle(screen, SPIKE_METAL, (bx, by), self.BLADE_R)
        pygame.draw.circle(screen, SPIKE_DARK, (bx, by), self.BLADE_R - 7)
        pygame.draw.circle(screen, OUTLINE, (bx, by), self.BLADE_R, 2)


ROCK = (112, 104, 118)
ROCK_DARK = (70, 64, 78)
# 落石 style=chandelier（吊燈）的顏色
CHANDELIER_GOLD = (214, 170, 70)
CHANDELIER_GOLD_DARK = (140, 100, 40)
CHANDELIER_CHAIN = (90, 80, 70)
CHANDELIER_GLASS = (200, 225, 240)
CHANDELIER_CANDLE = (235, 225, 200)
CHANDELIER_FLAME = (255, 170, 60)


class Rockfall:
    """
    zones 的 zone=rockfall：矩形上緣＝落石出現的天花板，下緣＝砸到的地板。
    警告（搖晃＋地上影子）→ 掉落 → 砸碎 → 等 interval 秒 → 再一顆。
    """

    WARN_TIME = 0.6
    GRAVITY = 1500.0

    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        size = max(16, min(40, self.rect.width))
        self.rock = pygame.Rect(0, 0, size, size)
        self.interval = data.get("interval", 2.0)
        self.damage = data.get("damage", 10)
        self.timer = max(0.0, data.get("offset", 0.0))   # 第一顆前等多久
        self.state = "wait"            # wait / warn / fall
        self.y = 0.0
        self.vy = 0.0
        self.debris = []               # [x, y, vx, vy, size, color]
        self.pebbles = []              # 警告時從天花板掉的小碎石 [x, y, vy]
        self.style = data.get("style", "")   # "chandelier"＝畫成吊燈（判定、時間都一樣）
        self.t = random.uniform(0, 6.3)

    @property
    def dangerous(self):
        return self.state == "fall"

    def _chandelier_hanging(self):
        """吊燈掛在天花板上嗎：預警中、或等下一盞時（上一盞的碎片清掉之後才掛回去）。"""
        return self.state == "warn" or (self.state == "wait" and not self.debris)

    def _crash_debris(self):
        if self.style == "chandelier":       # 吊燈：玻璃碎片、金屬、火星
            colors = (CHANDELIER_GLASS, CHANDELIER_GLASS, CHANDELIER_GOLD, CHANDELIER_FLAME)
            n = 16
        else:
            colors = (ROCK_DARK,)
            n = 10
        return [[random.uniform(self.rock.left, self.rock.right), float(self.rock.centery),
                 random.uniform(-160, 160), random.uniform(-380, -120),
                 random.choice((3, 4, 6)) if self.style else random.choice((4, 6, 8)),
                 random.choice(colors)] for _ in range(n)]

    def _draw_chandelier(self, screen, cx, top, shaking):
        """吊燈：金色骨架、三根蠟燭（火焰會閃）、垂下的水晶。cx, top＝螢幕座標的中央、上緣。"""
        w = max(40, int(self.rock.width * 1.6))
        h = int(self.rock.height * 1.0)
        if shaking:
            cx += random.choice((-2, 0, 2))
        sway = int(round(math.sin(self.t * 1.6) * 2))
        cx += sway
        # 主體：上面一個圓環、下面一個托盤
        pygame.draw.line(screen, CHANDELIER_GOLD_DARK, (cx, top), (cx, top + h // 2), 3)
        bar = pygame.Rect(0, 0, w, 6)
        bar.midtop = (cx, top + h // 2)
        pygame.draw.ellipse(screen, CHANDELIER_GOLD, bar)
        pygame.draw.ellipse(screen, OUTLINE, bar, 1)
        bowl = pygame.Rect(0, 0, w // 2, 8)
        bowl.midtop = (cx, bar.bottom - 2)
        pygame.draw.ellipse(screen, CHANDELIER_GOLD_DARK, bowl)
        # 水晶垂飾
        for i in range(5):
            x = bar.left + 4 + i * (w - 8) // 4
            pygame.draw.line(screen, CHANDELIER_GLASS, (x, bar.bottom), (x, bar.bottom + 4 + (i % 2) * 3), 1)
        # 蠟燭和火焰
        for x in (bar.left + 4, cx, bar.right - 4):
            pygame.draw.rect(screen, CHANDELIER_CANDLE, (x - 2, bar.top - 7, 4, 7))
            flick = random.randint(0, 2) if shaking else int(1 + math.sin(self.t * 9 + x) * 1)
            flame = pygame.Rect(0, 0, 4, 5 + flick)
            flame.midbottom = (x, bar.top - 7)
            pygame.draw.ellipse(screen, CHANDELIER_FLAME, flame)
            screen.fill((255, 245, 200), (x - 1, flame.bottom - 3, 2, 2))

    def update(self, dt):
        """回傳 'crash'（這幀砸到地板）或 None。"""
        self.t += dt
        for d in self.debris:
            d[3] += self.GRAVITY * dt
            d[0] += d[2] * dt
            d[1] = min(d[1] + d[3] * dt, self.rect.bottom - d[4])
        self.debris = [d for d in self.debris if d[3] < 1400]   # 落地後一陣子就消失
        for p in self.pebbles:
            p[2] += self.GRAVITY * dt
            p[1] += p[2] * dt
        self.pebbles = [p for p in self.pebbles if p[1] < self.rect.bottom]

        if self.state == "wait":
            self.timer -= dt
            if self.timer <= 0.0:
                self.state = "warn"
                self.timer = self.WARN_TIME
                self.rock.midtop = (self.rect.centerx, self.rect.top)
                self.y = float(self.rock.top)
                self.vy = 0.0
        elif self.state == "warn":
            self.timer -= dt
            if random.random() < 0.3:
                self.pebbles.append([random.uniform(self.rock.left, self.rock.right), float(self.rock.bottom), 0.0])
            if self.timer <= 0.0:
                self.state = "fall"
        else:
            self.vy += self.GRAVITY * dt
            self.y += self.vy * dt
            self.rock.top = round(self.y)
            if self.rock.bottom >= self.rect.bottom:
                self.rock.bottom = self.rect.bottom
                self.state = "wait"
                self.timer = self.interval
                self.debris = self._crash_debris()
                return "crash"
        return None

    def draw(self, screen, camera_x, camera_y):
        if self.state in ("warn", "fall"):
            # 地上的影子：石頭越近越大
            near = (self.rock.bottom - self.rect.top) / max(1, self.rect.height)
            w = int(self.rock.width * (0.6 + 0.6 * near))
            shadow = pygame.Rect(0, 0, w, 6)
            shadow.midbottom = (self.rect.centerx - camera_x, self.rect.bottom - camera_y)
            pygame.draw.ellipse(screen, OUTLINE, shadow)
        if self.style == "chandelier":
            # 吊燈：等待時也掛在天花板上（下一盞），掉下來時鍊子斷在上面
            cx = self.rect.centerx - camera_x
            chain_top = max(0, self.rect.top - 120) - camera_y
            if self._chandelier_hanging():
                top = self.rect.top - camera_y
                pygame.draw.line(screen, CHANDELIER_CHAIN, (cx, chain_top), (cx, top), 2)
                self._draw_chandelier(screen, cx, top, self.state == "warn")
            elif self.state == "wait":           # 剛砸碎：碎片還在地上，上面只剩斷掉的鍊子
                pygame.draw.line(screen, CHANDELIER_CHAIN, (cx, chain_top), (cx, self.rect.top - camera_y - 30), 2)
            else:
                pygame.draw.line(screen, CHANDELIER_CHAIN, (cx, chain_top),
                                 (cx + int(math.sin(self.t * 8) * 3), self.rect.top - camera_y - 6), 2)
                self._draw_chandelier(screen, cx, self.rock.top - camera_y, False)
        elif self.state in ("warn", "fall"):
            r = self.rock.move(-camera_x, -camera_y)
            if self.state == "warn":
                r = r.move(random.choice((-2, 0, 2)), 0)
            pts = [(r.left + 6, r.top), (r.right - 4, r.top + 2), (r.right, r.centery),
                   (r.right - 6, r.bottom), (r.left + 3, r.bottom - 2), (r.left, r.centery - 4)]
            pygame.draw.polygon(screen, ROCK, pts)
            pygame.draw.line(screen, ROCK_DARK, (r.left + 8, r.centery), (r.centerx + 4, r.bottom - 6), 2)
            pygame.draw.polygon(screen, OUTLINE, pts, 2)
        pebble = CHANDELIER_FLAME if self.style == "chandelier" else ROCK    # 吊燈預警：滴下燭蠟火星
        for x, y, _vy in self.pebbles:
            pygame.draw.rect(screen, pebble, (int(x - camera_x), int(y - camera_y), 2 if self.style else 3, 3))
        for x, y, _vx, _vy, size, color in self.debris:
            pygame.draw.rect(screen, color, (int(x - camera_x), int(y - camera_y), size, size))

    def flame_points(self):
        """吊燈火焰的世界座標（給 throne.py 畫光暈）；不是吊燈回傳空 list。"""
        if self.style != "chandelier":
            return []
        if self.state == "fall":
            top = self.rock.top
        elif self._chandelier_hanging():
            top = self.rect.top
        else:
            return []
        w = max(40, int(self.rock.width * 1.6))
        y = top + int(self.rock.height) // 2 - 10
        cx = self.rect.centerx
        return [(cx - w // 2 + 4, y), (cx, y), (cx + w // 2 - 4, y)]


GATE_IRON = (74, 76, 92)
GATE_TIP = (150, 154, 170)


class AmbushRoom:
    """
    zones 的 zone=ambush：玩家走進矩形 → 左右兩邊落下鐵柵欄、伏擊小怪出現；
    全部打倒才打開，之後不再觸發。
    """

    GATE_W = 16
    TRIGGER_MARGIN = 64      # 玩家中心離左右邊至少這麼遠才觸發（柵欄不會壓到人）

    def __init__(self, data, zone_key, cleared=False):
        r = pygame.Rect(data["rect"])
        self.rect = r
        self.zone_key = zone_key
        self.state = "cleared" if cleared else "idle"   # idle / active / cleared
        self.gates = [
            pygame.Rect(r.left, r.top, self.GATE_W, r.height),
            pygame.Rect(r.right - self.GATE_W, r.top, self.GATE_W, r.height),
        ]
        self.mobs = []
        self.drop = 0.0          # 柵欄落下動畫 0→1

    def should_trigger(self, player_rect):
        inner = self.rect.inflate(-2 * self.TRIGGER_MARGIN, 0)
        return self.state == "idle" and inner.collidepoint(player_rect.center)

    def update(self, dt):
        if self.state == "active":
            self.drop = min(1.0, self.drop + dt * 4.0)
        else:
            self.drop = 0.0

    def draw(self, screen, camera_x, camera_y):
        if self.state != "active":
            return
        for g in self.gates:
            r = g.move(-camera_x, -camera_y)
            h = max(8, int(r.height * self.drop))
            pygame.draw.rect(screen, GATE_IRON, (r.x, r.y, r.width, 8))          # 上面的橫樑
            for x in range(r.x + 2, r.right - 1, 6):                             # 直的鐵條
                pygame.draw.line(screen, GATE_IRON, (x, r.y), (x, r.y + h), 3)
                pygame.draw.polygon(screen, GATE_TIP, [(x - 2, r.y + h - 4), (x + 2, r.y + h - 4), (x, r.y + h + 2)])
            pygame.draw.rect(screen, OUTLINE, (r.x, r.y, r.width, h), 1)


TORCH_IRON = (60, 58, 70)
TORCH_WOOD = (110, 72, 40)
FLAME_OUT = (255, 120, 30)
FLAME_MID = (255, 190, 60)
FLAME_CORE = (255, 245, 190)


class Torch:
    """zones 的 zone=torch：牆上的火把，按 [E] 點亮；點亮後一直亮著、照開地下室的黑暗。"""

    def __init__(self, data, zone_key, lit=False):
        self.rect = pygame.Rect(data["rect"])
        self.zone_key = zone_key
        self.radius = data.get("radius", 160.0)
        self.flag = data.get("flag", "")
        self.lit = bool(lit)
        self.interaction_rect = self.rect.inflate(56, 48)
        self.can_interact = False
        self.t = random.uniform(0.0, 6.0)      # 每支火把跳動不同步

    def update(self, dt, player_rect):
        self.t += dt
        self.can_interact = (not self.lit) and self.interaction_rect.colliderect(player_rect)

    def draw(self, screen, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        cx = r.centerx
        # 木柄 + 鐵架
        pygame.draw.rect(screen, TORCH_WOOD, (cx - 3, r.centery - 2, 6, r.bottom - r.centery + 2))
        pygame.draw.rect(screen, TORCH_IRON, (cx - 8, r.centery - 4, 16, 6))
        pygame.draw.rect(screen, OUTLINE, (cx - 8, r.centery - 4, 16, 6), 1)
        top = r.centery - 4
        if self.lit:
            # 三層火焰，跟著時間跳動
            sway = math.sin(self.t * 9.0) * 2
            h = 16 + math.sin(self.t * 13.0) * 3
            for col, scale in ((FLAME_OUT, 1.0), (FLAME_MID, 0.7), (FLAME_CORE, 0.4)):
                w = 9 * scale
                pts = [(cx - w, top), (cx + w, top), (cx + sway * scale, top - h * scale)]
                pygame.draw.polygon(screen, col, pts)
        else:
            # 熄滅：一縷煙
            for i in range(3):
                y = top - 4 - ((self.t * 18 + i * 7) % 20)
                x = cx + math.sin(self.t * 2 + i) * 3
                pygame.draw.circle(screen, (90, 90, 100), (int(x), int(y)), 2)
        if self.can_interact:
            draw_floating_prompt_box(
                screen, self.rect.centerx, self.rect.top - 14, camera_x, camera_y,
                "[E]", font, border_color=(255, 160, 60),
            )


MUSHROOM_STEM = (210, 200, 180)
MUSHROOM_CAP = (70, 200, 190)
MUSHROOM_CAP_DARK = (30, 120, 120)
MUSHROOM_SPOT = (200, 255, 245)


class BouncePad:
    """zones 的 zone=bounce：發光蘑菇。單向平台，站上去就往上彈（power＝彈起速度 px/s）。
    有填 text 的蘑菇，玩家在附近的地上時，上方會浮出提示框（例如教玩家按空白跳上去）。"""

    HINT_RANGE_X = 220      # 玩家離蘑菇左右多近時顯示提示
    HINT_RANGE_Y = 120      # 上下多近

    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.power = data.get("power", 950.0)
        self.text = str(data.get("text") or "").strip()
        self.squash = 0.0
        self.t = random.uniform(0.0, 6.0)
        self.show_hint = False

    def update(self, dt, player_rect=None, player_on_ground=True):
        self.t += dt
        self.squash = max(0.0, self.squash - dt)
        self.show_hint = bool(
            self.text
            and player_rect is not None
            and player_on_ground
            and abs(player_rect.centerx - self.rect.centerx) <= self.HINT_RANGE_X
            and abs(player_rect.bottom - self.rect.bottom) <= self.HINT_RANGE_Y
        )

    def draw_hint(self, screen, camera_x, camera_y, font):
        """提示框：在黑暗之後畫，地下室也看得清楚。"""
        if self.show_hint:
            draw_floating_prompt_box(
                screen, self.rect.centerx, self.rect.top - 10, camera_x, camera_y,
                self.text, font, border_color=MUSHROOM_CAP,
            )

    def draw(self, screen, camera_x, camera_y):
        r = self.rect.move(-camera_x, -camera_y)
        k = self.squash / 0.25                      # 剛彈完會被壓扁一下
        cap_h = max(6, int(r.height * (0.75 - 0.3 * k)))
        cap = pygame.Rect(r.x - int(4 * k), r.bottom - cap_h - 6, r.width + int(8 * k), cap_h)
        pygame.draw.rect(screen, MUSHROOM_STEM, (r.centerx - 6, r.bottom - 8, 12, 8))
        pygame.draw.ellipse(screen, MUSHROOM_CAP, cap)
        pygame.draw.ellipse(screen, MUSHROOM_CAP_DARK, cap, 2)
        glow = 0.5 + 0.5 * math.sin(self.t * 3.0)
        spot = tuple(int(c * (0.7 + 0.3 * glow)) for c in MUSHROOM_SPOT)
        for fx in (0.25, 0.5, 0.75):
            pygame.draw.circle(screen, spot, (cap.x + int(cap.width * fx), cap.y + cap.height // 2), 3)
        pygame.draw.ellipse(screen, OUTLINE, cap, 1)


WATER_COLOR = (40, 110, 200, 120)
WATER_TOP = (150, 210, 255)
POISON_COLOR = (70, 170, 40, 140)
POISON_TOP = (170, 255, 110)


class Liquid:
    """zones 的 zone=water / poison：矩形上緣＝水面。泡進去移動變慢；毒沼還會持續扣血。"""

    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.kind = data["zone"]
        self.damage = data.get("damage", 5)
        self.t = random.uniform(0.0, 6.0)
        self.bubbles = []                      # 毒沼泡泡 [x, y, size]
        self._surf = None

    def update(self, dt):
        self.t += dt
        if self.kind == "poison":
            if random.random() < dt * 3.0:
                self.bubbles.append([random.uniform(self.rect.left + 6, self.rect.right - 6),
                                     float(self.rect.bottom - 4), random.choice((2, 3, 4))])
            for b in self.bubbles:
                b[1] -= 30 * dt
            self.bubbles = [b for b in self.bubbles if b[1] > self.rect.top + 2]

    def draw(self, screen, camera_x, camera_y):
        r = self.rect.move(-camera_x, -camera_y)
        if self._surf is None or self._surf.get_size() != r.size:
            self._surf = pygame.Surface(r.size, pygame.SRCALPHA)
        self._surf.fill(WATER_COLOR if self.kind == "water" else POISON_COLOR)
        screen.blit(self._surf, r.topleft)
        top_col = WATER_TOP if self.kind == "water" else POISON_TOP
        pts = [(x, r.top + 2 + math.sin(self.t * 3.0 + x * 0.08) * 2) for x in range(r.left, r.right + 1, 8)]
        if len(pts) >= 2:
            pygame.draw.lines(screen, top_col, False, pts, 2)
        for x, y, size in self.bubbles:
            pygame.draw.circle(screen, top_col, (int(x - camera_x), int(y - camera_y)), size, 1)


BRIDGE_COLOR = (150, 220, 255)
BRIDGE_EDGE = (220, 245, 255)


class LightBridge:
    """
    zones 的 zone=light_bridge：只有被光照到（手電筒、點亮的火把）才出現、踩得到的單向平台。
    rect 在 solid 時才放進 game_map.platforms（由 Main 處理）。
    """

    FADE_SPEED = 6.0

    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.alpha = 0.0
        self.solid = False
        self.t = random.uniform(0.0, 6.0)
        self._surf = None

    @property
    def state(self):
        """給小地圖用：看不到時當成 broken，不畫。"""
        return "solid" if self.solid else "broken"

    def update(self, dt, lit):
        """回傳 'on'（變成踩得到）、'off'（消失）或 None。"""
        self.t += dt
        target = 1.0 if lit else 0.0
        step = self.FADE_SPEED * dt
        self.alpha = min(target, self.alpha + step) if self.alpha < target else max(target, self.alpha - step)
        was = self.solid
        self.solid = self.alpha > 0.5
        if self.solid and not was:
            return "on"
        if was and not self.solid:
            return "off"
        return None

    def draw(self, screen, camera_x, camera_y):
        if self.alpha <= 0.02:
            return
        r = self.rect.move(-camera_x, -camera_y)
        if self._surf is None or self._surf.get_size() != r.size:
            self._surf = pygame.Surface(r.size, pygame.SRCALPHA)
        shimmer = 0.8 + 0.2 * math.sin(self.t * 5.0)
        a = int(200 * self.alpha * shimmer)
        self._surf.fill((*BRIDGE_COLOR, a // 2))
        pygame.draw.rect(self._surf, (*BRIDGE_EDGE, a), self._surf.get_rect(), 2)
        for x in range(6, r.width - 4, 14):                 # 一格一格的光磚
            pygame.draw.line(self._surf, (*BRIDGE_EDGE, a // 2), (x, 2), (x, r.height - 3), 1)
        screen.blit(self._surf, r.topleft)


CRYSTAL = (110, 230, 255)
CRYSTAL_DARK = (40, 120, 170)
CRYSTAL_LIGHT = (220, 250, 255)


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


SIGN_WOOD = (128, 92, 58)
SIGN_DARK = (80, 56, 36)


class Sign:
    """zones 的 zone=sign：木頭告示牌，玩家走近就在上面顯示 text。"""

    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.text = data.get("text", "")
        self.near = False

    def update(self, player_rect):
        self.near = self.rect.inflate(160, 80).colliderect(player_rect)

    def draw(self, screen, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        pygame.draw.rect(screen, SIGN_DARK, (r.centerx - 2, r.top + 12, 4, r.height - 12))   # 柱子
        board = pygame.Rect(r.x, r.y, r.width, 18)
        pygame.draw.rect(screen, SIGN_WOOD, board)                                          # 板子
        pygame.draw.rect(screen, SIGN_DARK, board, 1)
        if self.near and self.text:
            draw_floating_prompt_box(screen, self.rect.centerx, self.rect.top - 8,
                                     camera_x, camera_y, self.text, font)
