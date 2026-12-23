import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from audio_manager import get_audio

# =====================================================================
# 商店設定（價錢 / 上限 / 數值 / 音效）：要平衡遊戲時改這裡就好
# =====================================================================
FLASK_REFILL_PRICE = 10     # 血瓶補充：回滿 flasks
MAX_FLASK_PRICE = 25        # 血瓶上限 +1（max_flasks += 1、flasks += 1）
MAX_FLASK_LIMIT = 2         #   最多買幾次
MAX_HP_PRICE = 35           # 最大血量 +MAX_HP_BONUS 並補滿
MAX_HP_LIMIT = 3            #   最多買幾次
MAX_HP_BONUS = 10           #   每次增加多少最大血量

# 只使用 audio_manager.SFX_CONFIG 裡已有的音效名稱
SFX_BUY_OK = "checkpoint_heal"
SFX_BUY_FAIL = "block"
SFX_MOVE = "prompt_pop"

MESSAGE_DURATION = 1.6      # 紅字 / 綠字提示顯示秒數

# 商品清單：id 也是 Game.shop_purchases 的 key；limit=None 代表不限次數
ITEMS = [
    {"id": "flask_refill", "name": "Flask Refill", "price": FLASK_REFILL_PRICE, "limit": None},
    {"id": "max_flask", "name": "Flask Capacity +1", "price": MAX_FLASK_PRICE, "limit": MAX_FLASK_LIMIT},
    {"id": "max_hp", "name": f"Max HP +{MAX_HP_BONUS}", "price": MAX_HP_PRICE, "limit": MAX_HP_LIMIT},
]


def apply_item_effect(player, item_id):
    """Apply one purchased item's effect to the player."""
    if item_id == "flask_refill":
        player.flasks = player.max_flasks
    elif item_id == "max_flask":
        player.max_flasks += 1
        player.flasks = min(player.max_flasks, player.flasks + 1)
    elif item_id == "max_hp":
        player.max_hp += MAX_HP_BONUS
        player.player_hp = player.max_hp


def apply_saved_upgrades(player, purchases):
    """
    Re-apply permanent upgrades from the purchase record to a freshly created Player
    (used by CONTINUE, which builds a new Player object). Refills HP & flasks.
    """
    purchases = purchases or {}
    player.max_flasks += int(purchases.get("max_flask", 0))
    player.max_hp += int(purchases.get("max_hp", 0)) * MAX_HP_BONUS
    player.flasks = player.max_flasks
    player.player_hp = player.max_hp


def _draw_coin_icon(screen, x, y):
    """14x14 pixel gold coin (same look as the HUD coin)."""
    center = (x + 7, y + 7)
    pygame.draw.circle(screen, (70, 45, 10), center, 7)
    pygame.draw.circle(screen, (240, 190, 50), center, 6)
    pygame.draw.circle(screen, (255, 225, 110), center, 4)
    pygame.draw.rect(screen, (200, 145, 30), (x + 6, y + 4, 2, 6))
    pygame.draw.rect(screen, (255, 250, 220), (x + 3, y + 3, 2, 2))


class Shop:
    """
    Merchant shop overlay:
    - open(player, purchases) shows the menu; the game world should pause while `active`.
    - W/S or Up/Down select, E/Enter/Space buy, Esc close; mouse hover selects, left click buys.
    - Failed purchases (sold out / flasks full / not enough coins) show red text,
      play SFX_BUY_FAIL and never take coins.
    - `purchases` is the Game.shop_purchases dict and is updated in place.
    """

    def __init__(self):
        self.active = False
        self.player = None
        self.purchases = {}
        self.selected = 0
        self.message = ""
        self.message_color = (255, 255, 255)
        self.message_timer = 0.0
        self.row_rects = []

        self.font_title = get_pixel_font(33)
        self.font_item = get_pixel_font(22)
        self.font_small = get_pixel_font(16)
        self.font_hint = get_pixel_font(15)

        self.overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.overlay.fill((0, 0, 0, 165))

        self.panel_w, self.panel_h = 720, 420
        self.panel_x = (WIDTH - self.panel_w) // 2
        self.panel_y = (HEIGHT - self.panel_h) // 2

    # ------------------------------------------------------------------
    # Open / close
    # ------------------------------------------------------------------
    def open(self, player, purchases):
        self.player = player
        self.purchases = purchases if purchases is not None else {}
        self.selected = 0
        self.message = ""
        self.message_timer = 0.0
        self.active = True

    def close(self):
        self.active = False
        self.message = ""
        self.message_timer = 0.0

    # ------------------------------------------------------------------
    # Purchase logic
    # ------------------------------------------------------------------
    def bought_count(self, item):
        return int(self.purchases.get(item["id"], 0))

    def is_sold_out(self, item):
        return item["limit"] is not None and self.bought_count(item) >= item["limit"]

    def _show(self, text, ok):
        self.message = text
        self.message_color = (120, 255, 150) if ok else (255, 85, 85)
        self.message_timer = MESSAGE_DURATION

    def try_buy(self, index):
        """Attempt to buy ITEMS[index]. Returns True on success."""
        if self.player is None or not (0 <= index < len(ITEMS)):
            return False
        item = ITEMS[index]
        audio = get_audio()

        if self.is_sold_out(item):
            self._show("SOLD OUT", ok=False)
            audio.play_sfx(SFX_BUY_FAIL)
            return False
        if item["id"] == "flask_refill" and self.player.flasks >= self.player.max_flasks:
            self._show("FLASKS ALREADY FULL", ok=False)
            audio.play_sfx(SFX_BUY_FAIL)
            return False
        if getattr(self.player, "coins", 0) < item["price"]:
            self._show("NOT ENOUGH COINS", ok=False)
            audio.play_sfx(SFX_BUY_FAIL)
            return False

        self.player.coins -= item["price"]
        apply_item_effect(self.player, item["id"])
        self.purchases[item["id"]] = self.bought_count(item) + 1
        self._show("PURCHASED!", ok=True)
        audio.play_sfx(SFX_BUY_OK)
        print(f"[Shop] Bought {item['name']} for {item['price']} (coins left: {self.player.coins})")
        return True

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------
    def _move(self, delta):
        self.selected = (self.selected + delta) % len(ITEMS)
        get_audio().play_sfx(SFX_MOVE)

    def _row_at(self, pos):
        for i, rect in enumerate(self.row_rects):
            if rect.collidepoint(pos):
                return i
        return None

    def handle_event(self, event):
        """Handle one event while the shop is open. Returns True if consumed."""
        if not self.active:
            return False

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
            elif event.key in (pygame.K_w, pygame.K_UP):
                self._move(-1)
            elif event.key in (pygame.K_s, pygame.K_DOWN):
                self._move(1)
            elif event.key in (pygame.K_e, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.try_buy(self.selected)
            return True

        if event.type == pygame.MOUSEMOTION:
            row = self._row_at(event.pos)
            if row is not None and row != self.selected:
                self.selected = row
                get_audio().play_sfx(SFX_MOVE)
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            row = self._row_at(event.pos)
            if row is not None:
                self.selected = row
                self.try_buy(row)
            return True

        # Swallow every other event (mouse up, right click, ...) while open
        return True

    def update(self, raw_dt):
        if self.message_timer > 0.0:
            self.message_timer = max(0.0, self.message_timer - raw_dt)
            if self.message_timer <= 0.0:
                self.message = ""

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def _item_desc(self, item):
        p = self.player
        if item["id"] == "flask_refill":
            return f"Refill flasks ({p.flasks}/{p.max_flasks})"
        if item["id"] == "max_flask":
            if self.is_sold_out(item):
                return "Max flask capacity reached"
            return f"Flask capacity {p.max_flasks} -> {p.max_flasks + 1}"
        if item["id"] == "max_hp":
            if self.is_sold_out(item):
                return "Max HP fully upgraded"
            return f"Max HP {p.max_hp} -> {p.max_hp + MAX_HP_BONUS}"
        return ""

    def _text(self, screen, text, font, color, pos, anchor="topleft"):
        surf = font.render(text, False, color)
        rect = surf.get_rect(**{anchor: pos})
        screen.blit(surf, rect)
        return rect

    def draw(self, screen):
        if not self.active or self.player is None:
            return
        screen.blit(self.overlay, (0, 0))

        px, py, pw, ph = self.panel_x, self.panel_y, self.panel_w, self.panel_h
        panel = pygame.Rect(px, py, pw, ph)
        # Pixel double border frame (same style as the dialogue box)
        pygame.draw.rect(screen, (8, 8, 14), panel)
        pygame.draw.rect(screen, (255, 255, 255), panel, 4)
        pygame.draw.rect(screen, (255, 215, 90), panel.inflate(-14, -14), 2)

        # Title & coin count
        self._text(screen, "MERCHANT", self.font_title, (255, 215, 90), (px + 36, py + 26))
        coins = int(getattr(self.player, "coins", 0))
        coin_rect = self._text(
            screen, str(coins), self.font_item, (255, 225, 120), (px + pw - 36, py + 34), "topright"
        )
        _draw_coin_icon(screen, coin_rect.left - 22, coin_rect.centery - 7)

        # Item rows
        self.row_rects = []
        row_y = py + 92
        row_h = 62
        for i, item in enumerate(ITEMS):
            row = pygame.Rect(px + 28, row_y + i * (row_h + 8), pw - 56, row_h)
            self.row_rects.append(row)
            selected = i == self.selected
            sold_out = self.is_sold_out(item)

            if selected:
                pygame.draw.rect(screen, (40, 34, 18), row)
                pygame.draw.rect(screen, (255, 215, 90), row, 2)
                self._text(screen, ">", self.font_item, (255, 215, 90), (row.x + 10, row.y + 8))
            else:
                pygame.draw.rect(screen, (70, 70, 85), row, 1)

            name_col = (130, 130, 140) if sold_out else (255, 255, 255)
            self._text(screen, item["name"], self.font_item, name_col, (row.x + 34, row.y + 8))
            self._text(
                screen, self._item_desc(item), self.font_small, (160, 175, 200), (row.x + 34, row.y + 36)
            )

            # Right side: price or SOLD OUT, plus bought count for limited items
            if sold_out:
                self._text(screen, "SOLD OUT", self.font_item, (150, 150, 160), (row.right - 16, row.y + 8), "topright")
            else:
                afford = coins >= item["price"]
                price_col = (255, 225, 120) if afford else (255, 100, 100)
                pr = self._text(screen, str(item["price"]), self.font_item, price_col, (row.right - 16, row.y + 8), "topright")
                _draw_coin_icon(screen, pr.left - 22, pr.centery - 7)
            if item["limit"] is not None:
                self._text(
                    screen,
                    f"{self.bought_count(item)}/{item['limit']}",
                    self.font_small,
                    (140, 150, 170),
                    (row.right - 16, row.y + 38),
                    "topright",
                )

        # Feedback message (red = failed, green = purchased)
        if self.message:
            self._text(screen, self.message, self.font_item, self.message_color, (WIDTH // 2, py + ph - 68), "center")

        # Controls hint
        self._text(
            screen,
            "W/S: Select   E/Enter/Space/Click: Buy   Esc: Leave",
            self.font_hint,
            (150, 170, 200),
            (WIDTH // 2, py + ph - 30),
            "center",
        )
