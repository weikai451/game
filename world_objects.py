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
        self.debris = []               # [x, y, vx, vy, size]
        self.pebbles = []              # 警告時從天花板掉的小碎石 [x, y, vy]

    @property
    def dangerous(self):
        return self.state == "fall"

    def update(self, dt):
        """回傳 'crash'（這幀砸到地板）或 None。"""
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
                self.debris = [
                    [random.uniform(self.rock.left, self.rock.right), float(self.rock.centery),
                     random.uniform(-140, 140), random.uniform(-360, -120), random.choice((4, 6, 8))]
                    for _ in range(10)
                ]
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
            r = self.rock.move(-camera_x, -camera_y)
            if self.state == "warn":
                r = r.move(random.choice((-2, 0, 2)), 0)
            pts = [(r.left + 6, r.top), (r.right - 4, r.top + 2), (r.right, r.centery),
                   (r.right - 6, r.bottom), (r.left + 3, r.bottom - 2), (r.left, r.centery - 4)]
            pygame.draw.polygon(screen, ROCK, pts)
            pygame.draw.line(screen, ROCK_DARK, (r.left + 8, r.centery), (r.centerx + 4, r.bottom - 6), 2)
            pygame.draw.polygon(screen, OUTLINE, pts, 2)
        for x, y, _vy in self.pebbles:
            pygame.draw.rect(screen, ROCK, (int(x - camera_x), int(y - camera_y), 3, 3))
        for x, y, _vx, _vy, size in self.debris:
            pygame.draw.rect(screen, ROCK_DARK, (int(x - camera_x), int(y - camera_y), size, size))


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
