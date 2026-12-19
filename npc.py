import math
import os
import zlib
import pygame
from VFX import draw_floating_prompt_box

# Portrait box inside DialogueBox is ~108x108; keep NPC portraits within this size
PORTRAIT_MAX_SIZE = (84, 84)

# npc_id -> [(條件, 台詞)]，由上往下，第一個符合的就用；None = 其他情況
# 條件裡的 f 是 Game.get_story_flags() 回傳的劇情進度
NPC_DIALOGUE = {
    "butler": [
        (lambda f: f["throne_boss_defeated"], [
            "* The castle is quiet at last. Thank you.",
        ]),
        (lambda f: f["has_throne_key"], [
            "* That is the Throne Key! Hurry to the top floor.",
            "* The elevator in the clock tower will save you time.",
        ]),
        (lambda f: f["has_flashlight"], [
            "* You have been underground?",
            "* The key should be at the very bottom. Follow the light.",
        ]),
        (lambda f: f["visited_f4"], [
            "* The hallway is too dark, and the throne door is locked?",
            "* The flashlight and the key are both underground.",
            "* See the hole in the corner of this hall?",
            "* The miners used to go down from there.",
        ]),
        (None, [
            "* You are finally here.",
            "* The king is trapped in the throne room on the top floor.",
            "* But the throne door needs a key. Go upstairs and look around.",
            "* Oh, and the hole in the corner of this hall... stay away from it.",
        ]),
    ],
    "merchant": [
        (lambda f: f["has_flashlight"], [
            "* You climbed back out of that hole?",
            "* Things down there are not cheap. Need supplies?",
        ]),
        (None, [
            "* Did you bring enough coins?",
            "* Potions and weapons are all here.",
        ]),
    ],
    "librarian": [
        (lambda f: f["opened_f2_chest"], [
            "* You found that chest?",
            "* There is also a secret room behind the big clock in the tower.",
        ]),
        (lambda f: f["elevator_on"], [
            "* The elevator is moving again. Much faster from the hall.",
        ]),
        (None, [
            "* The book says the Throne Key is hidden deep under the castle.",
            "* I think there is something on the highest bookshelf.",
        ]),
    ],
    "knight": [
        (lambda f: f["has_throne_key"], [
            "* ...You really got it.",
            "* Go in. I will guard the door for you.",
        ]),
        (lambda f: f["has_flashlight"], [
            "* You have a light? You can cross the hallway now.",
            "* But the door still will not open.",
        ]),
        (None, [
            "* Without the key, no one can enter the throne room.",
            "* The hallway ahead is pitch black. Do not go without a light.",
        ]),
    ],
    "miner": [
        (lambda f: f["vergil_defeated"], [
            "* The exit is open! Now I can go home too.",
        ]),
        (lambda f: f["reached_b3"], [
            "* There is water further down. It will slow you down.",
            "* Something big guards the key at the very bottom.",
        ]),
        (None, [
            "* You fell down here too?",
            "* Your flashlight points the way you face.",
            "* Follow the glowing mushrooms and you will not get lost.",
        ]),
    ],
    "basement_merchant": [
        (None, [
            "* A customer, this far down?",
            "* Stock up before you go deeper.",
        ]),
    ],
    "tutor": [
        (None, [
            "* Left Click to attack.",
            "* Right Click to block the moment an enemy glows.",
        ]),
    ],
}

# 第二次以後對話、又落在「其他情況」時用的短句
NPC_SHORT_LINES = {
    "butler": ["* The throne is at the top. The key is underground."],
}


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
        npc_id="",
    ):
        super().__init__()
        self.name = str(name or "???")
        self.npc_id = (npc_id or "").strip().lower()
        self.rect = pygame.Rect(rect)
        self.lines = [str(l) for l in (lines or [])] or ["..."]
        self.on_finish = on_finish
        self.npc_type = (npc_type or "talk").strip().lower()
        if self.npc_type not in ("talk", "shop"):
            self.npc_type = "talk"

        self.interaction_rect = self.rect.inflate(48, 24)
        self.visible = True   # False = 不畫出來、也不能對話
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

    def get_lines(self, flags):
        """依劇情進度選台詞。"""
        default = None
        for condition, lines in NPC_DIALOGUE.get(self.npc_id, []):
            if condition is None:
                default = lines
            elif condition(flags):
                return lines              # 第一個符合的條件
        # 以下是「其他情況」
        talked = flags.get("talked", {}).get(self.npc_id or self.name, False)
        if talked and self.npc_id in NPC_SHORT_LINES:
            return NPC_SHORT_LINES[self.npc_id]
        if self.lines != ["..."]:
            return self.lines             # Tiled 的 dialogue
        return default or self.lines      # 表裡的預設台詞，再沒有就是 "..."

    def update(self, raw_dt, player_rect):
        if not self.visible:
            self.can_interact = False
            return
        self.anim_timer += raw_dt
        self.can_interact = self.interaction_rect.colliderect(player_rect)
        # Face the player when they come close
        if self.can_interact:
            self.facing_right = player_rect.centerx >= self.rect.centerx

    def draw(self, screen, camera_x, camera_y, font, show_prompt=True):
        if not self.visible:
            return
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
        if not self.visible:
            return
        pygame.draw.rect(screen, (255, 160, 60), self.rect.move(-camera_x, -camera_y), 2)
        pygame.draw.rect(
            screen, (255, 220, 120), self.interaction_rect.move(-camera_x, -camera_y), 1
        )
