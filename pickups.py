import math
import os
import random
import pygame
from Settings import GRAVITY
from audio_manager import get_audio
from VFX import FloatingTextVFX

# =====================================================================
# 金幣設定：要調整手感時改這裡就好
# =====================================================================
COIN_LIFETIME = 10.0        # 幾秒後自動消失
COIN_BLINK_TIME = 2.0       # 最後幾秒閃爍
COIN_PICKUP_DELAY = 0.3     # 噴出後幾秒內不能撿（讓玩家看到彈出效果）
COIN_MAGNET_RADIUS = 60     # 玩家在此距離內，金幣會被吸過去
COIN_MAGNET_SPEED = 420.0   # 被吸過去的速度 (px/s)
COIN_SFX = "prompt_pop"     # 撿起音效（audio_manager 已有的名稱）
COINS_PER_DROP = (8, 12)    # 每隻小怪掉幾枚（含頭尾，隨機）
COIN_SIZE = 12              # 金幣大小 (px)
# 金幣圖片：檔案存在就用圖片，不存在就用程式畫的像素金幣
COIN_IMAGE_PATH = "assets/sprites/coin.png"

_COIN_IMAGE_CACHE = {"loaded": False, "surface": None}


def _get_coin_image():
    """Load COIN_IMAGE_PATH once; None when missing/broken (fallback to drawn coin)."""
    if not _COIN_IMAGE_CACHE["loaded"]:
        _COIN_IMAGE_CACHE["loaded"] = True
        if os.path.exists(COIN_IMAGE_PATH):
            try:
                img = pygame.image.load(COIN_IMAGE_PATH).convert_alpha()
                _COIN_IMAGE_CACHE["surface"] = pygame.transform.scale(
                    img, (COIN_SIZE, COIN_SIZE)
                )
            except Exception as exc:
                print(f"[Coin] Failed to load {COIN_IMAGE_PATH}: {exc} (using drawn coin)")
    return _COIN_IMAGE_CACHE["surface"]


def _draw_pixel_coin(width, height):
    """Programmatic pixel coin (same palette as the HUD coin), squashed to `width` for spin."""
    surf = pygame.Surface((max(2, width), height), pygame.SRCALPHA)
    r = surf.get_rect()
    pygame.draw.ellipse(surf, (70, 45, 10), r)
    if r.width > 4:
        pygame.draw.ellipse(surf, (240, 190, 50), r.inflate(-2, -2))
        pygame.draw.ellipse(surf, (255, 225, 110), r.inflate(-5, -5))
        # Centre groove & top-left shine
        pygame.draw.rect(surf, (200, 145, 30), (r.centerx - 1, r.y + 3, 2, r.height - 6))
        pygame.draw.rect(surf, (255, 250, 220), (r.x + 2, r.y + 2, 2, 2))
    return surf


class Coin(pygame.sprite.Sprite):
    """
    One dropped coin:
    - Pops up with a random sideways velocity, falls with gravity and rests on the first
      solid floor or one-way platform beneath it.
    - After COIN_PICKUP_DELAY, gets pulled toward the player inside COIN_MAGNET_RADIUS.
    - Collected on touching the player's collision_rect; disappears after COIN_LIFETIME
      (blinking during the last COIN_BLINK_TIME seconds).
    """

    def __init__(self, x, y, game_map=None):
        super().__init__()
        self.pos_x = float(x)
        self.pos_y = float(y)  # bottom of the coin
        self.vx = random.uniform(-90.0, 90.0)
        self.vy = -random.uniform(200.0, 320.0)
        self.game_map = game_map
        self.on_ground = False
        self.age = 0.0
        self.collected = False
        self.spin_phase = random.uniform(0.0, math.tau)
        self.rect = pygame.Rect(0, 0, COIN_SIZE, COIN_SIZE)
        self._sync_rect()

    def _sync_rect(self):
        self.rect.midbottom = (int(round(self.pos_x)), int(round(self.pos_y)))

    def _landing_y(self, prev_bottom, new_bottom):
        """Top of the first floor/platform crossed while falling from prev_bottom to new_bottom."""
        if self.game_map is None:
            return None
        best = None
        surfaces = list(getattr(self.game_map, "collisions", ())) + list(
            getattr(self.game_map, "platforms", ())
        )
        for r in surfaces:
            if r.left <= self.pos_x <= r.right and prev_bottom <= r.top <= new_bottom:
                if best is None or r.top < best:
                    best = r.top
        return best

    def update(self, dt, player_rect=None):
        self.age += dt
        if self.age >= COIN_LIFETIME:
            self.kill()
            return

        # Magnet pull toward the player (ignores gravity while flying)
        if player_rect is not None and self.age >= COIN_PICKUP_DELAY:
            dx = player_rect.centerx - self.pos_x
            dy = player_rect.centery - (self.pos_y - COIN_SIZE / 2)
            dist = math.hypot(dx, dy)
            if dist <= COIN_MAGNET_RADIUS:
                if dist > 0.01:
                    step = min(dist, COIN_MAGNET_SPEED * dt)
                    self.pos_x += dx / dist * step
                    self.pos_y += dy / dist * step
                self.on_ground = False
                self.vx = self.vy = 0.0
                self._sync_rect()
                if self.rect.colliderect(player_rect):
                    self.collected = True
                    self.kill()
                return

        # Gravity & landing
        if not self.on_ground:
            self.vy += GRAVITY * dt
            prev_bottom = self.pos_y
            self.pos_x += self.vx * dt
            self.pos_y += self.vy * dt
            if self.vy > 0.0:
                land = self._landing_y(prev_bottom, self.pos_y)
                if land is not None:
                    self.pos_y = float(land)
                    self.vx = self.vy = 0.0
                    self.on_ground = True
            # Keep inside the map; drop coins that fall out of the world
            if self.game_map is not None:
                map_w = getattr(self.game_map, "width", None)
                map_h = getattr(self.game_map, "height", None)
                if map_w:
                    self.pos_x = max(COIN_SIZE, min(float(map_w) - COIN_SIZE, self.pos_x))
                if map_h and self.pos_y > map_h + 64:
                    self.kill()
                    return
        self._sync_rect()

        # Touch pickup (also when the magnet is not active, e.g. player standing on it)
        if (
            player_rect is not None
            and self.age >= COIN_PICKUP_DELAY
            and self.rect.colliderect(player_rect)
        ):
            self.collected = True
            self.kill()

    def draw(self, screen, camera_x, camera_y):
        remaining = COIN_LIFETIME - self.age
        if remaining <= COIN_BLINK_TIME and int(self.age / 0.1) % 2 == 1:
            return  # blink off-frame
        img = _get_coin_image()
        # Spin: squash the width with a cosine
        spin = abs(math.cos(self.age * 6.0 + self.spin_phase))
        width = max(2, int(round(COIN_SIZE * (0.25 + 0.75 * spin))))
        if img is not None:
            img = pygame.transform.scale(img, (width, COIN_SIZE))
        else:
            img = _draw_pixel_coin(width, COIN_SIZE)
        dest = img.get_rect(midbottom=(self.rect.centerx - camera_x, self.rect.bottom - camera_y))
        screen.blit(img, dest)


def spawn_coin_burst(x, y, game_map, coin_group, count=None):
    """Spawn COINS_PER_DROP (random) coins at world (x, y) into coin_group. Returns the count."""
    if count is None:
        count = random.randint(COINS_PER_DROP[0], COINS_PER_DROP[1])
    for _ in range(count):
        coin_group.add(Coin(x, y, game_map))
    return count


def update_coins(coin_group, dt, player, vfx_group=None):
    """
    Update every coin; for each collected coin: player.coins += 1, play COIN_SFX and
    show a floating '+1'. Returns how many coins were collected this frame.
    """
    player_rect = getattr(player, "collision_rect", None) or getattr(player, "rect", None)
    collected = 0
    for coin in list(coin_group):
        coin.update(dt, player_rect)
        if coin.collected:
            collected += 1
    if collected:
        player.coins = int(getattr(player, "coins", 0)) + collected
        get_audio().play_sfx(COIN_SFX)
        if vfx_group is not None:
            vfx_group.add(
                FloatingTextVFX(
                    player.pos_x,
                    player_rect.top - 10,
                    text=f"+{collected}",
                    color=(255, 220, 90),
                    outline_color=(40, 25, 5),
                    font_size=16,
                    duration=0.6,
                    rise_speed=40.0,
                )
            )
    return collected
