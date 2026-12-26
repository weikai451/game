import os
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from audio_manager import get_audio


class DialogueBox:
    """
    Undertale-Style Pre-Boss Pixel Dialogue Box:
    - Classic black box with crisp 4px white pixel border anchored at bottom-center.
    - Left-side Sans pixel portrait (cached once from assets/sprites/sans/sans_idle.png).
    - Typewriter character-by-character reveal with low retro `sans_blip` voice SFX.
    - Press SPACE / ENTER / Left Click to complete current line or advance to next line.
    """

    def __init__(self):
        self.active = False
        self.lines = []
        self.line_index = 0
        self.char_progress = 0.0
        self.chars_per_sec = 32.0
        self._last_char_count = 0
        self.on_complete = None

        self.font = get_pixel_font(22)
        self.hint_font = get_pixel_font(15)
        self.name_font = get_pixel_font(18)
        self.sans_portrait = self._load_sans_portrait()
        self.mohg_portrait = self._load_mohg_portrait()

        # Per-conversation settings (reset by start())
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
            except Exception:
                pass
        return None

    def _load_mohg_portrait(self):
        path = os.path.join("assets", "sprites", "mohg", "mohg_p1_idle.png")
        if os.path.exists(path):
            try:
                sheet = pygame.image.load(path).convert_alpha()
                sw, sh = sheet.get_size()
                fw = max(1, sw // 6)
                # Crop horned head & royal gold shoulders cleanly (keep integer-ish crisp pixels)
                crop = pygame.Rect(int(fw * 0.24), int(sh * 0.08), int(fw * 0.54), int(sh * 0.52))
                crop.clamp_ip(pygame.Rect(0, 0, fw, sh))
                head = sheet.subsurface(crop).copy()
                return pygame.transform.scale(head, (92, 86))
            except Exception:
                pass
        return None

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
        """
        Open the dialogue box.
        - portrait: pygame.Surface, or None for the theme's default portrait.
        - speaker: name drawn above the text (None = no name, as for Sans).
        - voice: audio_manager SFX name for the typewriter blip; None = silent.
        - highlight_last: tint the final line (Sans' iconic last line).
        - theme: 'default' (Undertale black/white) or 'mohg' (Elden Ring crimson/gold).
        - skippable: if True, pressing ESC skips the dialogue immediately via skip().
        """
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
        self.lines = list(lines)
        self.line_index = 0
        self.char_progress = 0.0
        self._last_char_count = 0
        self.on_complete = on_complete
        self.active = bool(self.lines)

    def reset(self):
        """Force-close dialogue and discard any pending on_complete callback (safe on New Game / Main Menu)."""
        self.active = False
        self.lines = []
        self.line_index = 0
        self.char_progress = 0.0
        self._last_char_count = 0
        self.on_complete = None

    def skip(self):
        """Immediately finish the current dialogue and invoke on_complete."""
        if not self.active:
            return
        self.active = False
        cb = self.on_complete
        self.on_complete = None
        if cb is not None:
            cb()

    def _current_line(self):
        if 0 <= self.line_index < len(self.lines):
            return self.lines[self.line_index]
        return ""

    def advance(self):
        """Instant-complete the current line, or advance to the next line / close."""
        if not self.active:
            return
        line = self._current_line()
        if int(self.char_progress) < len(line):
            self.char_progress = float(len(line))
            self._last_char_count = len(line)
            return

        self.line_index += 1
        if self.line_index >= len(self.lines):
            self.active = False
            cb = self.on_complete
            self.on_complete = None
            if cb is not None:
                cb()
        else:
            self.char_progress = 0.0
            self._last_char_count = 0

    def handle_event(self, event):
        if not self.active:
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
        line = self._current_line()
        if int(self.char_progress) < len(line):
            self.char_progress = min(
                float(len(line)), self.char_progress + self.chars_per_sec * raw_dt
            )
            cur_count = int(self.char_progress)
            if cur_count > self._last_char_count:
                ch = line[cur_count - 1]
                if self.voice and ch not in (" ", "*", "."):
                    try:
                        # play_sfx silently ignores unknown / unloaded sound names
                        get_audio().play_sfx(self.voice)
                    except Exception:
                        pass
                self._last_char_count = cur_count

    def draw(self, screen):
        if not self.active:
            return
        box_w = WIDTH - 220
        box_h = 156
        box_x = (WIDTH - box_w) // 2
        box_y = HEIGHT - box_h - 36

        if self.theme == "mohg":
            panel = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            panel.fill((7, 8, 15, 228))
            screen.blit(panel, (box_x, box_y))
            # Elden Ring-inspired royal dark-gold outer border + crimson inner trim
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
            pygame.draw.rect(screen, (0, 0, 0), (box_x, box_y, box_w, box_h))
            pygame.draw.rect(screen, (255, 255, 255), (box_x, box_y, box_w, box_h), 4)
            p_bg = (18, 22, 34)
            p_border = (220, 230, 245)
            name_col = (255, 215, 90)
            base_text_col = (255, 255, 255)
            last_text_col = (255, 235, 235)
            hint_col = (190, 225, 255)

        text_x = box_x + 28
        if self.portrait is not None:
            p_rect = self.portrait.get_rect(center=(box_x + 74, box_y + box_h // 2))
            pygame.draw.rect(
                screen, p_bg, (box_x + 20, box_y + 24, 108, box_h - 48)
            )
            pygame.draw.rect(
                screen, p_border, (box_x + 20, box_y + 24, 108, box_h - 48), 2
            )
            screen.blit(self.portrait, p_rect)
            text_x = box_x + 152

        if self.speaker:
            name_surf = self.name_font.render(str(self.speaker), False, name_col)
            screen.blit(name_surf, (text_x, box_y + 18))

        line = self._current_line()
        visible = line[: int(self.char_progress)]
        is_last = self.highlight_last and self.line_index == len(self.lines) - 1
        text_col = last_text_col if is_last else base_text_col
        txt_surf = self.font.render(visible, False, text_col)
        screen.blit(txt_surf, (text_x, box_y + 54 if self.speaker else box_y + 48))

        if self.skippable:
            skip_surf = self.hint_font.render("[ESC] SKIP", False, (185, 165, 145))
            screen.blit(skip_surf, (box_x + box_w - skip_surf.get_width() - 22, box_y + 18))

        if int(self.char_progress) >= len(line):
            blink = (pygame.time.get_ticks() // 380) % 2 == 0
            if blink:
                hint = self.hint_font.render(
                    "[E / SPACE / CLICK] CONTINUE >>", False, hint_col
                )
                screen.blit(
                    hint, (box_x + box_w - hint.get_width() - 22, box_y + box_h - 32)
                )
