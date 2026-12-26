import math
import os
import zlib
import pygame
from VFX import draw_floating_prompt_box

# Portrait box inside DialogueBox is ~108x108; keep NPC portraits within this size
PORTRAIT_MAX_SIZE = (84, 84)

# Standing draw height (px), matching Sans's visual scale while keeping Tiled collision/interaction rects intact
NPC_DRAW_HEIGHT = 93

# Dynamic story-aware English dialogues for INDIE CROSS NPCs (preserving local 1F Torch, 4F Rift & Dual-Ending lore)
NPC_DIALOGUE = {
    "butler": [
        (lambda f: f.get("vergil_defeated"), [
            "* The throne is free at last. Thank you, traveler.",
        ]),
        (lambda f: f.get("sans_spared") and not f.get("sans_defeated"), [
            "* The Judgement Hall guardian let you pass unscathed.",
            "* Take the eastern lift up to the 4F Throne Room to face Vergil.",
        ]),
        (lambda f: f.get("sans_resolved") or f.get("sans_defeated"), [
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
        (lambda f: f.get("sans_resolved") or f.get("sans_defeated") or f.get("sans_spared"), [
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
        (lambda f: f.get("vergil_defeated") and f.get("altar_choice") == "sacrifice", [
            "* The storm of Yamato is silenced... yet I smell the Blood Altar upon you.",
            "* You paid with your own flesh to break my seal.",
            "* Take this crimson throne, Lord of the Blood Rift.",
        ]),
        (lambda f: f.get("vergil_defeated"), [
            "* The storm of Yamato has fallen quiet at last.",
            "* You bore the purified Throne Key and freed this hall unstained.",
            "* My kingdom may finally rest. Farewell, Sovereign of the Rift.",
        ]),
        (lambda f: f.get("altar_choice") == "sacrifice", [
            "* ...The seal yielded to blood. What did you offer at the altar?",
            "* Beyond that dimensional rift awaits Vergil.",
            "* Step through when you are ready to claim your fate.",
        ]),
        (None, [
            "* ...You made it this far.",
            "* The swordsman Vergil awaits beyond the dimensional rift beside my throne.",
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


def _scale_to_height(frames, height):
    """Uniformly scale all frames using frame 0's visible body height (nearest-neighbour)."""
    body = frames[0].get_bounding_rect(min_alpha=40).height or frames[0].get_height()
    scale = float(height) / max(1, body)
    return [
        pygame.transform.scale(
            f,
            (max(1, int(round(f.get_width() * scale))), max(1, int(round(f.get_height() * scale)))),
        )
        for f in frames
    ]


def _slice_frames(sheet, frames, rows, row):
    """
    Slice one horizontal row of frames (frames cols x rows rows, 1-indexed row).
    Horizontally centers each frame's visible silhouette to eliminate animation jitter,
    while preserving vertical offsets so hopping/bobbing motions remain intact.
    """
    cw = sheet.get_width() // max(1, int(frames))
    ch = sheet.get_height() // max(1, int(rows))
    if cw <= 0 or ch <= 0:
        return []
    row_idx = max(0, min(int(rows) - 1, int(row) - 1))
    cells = []
    for i in range(int(frames)):
        cell = sheet.subsurface((i * cw, row_idx * ch, cw, ch))
        box = cell.get_bounding_rect(min_alpha=40)
        if box.width > 0 and box.height > 0:
            cells.append((cell, box))
    if not cells:
        return []
    top = min(b.top for _, b in cells)
    bottom = max(b.bottom for _, b in cells)
    width = max(b.width for _, b in cells)
    result = []
    for cell, box in cells:
        frame = pygame.Surface((width, bottom - top), pygame.SRCALPHA)
        frame.blit(cell, ((width - box.width) // 2, box.top - top), box)
        result.append(frame)
    return result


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


def _draw_placeholder_figure(w, h, name, is_shop=False, is_king=False):
    """Simple pixel person: body rectangle + head + eyes (used when no sprite is given)."""
    w, h = max(16, int(w)), max(24, int(h))
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    body_col, trim_col = _palette_for(name)
    outline = (20, 18, 28)
    skin = (240, 205, 170)

    head_h = int(h * 0.34)
    head_w = int(w * 0.70)
    head_top = 10 if is_king else 6
    head = pygame.Rect((w - head_w) // 2, head_top, head_w, head_h)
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
    if is_king:
        gold, gold_dark = (255, 210, 70), (170, 120, 30)
        base = pygame.Rect(head.x + 1, head.y - 5, head_w - 2, 5)
        pygame.draw.rect(surf, gold, base)
        for px in (base.x, base.centerx - 2, base.right - 4):
            pygame.draw.rect(surf, gold, (px, base.y - 4, 4, 4))
        pygame.draw.rect(surf, gold_dark, base, 1)
        surf.set_alpha(170)
    return surf


class NPC(pygame.sprite.Sprite):
    """
    Generic talkable NPC supporting single sprites, anti-jitter animated sprite sheets,
    NPC_DRAW_HEIGHT=93 visual scaling, Old King ghostly floating aura, dynamic `npc_id`
    dialogue resolution, and shop triggers.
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
        self.visible = True
        self.can_interact = False
        self.anim_timer = 0.0
        self.fps = float(fps)
        self.facing_right = True

        draw_h = max(NPC_DRAW_HEIGHT, self.rect.height)
        loaded = _load_image(sprite_path)
        sources = []
        if loaded is not None:
            if frames > 1 or rows > 1:
                sources = _slice_frames(loaded, frames, rows, row)
            if not sources:
                bbox = loaded.get_bounding_rect(min_alpha=40)
                sources = [loaded.subsurface(bbox).copy() if bbox.width > 0 and bbox.height > 0 else loaded]
            if faces_left:
                sources = [pygame.transform.flip(f, True, False) for f in sources]
            self.frames_right = _scale_to_height(sources, draw_h)
            self.frames_left = [pygame.transform.flip(f, True, False) for f in self.frames_right]
        else:
            ph = _draw_placeholder_figure(
                self.rect.width * draw_h // max(1, self.rect.height),
                draw_h,
                self.name,
                self.npc_type == "shop",
                is_king=(self.npc_id == "old_king"),
            )
            self.frames_right = [ph]
            self.frames_left = [pygame.transform.flip(ph, True, False)]

        self.image = self.frames_right[0]
        self.image_flipped = self.frames_left[0]

        portrait_src = _load_image(portrait_path) or (sources[0] if sources else self.frames_right[0])
        self.portrait = _fit(portrait_src, *PORTRAIT_MAX_SIZE)

    def get_lines(self, story_flags=None):
        if self.static_lines:
            return list(self.static_lines)
        return resolve_npc_dialogue(self.npc_id, story_flags=story_flags)

    def update(self, raw_dt, player_rect):
        if not self.visible:
            self.can_interact = False
            return
        self.anim_timer += raw_dt
        self.can_interact = self.interaction_rect.colliderect(player_rect)
        if self.can_interact:
            self.facing_right = player_rect.centerx >= self.rect.centerx

    def _current_img_and_rect(self):
        seq = self.frames_right if self.facing_right else self.frames_left
        idx = int(self.anim_timer * self.fps) % len(seq) if len(seq) > 1 else 0
        img = seq[idx]
        bob = 1 if (len(seq) == 1 and math.sin(self.anim_timer * 2.6) > 0.6) else 0
        if self.npc_id == "old_king":
            # Ghostly floating bob + ethereal pulsing transparency
            bob = -6 + int(round(math.sin(self.anim_timer * 1.8) * 3.0))
        img_rect = img.get_rect(midbottom=(self.rect.centerx, self.rect.bottom + bob))
        return img, img_rect

    def draw(self, screen, camera_x, camera_y, font, show_prompt=True):
        if not self.visible:
            return
        img, img_rect = self._current_img_and_rect()
        if self.npc_id == "old_king":
            img = img.copy()
            img.set_alpha(135 + int(35 * math.sin(self.anim_timer * 2.3)))
        screen.blit(img, img_rect.move(-camera_x, -camera_y))

        if show_prompt:
            self.draw_prompt(screen, camera_x, camera_y, font)

    def draw_prompt(self, screen, camera_x, camera_y, font):
        """Render floating '[E]' prompt box (call AFTER darkness overlays so it stays crisp)."""
        if not self.visible or not self.can_interact:
            return
        _, img_rect = self._current_img_and_rect()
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
