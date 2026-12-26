import math
import random
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from audio_manager import get_audio
from difficulty import DIFFICULTY_ORDER, get_difficulty_config


class Menu:
    """
    Pixel-art Menu supporting both standard buttons and interactive Volume Sliders
    (keyboard Up/Down/Left/Right + mouse click & drag). All text rendered with antialias=False.
    """

    def __init__(self, title, options, fill_background=True, sliders=None):
        self.title = title
        self.fill_background = fill_background
        self.options = list(options)
        self.sliders = list(sliders) if sliders else []
        self.selected = 0
        self._dragging_slider = None

        self.title_font = get_pixel_font(62)
        self.option_font = get_pixel_font(30)
        self.slider_font = get_pixel_font(20)
        self.hint_font = get_pixel_font(15)

        self.color_normal = (185, 190, 205)
        self.color_selected = (255, 220, 100)

    def _total_items(self):
        return len(self.sliders) + len(self.options)

    def slider_row_rect(self, idx):
        w, h = 500, 44
        x = (WIDTH - w) // 2
        y = 215 + idx * 54
        return pygame.Rect(x, y, w, h)

    def slider_track_rect(self, idx):
        row = self.slider_row_rect(idx)
        return pygame.Rect(row.x + 215, row.y + 14, 210, 16)

    def option_rect(self, i):
        """Button bounds for the i-th standard option."""
        if self.sliders:
            w, h = 340, 52
            x = (WIDTH - w) // 2
            base_y = 215 + len(self.sliders) * 54 + 24
            y = base_y + i * 64
        else:
            w, h = 340, 60
            x = (WIDTH - w) // 2
            y = 330 + i * 80
        return pygame.Rect(x, y, w, h)

    def _set_slider_from_mouse(self, idx, mouse_x, play_preview=False):
        track = self.slider_track_rect(idx)
        ratio = max(0.0, min(1.0, (mouse_x - track.x) / max(1, track.width)))
        # Snap to 5% steps for crisp UX
        snapped = round(ratio * 20) / 20.0
        key = self.sliders[idx]["key"]
        audio = get_audio()
        prev = audio.get_channel_volume(key)
        audio.set_channel_volume(key, snapped)
        if play_preview and abs(snapped - prev) >= 0.01 and key in ("master", "sfx"):
            audio.play_sfx("prompt_pop")

    def _nudge_slider(self, idx, delta):
        key = self.sliders[idx]["key"]
        audio = get_audio()
        cur = audio.get_channel_volume(key)
        new_val = round(max(0.0, min(1.0, cur + delta)) * 20) / 20.0
        audio.set_channel_volume(key, new_val)
        audio.save_settings()
        if key in ("master", "sfx"):
            audio.play_sfx("prompt_pop")

    def handle_event(self, event):
        """Handle keyboard/mouse input. Returns selected option name or None."""
        total = self._total_items()
        num_sliders = len(self.sliders)

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % total
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % total
            elif event.key in (pygame.K_LEFT, pygame.K_a) and self.selected < num_sliders:
                self._nudge_slider(self.selected, -0.05)
            elif event.key in (pygame.K_RIGHT, pygame.K_d) and self.selected < num_sliders:
                self._nudge_slider(self.selected, 0.05)
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE) and self.selected >= num_sliders:
                return self.options[self.selected - num_sliders]

        elif event.type == pygame.MOUSEMOTION:
            if self._dragging_slider is not None:
                self._set_slider_from_mouse(
                    self._dragging_slider, event.pos[0], play_preview=False
                )
            else:
                for i in range(num_sliders):
                    if self.slider_row_rect(i).collidepoint(event.pos):
                        self.selected = i
                        return None
                for i in range(len(self.options)):
                    if self.option_rect(i).collidepoint(event.pos):
                        self.selected = num_sliders + i
                        return None

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for i in range(num_sliders):
                row = self.slider_row_rect(i)
                track = self.slider_track_rect(i).inflate(14, 14)
                if track.collidepoint(event.pos) or row.collidepoint(event.pos):
                    self.selected = i
                    self._dragging_slider = i
                    self._set_slider_from_mouse(i, event.pos[0], play_preview=True)
                    return None
            for i in range(len(self.options)):
                if self.option_rect(i).collidepoint(event.pos):
                    return self.options[i]

        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self._dragging_slider is not None:
                key = self.sliders[self._dragging_slider]["key"]
                audio = get_audio()
                audio.save_settings()
                if key in ("master", "sfx"):
                    audio.play_sfx("prompt_pop")
                self._dragging_slider = None

        return None

    def draw(self, screen, subtitle=None, subtitle_color=None):
        if self.fill_background:
            screen.fill((20, 20, 40))

        title_y = 98 if (self.sliders and subtitle) else (128 if self.sliders else 200)
        title_img = self.title_font.render(self.title, False, (255, 255, 255))
        screen.blit(title_img, title_img.get_rect(center=(WIDTH // 2, title_y)))

        if subtitle:
            scol = subtitle_color or (175, 195, 225)
            sub_surf = self.slider_font.render(str(subtitle), False, scol)
            sr = sub_surf.get_rect(center=(WIDTH // 2, title_y + 56))
            pill = sr.inflate(20, 8)
            pygame.draw.rect(screen, (12, 16, 28), pill, border_radius=4)
            pygame.draw.rect(screen, scol, pill, 1, border_radius=4)
            screen.blit(sub_surf, sr)

        audio = get_audio()
        num_sliders = len(self.sliders)

        # 1. Draw Pixel Volume Sliders (Master / BGM / SFX)
        for i, sl in enumerate(self.sliders):
            row = self.slider_row_rect(i)
            track = self.slider_track_rect(i)
            is_sel = (self.selected == i)
            val = audio.get_channel_volume(sl["key"])
            pct = int(round(val * 100))

            bg_col = (48, 54, 82) if is_sel else (26, 30, 48)
            border_col = self.color_selected if is_sel else (90, 100, 130)
            pygame.draw.rect(screen, bg_col, row, border_radius=6)
            pygame.draw.rect(screen, border_col, row, 2 if is_sel else 1, border_radius=6)

            lbl_col = self.color_selected if is_sel else (210, 218, 235)
            lbl_surf = self.slider_font.render(sl["label"], False, lbl_col)
            screen.blit(lbl_surf, (row.x + 14, row.centery - lbl_surf.get_height() // 2))

            # Track background & filled portion
            pygame.draw.rect(screen, (16, 18, 28), track, border_radius=3)
            fill_w = int(round(track.width * val))
            if fill_w > 0:
                fill_col = (90, 230, 255) if is_sel else (70, 175, 225)
                pygame.draw.rect(
                    screen, fill_col, (track.x, track.y, fill_w, track.height), border_radius=3
                )
            pygame.draw.rect(screen, (200, 220, 240), track, 1, border_radius=3)

            # Pixel handle knob
            knob_x = track.x + fill_w
            knob_rect = pygame.Rect(knob_x - 5, track.y - 4, 10, track.height + 8)
            pygame.draw.rect(
                screen, (255, 240, 160) if is_sel else (225, 235, 245), knob_rect, border_radius=2
            )

            pct_surf = self.slider_font.render(f"{pct:3d}%", False, (245, 250, 255))
            screen.blit(pct_surf, (track.right + 12, row.centery - pct_surf.get_height() // 2))

        if self.sliders:
            hint = self.hint_font.render(
                "LEFT/RIGHT or Drag Slider to Adjust Volume", False, (150, 170, 200)
            )
            screen.blit(hint, hint.get_rect(center=(WIDTH // 2, 194)))

        # 2. Draw Standard Menu Buttons
        for i, text in enumerate(self.options):
            rect = self.option_rect(i)
            if self.selected == num_sliders + i:
                color = self.color_selected
                pygame.draw.rect(screen, (60, 60, 90), rect, border_radius=10)
                pygame.draw.rect(screen, color, rect, 3, border_radius=10)
            else:
                color = self.color_normal
            img = self.option_font.render(text, False, color)
            screen.blit(img, img.get_rect(center=rect.center))


class MainMenu:
    """
    INDIE CROSS Dimensional Rift Main Menu (Pure Pygame Pixel Art, antialias=False):
    - Deep void background (#07080F) with drifting cyan (#00D8FF) & crimson (#FF2A4B) pixel squares.
    - Central low-frequency breathing 4-point Cross-Star Dimensional Rift (zero strobe).
    - Chromatic dual-shadow 'INDIE CROSS' pixel logo + thin cyan-white divider line.
    - Clean options: START GAME, CONTINUE (enabled only with Checkpoint save), SETTINGS, QUIT.
    - Keyboard + Mouse dual input with smooth slide offset & rotating pixel Star Cursor.
    """

    OPTIONS = ("START GAME", "CONTINUE", "SETTINGS", "QUIT")

    def __init__(self):
        self.selected = 0
        self.elapsed = 0.0
        self.hover_offsets = [0.0 for _ in self.OPTIONS]

        self.logo_font = get_pixel_font(84)
        self.option_font = get_pixel_font(30)

        # Pre-generate 48 drifting void pixel squares
        self.particles = []
        for _ in range(48):
            self.particles.append(
                [
                    random.uniform(0, WIDTH),
                    random.uniform(0, HEIGHT),
                    random.uniform(-10.0, 10.0),
                    random.uniform(-24.0, -7.0),
                    random.choice((4, 4, 6, 6, 8)),
                    random.choice(
                        (
                            (0, 216, 255),
                            (0, 170, 225),
                            (255, 42, 75),
                            (215, 35, 65),
                            (130, 145, 185),
                        )
                    ),
                    random.uniform(0.0, math.tau),
                ]
            )

    def _is_enabled(self, idx, has_save):
        if self.OPTIONS[idx] == "CONTINUE":
            return bool(has_save)
        return True

    def option_rect(self, idx):
        w, h = 340, 48
        x = (WIDTH - w) // 2
        y = 350 + idx * 60
        return pygame.Rect(x, y, w, h)

    def update(self, dt):
        self.elapsed += dt
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            if p[1] < -12:
                p[1] = HEIGHT + 10
                p[0] = random.uniform(0, WIDTH)
            elif p[0] < -12:
                p[0] = WIDTH + 10
            elif p[0] > WIDTH + 12:
                p[0] = -10

        for i in range(len(self.OPTIONS)):
            target = 14.0 if i == self.selected else 0.0
            self.hover_offsets[i] += (target - self.hover_offsets[i]) * min(1.0, dt * 14.0)

    def _step_selection(self, delta, has_save):
        n = len(self.OPTIONS)
        cur = self.selected
        for _ in range(n):
            cur = (cur + delta) % n
            if self._is_enabled(cur, has_save):
                if cur != self.selected:
                    self.selected = cur
                    get_audio().play_sfx("prompt_pop")
                return

    def handle_event(self, event, has_save=False):
        if not self._is_enabled(self.selected, has_save):
            self.selected = 0

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self._step_selection(-1, has_save)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self._step_selection(1, has_save)
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                if self._is_enabled(self.selected, has_save):
                    get_audio().play_sfx("sheathe")
                    return self.OPTIONS[self.selected]

        elif event.type == pygame.MOUSEMOTION:
            for i in range(len(self.OPTIONS)):
                if self._is_enabled(i, has_save) and self.option_rect(i).collidepoint(event.pos):
                    if self.selected != i:
                        self.selected = i
                        get_audio().play_sfx("prompt_pop")
                    break

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for i in range(len(self.OPTIONS)):
                if self._is_enabled(i, has_save) and self.option_rect(i).collidepoint(event.pos):
                    self.selected = i
                    get_audio().play_sfx("sheathe")
                    return self.OPTIONS[i]

        return None

    def _star_points(self, cx, cy, outer_r, inner_r, rot_rad=0.0):
        pts = []
        for i in range(8):
            ang = rot_rad + i * (math.pi * 0.25)
            r = outer_r if i % 2 == 0 else inner_r
            pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
        return pts

    def draw_void_background(self, screen):
        """Render the animated #07080F void, drifting pixel squares & central breathing Cross-Star Rift."""
        screen.fill((7, 8, 15))
        t = self.elapsed

        # 1. Drifting cyan & crimson pixel-square particles
        for px, py, _, _, sz, col, phase in self.particles:
            twinkle = 0.60 + 0.40 * math.sin(t * 2.2 + phase)
            c = (int(col[0] * twinkle), int(col[1] * twinkle), int(col[2] * twinkle))
            pygame.draw.rect(screen, c, (int(px), int(py), sz, sz))

        # 2. Central low-frequency breathing 4-Point Cross-Star Rift (smooth 0.45Hz pulse, zero strobe)
        cx, cy = WIDTH // 2, 224
        breath = 1.0 + 0.08 * math.sin(t * 0.45 * math.tau)
        rot = math.sin(t * 0.35) * 0.08

        # Subtle concentric void rings
        for ring_i in range(2):
            r_rad = int((118 + ring_i * 42) * breath)
            r_col = (18, 52, 74) if ring_i == 0 else (46, 14, 28)
            pygame.draw.circle(screen, r_col, (cx, cy), r_rad, 2)

        pts_cyan = self._star_points(cx, cy, 132.0 * breath, 24.0 * breath, rot_rad=rot)
        pts_red = self._star_points(cx, cy, 112.0 * breath, 19.0 * breath, rot_rad=-rot * 0.6)
        pts_core = self._star_points(cx, cy, 78.0 * breath, 12.0 * breath, rot_rad=0.0)

        pygame.draw.polygon(screen, (0, 175, 215), pts_cyan)
        pygame.draw.polygon(screen, (215, 34, 62), pts_red)
        pygame.draw.polygon(screen, (7, 8, 15), pts_core)
        pygame.draw.polygon(screen, (150, 235, 255), pts_core, 1)

    def draw(self, screen, has_save=False):
        self.draw_void_background(screen)
        t = self.elapsed

        # 1. Chromatic Dual-Shadow Pixel Title: 'INDIE CROSS' (antialias=False)
        title_cx, title_cy = WIDTH // 2, 222
        red_shadow = self.logo_font.render("INDIE CROSS", False, (230, 46, 77))
        cyan_shadow = self.logo_font.render("INDIE CROSS", False, (0, 216, 255))
        main_logo = self.logo_font.render("INDIE CROSS", False, (255, 255, 255))

        screen.blit(red_shadow, red_shadow.get_rect(center=(title_cx - 5, title_cy + 3)))
        screen.blit(cyan_shadow, cyan_shadow.get_rect(center=(title_cx + 5, title_cy + 3)))
        screen.blit(main_logo, main_logo.get_rect(center=(title_cx, title_cy)))

        # 2. Thin cyan-white gradient horizontal divider line beneath title
        div_y = 292
        half_w = 220
        for step in range(half_w):
            ratio = 1.0 - (step / half_w)
            r_c = int(225 * ratio * ratio)
            g_c = int(245 * ratio)
            b_c = int(255 * ratio)
            if b_c > 8:
                pygame.draw.rect(screen, (r_c, g_c, b_c), (title_cx + step, div_y, 1, 2))
                pygame.draw.rect(screen, (r_c, g_c, b_c), (title_cx - step, div_y, 1, 2))

        # 3. Clean Interactive Menu Options + Rotating Pixel Star Cursor
        for i, label in enumerate(self.OPTIONS):
            rect = self.option_rect(i)
            enabled = self._is_enabled(i, has_save)
            is_sel = (i == self.selected) and enabled
            slide_x = int(round(self.hover_offsets[i]))

            if not enabled:
                col = (88, 92, 112)
            elif is_sel:
                col = (225, 250, 255)
            else:
                col = (165, 175, 198)

            txt_surf = self.option_font.render(label, False, col)
            txt_rect = txt_surf.get_rect(center=(rect.centerx + slide_x, rect.centery))

            if is_sel:
                # Subtle cyan glow shadow behind active text
                glow_surf = self.option_font.render(label, False, (0, 165, 210))
                screen.blit(glow_surf, (txt_rect.x + 2, txt_rect.y + 2))
                # Rotating / pulsing 4-point pixel Star Cursor on the left
                star_cx = txt_rect.left - 24
                star_cy = txt_rect.centery
                star_r = 10.0 + 2.0 * math.sin(t * 6.0)
                star_pts = self._star_points(star_cx, star_cy, star_r, 3.0, rot_rad=t * 2.2)
                pygame.draw.polygon(screen, (0, 216, 255), star_pts)
                pygame.draw.circle(screen, (255, 255, 255), (star_cx, star_cy), 2)

            screen.blit(txt_surf, txt_rect)


class SaveSlotMenu:
    """
    Minimalist INDIE CROSS 3-Slot Save Selector & Save Panel.
    Modes:
      - "NEW":      START GAME -> EMPTY starts directly, VALID/CORRUPTED asks OVERWRITE? YES / NO
      - "CONTINUE": CONTINUE   -> only VALID slots selectable (CORRUPTED can still be deleted)
      - "SAVE":     Checkpoint -> active_slot_id & EMPTY save directly, other occupied asks OVERWRITE?
    Returns: ("SELECT", slot_id) | ("DELETE", slot_id) | ("BACK", None) | None
    """

    def __init__(self):
        self.mode = "CONTINUE"  # "NEW" | "CONTINUE" | "SAVE"
        self.selected = 0       # 0..2
        self.active_slot_id = 1
        self.elapsed = 0.0

        # Inline confirmation dialog state: None or ("OVERWRITE" | "DELETE", slot_id, choice_idx)
        # choice_idx: 0 = YES, 1 = NO
        self.confirm = None

        self.title_font = get_pixel_font(42)
        self.slot_font = get_pixel_font(26)
        self.info_font = get_pixel_font(20)
        self.small_font = get_pixel_font(15)

        self.cyan = (0, 216, 255)
        self.crimson = (230, 46, 77)
        self.white = (242, 248, 255)
        self.dim = (108, 114, 136)

    def open(self, mode, default_slot_id=1, active_slot_id=1):
        self.mode = mode
        self.active_slot_id = max(1, min(3, int(active_slot_id)))
        sid = max(1, min(3, int(default_slot_id)))
        self.selected = sid - 1
        self.confirm = None

    def update(self, dt):
        self.elapsed += dt

    def _star_points(self, cx, cy, outer_r, inner_r, rot_rad=0.0):
        pts = []
        for i in range(8):
            ang = rot_rad + i * (math.pi * 0.25)
            r = outer_r if i % 2 == 0 else inner_r
            pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
        return pts

    def card_rect(self, idx):
        w, h = 680, 104
        x = (WIDTH - w) // 2 - 18
        y = 192 + idx * 128
        return pygame.Rect(x, y, w, h)

    def delete_rect(self, idx):
        card = self.card_rect(idx)
        return pygame.Rect(card.right + 12, card.centery - 20, 40, 40)

    def _confirm_rects(self):
        box = pygame.Rect((WIDTH - 420) // 2, (HEIGHT - 186) // 2, 420, 186)
        yes_r = pygame.Rect(box.centerx - 128, box.bottom - 66, 112, 42)
        no_r = pygame.Rect(box.centerx + 16, box.bottom - 66, 112, 42)
        return box, yes_r, no_r

    def _can_select_slot(self, slot_entry):
        if self.mode == "CONTINUE":
            return slot_entry["status"] == "VALID"
        return True

    def _can_delete_slot(self, slot_entry):
        return slot_entry["status"] in ("VALID", "CORRUPTED")

    def _activate_slot(self, slot_entry):
        sid = int(slot_entry["slot_id"])
        status = slot_entry["status"]
        if not self._can_select_slot(slot_entry):
            get_audio().play_sfx("block")
            return None

        if self.mode == "NEW" and status in ("VALID", "CORRUPTED"):
            self.confirm = ("OVERWRITE", sid, 1)  # default NO for safety
            get_audio().play_sfx("prompt_pop")
            return None

        if self.mode == "SAVE" and status in ("VALID", "CORRUPTED") and sid != self.active_slot_id:
            self.confirm = ("OVERWRITE", sid, 1)  # default NO when overwriting another slot
            get_audio().play_sfx("prompt_pop")
            return None

        get_audio().play_sfx("sheathe")
        return ("SELECT", sid)

    def _request_delete(self, slot_entry):
        if not self._can_delete_slot(slot_entry):
            return None
        sid = int(slot_entry["slot_id"])
        self.confirm = ("DELETE", sid, 1)  # default NO
        get_audio().play_sfx("prompt_pop")
        return None

    def handle_event(self, event, slots):
        if not slots:
            return None

        # Inline confirmation dialog gets priority
        if self.confirm is not None:
            action, sid, choice_idx = self.confirm
            _, yes_r, no_r = self._confirm_rects()
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                    self.confirm = (action, sid, 1 - choice_idx)
                    get_audio().play_sfx("prompt_pop")
                elif event.key == pygame.K_ESCAPE:
                    self.confirm = None
                    get_audio().play_sfx("prompt_pop")
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.confirm = None
                    if choice_idx == 0:
                        get_audio().play_sfx("sheathe" if action == "OVERWRITE" else "block")
                        return ("SELECT" if action == "OVERWRITE" else "DELETE", sid)
                    get_audio().play_sfx("prompt_pop")
            elif event.type == pygame.MOUSEMOTION:
                if yes_r.collidepoint(event.pos) and choice_idx != 0:
                    self.confirm = (action, sid, 0)
                    get_audio().play_sfx("prompt_pop")
                elif no_r.collidepoint(event.pos) and choice_idx != 1:
                    self.confirm = (action, sid, 1)
                    get_audio().play_sfx("prompt_pop")
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if yes_r.collidepoint(event.pos):
                    self.confirm = None
                    get_audio().play_sfx("sheathe" if action == "OVERWRITE" else "block")
                    return ("SELECT" if action == "OVERWRITE" else "DELETE", sid)
                if no_r.collidepoint(event.pos):
                    self.confirm = None
                    get_audio().play_sfx("prompt_pop")
            return None

        # Normal slot selection state
        n = len(slots)
        self.selected = max(0, min(n - 1, self.selected))

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % n
                get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % n
                get_audio().play_sfx("prompt_pop")
            elif event.key == pygame.K_ESCAPE:
                get_audio().play_sfx("prompt_pop")
                return ("BACK", None)
            elif event.key in (pygame.K_DELETE, pygame.K_BACKSPACE):
                return self._request_delete(slots[self.selected])
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                return self._activate_slot(slots[self.selected])

        elif event.type == pygame.MOUSEMOTION:
            for i in range(n):
                if self.card_rect(i).collidepoint(event.pos) or (
                    self._can_delete_slot(slots[i]) and self.delete_rect(i).collidepoint(event.pos)
                ):
                    if self.selected != i:
                        self.selected = i
                        get_audio().play_sfx("prompt_pop")
                    break

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for i, entry in enumerate(slots):
                if self._can_delete_slot(entry) and self.delete_rect(i).collidepoint(event.pos):
                    self.selected = i
                    return self._request_delete(entry)
                if self.card_rect(i).collidepoint(event.pos):
                    self.selected = i
                    return self._activate_slot(entry)

        return None

    def draw(self, screen, slots, overlay_only=False):
        if overlay_only:
            dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            dim.fill((7, 8, 15, 205))
            screen.blit(dim, (0, 0))

        # Heading
        if self.mode == "NEW":
            heading = "NEW GAME"
        elif self.mode == "SAVE":
            heading = "SAVE GAME"
        else:
            heading = "CONTINUE"

        red_s = self.title_font.render(heading, False, self.crimson)
        cyan_s = self.title_font.render(heading, False, self.cyan)
        main_s = self.title_font.render(heading, False, self.white)
        screen.blit(red_s, red_s.get_rect(center=(WIDTH // 2 - 3, 114 + 2)))
        screen.blit(cyan_s, cyan_s.get_rect(center=(WIDTH // 2 + 3, 114 + 2)))
        screen.blit(main_s, main_s.get_rect(center=(WIDTH // 2, 114)))

        t = self.elapsed
        for i, entry in enumerate(slots):
            card = self.card_rect(i)
            is_sel = i == self.selected and self.confirm is None
            status = entry["status"]
            enabled = self._can_select_slot(entry)
            sid = entry["slot_id"]

            # Card fill & border
            bg = pygame.Surface((card.width, card.height), pygame.SRCALPHA)
            if status == "CORRUPTED":
                bg.fill((36, 12, 18, 225) if is_sel else (24, 10, 14, 205))
                border = self.crimson if is_sel else (130, 38, 55)
            elif is_sel and enabled:
                bg.fill((14, 24, 42, 238))
                border = self.cyan
            elif is_sel and not enabled:
                bg.fill((16, 18, 28, 215))
                border = (115, 122, 145)
            else:
                bg.fill((11, 13, 22, 215))
                border = (54, 62, 86)
            screen.blit(bg, card.topleft)
            pygame.draw.rect(screen, border, card, 3 if is_sel else 2, border_radius=4)

            # Rotating cross-star cursor left of selected card
            if is_sel:
                star_cx = card.left - 24
                star_cy = card.centery
                star_r = 9.0 + 1.8 * math.sin(t * 6.0)
                star_col = self.crimson if status == "CORRUPTED" else (self.cyan if enabled else self.dim)
                pts = self._star_points(star_cx, star_cy, star_r, 2.8, rot_rad=t * 2.2)
                pygame.draw.polygon(screen, star_col, pts)
                pygame.draw.circle(screen, self.white, (star_cx, star_cy), 2)

            # Slot label + Player Name (persisted per save slot)
            slot_col = self.white if enabled else self.dim
            if status == "CORRUPTED":
                slot_col = (255, 135, 150)
            slot_lbl = self.slot_font.render(f"SLOT {sid}", False, slot_col)
            screen.blit(slot_lbl, (card.x + 26, card.y + 18))

            # Active slot marker in SAVE mode (sits cleanly beside SLOT N)
            if self.mode == "SAVE" and sid == self.active_slot_id:
                tag = self.small_font.render("ACTIVE", False, self.cyan)
                screen.blit(tag, (card.x + 124, card.y + 24))

            if status == "VALID":
                pname = str(entry.get("player_name", "TRAVELER") or "TRAVELER")[:12]
                pn_surf = self.small_font.render(pname, False, (245, 224, 148) if enabled else self.dim)
                screen.blit(pn_surf, (card.x + 26, card.y + 58))

            if status == "EMPTY":
                empty_surf = self.slot_font.render("EMPTY", False, self.dim)
                screen.blit(empty_surf, empty_surf.get_rect(center=(card.centerx + 40, card.centery)))
            elif status == "CORRUPTED":
                bad_surf = self.slot_font.render("CORRUPTED", False, self.crimson)
                screen.blit(bad_surf, bad_surf.get_rect(center=(card.centerx + 40, card.centery)))
            else:
                # Area + Checkpoint + Colored Difficulty Badge
                area_surf = self.info_font.render(entry["area_label"], False, self.cyan if enabled else self.dim)
                screen.blit(area_surf, (card.x + 178, card.y + 24))
                cp_end_x = card.x + 178
                if entry["cp_label"]:
                    cp_surf = self.small_font.render(entry["cp_label"], False, (175, 190, 215))
                    screen.blit(cp_surf, (card.x + 178, card.y + 60))
                    cp_end_x = card.x + 178 + cp_surf.get_width() + 12

                dcfg = get_difficulty_config(entry.get("difficulty", "hell"))
                dcol = dcfg["color"]
                d_surf = self.small_font.render(dcfg["label"], False, dcol)
                d_rect = pygame.Rect(cp_end_x, card.y + 55, d_surf.get_width() + 12, 22)
                pygame.draw.rect(screen, (16, 20, 34), d_rect, border_radius=3)
                pygame.draw.rect(screen, dcol, d_rect, 1, border_radius=3)
                screen.blit(d_surf, d_surf.get_rect(center=d_rect.center))

                # Boss defeated badges
                badge_x = card.x + 356
                for label, defeated, color in (
                    ("SANS", entry["boss_sans"], (95, 225, 255)),
                    ("VERGIL", entry["boss_vergil"], (170, 125, 255)),
                ):
                    if defeated:
                        b_surf = self.small_font.render(label, False, color)
                        b_rect = pygame.Rect(badge_x, card.y + 26, b_surf.get_width() + 14, 24)
                        pygame.draw.rect(screen, (20, 28, 48), b_rect, border_radius=3)
                        pygame.draw.rect(screen, color, b_rect, 1, border_radius=3)
                        screen.blit(b_surf, b_surf.get_rect(center=b_rect.center))
                        badge_x = b_rect.right + 10

                # Play time & date (right-aligned)
                time_surf = self.info_font.render(entry["play_time_label"], False, self.white)
                date_surf = self.small_font.render(entry["date_label"], False, (150, 162, 188))
                screen.blit(time_surf, time_surf.get_rect(topright=(card.right - 24, card.y + 24)))
                screen.blit(date_surf, date_surf.get_rect(topright=(card.right - 24, card.y + 60)))

            # Minimalist [X] delete button for VALID / CORRUPTED slots
            if self._can_delete_slot(entry):
                dr = self.delete_rect(i)
                x_hot = is_sel
                pygame.draw.rect(
                    screen,
                    (52, 16, 26) if x_hot else (26, 14, 20),
                    dr,
                    border_radius=3,
                )
                pygame.draw.rect(
                    screen,
                    self.crimson if x_hot else (130, 48, 66),
                    dr,
                    2,
                    border_radius=3,
                )
                x_surf = self.info_font.render("X", False, (255, 190, 200) if x_hot else self.crimson)
                screen.blit(x_surf, x_surf.get_rect(center=dr.center))

        # Minimalist key legend at bottom
        hint = self.small_font.render(
            "[ENTER] SELECT   [DEL] DELETE   [ESC] BACK",
            False,
            (130, 142, 168),
        )
        screen.blit(hint, hint.get_rect(center=(WIDTH // 2, 608)))

        # Inline confirmation dialog (OVERWRITE? / DELETE?)
        if self.confirm is not None:
            action, sid, choice_idx = self.confirm
            shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            shade.fill((0, 0, 0, 155))
            screen.blit(shade, (0, 0))

            box, yes_r, no_r = self._confirm_rects()
            pygame.draw.rect(screen, (10, 14, 26), box, border_radius=4)
            accent = self.crimson if action == "DELETE" else self.cyan
            pygame.draw.rect(screen, accent, box, 3, border_radius=4)

            q_text = f"{action}?  SLOT {sid}"
            q_surf = self.slot_font.render(q_text, False, self.white)
            screen.blit(q_surf, q_surf.get_rect(center=(box.centerx, box.top + 56)))

            for idx, (label, btn_r) in enumerate((("YES", yes_r), ("NO", no_r))):
                active = idx == choice_idx
                btn_col = accent if (active and idx == 0) else (self.cyan if active else (68, 76, 98))
                pygame.draw.rect(screen, (20, 28, 46) if active else (12, 15, 24), btn_r, border_radius=3)
                pygame.draw.rect(screen, btn_col, btn_r, 2, border_radius=3)
                t_surf = self.info_font.render(label, False, self.white if active else self.dim)
                screen.blit(t_surf, t_surf.get_rect(center=btn_r.center))


class DifficultyMenu:
    """
    Minimalist INDIE CROSS 3-Tier Difficulty Selector (NORMAL / HARD / HELL).
    Returns: ("SELECT", diff_id) | ("BACK", None) | None
    """

    def __init__(self):
        self.selected = 2  # Default highlight on HELL (original 1.0x) or selectable freely
        self.elapsed = 0.0
        self.title_font = get_pixel_font(42)
        self.name_font = get_pixel_font(36)
        self.sub_font = get_pixel_font(17)
        self.small_font = get_pixel_font(15)
        self.white = (242, 248, 255)
        self.dim = (118, 126, 150)

    def open(self, default_diff="normal"):
        if default_diff in DIFFICULTY_ORDER:
            self.selected = DIFFICULTY_ORDER.index(default_diff)
        else:
            self.selected = 0

    def update(self, dt):
        self.elapsed += dt

    def _star_points(self, cx, cy, outer_r, inner_r, rot_rad=0.0):
        pts = []
        for i in range(8):
            ang = rot_rad + i * (math.pi * 0.25)
            r = outer_r if i % 2 == 0 else inner_r
            pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
        return pts

    def card_rect(self, idx):
        w, h = 640, 102
        x = (WIDTH - w) // 2
        y = 200 + idx * 124
        return pygame.Rect(x, y, w, h)

    def handle_event(self, event):
        n = len(DIFFICULTY_ORDER)
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % n
                get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % n
                get_audio().play_sfx("prompt_pop")
            elif event.key == pygame.K_ESCAPE:
                get_audio().play_sfx("prompt_pop")
                return ("BACK", None)
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                get_audio().play_sfx("sheathe")
                return ("SELECT", DIFFICULTY_ORDER[self.selected])
        elif event.type == pygame.MOUSEMOTION:
            for i in range(n):
                if self.card_rect(i).collidepoint(event.pos):
                    if self.selected != i:
                        self.selected = i
                        get_audio().play_sfx("prompt_pop")
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for i in range(n):
                if self.card_rect(i).collidepoint(event.pos):
                    self.selected = i
                    get_audio().play_sfx("sheathe")
                    return ("SELECT", DIFFICULTY_ORDER[i])
        return None

    def draw(self, screen):
        heading = "DIFFICULTY"
        red_s = self.title_font.render(heading, False, (230, 46, 77))
        cyan_s = self.title_font.render(heading, False, (0, 216, 255))
        main_s = self.title_font.render(heading, False, self.white)
        screen.blit(red_s, red_s.get_rect(center=(WIDTH // 2 - 3, 118 + 2)))
        screen.blit(cyan_s, cyan_s.get_rect(center=(WIDTH // 2 + 3, 118 + 2)))
        screen.blit(main_s, main_s.get_rect(center=(WIDTH // 2, 118)))

        t = self.elapsed
        for i, diff_id in enumerate(DIFFICULTY_ORDER):
            cfg = get_difficulty_config(diff_id)
            col = cfg["color"]
            card = self.card_rect(i)
            is_sel = i == self.selected

            bg = pygame.Surface((card.width, card.height), pygame.SRCALPHA)
            bg.fill((16, 22, 38, 236) if is_sel else (10, 12, 22, 212))
            screen.blit(bg, card.topleft)
            pygame.draw.rect(screen, col if is_sel else (54, 62, 86), card, 3 if is_sel else 2, border_radius=4)

            if is_sel:
                star_cx = card.left - 26
                star_cy = card.centery
                star_r = 9.0 + 1.8 * math.sin(t * 6.0)
                pts = self._star_points(star_cx, star_cy, star_r, 2.8, rot_rad=t * 2.2)
                pygame.draw.polygon(screen, col, pts)
                pygame.draw.circle(screen, self.white, (star_cx, star_cy), 2)

            lbl_col = col if is_sel else (185, 195, 218)
            lbl = self.name_font.render(cfg["label"], False, lbl_col)
            lbl_rect = lbl.get_rect(center=card.center)
            if is_sel:
                shadow = self.name_font.render(cfg["label"], False, (8, 12, 22))
                screen.blit(shadow, (lbl_rect.x + 2, lbl_rect.y + 2))
            screen.blit(lbl, lbl_rect)

        hint = self.small_font.render(
            "[ENTER] START   [ESC] BACK",
            False,
            (130, 142, 168),
        )
        screen.blit(hint, hint.get_rect(center=(WIDTH // 2, 608)))


class NameInputMenu:
    """
    Minimalist INDIE CROSS Pre-Game Player Name Input Panel (A1 charset: A-Za-z0-9 _-, 1..12 chars):
      - Translucent abyssal void panel (#07080F) with cyan/crimson pixel rules & blinking caret
      - Uses pygame.TEXTINPUT + KEYDOWN (Backspace / Enter / ESC / TAB->TRAVELER)
      - Rejects empty / whitespace-only names with brief crimson warning
      - Returns: ("CONFIRM", cleaned_name) | ("BACK", None) | None
    """

    MAX_LEN = 12
    ALLOWED_EXTRA = frozenset(" _-")

    def __init__(self):
        self.text = ""
        self.elapsed = 0.0
        self.error_timer = 0.0
        self.error_msg = ""
        self.hover_btn = None  # "CONFIRM" | "BACK" | None
        self.title_font = get_pixel_font(40)
        self.input_font = get_pixel_font(34)
        self.btn_font = get_pixel_font(22)
        self.small_font = get_pixel_font(15)
        self.cyan = (0, 216, 255)
        self.crimson = (230, 46, 77)
        self.white = (242, 248, 255)
        self.dim = (118, 126, 150)

    def open(self, initial_text=""):
        self.text = self._filter_chars(str(initial_text or ""))[: self.MAX_LEN]
        self.elapsed = 0.0
        self.error_timer = 0.0
        self.error_msg = ""
        self.hover_btn = None

    @classmethod
    def _filter_chars(cls, s):
        out = []
        for ch in s:
            if ch.isascii() and (ch.isalnum() or ch in cls.ALLOWED_EXTRA):
                out.append(ch)
        return "".join(out)

    def _box_rects(self):
        panel = pygame.Rect((WIDTH - 560) // 2, 224, 560, 252)
        field = pygame.Rect(panel.x + 56, panel.y + 62, panel.width - 112, 62)
        confirm_r = pygame.Rect(panel.centerx - 166, panel.bottom - 72, 150, 44)
        back_r = pygame.Rect(panel.centerx + 16, panel.bottom - 72, 150, 44)
        return panel, field, confirm_r, back_r

    def update(self, dt):
        self.elapsed += dt
        if self.error_timer > 0.0:
            self.error_timer = max(0.0, self.error_timer - dt)

    def _try_confirm(self):
        cleaned = self.text.strip()[: self.MAX_LEN]
        if not cleaned:
            self.error_msg = "NAME CANNOT BE EMPTY"
            self.error_timer = 1.6
            get_audio().play_sfx("block")
            return None
        get_audio().play_sfx("sheathe")
        return ("CONFIRM", cleaned)

    def handle_event(self, event):
        _, _, confirm_r, back_r = self._box_rects()

        if event.type == pygame.TEXTINPUT:
            raw_text = getattr(event, "text", "")
            # Filter control characters and enforce A1 charset (A-Za-z0-9 _-)
            filtered = self._filter_chars(raw_text)
            if filtered and len(self.text) < self.MAX_LEN:
                room = self.MAX_LEN - len(self.text)
                self.text += filtered[:room]
                self.error_timer = 0.0
                get_audio().play_sfx("prompt_pop")
            return None

        if event.type == pygame.KEYDOWN:
            # Control keys ONLY — character insertion is handled exclusively by pygame.TEXTINPUT
            # so SDL2 KEYDOWN(unicode) + TEXTINPUT(text) never double-appends a character.
            if event.key == pygame.K_ESCAPE:
                get_audio().play_sfx("prompt_pop")
                return ("BACK", None)
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._try_confirm()
            if event.key == pygame.K_BACKSPACE:
                if self.text:
                    self.text = self.text[:-1]
                    get_audio().play_sfx("prompt_pop")
                return None
            if event.key == pygame.K_TAB and not self.text.strip():
                self.text = "TRAVELER"
                self.error_timer = 0.0
                get_audio().play_sfx("prompt_pop")
                return None
            return None

        if event.type == pygame.MOUSEMOTION:
            if confirm_r.collidepoint(event.pos):
                self.hover_btn = "CONFIRM"
            elif back_r.collidepoint(event.pos):
                self.hover_btn = "BACK"
            else:
                self.hover_btn = None
            return None

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if confirm_r.collidepoint(event.pos):
                return self._try_confirm()
            if back_r.collidepoint(event.pos):
                get_audio().play_sfx("prompt_pop")
                return ("BACK", None)

        return None

    def draw(self, screen):
        heading = "ENTER YOUR NAME"
        red_s = self.title_font.render(heading, False, self.crimson)
        cyan_s = self.title_font.render(heading, False, self.cyan)
        main_s = self.title_font.render(heading, False, self.white)
        screen.blit(red_s, red_s.get_rect(center=(WIDTH // 2 - 3, 146 + 2)))
        screen.blit(cyan_s, cyan_s.get_rect(center=(WIDTH // 2 + 3, 146 + 2)))
        screen.blit(main_s, main_s.get_rect(center=(WIDTH // 2, 146)))

        panel, field, confirm_r, back_r = self._box_rects()
        bg = pygame.Surface(panel.size, pygame.SRCALPHA)
        bg.fill((7, 8, 15, 232))
        screen.blit(bg, panel.topleft)
        pygame.draw.rect(screen, self.cyan, panel, 2, border_radius=4)
        pygame.draw.line(screen, self.crimson, (panel.x + 24, panel.y + 8), (panel.right - 24, panel.y + 8), 1)
        pygame.draw.line(screen, self.crimson, (panel.x + 24, panel.bottom - 8), (panel.right - 24, panel.bottom - 8), 1)

        # Input field
        field_border = self.crimson if self.error_timer > 0.0 else self.cyan
        pygame.draw.rect(screen, (13, 17, 30), field, border_radius=3)
        pygame.draw.rect(screen, field_border, field, 2, border_radius=3)

        display_str = self.text
        if display_str:
            txt_surf = self.input_font.render(display_str, False, self.white)
            txt_rect = txt_surf.get_rect(center=field.center)
            screen.blit(txt_surf, txt_rect)
            caret_x = txt_rect.right + 4
        else:
            ph_surf = self.btn_font.render("TRAVELER", False, (68, 76, 98))
            screen.blit(ph_surf, ph_surf.get_rect(center=field.center))
            caret_x = field.centerx

        # Crisp blinking pixel block cursor
        if int(self.elapsed * 2.2) % 2 == 0 and len(self.text) < self.MAX_LEN:
            pygame.draw.rect(screen, self.cyan, (min(field.right - 14, caret_x), field.y + 14, 4, field.height - 28))

        # Character count or validation feedback
        if self.error_timer > 0.0 and self.error_msg:
            err_s = self.small_font.render(self.error_msg, False, self.crimson)
            screen.blit(err_s, err_s.get_rect(center=(panel.centerx, field.bottom + 24)))
        else:
            cnt_s = self.small_font.render(
                f"{len(self.text)} / {self.MAX_LEN}   [TAB] DEFAULT: TRAVELER",
                False,
                (140, 152, 178),
            )
            screen.blit(cnt_s, cnt_s.get_rect(center=(panel.centerx, field.bottom + 24)))

        # CONFIRM / BACK buttons
        for key, label, rect, accent in (
            ("CONFIRM", "CONFIRM", confirm_r, self.cyan),
            ("BACK", "BACK", back_r, self.crimson),
        ):
            hot = self.hover_btn == key
            pygame.draw.rect(screen, (20, 30, 50) if hot else (12, 15, 26), rect, border_radius=3)
            pygame.draw.rect(screen, accent if hot else (66, 76, 100), rect, 2, border_radius=3)
            b_surf = self.btn_font.render(label, False, self.white if hot else (175, 185, 206))
            screen.blit(b_surf, b_surf.get_rect(center=rect.center))

        hint = self.small_font.render(
            "[ENTER] START   [BACKSPACE] DELETE   [ESC] BACK",
            False,
            (130, 142, 168),
        )
        screen.blit(hint, hint.get_rect(center=(WIDTH // 2, 548)))
