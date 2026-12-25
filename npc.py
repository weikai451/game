import math
import os
import zlib
import pygame
from VFX import draw_floating_prompt_box

# Portrait box inside DialogueBox is ~108x108; keep NPC portraits within this size
PORTRAIT_MAX_SIZE = (84, 84)

# Dynamic story-aware English dialogues for origin/map NPCs (aligned with 4F Throne Room Vergil)
NPC_DIALOGUE = {
    "butler": [
        (lambda f: f.get("vergil_defeated"), [
            "* The throne is free at last. Thank you, traveler.",
        ]),
        (lambda f: f.get("sans_defeated"), [
            "* The Judgement Hall guardian has fallen.",
            "* Take the eastern lift up to the 4F Throne Room to face Vergil.",
        ]),
        (None, [
            "* You are finally here.",
            "* Your goal lies in the 4F Throne Room at the top of the castle.",
            "* First, face the guardian waiting in the Judgement Hall ahead.",
        ]),
    ],
    "merchant": [
        (lambda f: f.get("vergil_defeated"), [
            "* You actually took down Vergil on 4F? Legend!",
        ]),
        (None, [
            "* Stock up on flasks and upgrades before climbing higher!",
            "* Coins drop from enemies along every floor.",
        ]),
    ],
    "knight": [
        (lambda f: f.get("sans_defeated"), [
            "* The sewer hatch below is unsealed now.",
            "* Stand over the opening and press [S + SPACE] to descend.",
        ]),
        (None, [
            "* The Judgement Hall guardian still bars the way.",
            "* Defeat Sans first to unseal the passages ahead.",
        ]),
    ],
    "lift_keeper": [
        (None, [
            "* This eastern lift reaches 2F, 3F, and the 4F Throne Hall.",
            "* Step onto the platform when it arrives.",
        ]),
    ],
    "librarian": [
        (lambda f: f.get("vergil_defeated"), [
            "* The storm on the fourth floor has finally quieted.",
        ]),
        (None, [
            "* A powerful swordsman has claimed the 4F Throne Room above.",
            "* Ride the lifts upward when you are ready to challenge him.",
        ]),
    ],
    "guard": [
        (lambda f: f.get("vergil_defeated"), [
            "* Victory belongs to you, warrior.",
        ]),
        (None, [
            "* One floor higher lies the 4F Throne Room.",
            "* Vergil awaits behind the throne chamber gate.",
        ]),
    ],
    "old_king": [
        (lambda f: f.get("vergil_defeated"), [
            "* My throne is quiet once more. Farewell, hero.",
        ]),
        (None, [
            "* ...You made it this far.",
            "* The swordsman Vergil has claimed this 4F Throne Room.",
            "* Defeat him and free this hall.",
        ]),
    ],
    "miner": [
        (None, [
            "* Watch your step down here in the dark.",
            "* There is a merchant camped deeper in the lower tunnel.",
        ]),
    ],
    "basement_merchant": [
        (None, [
            "* Rare customer down in the sewers! Need supplies?",
        ]),
    ],
}


def resolve_npc_dialogue(npc_id, story_flags=None, fallback_lines=None):
    """Return context-appropriate dialogue lines for a given npc_id."""
    if fallback_lines:
        return list(fallback_lines)
    key = str(npc_id or "").strip().lower()
    entries = NPC_DIALOGUE.get(key)
    if not entries:
        return ["..."]
    flags = story_flags or {}
    for cond, lines in entries:
        if cond is None or cond(flags):
            return list(lines)
    return ["..."]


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


def _slice_sheet(sheet, frames, rows, row):
    """Slice one horizontal row of frames from an NPC sprite sheet and trim transparent padding."""
    sw, sh = sheet.get_size()
    fw = max(1, sw // max(1, frames))
    fh = max(1, sh // max(1, rows))
    row_idx = max(0, min(rows - 1, row - 1))
    out = []
    for i in range(frames):
        sub = sheet.subsurface(pygame.Rect(i * fw, row_idx * fh, fw, fh)).copy()
        bbox = sub.get_bounding_rect(min_alpha=10)
        if bbox.width > 0 and bbox.height > 0:
            sub = sub.subsurface(bbox).copy()
        out.append(sub)
    return out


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

    pygame.draw.rect(surf, body_col, body)
    pygame.draw.rect(surf, trim_col, (body.x, body.y, body.width, 4))
    pygame.draw.rect(surf, outline, body, 2)
    pygame.draw.rect(surf, outline, (w // 2 - 7, legs_y, 5, 6))
    pygame.draw.rect(surf, outline, (w // 2 + 2, legs_y, 5, 6))
    pygame.draw.rect(surf, skin, head)
    pygame.draw.rect(surf, outline, head, 2)
    eye_y = head.y + head_h // 2 - 1
    pygame.draw.rect(surf, outline, (head.x + head_w // 4 - 1, eye_y, 3, 4))
    pygame.draw.rect(surf, outline, (head.right - head_w // 4 - 2, eye_y, 3, 4))

    if is_shop:
        pygame.draw.rect(surf, (90, 60, 30), (head.x - 4, head.y - 1, head_w + 8, 4))
        pygame.draw.rect(surf, (110, 75, 40), (head.x + 3, head.y - 6, head_w - 6, 6))
        pygame.draw.circle(surf, (255, 210, 70), (w // 2, body.y + body.height // 2), 4)
        pygame.draw.circle(surf, outline, (w // 2, body.y + body.height // 2), 4, 1)
    return surf


class NPC(pygame.sprite.Sprite):
    """
    Generic talkable NPC supporting single sprites, animated sprite sheets (`frames`/`rows`),
    dynamic `npc_id` dialogue resolution, and shop triggers.
    """

    def __init__(
        self,
        name,
        rect,
        lines=None,
        sprite_path=None,
        portrait_path=None,
        on_finish=None,
        npc_type="talk",
        npc_id=None,
        frames=1,
        rows=1,
        row=1,
        fps=6.0,
        faces_left=False,
    ):
        super().__init__()
        self.name = str(name or "???")
        self.npc_id = str(npc_id).strip().lower() if npc_id else None
        self.rect = pygame.Rect(rect)
        self.static_lines = [str(l) for l in (lines or [])] if lines else []
        self.lines = self.static_lines or resolve_npc_dialogue(self.npc_id)
        self.on_finish = on_finish
        self.npc_type = (npc_type or "talk").strip().lower()
        if self.npc_type not in ("talk", "shop"):
            self.npc_type = "talk"

        self.interaction_rect = self.rect.inflate(48, 24)
        self.can_interact = False
        self.anim_timer = 0.0
        self.fps = float(fps)
        self.facing_right = not bool(faces_left)

        loaded = _load_image(sprite_path)
        if loaded is not None:
            if frames > 1 or rows > 1:
                raw_frames = _slice_sheet(loaded, frames, rows, row)
            else:
                bbox = loaded.get_bounding_rect(min_alpha=10)
                raw_frames = [loaded.subsurface(bbox).copy() if bbox.width > 0 else loaded]
            fitted = [_fit(f, max(self.rect.width * 3, 1), self.rect.height) for f in raw_frames]
            if faces_left:
                self.frames_left = fitted
                self.frames_right = [pygame.transform.flip(f, True, False) for f in fitted]
            else:
                self.frames_right = fitted
                self.frames_left = [pygame.transform.flip(f, True, False) for f in fitted]
        else:
            ph = _draw_placeholder_figure(
                self.rect.width, self.rect.height, self.name, self.npc_type == "shop"
            )
            self.frames_right = [ph]
            self.frames_left = [pygame.transform.flip(ph, True, False)]

        self.image = self.frames_right[0]
        self.image_flipped = self.frames_left[0]

        portrait_src = _load_image(portrait_path) or self.frames_right[0]
        self.portrait = _fit(portrait_src, *PORTRAIT_MAX_SIZE)

    def get_lines(self, story_flags=None):
        if self.static_lines:
            return list(self.static_lines)
        return resolve_npc_dialogue(self.npc_id, story_flags=story_flags)

    def update(self, raw_dt, player_rect):
        self.anim_timer += raw_dt
        self.can_interact = self.interaction_rect.colliderect(player_rect)
        if self.can_interact:
            self.facing_right = player_rect.centerx >= self.rect.centerx

    def draw(self, screen, camera_x, camera_y, font, show_prompt=True):
        seq = self.frames_right if self.facing_right else self.frames_left
        idx = int(self.anim_timer * self.fps) % len(seq) if len(seq) > 1 else 0
        img = seq[idx]
        bob = 1 if (len(seq) == 1 and math.sin(self.anim_timer * 2.6) > 0.6) else 0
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
