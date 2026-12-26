import math
import os
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from audio_manager import get_audio


def _sanitize_ascii_punct(text):
    """Normalize smart/curly quotes & ellipsis into crisp ASCII equivalents."""
    s = str(text or "")
    return (
        s.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2026", "...")
        .replace("\u2014", "-")
    )


class DialogueBox:
    """
    Undertale / INDIE CROSS Pixel Dialogue Box supporting both:
      1. Linear dialogue (`start(lines, on_complete=...)`)
      2. Interactive Branching Choice Trees (`start_tree(nodes, start_id, ...)`)
         - Keyboard W/S or Up/Down + E/Enter/Space & Mouse hover/click
         - Typing acceleration never accidentally clicks a choice
         - Pure pixel font (antialias=False) & AudioManager sans_blip voice
    """

    def __init__(self):
        self.active = False
        self.lines = []
        self.line_index = 0
        self.char_progress = 0.0
        self.chars_per_sec = 32.0
        self._last_char_count = 0
        self.on_complete = None

        # Branching choice-tree state
        self.tree_nodes = None
        self.current_node_id = None
        self.choices = []          # list[dict]: {"label": str, "next": id_or_None, "on_select": fn_or_None}
        self.selected_choice = 0
        self.choice_rects = []
        self.elapsed = 0.0

        self.font = get_pixel_font(22)
        self.choice_font = get_pixel_font(20)
        self.hint_font = get_pixel_font(15)
        self.name_font = get_pixel_font(18)
        self.sans_portrait = self._load_sans_portrait()
        self.mohg_portrait = self._load_mohg_portrait()

        # Per-conversation settings (reset by start / start_tree)
        self.portrait = self.sans_portrait
        self.speaker = None
        self.voice = "sans_blip"
        self.highlight_last = True
        self.theme = "default"
        self.skippable = False

    def _load_sans_portrait(self):
        path = os.path.join("assets", "sprites", "sans", "sans_idle.png")
        if os.path.exists(path):
            try:
                sheet = pygame.image.load(path).convert_alpha()
                fw = sheet.get_width() // 4
                fh = sheet.get_height()
                head = sheet.subsurface(pygame.Rect(0, 0, fw, min(fh, int(fh * 0.58)))).copy()
                return pygame.transform.scale(head, (84, 62))
            except (pygame.error, OSError) as exc:
                print(f"[DialogueBox] Warning: failed loading Sans portrait '{path}': {exc}")
        return None

    def _load_mohg_portrait(self):
        path = os.path.join("assets", "sprites", "mohg", "mohg_p1_idle.png")
        if os.path.exists(path):
            try:
                sheet = pygame.image.load(path).convert_alpha()
                sw, sh = sheet.get_size()
                fw = max(1, sw // 6)
                crop = pygame.Rect(int(fw * 0.24), int(sh * 0.08), int(fw * 0.54), int(sh * 0.52))
                crop.clamp_ip(pygame.Rect(0, 0, fw, sh))
                head = sheet.subsurface(crop).copy()
                return pygame.transform.scale(head, (92, 86))
            except (pygame.error, OSError) as exc:
                print(f"[DialogueBox] Warning: failed loading Mohg portrait '{path}': {exc}")
        return None

    def _configure_style(self, speaker, portrait, voice, highlight_last, theme, skippable):
        self.theme = str(theme or "default")
        self.skippable = bool(skippable)
        self.speaker = speaker
        if portrait is not None:
            self.portrait = portrait
        elif self.theme == "mohg":
            self.portrait = self.mohg_portrait
        else:
            self.portrait = self.sans_portrait
        self.voice = voice
        self.highlight_last = bool(highlight_last)

    def start(
        self,
        lines,
        on_complete=None,
        speaker=None,
        portrait=None,
        voice="sans_blip",
        highlight_last=True,
        theme="default",
        skippable=False,
    ):
        self._configure_style(speaker, portrait, voice, highlight_last, theme, skippable)
        self.tree_nodes = None
        self.current_node_id = None
        self.choices = []
        self.selected_choice = 0
        self.choice_rects = []
        self.lines = [_sanitize_ascii_punct(ln) for ln in (lines or [])]
        self.line_index = 0
        self.char_progress = 0.0
        self._last_char_count = 0
        self.on_complete = on_complete
        self.elapsed = 0.0
        self.active = bool(self.lines)

    def start_tree(
        self,
        nodes,
        start_id,
        speaker=None,
        portrait=None,
        voice="sans_blip",
        theme="default",
    ):
        """Open a node-based interactive branching dialogue tree."""
        self._configure_style(speaker, portrait, voice, False, theme, False)
        self.tree_nodes = dict(nodes or {})
        self.elapsed = 0.0
        self._enter_node(start_id)

    def _enter_node(self, node_id):
        if self.tree_nodes is None or node_id not in self.tree_nodes:
            self.active = False
            self.tree_nodes = None
            self.current_node_id = None
            self.choices = []
            return
        node = self.tree_nodes[node_id]
        self.current_node_id = node_id
        raw_lines = node.get("lines", [])
        self.lines = [_sanitize_ascii_punct(ln) for ln in raw_lines]
        self.line_index = 0
        self.char_progress = 0.0
        self._last_char_count = 0
        self.highlight_last = bool(node.get("highlight_last", False))
        self.on_complete = node.get("on_finish")
        raw_choices = node.get("choices") or []
        self.choices = [
            {
                "label": _sanitize_ascii_punct(c.get("label", "")),
                "next": c.get("next"),
                "on_select": c.get("on_select"),
            }
            for c in raw_choices
        ]
        self.selected_choice = 0
        self.choice_rects = []
        self.active = bool(self.lines)

    def reset(self):
        """Force-close dialogue and discard any pending callbacks (safe on New Game / Main Menu)."""
        self.active = False
        self.lines = []
        self.line_index = 0
        self.char_progress = 0.0
        self._last_char_count = 0
        self.on_complete = None
        self.tree_nodes = None
        self.current_node_id = None
        self.choices = []
        self.selected_choice = 0
        self.choice_rects = []

    def skip(self):
        """Immediately finish the current linear dialogue and invoke on_complete."""
        if not self.active:
            return
        self.active = False
        cb = self.on_complete
        self.on_complete = None
        self.tree_nodes = None
        self.choices = []
        if cb is not None:
            cb()

    def _current_line(self):
        if 0 <= self.line_index < len(self.lines):
            return self.lines[self.line_index]
        return ""

    def _choices_ready(self):
        """True only when the final line of a choice node has finished typing."""
        if not self.active or not self.choices:
            return False
        if self.line_index < len(self.lines) - 1:
            return False
        return int(self.char_progress) >= len(self._current_line())

    def _confirm_choice(self, idx):
        if not self._choices_ready() or not (0 <= idx < len(self.choices)):
            return
        ch = self.choices[idx]
        get_audio().play_sfx("sheathe")
        on_sel = ch.get("on_select")
        nxt = ch.get("next")
        if callable(on_sel):
            next_override = on_sel()
            if isinstance(next_override, str) and self.tree_nodes and next_override in self.tree_nodes:
                self._enter_node(next_override)
                return
            if next_override is False:
                return
        if nxt is not None and self.tree_nodes and nxt in self.tree_nodes:
            self._enter_node(nxt)
            return
        # End dialogue if no next node
        self.active = False
        self.tree_nodes = None
        self.choices = []
        self.choice_rects = []

    def advance(self):
        """Instant-complete the current line, confirm active choice, or advance / close."""
        if not self.active:
            return
        line = self._current_line()
        if int(self.char_progress) < len(line):
            self.char_progress = float(len(line))
            self._last_char_count = len(line)
            return

        if self._choices_ready():
            self._confirm_choice(self.selected_choice)
            return

        self.line_index += 1
        if self.line_index >= len(self.lines):
            self.active = False
            cb = self.on_complete
            self.on_complete = None
            self.tree_nodes = None
            self.choices = []
            self.choice_rects = []
            if cb is not None:
                cb()
        else:
            self.char_progress = 0.0
            self._last_char_count = 0

    def handle_event(self, event):
        if not self.active:
            return False

        if self._choices_ready():
            n = len(self.choices)
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_w):
                    self.selected_choice = (self.selected_choice - 1) % n
                    get_audio().play_sfx("prompt_pop")
                    return True
                if event.key in (pygame.K_DOWN, pygame.K_s):
                    self.selected_choice = (self.selected_choice + 1) % n
                    get_audio().play_sfx("prompt_pop")
                    return True
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
                    self._confirm_choice(self.selected_choice)
                    return True
                return False
            if event.type == pygame.MOUSEMOTION:
                for i, rect in enumerate(self.choice_rects):
                    if rect.collidepoint(event.pos):
                        if self.selected_choice != i:
                            self.selected_choice = i
                            get_audio().play_sfx("prompt_pop")
                        break
                return True
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for i, rect in enumerate(self.choice_rects):
                    if rect.collidepoint(event.pos):
                        self.selected_choice = i
                        self._confirm_choice(i)
                        return True
                return False
            return False

        if event.type == pygame.KEYDOWN and event.key in (
            pygame.K_SPACE,
            pygame.K_RETURN,
            pygame.K_e,
        ):
            self.advance()
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.advance()
            return True
        return False

    def update(self, raw_dt):
        if not self.active:
            return
        self.elapsed += raw_dt
        line = self._current_line()
        if int(self.char_progress) < len(line):
            self.char_progress = min(
                float(len(line)), self.char_progress + self.chars_per_sec * raw_dt
            )
            cur_count = int(self.char_progress)
            if cur_count > self._last_char_count:
                ch = line[cur_count - 1]
                if self.voice and ch not in (" ", "*", "."):
                    get_audio().play_sfx(self.voice)
                self._last_char_count = cur_count

    @staticmethod
    def _wrap_text(text, font, max_w):
        words = text.split(" ")
        lines = []
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip() if cur else w
            if font.size(cand)[0] <= max_w or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines or [""]

    @staticmethod
    def _star_points(cx, cy, outer_r, inner_r, rot_rad=0.0):
        pts = []
        for i in range(8):
            ang = rot_rad + i * (math.pi * 0.25)
            r = outer_r if i % 2 == 0 else inner_r
            pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
        return pts

    def draw(self, screen):
        if not self.active:
            return
        show_choices = self._choices_ready()
        box_w = WIDTH - 200
        box_h = 204 if show_choices else 156
        box_x = (WIDTH - box_w) // 2
        box_y = HEIGHT - box_h - 30

        if self.theme == "mohg":
            panel = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            panel.fill((7, 8, 15, 228))
            screen.blit(panel, (box_x, box_y))
            pygame.draw.rect(screen, (200, 168, 107), (box_x, box_y, box_w, box_h), 3)
            pygame.draw.rect(
                screen, (230, 46, 77), (box_x + 5, box_y + 5, box_w - 10, box_h - 10), 1
            )
            p_bg = (22, 10, 18)
            p_border = (200, 168, 107)
            name_col = (226, 186, 102)
            base_text_col = (244, 236, 226)
            last_text_col = (255, 118, 132)
            hint_col = (212, 178, 122)
        else:
            panel = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            panel.fill((7, 8, 15, 238))
            screen.blit(panel, (box_x, box_y))
            pygame.draw.rect(screen, (255, 255, 255), (box_x, box_y, box_w, box_h), 3)
            pygame.draw.rect(
                screen, (0, 216, 255), (box_x + 5, box_y + 5, box_w - 10, box_h - 10), 1
            )
            p_bg = (14, 18, 30)
            p_border = (210, 226, 245)
            name_col = (255, 215, 90)
            base_text_col = (255, 255, 255)
            last_text_col = (255, 235, 235)
            hint_col = (150, 228, 255)

        text_x = box_x + 28
        if self.portrait is not None:
            p_h = min(116, box_h - 44)
            p_box = pygame.Rect(box_x + 20, box_y + (box_h - p_h) // 2, 108, p_h)
            pygame.draw.rect(screen, p_bg, p_box)
            pygame.draw.rect(screen, p_border, p_box, 2)
            screen.blit(self.portrait, self.portrait.get_rect(center=p_box.center))
            text_x = box_x + 150

        max_text_w = (box_x + box_w - 28) - text_x
        top_y = box_y + 18
        if self.speaker:
            name_surf = self.name_font.render(str(self.speaker), False, name_col)
            screen.blit(name_surf, (text_x, top_y))
            top_y += 28
        else:
            top_y = box_y + (24 if show_choices else 42)

        line = self._current_line()
        visible = line[: int(self.char_progress)]
        is_last = self.highlight_last and self.line_index == len(self.lines) - 1
        text_col = last_text_col if is_last else base_text_col
        wrapped = self._wrap_text(visible, self.font, max_text_w)
        for i, wline in enumerate(wrapped[:2]):
            txt_surf = self.font.render(wline, False, text_col)
            screen.blit(txt_surf, (text_x, top_y + i * 28))

        if self.skippable:
            skip_surf = self.hint_font.render("[ESC] SKIP", False, (185, 165, 145))
            screen.blit(skip_surf, (box_x + box_w - skip_surf.get_width() - 22, box_y + 18))

        self.choice_rects = []
        if show_choices:
            choice_y = box_y + box_h - 94
            row_h = 34
            for i, ch in enumerate(self.choices):
                rect = pygame.Rect(text_x, choice_y + i * (row_h + 6), max_text_w, row_h)
                self.choice_rects.append(rect)
                is_sel = i == self.selected_choice
                if is_sel:
                    pygame.draw.rect(screen, (16, 30, 52), rect, border_radius=3)
                    pygame.draw.rect(screen, (0, 216, 255), rect, 2, border_radius=3)
                    pts = self._star_points(
                        rect.x + 14, rect.centery, 7.0, 2.2, rot_rad=self.elapsed * 2.4
                    )
                    pygame.draw.polygon(screen, (0, 216, 255), pts)
                    pygame.draw.rect(screen, (255, 255, 255), (rect.x + 13, rect.centery - 1, 2, 2))
                    col = (232, 250, 255)
                else:
                    pygame.draw.rect(screen, (11, 14, 24), rect, border_radius=3)
                    pygame.draw.rect(screen, (52, 62, 86), rect, 1, border_radius=3)
                    col = (165, 176, 200)
                c_surf = self.choice_font.render(ch["label"], False, col)
                screen.blit(c_surf, c_surf.get_rect(midleft=(rect.x + 30, rect.centery)))
        elif int(self.char_progress) >= len(line):
            blink = (pygame.time.get_ticks() // 380) % 2 == 0
            if blink:
                hint = self.hint_font.render(
                    "[E / SPACE / CLICK] CONTINUE >>", False, hint_col
                )
                screen.blit(
                    hint, (box_x + box_w - hint.get_width() - 22, box_y + box_h - 28)
                )
