import math
import os
import zlib
import pygame
from VFX import draw_floating_prompt_box

# Portrait box inside DialogueBox is ~108x108; keep NPC portraits within this size
PORTRAIT_MAX_SIZE = (84, 84)


def _load_image(path):
    """Load an image with alpha; return None (never raise) when missing or broken."""
    if not path:
        return None
    candidates = [path, os.path.join("assets", path), os.path.join("assets", "npcs", path)]
    for p in candidates:
        if os.path.exists(p):
            try:
                return pygame.image.load(p).convert_alpha()
            except Exception as exc:
                print(f"[NPC] Failed to load image {p}: {exc}")
                return None
    print(f"[NPC] Image not found: {path} (using pixel placeholder)")
    return None


def _fit(surface, max_w, max_h):
    """Scale surface to fit inside max_w x max_h, keeping aspect ratio (nearest-neighbour)."""
    w, h = surface.get_size()
    if w <= 0 or h <= 0:
        return surface
    scale = min(max_w / w, max_h / h)
    new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
    return pygame.transform.scale(surface, new_size)


def _palette_for(name):
    """Stable per-name colours so different placeholder NPCs look different."""
    seed = zlib.crc32(str(name).encode("utf-8"))
    hues = [
        (70, 120, 190),
        (160, 70, 70),
        (80, 150, 90),
        (150, 110, 60),
        (120, 80, 160),
        (60, 140, 150),
    ]
    body = hues[seed % len(hues)]
    trim = tuple(min(255, c + 70) for c in body)
    return body, trim


def _draw_placeholder_figure(w, h, name, is_shop=False):
    """Simple pixel person: body rectangle + head + eyes (used when no sprite is given)."""
    w, h = max(16, int(w)), max(24, int(h))
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    body_col, trim_col = _palette_for(name)
    outline = (20, 18, 28)
    skin = (240, 205, 170)

    head_h = int(h * 0.34)
    head_w = int(w * 0.70)
    head = pygame.Rect((w - head_w) // 2, 6, head_w, head_h)
    body = pygame.Rect(2, head.bottom, w - 4, h - head.bottom - 6)
    legs_y = h - 6

    # Body / robe
    pygame.draw.rect(surf, body_col, body)
    pygame.draw.rect(surf, trim_col, (body.x, body.y, body.width, 4))
    pygame.draw.rect(surf, outline, body, 2)
    # Legs
    pygame.draw.rect(surf, outline, (w // 2 - 7, legs_y, 5, 6))
    pygame.draw.rect(surf, outline, (w // 2 + 2, legs_y, 5, 6))
    # Head
    pygame.draw.rect(surf, skin, head)
    pygame.draw.rect(surf, outline, head, 2)
    # Eyes
    eye_y = head.y + head_h // 2 - 1
    pygame.draw.rect(surf, outline, (head.x + head_w // 4 - 1, eye_y, 3, 4))
    pygame.draw.rect(surf, outline, (head.right - head_w // 4 - 2, eye_y, 3, 4))

    if is_shop:
        # Merchant: wide-brim hat + gold coin badge
        pygame.draw.rect(surf, (90, 60, 30), (head.x - 4, head.y - 1, head_w + 8, 4))
        pygame.draw.rect(surf, (110, 75, 40), (head.x + 3, head.y - 6, head_w - 6, 6))
        pygame.draw.circle(surf, (255, 210, 70), (w // 2, body.y + body.height // 2), 4)
        pygame.draw.circle(surf, outline, (w // 2, body.y + body.height // 2), 4, 1)
    return surf


class NPC(pygame.sprite.Sprite):
    """
    Generic talkable NPC:
    - rect: world rect whose midbottom sits on the ground.
    - lines: dialogue lines (list[str]) shown in the shared DialogueBox.
    - sprite_path / portrait_path: optional images; missing files fall back to a pixel placeholder.
    - on_finish: optional callback called when the conversation closes.
    - npc_type: "talk" or "shop" (shop NPCs open the shop after talking).
    """

    def __init__(
        self,
        name,
        rect,
        lines,
        sprite_path=None,
        portrait_path=None,
        on_finish=None,
        npc_type="talk",
    ):
        super().__init__()
        self.name = str(name or "???")
        self.rect = pygame.Rect(rect)
        self.lines = [str(l) for l in (lines or [])] or ["..."]
        self.on_finish = on_finish
        self.npc_type = (npc_type or "talk").strip().lower()
        if self.npc_type not in ("talk", "shop"):
            self.npc_type = "talk"

        self.interaction_rect = self.rect.inflate(48, 24)
        self.can_interact = False
        self.anim_timer = 0.0
        self.facing_right = True

        # World sprite (fitted to rect height, aligned to rect midbottom)
        loaded = _load_image(sprite_path)
        if loaded is not None:
            self.image = _fit(loaded, max(self.rect.width * 3, 1), self.rect.height)
        else:
            self.image = _draw_placeholder_figure(
                self.rect.width, self.rect.height, self.name, self.npc_type == "shop"
            )
        self.image_flipped = pygame.transform.flip(self.image, True, False)

        # Dialogue portrait: explicit portrait image, else the world sprite scaled up.
        # Always a Surface, so the DialogueBox never falls back to the Sans portrait.
        portrait_src = _load_image(portrait_path) or self.image
        self.portrait = _fit(portrait_src, *PORTRAIT_MAX_SIZE)

    def update(self, raw_dt, player_rect):
        self.anim_timer += raw_dt
        self.can_interact = self.interaction_rect.colliderect(player_rect)
        # Face the player when they come close
        if self.can_interact:
            self.facing_right = player_rect.centerx >= self.rect.centerx

    def draw(self, screen, camera_x, camera_y, font, show_prompt=True):
        img = self.image if self.facing_right else self.image_flipped
        # Gentle 1px idle breathing bob
        bob = 1 if math.sin(self.anim_timer * 2.6) > 0.6 else 0
        img_rect = img.get_rect(midbottom=(self.rect.centerx, self.rect.bottom + bob))
        screen.blit(img, img_rect.move(-camera_x, -camera_y))

        if show_prompt and self.can_interact:
            draw_floating_prompt_box(
                screen,
                self.rect.centerx,
                min(self.rect.top, img_rect.top) - 10,
                camera_x,
                camera_y,
                "[E]",
                font,
                border_color=(255, 215, 90) if self.npc_type == "shop" else (90, 230, 255),
                text_color=(245, 252, 255),
            )

    def draw_debug(self, screen, camera_x, camera_y):
        pygame.draw.rect(screen, (255, 160, 60), self.rect.move(-camera_x, -camera_y), 2)
        pygame.draw.rect(
            screen, (255, 220, 120), self.interaction_rect.move(-camera_x, -camera_y), 1
        )
