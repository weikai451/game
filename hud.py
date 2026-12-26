import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font


class HUD:
    def __init__(self, player, boss=None, is_tutorial=False):
        self.player = player
        self.boss = boss
        self.is_tutorial = is_tutorial

        # Global pixel fonts (rendered with antialias=False)
        self.font_big = get_pixel_font(55)
        self.font_mid = get_pixel_font(33)
        self.font_small = get_pixel_font(22)
        self.font_hud = get_pixel_font(16)
        self._prompt_overlay_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

        self.player_display_hp = float(getattr(player, "player_hp", 100))
        self.boss_display_hp = (
            float(getattr(boss, "boss_health", 100)) if boss else 0.0
        )

    def reset(self, player, boss=None, is_tutorial=False):
        """Reset bound Player, Boss, and state when starting a new game or switching maps"""
        self.player = player
        self.boss = boss
        self.is_tutorial = is_tutorial
        self.player_display_hp = float(getattr(player, "player_hp", 100))
        self.boss_display_hp = (
            float(getattr(boss, "boss_health", 100)) if boss else 0.0
        )

    def update(self, raw_dt):
        """Update smooth HP transition bars (both damage decay and checkpoint heal fill)"""
        decay_speed = 42.0 * raw_dt
        heal_speed = 140.0 * raw_dt
        self.player_display_hp = self._smooth_hp(
            self.player_display_hp,
            self.player.player_hp,
            decay_speed,
            heal_speed,
        )
        if self.boss is not None and hasattr(self.boss, "boss_health"):
            self.boss_display_hp = self._smooth_hp(
                self.boss_display_hp,
                self.boss.boss_health,
                decay_speed,
                heal_speed,
            )

    def _smooth_hp(self, current_disp, target_hp, down_step, up_step):
        target_f = float(target_hp)
        if current_disp > target_f:
            return max(target_f, current_disp - down_step)
        if current_disp < target_f:
            return min(target_f, current_disp + up_step)
        return target_f

    def draw_text(self, screen, text, font, color, center):
        """Render crisp pixel text (antialias=False)"""
        img = font.render(text, False, color)
        screen.blit(img, img.get_rect(center=center))

    def draw_gameplay_hud(self, screen):
        """
        Draw fixed top-level HUD on screen (called after 1.15x World Zoom-in)
        """
        self._draw_player_hp(screen)
        if (
            not self.is_tutorial
            and self.boss is not None
            and getattr(self.boss, "alive", lambda: False)()
        ):
            self._draw_boss_hp(screen)

    def _draw_player_hp(self, screen):
        """Draw top-left Player HP bar with smooth damage trail and heal fill animation"""
        x, y = 24, 25
        bar_w, bar_h = 300, 24
        max_hp = max(1.0, float(getattr(self.player, "max_hp", 100)))
        actual_hp = max(0.0, min(max_hp, float(self.player.player_hp)))
        disp_hp = max(0.0, min(max_hp, float(self.player_display_hp)))
        god_mode = getattr(self.player, "god_mode", False)

        is_healing = disp_hp < actual_hp - 0.1
        main_hp = disp_hp if is_healing else actual_hp
        trail_hp = actual_hp if is_healing else max(disp_hp, actual_hp)

        main_ratio = max(0.0, min(1.0, main_hp / max_hp))
        trail_ratio = max(0.0, min(1.0, trail_hp / max_hp))

        # 1. Background bar
        pygame.draw.rect(screen, (35, 35, 45), (x, y, bar_w, bar_h), border_radius=4)
        # 2. Transition bar (Amber for damage trail, Emerald for checkpoint heal preview)
        if trail_ratio > 0:
            trail_col = (80, 255, 160) if is_healing else (245, 190, 65)
            pygame.draw.rect(
                screen,
                trail_col,
                (x, y, int(bar_w * trail_ratio), bar_h),
                border_radius=4,
            )
        # 3. Current HP bar
        bar_color = (50, 205, 110) if god_mode else (215, 45, 55)
        if main_ratio > 0:
            pygame.draw.rect(
                screen,
                bar_color,
                (x, y, int(bar_w * main_ratio), bar_h),
                border_radius=4,
            )
        # 4. Border
        border_color = (100, 255, 140) if god_mode else (240, 240, 245)
        pygame.draw.rect(
            screen, border_color, (x, y, bar_w, bar_h), 2, border_radius=4
        )

        # 5. Pure Graphical Player HP Bar + 3 Pixel Crimson Tears Flask Icons directly below
        # (Zero redundant text labels, controls lists, or status banners!)
        max_flasks = getattr(self.player, "max_flasks", 3)
        cur_flasks = getattr(self.player, "flasks", 0)
        fx_base = x
        fy_base = y + bar_h + 8
        for i in range(max_flasks):
            fx = fx_base + i * 24
            fy = fy_base
            filled = i < cur_flasks
            # Cork stopper & glass neck
            pygame.draw.rect(screen, (190, 145, 80) if filled else (75, 75, 85), (fx + 6, fy, 6, 3))
            pygame.draw.rect(screen, (220, 215, 200) if filled else (90, 90, 102), (fx + 6, fy + 3, 6, 4))
            # Rounded pixel flask belly
            belly = pygame.Rect(fx + 2, fy + 7, 14, 15)
            if filled:
                pygame.draw.rect(screen, (195, 28, 48), belly, border_radius=3)
                pygame.draw.rect(screen, (255, 78, 95), (fx + 4, fy + 9, 10, 6), border_radius=2)
                pygame.draw.rect(screen, (255, 240, 240), (fx + 5, fy + 10, 3, 3))
                pygame.draw.rect(screen, (245, 205, 110), belly, 2, border_radius=3)
            else:
                pygame.draw.rect(screen, (30, 32, 42), belly, border_radius=3)
                pygame.draw.rect(screen, (100, 102, 118), belly, 2, border_radius=3)

        # 5b. Coin counter right after the last flask (moves right when max_flasks grows)
        coins = int(getattr(self.player, "coins", 0))
        cx = fx_base + max_flasks * 24 + 12
        cy = fy_base + 4
        self._draw_coin_icon(screen, cx, cy)
        num_x = cx + 20
        num_y = cy + 7 - self.font_hud.get_height() // 2
        shadow = self.font_hud.render(str(coins), False, (30, 20, 10))
        screen.blit(shadow, (num_x + 1, num_y + 1))
        num_surf = self.font_hud.render(str(coins), False, (255, 225, 120))
        screen.blit(num_surf, (num_x, num_y))

        # 5c. Minimalist Bloodloss Gauge (shown ONLY while bloodloss > 0; auto-hidden otherwise!)
        bloodloss = float(getattr(self.player, "bloodloss", 0.0))
        next_badge_y = fy_base + 28
        if bloodloss > 0.5:
            bl_w, bl_h = 168, 7
            bl_x, bl_y = x, fy_base + 28
            bl_ratio = max(0.0, min(1.0, bloodloss / 100.0))
            pygame.draw.rect(screen, (26, 12, 16), (bl_x, bl_y, bl_w, bl_h), border_radius=2)
            fill_col = (255, 62, 82) if bl_ratio >= 0.75 else (196, 24, 46)
            pygame.draw.rect(
                screen,
                fill_col,
                (bl_x, bl_y, max(2, int(bl_w * bl_ratio)), bl_h),
                border_radius=2,
            )
            pygame.draw.rect(screen, (150, 38, 52), (bl_x, bl_y, bl_w, bl_h), 1, border_radius=2)
            # Tiny crimson blood droplet pixel marker beside the gauge
            dx, dy = bl_x + bl_w + 7, bl_y + 3
            pygame.draw.polygon(screen, (225, 36, 58), [(dx, dy - 4), (dx + 3, dy + 1), (dx, dy + 4), (dx - 3, dy + 1)])
            next_badge_y = bl_y + 13

        # 6. [DEBUG] indicator ONLY when debug mode (F1/TAB) is active (+ [FLY] badge when noclip flying)
        if god_mode:
            god_surf = self.font_hud.render("[DEBUG]", False, (80, 255, 120))
            badge_bg = pygame.Rect(
                x, next_badge_y, god_surf.get_width() + 12, god_surf.get_height() + 6
            )
            pygame.draw.rect(screen, (20, 45, 30), badge_bg, border_radius=4)
            pygame.draw.rect(screen, (80, 255, 120), badge_bg, 1, border_radius=4)
            screen.blit(god_surf, (badge_bg.x + 6, badge_bg.y + 3))
            if getattr(self.player, "is_flying", False):
                fly_surf = self.font_hud.render("[FLY]", False, (0, 225, 255))
                fly_bg = pygame.Rect(
                    badge_bg.right + 8,
                    badge_bg.y,
                    fly_surf.get_width() + 12,
                    badge_bg.height,
                )
                pygame.draw.rect(screen, (14, 34, 48), fly_bg, border_radius=4)
                pygame.draw.rect(screen, (0, 225, 255), fly_bg, 1, border_radius=4)
                screen.blit(fly_surf, (fly_bg.x + 6, fly_bg.y + 3))

    @staticmethod
    def _draw_coin_icon(screen, x, y):
        """14x14 pixel gold coin: dark outline, gold body, highlight dot & centre groove."""
        center = (x + 7, y + 7)
        pygame.draw.circle(screen, (70, 45, 10), center, 7)
        pygame.draw.circle(screen, (240, 190, 50), center, 6)
        pygame.draw.circle(screen, (255, 225, 110), center, 4)
        pygame.draw.rect(screen, (200, 145, 30), (x + 6, y + 4, 2, 6))
        pygame.draw.rect(screen, (255, 250, 220), (x + 3, y + 3, 2, 2))

    def _draw_boss_hp(self, screen):
        """
        Draw top-center Boss HP bar and state label (x = (WIDTH - bar_w) // 2, y = 25)
        Hidden while Boss is peacefully waiting for [E] Talk pre-battle dialogue.
        """
        if (
            self.boss is None
            or getattr(self.boss, "waiting_for_dialogue", False)
            or getattr(self.boss, "dormant", False)
            or getattr(self.boss, "state", "") == "DYING"
        ):
            return

        max_hp = max(1.0, float(getattr(self.boss, "max_health", 100)))
        cur_hp = max(0.0, min(max_hp, float(self.boss.boss_health)))
        disp_hp = max(cur_hp, min(max_hp, float(self.boss_display_hp)))

        bar_w, bar_h = 520, 24
        x = (WIDTH - bar_w) // 2
        y = 25

        intro_scale = max(0.0, min(1.0, float(getattr(self.boss, "intro_progress", 1.0))))
        cur_ratio = max(0.0, min(1.0, (cur_hp / max_hp) * intro_scale))
        disp_ratio = max(0.0, min(1.0, (disp_hp / max_hp) * intro_scale))

        pygame.draw.rect(screen, (35, 30, 45), (x, y, bar_w, bar_h), border_radius=4)
        if disp_ratio > 0:
            pygame.draw.rect(
                screen,
                (245, 215, 255),
                (x, y, int(bar_w * disp_ratio), bar_h),
                border_radius=4,
            )
        if cur_ratio > 0:
            boss_name_upper = str(getattr(self.boss, "boss_name", "")).upper()
            hp_col = (182, 22, 42) if "MOHG" in boss_name_upper else (165, 35, 185)
            pygame.draw.rect(
                screen,
                hp_col,
                (x, y, int(bar_w * cur_ratio), bar_h),
                border_radius=4,
            )
        pygame.draw.rect(
            screen, (245, 245, 250), (x, y, bar_w, bar_h), 2, border_radius=4
        )

        # Pure Visual Gauge Only: display ONLY Boss name (no numeric HP, fractions, or percentages!)
        boss_name = getattr(self.boss, "boss_name", "SANS")
        self.draw_text(
            screen, boss_name, self.font_hud, (15, 15, 25), (WIDTH // 2 + 1, y + bar_h // 2 + 1)
        )
        self.draw_text(
            screen, boss_name, self.font_hud, (255, 255, 255), (WIDTH // 2, y + bar_h // 2)
        )

        # Optional pure visual Stamina Bar directly under HP Bar (no numeric stamina text!)
        next_label_y = y + bar_h + 14
        max_stam = getattr(self.boss, "max_stamina", 0)
        if max_stam > 0:
            cur_stam = max(0, min(max_stam, getattr(self.boss, "stamina", 0)))
            stam_ratio = max(0.0, min(1.0, (cur_stam / max(1, max_stam)) * intro_scale))
            s_w = 340
            s_h = 12
            sx = (WIDTH - s_w) // 2
            sy = y + bar_h + 5

            pygame.draw.rect(screen, (24, 28, 42), (sx, sy, s_w, s_h), border_radius=3)
            if stam_ratio > 0:
                fill_col = (255, 215, 60) if cur_stam > max_stam * 0.25 else (75, 235, 255)
                pygame.draw.rect(
                    screen,
                    fill_col,
                    (sx, sy, max(2, int(s_w * stam_ratio)), s_h),
                    border_radius=3,
                )
            pygame.draw.rect(
                screen, (215, 235, 250), (sx, sy, s_w, s_h), 1, border_radius=3
            )

    # =========================================================================
    # Tutorial Prompt Dialog (TUTORIAL_PROMPT) & Guided Stage Banner
    # =========================================================================

    def draw_tutorial_prompt(self, screen, selected_option=0):
        self._prompt_overlay_surf.fill((10, 10, 20, 185))
        screen.blit(self._prompt_overlay_surf, (0, 0))

        box_w, box_h = 760, 400
        box_x = (WIDTH - box_w) // 2
        box_y = (HEIGHT - box_h) // 2
        dialog_rect = pygame.Rect(box_x, box_y, box_w, box_h)

        pygame.draw.rect(screen, (22, 26, 38), dialog_rect, border_radius=12)
        pygame.draw.rect(screen, (80, 130, 190), dialog_rect, 3, border_radius=12)

        self.draw_text(
            screen,
            "ENTER GUIDED TUTORIAL?",
            self.font_mid,
            (255, 215, 80),
            (WIDTH // 2, box_y + 65),
        )
        self.draw_text(
            screen,
            "5-Stage Interactive Training: Move, Jump, Pogo Slash, Perfect Parry & Portals",
            self.font_hud,
            (180, 205, 230),
            (WIDTH // 2, box_y + 145),
        )

        btn_w, btn_h = 280, 56
        btn_y = box_y + 240
        gap = 40
        yes_x = WIDTH // 2 - btn_w - gap // 2
        no_x = WIDTH // 2 + gap // 2

        yes_rect = pygame.Rect(yes_x, btn_y, btn_w, btn_h)
        no_rect = pygame.Rect(no_x, btn_y, btn_w, btn_h)

        is_yes = selected_option == 0
        yes_bg = (40, 110, 170) if is_yes else (32, 38, 52)
        yes_border = (100, 220, 255) if is_yes else (70, 80, 100)
        yes_text_color = (255, 255, 255) if is_yes else (170, 180, 200)
        pygame.draw.rect(screen, yes_bg, yes_rect, border_radius=8)
        pygame.draw.rect(
            screen, yes_border, yes_rect, 3 if is_yes else 1, border_radius=8
        )
        self.draw_text(
            screen,
            "YES (Play Tutorial)",
            self.font_small,
            yes_text_color,
            yes_rect.center,
        )

        is_no = selected_option == 1
        no_bg = (160, 55, 65) if is_no else (32, 38, 52)
        no_border = (255, 120, 130) if is_no else (70, 80, 100)
        no_text_color = (255, 255, 255) if is_no else (170, 180, 200)
        pygame.draw.rect(screen, no_bg, no_rect, border_radius=8)
        pygame.draw.rect(
            screen, no_border, no_rect, 3 if is_no else 1, border_radius=8
        )
        self.draw_text(
            screen,
            "NO (Skip to Main Game)",
            self.font_small,
            no_text_color,
            no_rect.center,
        )

        self.draw_text(
            screen,
            "LEFT / RIGHT or A / D: Select  |  ENTER: Confirm  |  Mouse Click Supported",
            self.font_hud,
            (130, 155, 185),
            (WIDTH // 2, box_y + 355),
        )

        return {"YES": yes_rect, "NO": no_rect}

    def draw_tutorial_stage_banner(
        self, screen, stage_title, primary_hint, secondary_hint="", completed=False
    ):
        """
        Draw the active Guided Tutorial stage banner at the top-center of the screen.
        """
        panel_w, panel_h = 720, 86
        panel_x = (WIDTH - panel_w) // 2
        panel_y = 18
        panel_rect = pygame.Rect(panel_x, panel_y, panel_w, panel_h)

        panel_surf = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        panel_surf.fill((14, 18, 32, 225))
        screen.blit(panel_surf, (panel_x, panel_y))

        border_col = (80, 255, 145) if completed else (90, 205, 255)
        pygame.draw.rect(screen, (32, 46, 74), panel_rect.inflate(4, 4), 2, border_radius=6)
        pygame.draw.rect(screen, border_col, panel_rect, 2, border_radius=6)

        title_col = (100, 255, 160) if completed else (255, 220, 85)
        self.draw_text(
            screen,
            stage_title,
            self.font_small,
            title_col,
            (WIDTH // 2, panel_y + 24),
        )
        self.draw_text(
            screen,
            primary_hint,
            self.font_hud,
            (240, 248, 255),
            (WIDTH // 2, panel_y + 50),
        )
        if secondary_hint:
            self.draw_text(
                screen,
                secondary_hint,
                self.font_hud,
                (120, 230, 255),
                (WIDTH // 2, panel_y + 70),
            )


# =============================================================================
# Unified Timed Fade Banner Manager (Boss Defeats & Charm Pickups)
# =============================================================================
class TimedBannerManager:
    """
    Renders non-overlapping timed screen banners with smooth fade-in / hold / fade-out:
      - Default 4.0s timeline: 0.30s fade-in -> 3.00s hold -> 0.70s fade-out.
      - Strictly clamped 0..255 alpha & Pixel Font (antialias=False).
      - Pause-aware: freezes elapsed timer while ESC / Inventory / Save / Shop /
        Dialogue / Waygate Modal / Map Transitions are active.
      - FIFO queue prevents simultaneous Boss defeat & Charm pickup banners from
        ever overlapping on screen.
    """

    def __init__(self):
        self.queue = []
        self.active = None
        self.font_demigod = get_pixel_font(52)
        self.font_boss = get_pixel_font(40)
        self.font_sub = get_pixel_font(18)
        self.font_charm = get_pixel_font(18)

    def clear(self):
        self.queue.clear()
        self.active = None

    @property
    def is_active(self):
        return self.active is not None

    def push(
        self,
        title,
        subtitle="",
        style="boss",
        duration=4.0,
        fade_in=0.30,
        fade_out=0.70,
        accent_color=None,
    ):
        title = str(title or "").strip()
        subtitle = str(subtitle or "").strip()
        if not title:
            return
        # Deduplicate back-to-back identical entries
        if self.active is not None and self.active["title"] == title and self.active["subtitle"] == subtitle:
            return
        for item in self.queue:
            if item["title"] == title and item["subtitle"] == subtitle:
                return

        dur = max(1.2, float(duration))
        fi = max(0.05, min(dur * 0.3, float(fade_in)))
        fo = max(0.10, min(dur * 0.4, float(fade_out)))
        entry = {
            "title": title,
            "subtitle": subtitle,
            "style": str(style or "boss"),
            "duration": dur,
            "fade_in": fi,
            "fade_out": fo,
            "accent": accent_color,
            "elapsed": 0.0,
        }
        if self.active is None:
            self.active = entry
        else:
            self.queue.append(entry)

    def update(self, dt, paused=False):
        if paused:
            return
        if self.active is None:
            if self.queue:
                self.active = self.queue.pop(0)
            return
        self.active["elapsed"] += max(0.0, float(dt))
        if self.active["elapsed"] >= self.active["duration"]:
            self.active = self.queue.pop(0) if self.queue else None

    def current_alpha(self):
        if self.active is None:
            return 0
        e = self.active["elapsed"]
        d = self.active["duration"]
        fi = self.active["fade_in"]
        fo = self.active["fade_out"]
        if e < fi:
            k = e / fi
        elif e > d - fo:
            k = (d - e) / fo
        else:
            k = 1.0
        return max(0, min(255, int(round(255.0 * max(0.0, min(1.0, k))))))

    def draw(self, screen):
        if self.active is None:
            return
        alpha = self.current_alpha()
        if alpha <= 2:
            return

        style = self.active["style"]
        title = self.active["title"]
        subtitle = self.active["subtitle"]
        accent = self.active["accent"]
        ratio = alpha / 255.0

        if style == "demigod":
            band_h = 112
            by = HEIGHT // 2 - band_h // 2
            band = pygame.Surface((WIDTH, band_h), pygame.SRCALPHA)
            band.fill((8, 6, 10, max(0, min(255, int(round(204 * ratio))))))
            gold_a = (200, 168, 107, alpha)
            crim_a = (230, 46, 77, max(0, min(255, int(round(190 * ratio)))))
            pygame.draw.line(band, gold_a, (140, 2), (WIDTH - 140, 2), 2)
            pygame.draw.line(band, gold_a, (140, band_h - 3), (WIDTH - 140, band_h - 3), 2)
            pygame.draw.line(band, crim_a, (220, 8), (WIDTH - 220, 8), 1)
            pygame.draw.line(band, crim_a, (220, band_h - 9), (WIDTH - 220, band_h - 9), 1)
            screen.blit(band, (0, by))

            sh = self.font_demigod.render(title, False, (48, 30, 14))
            fg = self.font_demigod.render(title, False, (228, 188, 104))
            sh.set_alpha(alpha)
            fg.set_alpha(alpha)
            screen.blit(sh, sh.get_rect(center=(WIDTH // 2 + 3, HEIGHT // 2 + 3)))
            screen.blit(fg, fg.get_rect(center=(WIDTH // 2, HEIGHT // 2)))
            return

        if style == "boss":
            band_h = 104 if subtitle else 82
            by = 108
            border_col = accent if accent is not None else (255, 215, 90)
            band = pygame.Surface((WIDTH, band_h), pygame.SRCALPHA)
            band.fill((10, 13, 24, max(0, min(255, int(round(208 * ratio))))))
            pygame.draw.line(band, (*border_col[:3], alpha), (180, 2), (WIDTH - 180, 2), 2)
            pygame.draw.line(band, (*border_col[:3], alpha), (180, band_h - 3), (WIDTH - 180, band_h - 3), 2)
            screen.blit(band, (0, by))

            t_cy = by + (36 if subtitle else band_h // 2)
            sh = self.font_boss.render(title, False, (18, 18, 28))
            fg = self.font_boss.render(title, False, border_col)
            sh.set_alpha(alpha)
            fg.set_alpha(alpha)
            screen.blit(sh, sh.get_rect(center=(WIDTH // 2 + 2, t_cy + 2)))
            screen.blit(fg, fg.get_rect(center=(WIDTH // 2, t_cy)))
            if subtitle:
                sub_s = self.font_sub.render(subtitle, False, (215, 240, 255))
                sub_s.set_alpha(alpha)
                screen.blit(sub_s, sub_s.get_rect(center=(WIDTH // 2, by + 76)))
            return

        # Compact sleek pill ("charm" / "portal")
        border_col = accent if accent is not None else (0, 216, 255)
        txt_s = self.font_charm.render(title, False, (238, 250, 255))
        bw = txt_s.get_width() + 32
        bh = txt_s.get_height() + 16
        bx = (WIDTH - bw) // 2
        by = 98
        pill = pygame.Surface((bw, bh), pygame.SRCALPHA)
        pill.fill((10, 14, 28, max(0, min(255, int(round(224 * ratio))))))
        pygame.draw.rect(pill, (*border_col[:3], alpha), (0, 0, bw, bh), 2, border_radius=4)
        txt_s.set_alpha(alpha)
        pill.blit(txt_s, (16, 8))
        screen.blit(pill, (bx, by))


# =============================================================================
# Shared Full-Screen Pixel-Font Boss Title Card (Sans / Vergil / Mohg)
# =============================================================================
def draw_boss_title_card(screen, surf, style, tc_t, font_sub, font_main):
    """
    Unified programmatic Boss Title Card renderer (antialias=False Pixel Font):
      - 'sans'  : 2.00s pure-white minimalist ('The weakest ?' / 'Sans')
      - 'vergil': 2.10s abyssal navy + diagonal cyan-purple fissure ('The Alpha and the Omega' / 'VERGIL')
      - 'mohg'  : 2.10s obsidian-crimson + horizontal crimson-gold blood-flame fissure ('Lord of Blood' / 'Mohg')
    """
    t = max(0.0, float(tc_t))
    if style == "vergil":
        if t < 0.35:
            bg_alpha = int(255 * min(1.0, t / 0.28))
        elif t > 1.75:
            bg_alpha = int(255 * max(0.0, 1.0 - (t - 1.75) / 0.35))
        else:
            bg_alpha = 255

        bg_alpha = max(0, min(255, bg_alpha))
        surf.fill((8, 10, 18, bg_alpha))

        slash_p = min(1.0, t / 0.25)
        close_p = max(0.0, min(1.0, (t - 1.75) / 0.35))
        line_alpha = max(0, min(255, int(bg_alpha * (1.0 - close_p * 0.85))))
        x_start = int(WIDTH * (0.04 + 0.44 * close_p))
        x_end = int(WIDTH * (0.04 + 0.92 * slash_p - 0.44 * close_p))
        y_start = int(HEIGHT * 0.54 + 42)
        y_end = int(HEIGHT * 0.46 - 42)
        if x_end > x_start and line_alpha > 8:
            pygame.draw.line(surf, (106, 13, 173, line_alpha), (x_start, y_start), (x_end, y_end), 9 if t < 0.35 else 5)
            pygame.draw.line(surf, (0, 216, 255, line_alpha), (x_start, y_start), (x_end, y_end), 5 if t < 0.35 else 2)
            if t < 0.38:
                pygame.draw.line(surf, (235, 252, 255, line_alpha), (x_start, y_start), (x_end, y_end), 2)

        if t >= 0.35:
            sub_a = max(0, min(bg_alpha, int(255 * min(1.0, (t - 0.35) / 0.22))))
            sub_surf = font_sub.render("The Alpha and the Omega", False, (160, 200, 255))
            sub_surf.set_alpha(sub_a)
            surf.blit(sub_surf, sub_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 70)))

        if t >= 0.72:
            main_a = max(0, min(bg_alpha, int(255 * min(1.0, (t - 0.72) / 0.12))))
            shadow_surf = font_main.render("VERGIL", False, (0, 216, 255))
            shadow_surf.set_alpha(int(main_a * 0.85))
            main_surf = font_main.render("VERGIL", False, (255, 255, 255))
            main_surf.set_alpha(main_a)
            surf.blit(shadow_surf, shadow_surf.get_rect(center=(WIDTH // 2 + 4, HEIGHT // 2 + 39)))
            surf.blit(main_surf, main_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 35)))

        screen.blit(surf, (0, 0))
        return

    if style == "mohg":
        if t < 0.35:
            bg_alpha = int(255 * min(1.0, t / 0.28))
        elif t > 1.75:
            bg_alpha = int(255 * max(0.0, 1.0 - (t - 1.75) / 0.35))
        else:
            bg_alpha = 255

        bg_alpha = max(0, min(255, bg_alpha))
        surf.fill((10, 4, 8, bg_alpha))

        # Crimson & Antique-Gold horizontal Blood-Flame Fissure Line (matching Vergil's pacing)
        slash_p = min(1.0, t / 0.25)
        close_p = max(0.0, min(1.0, (t - 1.75) / 0.35))
        line_alpha = max(0, min(255, int(bg_alpha * (1.0 - close_p * 0.85))))
        x_start = int(WIDTH * (0.06 + 0.42 * close_p))
        x_end = int(WIDTH * (0.06 + 0.88 * slash_p - 0.42 * close_p))
        y_mid = HEIGHT // 2 - 14
        if x_end > x_start and line_alpha > 8:
            # Outer crimson bloodflame aura + antique gold accent rule
            pygame.draw.line(surf, (140, 14, 30, line_alpha), (x_start, y_mid), (x_end, y_mid), 9 if t < 0.35 else 5)
            pygame.draw.line(surf, (230, 46, 77, line_alpha), (x_start, y_mid), (x_end, y_mid), 5 if t < 0.35 else 2)
            pygame.draw.line(surf, (200, 168, 107, line_alpha), (x_start + 24, y_mid - 6), (max(x_start + 24, x_end - 24), y_mid - 6), 1)
            pygame.draw.line(surf, (200, 168, 107, line_alpha), (x_start + 24, y_mid + 6), (max(x_start + 24, x_end - 24), y_mid + 6), 1)
            if t < 0.38:
                pygame.draw.line(surf, (255, 224, 175, line_alpha), (x_start, y_mid), (x_end, y_mid), 2)

        # Top Subtitle: 'Lord of Blood' (#C8A86B Antique Gold)
        if t >= 0.35:
            sub_a = max(0, min(bg_alpha, int(255 * min(1.0, (t - 0.35) / 0.22))))
            sub_surf = font_sub.render("Lord of Blood", False, (200, 168, 107))
            sub_surf.set_alpha(sub_a)
            surf.blit(sub_surf, sub_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 70)))

        # Bottom Main Title: 'Mohg' (#FFF5EB with #E62E4D crimson pixel shadow)
        if t >= 0.72:
            main_a = max(0, min(bg_alpha, int(255 * min(1.0, (t - 0.72) / 0.12))))
            shadow_surf = font_main.render("Mohg", False, (230, 46, 77))
            shadow_surf.set_alpha(int(main_a * 0.90))
            main_surf = font_main.render("Mohg", False, (255, 245, 235))
            main_surf.set_alpha(main_a)
            surf.blit(shadow_surf, shadow_surf.get_rect(center=(WIDTH // 2 + 4, HEIGHT // 2 + 39)))
            surf.blit(main_surf, main_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 35)))

        screen.blit(surf, (0, 0))
        return

    # Default: Sans Pure-White Minimalist Title Card ('The weakest ?' / 'Sans')
    if t < 0.25:
        bg_alpha = int(255 * (t / 0.25))
    elif t > 1.70:
        bg_alpha = int(255 * max(0.0, 1.0 - (t - 1.70) / 0.30))
    else:
        bg_alpha = 255

    bg_alpha = max(0, min(255, bg_alpha))
    surf.fill((255, 255, 255, bg_alpha))
    if t >= 0.25:
        sub_a = min(bg_alpha, max(0, min(255, int(255 * min(1.0, (t - 0.25) / 0.15)))))
        sub_surf = font_sub.render("The weakest ?", False, (0, 0, 0))
        sub_surf.set_alpha(sub_a)
        surf.blit(sub_surf, sub_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 65)))
    if t >= 0.60:
        main_a = min(bg_alpha, max(0, min(255, int(255 * min(1.0, (t - 0.60) / 0.10)))))
        main_surf = font_main.render("Sans", False, (0, 0, 0))
        main_surf.set_alpha(main_a)
        surf.blit(main_surf, main_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 30)))
    screen.blit(surf, (0, 0))
