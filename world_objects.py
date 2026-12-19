import pygame
from VFX import draw_floating_prompt_box

REWARD_SHOW_TIME = 1.2   # 打開後 "+N G" 顯示幾秒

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
    """

    def __init__(self, chest_id, coins, rect, opened=False):
        self.chest_id = chest_id
        self.coins = int(coins)
        self.rect = pygame.Rect(rect)
        self.interaction_rect = self.rect.inflate(48, 24)
        self.opened = bool(opened)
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
        self.can_interact = not self.opened and bool(
            self.interaction_rect.colliderect(player_rect)
        )

    def draw(self, screen, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if self.opened:
            self._draw_open(screen, r)
        else:
            self._draw_closed(screen, r)

        if self.reward_timer > 0.0:
            text = f"+{self.coins} G"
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
}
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
        self.interaction_rect = self.rect.inflate(48, 24)
        self.opened = bool(opened)        # 門：已打開
        self.is_on = False                # 開關：旗標已經是 True
        self.can_interact = False
        self.wall_rect = None             # 目前放在 game_map.collisions 裡的牆，沒有就是 None

    def blocks(self, flags):
        """這個 zone 現在要不要擋路。"""
        if self.kind == "dark_wall":
            return not flags.get(self.requires, False)
        return self.kind == "door" and not self.opened

    def update(self, player_rect, flags):
        near = bool(self.interaction_rect.colliderect(player_rect))
        if self.kind == "door":
            self.can_interact = near and not self.opened
        elif self.kind == "switch":
            self.is_on = bool(flags.get(self.flag, False))
            self.can_interact = near and not self.is_on

    def draw(self, screen, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if self.kind == "door":
            self._draw_door(screen, r)
        elif self.kind == "switch":
            self._draw_switch(screen, r)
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

    def draw_debug(self, screen, camera_x, camera_y):
        color = ZONE_DEBUG_COLORS[self.kind]
        pygame.draw.rect(screen, color, self.rect.move(-camera_x, -camera_y), 2)
        if self.kind in ("door", "switch"):
            pygame.draw.rect(
                screen, color, self.interaction_rect.move(-camera_x, -camera_y), 1
            )
