import math
import os
import zlib
import pygame
from VFX import draw_floating_prompt_box

# Portrait box inside DialogueBox is ~108x108; keep NPC portraits within this size
PORTRAIT_MAX_SIZE = (84, 84)

# NPC 站著時畫出來的身高（px），跟 Sans 一樣高。只影響圖的大小，Tiled 的框和對話範圍不變；
# Tiled 的框比這個還高時，用框的高度。
NPC_DRAW_HEIGHT = 93

# npc_id -> [(條件, 台詞)]，由上往下，第一個符合的就用；None = 其他情況
# 條件裡的 f 是 Game.get_story_flags() 回傳的劇情進度
NPC_DIALOGUE = {
    "old_king": [                    # 4F 王座前（最後一段劇情）
        (None, [
            "* ...You made it. I have waited a long time.",
            "* I was the king of this castle, long ago.",
            "* The thing that took my throne is waiting behind that wall.",
            "* Break the wall behind my throne, then go through.",
            "* I cannot fight anymore. But you can.",
        ]),
    ],
    "butler": [                      # 1F，start 旁（流程 2）
        (lambda f: f["throne_boss_defeated"], [
            "* It is over. Thank you, hero.",
        ]),
        (lambda f: f["boss3_defeated"], [
            "* Only one enemy is left. It waits on the fourth floor.",
        ]),
        (lambda f: f["has_throne_key"], [
            "* The Throne Key! Now go to the third floor.",
        ]),
        (lambda f: f["has_flashlight"], [
            "* A flashlight! Now you can go to the basement.",
        ]),
        (lambda f: f["sans_defeated"], [
            "* The guardian has fallen. Go up to the second floor.",
        ]),
        (None, [
            "* You are finally here.",
            "* Your goal is the throne room on the top floor.",
            "* The last enemy waits there, behind a locked door.",
            "* First, face the guardian in the Judgement Hall ahead.",
        ]),
    ],
    "merchant": [                    # 1F 商店（流程 3），講完照樣開商店
        (lambda f: f["has_throne_key"], [
            "* That key looks important. Stock up before the big fight.",
        ]),
        (lambda f: f["has_flashlight"], [
            "* You found a light! The basement is waiting for you.",
        ]),
        (None, [
            "* Looking for the Throne Key?",
            "* I heard the basement may have what you need.",
        ]),
    ],
    "knight": [                      # 1F 地洞前（流程 4、6）
        (lambda f: f["has_flashlight"], [
            "* You have a flashlight now.",
            "* Stand on the hole and press E to go down.",
        ]),
        (None, [
            "* Stop. It is pitch black down there.",
            "* You need a flashlight before you go down.",
            "* Try the second floor first.",
        ]),
    ],
    "librarian": [                   # 2F boss2 門旁（流程 6、7）
        (lambda f: f["elevator_on"], [
            "* The elevator goes straight down to the hole on the first floor.",
        ]),
        (lambda f: f["has_flashlight"], [
            "* You got the flashlight! You can go to the basement now.",
            "* Turn on the switch by the elevator, then go down.",
        ]),
        (None, [
            "* A strong swordsman waits behind this door.",
            "* They say he keeps a flashlight.",
        ]),
    ],
    "guard": [                       # 3F boss3 門旁（流程 11）
        (lambda f: f["boss3_defeated"], [
            "* You beat it! The last enemy is on the fourth floor.",
            "* Use the Throne Key on the door at the far left.",
        ]),
        (lambda f: f["boss4_defeated"], [
            "* You have the key. A strong enemy is behind this door.",
        ]),
        (None, [
            "* This door will not open yet.",
            "* Find the key underground first.",
        ]),
    ],
    "miner": [                       # B1（流程 8）
        (lambda f: f["has_throne_key"], [
            "* You found the key! Go back up to the castle.",
        ]),
        (None, [
            "* You came down with a light? Good.",
            "* The key may be further down.",
            "* Something big is waiting on the lowest floor.",
        ]),
    ],
    "lift_keeper": [                 # 1F 右邊升降梯前：教玩家等升降梯上二樓
        (None, [
            "* This lift moves up and down on its own.",
            "* Wait here until it comes down to you.",
            "* Step on, and it will carry you up to the second floor.",
        ]),
    ],
    "basement_merchant": [           # B2
        (None, [
            "* A customer, this far down?",
            "* Something big is behind that door. Stock up first.",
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
    "butler": ["* The throne room is on the top floor. Start with the hall ahead."],
    "old_king": ["* Break the wall behind the throne. Good luck."],
    "lift_keeper": ["* Wait here. The lift will come back down."],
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


def _scale_to_height(frames, height):
    """所有格用同一個倍率放大，讓第一格（站著）的角色剛好 height px 高；跳起來的格可以更高。"""
    body = frames[0].get_bounding_rect(min_alpha=40).height or frames[0].get_height()
    scale = height / max(1, body)
    return [
        pygame.transform.scale(f, (max(1, round(f.get_width() * scale)), max(1, round(f.get_height() * scale))))
        for f in frames
    ]


def _slice_frames(sheet, frames, rows, row):
    """
    把動畫圖切成一格一格（frames 欄 × rows 列，取第 row 列，從 1 開始數）。
    每格依角色的左右中心對齊（圖裡位置飄一點也不會抖），上下位置保留，跳起來的動作才看得出來。
    整列都是空白時回傳空 list。
    """
    cw, ch = sheet.get_width() // frames, sheet.get_height() // rows
    if cw <= 0 or ch <= 0:
        return []
    cells = []
    for i in range(frames):
        cell = sheet.subsurface((i * cw, (row - 1) * ch, cw, ch))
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
    head_top = 10 if is_king else 6          # 國王往下移，頭上才放得下王冠
    head = pygame.Rect((w - head_w) // 2, head_top, head_w, head_h)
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
    if is_king:
        # Old king's ghost: gold crown + see-through body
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
    Generic talkable NPC:
    - rect: world rect whose midbottom sits on the ground.
    - lines: dialogue lines (list[str]) shown in the shared DialogueBox.
    - sprite_path / portrait_path: optional images; missing files fall back to a pixel placeholder.
    - frames / rows / row / fps: sprite 是動畫圖時的欄數、列數、播第幾列、每秒幾格（frames=1 就是單張圖）。
    - faces_left: 圖裡的角色原本面向左邊時設 True。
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
        frames=1,
        rows=1,
        row=1,
        fps=6.0,
        faces_left=False,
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

        # World sprite (standing pose = NPC_DRAW_HEIGHT, aligned to rect midbottom)
        draw_h = max(NPC_DRAW_HEIGHT, self.rect.height)
        loaded = _load_image(sprite_path)
        self.fps = fps
        sources = []
        if loaded is not None:
            sources = _slice_frames(loaded, frames, rows, row) if frames > 1 or rows > 1 else []
            if not sources:               # 單張圖：去掉四周的透明邊，腳才會貼地
                box = loaded.get_bounding_rect(min_alpha=40)
                sources = [loaded.subsurface(box).copy() if box.width and box.height else loaded]
            if faces_left:
                sources = [pygame.transform.flip(s, True, False) for s in sources]
            self.frames = _scale_to_height(sources, draw_h)
            self.image = self.frames[0]
        else:
            self.image = _draw_placeholder_figure(
                self.rect.width * draw_h // max(1, self.rect.height), draw_h, self.name, self.npc_type == "shop",
                is_king=self.npc_id == "old_king",
            )
            self.frames = [self.image]
        self.frames_flipped = [pygame.transform.flip(f, True, False) for f in self.frames]

        # Dialogue portrait: explicit portrait image, else the world sprite scaled up.
        # Always a Surface, so the DialogueBox never falls back to the Sans portrait.
        portrait_src = _load_image(portrait_path) or (sources[0] if sources else self.image)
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
        images = self.frames if self.facing_right else self.frames_flipped
        img = images[int(self.anim_timer * self.fps) % len(images)]
        # 單張圖：上下動 1px 當呼吸；有動畫的就不用
        bob = 1 if len(images) == 1 and math.sin(self.anim_timer * 2.6) > 0.6 else 0
        if self.npc_id == "old_king":
            # 國王鬼魂：離地飄著、慢慢上下浮動，透明度忽明忽暗
            bob = -6 + int(round(math.sin(self.anim_timer * 1.8) * 3))
            img = img.copy()
            img.set_alpha(135 + int(35 * math.sin(self.anim_timer * 2.3)))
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
