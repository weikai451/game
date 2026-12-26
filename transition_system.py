import math
import os
import random
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from VFX import draw_floating_prompt_box, PortalTeleportVFX

_WAYGATE_FRAME_CACHE = {}


def _get_waygate_frames(dormant=False):
    key = "dormant" if dormant else "active"
    if key in _WAYGATE_FRAME_CACHE:
        return _WAYGATE_FRAME_CACHE[key]
    fname = "waygate_dormant.png" if dormant else "waygate_active.png"
    n_frames = 2 if dormant else 6
    path = os.path.join("assets", "sprites", "sewer", fname)
    frames = []
    if os.path.exists(path):
        sheet = pygame.image.load(path).convert_alpha()
        sw, sh = sheet.get_size()
        fw = max(1, sw // n_frames)
        for i in range(n_frames):
            if i * fw + fw <= sw:
                frames.append(sheet.subsurface(pygame.Rect(i * fw, 0, fw, sh)).copy())
    _WAYGATE_FRAME_CACHE[key] = frames
    return frames


class MapTrigger:
    """
    Stage Portal / Map Transition Trigger:
    - Completely hidden and non-interactable until `unlock(vfx_group)` is triggered
      upon completing the current stage's clear condition.
    - Plays a materializing scale-in & particle convergence animation upon unlock.
    - Shows `[E] Enter Portal` when the player stands near an unlocked portal.
    """

    def __init__(
        self,
        rect,
        target_map,
        spawn_pos,
        require_boss_dead=False,
        boss_type=None,
        name="Portal",
        unlocked=False,
        trigger_mode="interact",
        hidden=False,
        portal_style="default",
        dormant=False,
    ):
        self.rect = rect if isinstance(rect, pygame.Rect) else pygame.Rect(rect)
        self.interaction_rect = self.rect.inflate(36, 20)
        self.target_map = target_map
        self.spawn_pos = spawn_pos
        self.require_boss_dead = require_boss_dead
        self.boss_type = boss_type
        self.name = name
        self.trigger_mode = trigger_mode  # "interact" ([E]), "collision" (auto overlap), "hole_jump" (overlap + jump)
        self.hidden = bool(hidden)
        self.portal_style = str(portal_style or "default")  # "default", "waygate", "waygate_return"
        self.dormant = bool(dormant)

        self.unlocked = bool(unlocked)
        self.unlock_anim_timer = 0.65 if self.unlocked else 0.0
        self.can_interact = False
        self.anim_timer = 0.0

    def unlock(self, vfx_group=None):
        """Reveal and activate this portal with a particle convergence burst."""
        if self.unlocked:
            return False
        self.unlocked = True
        self.unlock_anim_timer = 0.0
        if vfx_group is not None:
            vfx_group.add(
                PortalTeleportVFX(
                    self.rect.centerx,
                    self.rect.bottom,
                    duration=0.75,
                    mode="arrive",
                )
            )
        return True

    def is_locked(self, boss=None):
        if not self.unlocked:
            return True
        return bool(self.require_boss_dead and boss is not None and boss.alive())

    def update(self, raw_dt, player_rect):
        if not self.unlocked:
            self.can_interact = False
            return
        self.anim_timer += raw_dt
        if self.unlock_anim_timer < 0.65:
            self.unlock_anim_timer = min(0.65, self.unlock_anim_timer + raw_dt)
        hit_rect = self.interaction_rect if self.trigger_mode == "interact" else self.rect
        self.can_interact = hit_rect.colliderect(player_rect)

    def can_trigger(self, player_rect, boss=None):
        """Only allow portal interaction after the portal is unlocked and player is in range."""
        if not self.unlocked:
            return False
        hit_rect = self.interaction_rect if self.trigger_mode == "interact" else self.rect
        if not hit_rect.colliderect(player_rect):
            return False
        if self.is_locked(boss):
            return False
        return True

    def draw(self, screen, camera_x, camera_y, font, boss=None):
        """Render pixel-art portal body & aura (prompts are rendered in draw_prompt() above darkness!)."""
        if self.trigger_mode == "hole_jump":
            return
        if self.hidden or not self.unlocked:
            return

        if self.portal_style in ("waygate", "waygate_return"):
            self._draw_waygate(screen, camera_x, camera_y, font, boss=boss)
            return

        if self.portal_style == "return_1f":
            self._draw_return_1f(screen, camera_x, camera_y, boss=boss)
            return

        if self.portal_style in ("vergil_rift", "vergil_return"):
            self._draw_vergil_rift(screen, camera_x, camera_y, boss=boss)
            return

        cx, cy = self.rect.center
        sx = int(round(cx - camera_x))
        locked = self.is_locked(boss)

        # Smooth pixel scale-in reveal animation (0.0 -> 0.65s)
        reveal = min(1.0, self.unlock_anim_timer / 0.65)
        scale_t = 0.18 + 0.82 * (1.0 - (1.0 - reveal) ** 3)

        pw, ph = 52, 76
        low_w, low_h = pw // 2, ph // 2
        low_surf = pygame.Surface((low_w, low_h), pygame.SRCALPHA)
        lcx, lcy = low_w // 2, low_h // 2

        outer_col = (255, 85, 95, 185) if locked else (90, 225, 255, 215)
        inner_col = (180, 50, 70, 150) if locked else (165, 105, 255, 195)
        pulse = int(math.sin(self.anim_timer * 5.0) * 2)

        pygame.draw.ellipse(
            low_surf,
            outer_col,
            (3, 3 - pulse // 2, low_w - 6, low_h - 6 + pulse),
            2,
        )
        pygame.draw.ellipse(
            low_surf,
            inner_col,
            (7, 8, low_w - 14, low_h - 16),
            2,
        )
        pygame.draw.ellipse(
            low_surf,
            (230, 250, 255, 115) if not locked else (255, 140, 140, 80),
            (10, 13, low_w - 20, low_h - 26),
        )

        # Orbiting pixel sparks
        for i in range(4):
            ang = self.anim_timer * 3.5 + i * (math.pi * 0.5)
            px = int(lcx + math.cos(ang) * (low_w * 0.38))
            py = int(lcy + math.sin(ang) * (low_h * 0.40))
            low_surf.fill((245, 255, 255, 240), pygame.Rect(px, py, 2, 2))

        cur_w = max(4, int(round(pw * scale_t)))
        cur_h = max(6, int(round(ph * scale_t)))
        hi_surf = pygame.transform.scale(low_surf, (cur_w, cur_h))
        screen.blit(hi_surf, (sx - cur_w // 2, self.rect.bottom - camera_y - cur_h))

    def _draw_return_1f(self, screen, camera_x, camera_y, boss=None):
        """
        Distinct cool cyan & warm-white ancient stone return portal (Sewer End -> 1F).
        Anchored strictly at midbottom = self.rect.midbottom (0px floating/sinking).
        """
        cx = self.rect.centerx
        sx = int(round(cx - camera_x))
        by = int(round(self.rect.bottom - camera_y))
        sw, sh = screen.get_size()
        if sx < -120 or sx > sw + 120 or by < -40 or by > sh + 160:
            return

        t = self.anim_timer
        # Crisp 1x -> 2x NEAREST stone arch with cyan-white ascending light vortex
        low_w, low_h = 36, 64
        low = pygame.Surface((low_w, low_h), pygame.SRCALPHA)
        # Stepped stone plinth grounded at bottom row (y = low_h - 1)
        pygame.draw.rect(low, (74, 86, 108), (2, low_h - 4, low_w - 4, 4))
        pygame.draw.rect(low, (124, 144, 172), (4, low_h - 6, low_w - 8, 2))
        # Twin pale carved stone pillars + pointed arch cap
        pygame.draw.rect(low, (82, 94, 118), (5, 14, 5, low_h - 18))
        pygame.draw.rect(low, (82, 94, 118), (low_w - 10, 14, 5, low_h - 18))
        pygame.draw.rect(low, (148, 168, 196), (6, 15, 2, low_h - 20))
        pygame.draw.rect(low, (148, 168, 196), (low_w - 9, 15, 2, low_h - 20))
        pygame.draw.polygon(
            low,
            (96, 112, 140),
            [(4, 16), (low_w // 2, 2), (low_w - 4, 16), (low_w - 8, 18), (low_w // 2, 8), (8, 18)],
        )
        pygame.draw.polygon(low, (195, 224, 245), [(low_w // 2, 4), (low_w // 2 + 2, 8), (low_w // 2, 11), (low_w // 2 - 2, 8)])

        # Inner glowing cyan-white portal aperture
        pulse = int(round(math.sin(t * 4.5) * 1.0))
        inner = pygame.Rect(10, 16, low_w - 20, low_h - 22)
        pygame.draw.rect(low, (12, 54, 88, 220), inner)
        pygame.draw.rect(low, (0, 216, 255, 235), inner, 1)
        pygame.draw.ellipse(low, (95, 238, 255, 195), inner.inflate(-3, -4 + pulse))
        pygame.draw.ellipse(low, (235, 252, 255, 230), inner.inflate(-8, -14))
        # Subtle dark silhouette outline around stone base
        pygame.draw.rect(low, (22, 28, 42), (2, low_h - 4, low_w - 4, 4), 1)

        hi = pygame.transform.scale(low, (low_w * 2, low_h * 2))
        screen.blit(hi, (sx - hi.get_width() // 2, by - hi.get_height()))

        # Rising cyan-white pixel light motes
        for i in range(6):
            p = (t * 0.65 + i * 0.29) % 1.0
            mx = sx + int(math.sin(t * 2.4 + i * 1.7) * 24)
            my = by - 12 - int(p * 114)
            col = (235, 252, 255) if i % 2 == 0 else (0, 216, 255)
            pygame.draw.rect(screen, col, (mx - 1, my - 1, 3, 3))

    def _draw_vergil_rift(self, screen, camera_x, camera_y, boss=None):
        """
        Yamato Dimensional Rift Portal (4F Throne Room -> Vergil Arena, and Return Rift):
        - Sharp jagged vertical spatial tear in deep void-violet (#100C26 / #6A0DAD),
          electric cyan (#00D8FF) and silver-white core (#EBFBFF), 1x -> 2x NEAREST.
        - Grounded strictly at midbottom = self.rect.midbottom (0px floating/sinking).
        - When dormant (Vergil already defeated), displays a calm silver-blue afterglow.
        """
        cx = self.rect.centerx
        sx = int(round(cx - camera_x))
        by = int(round(self.rect.bottom - camera_y))
        sw, sh = screen.get_size()
        if sx < -140 or sx > sw + 140 or by < -40 or by > sh + 180:
            return

        t = self.anim_timer
        calm = bool(self.dormant)
        pulse = 0.5 + 0.5 * math.sin(t * (2.6 if calm else 5.2))

        low_w, low_h = 44, 68
        low = pygame.Surface((low_w, low_h), pygame.SRCALPHA)
        lcx = low_w // 2
        lcy = low_h // 2 + 2

        # Grounded stone-shard / dimensional anchor base strictly at bottom row (y = low_h - 1)
        pygame.draw.ellipse(
            low,
            (18, 28, 56, 175) if calm else (22, 48, 86, 210),
            (6, low_h - 6, low_w - 12, 6),
        )
        pygame.draw.line(
            low,
            (120, 175, 225, 190) if calm else (0, 216, 255, 235),
            (10, low_h - 3),
            (low_w - 10, low_h - 3),
            1,
        )

        # Outer violet-indigo dimensional halo diamond
        w_out = int((13 if calm else 16) + 2 * pulse)
        h_out = 29
        outer_pts = [
            (lcx, lcy - h_out),
            (lcx + w_out, lcy - 7),
            (lcx + w_out - 3, lcy + 8),
            (lcx, lcy + h_out - 2),
            (lcx - w_out + 3, lcy + 8),
            (lcx - w_out, lcy - 7),
        ]
        # Inner jagged Yamato rift tear
        w_mid = max(6, w_out - 5)
        mid_pts = [
            (lcx + 1, lcy - h_out + 3),
            (lcx + w_mid, lcy - 5),
            (lcx + w_mid - 2, lcy + 7),
            (lcx - 1, lcy + h_out - 5),
            (lcx - w_mid + 2, lcy + 7),
            (lcx - w_mid, lcy - 5),
        ]
        core_pts = [
            (lcx, lcy - h_out + 8),
            (lcx + max(3, w_mid - 4), lcy),
            (lcx, lcy + h_out - 10),
            (lcx - max(3, w_mid - 4), lcy),
        ]

        if calm:
            pygame.draw.polygon(low, (26, 36, 68, 165), outer_pts)
            pygame.draw.polygon(low, (98, 148, 215, 200), outer_pts, 1)
            pygame.draw.polygon(low, (12, 16, 34, 235), mid_pts)
            pygame.draw.polygon(low, (145, 208, 245, 215), mid_pts, 1)
            pygame.draw.polygon(low, (215, 238, 255, 195), core_pts)
        else:
            pygame.draw.polygon(low, (78, 24, 152, 195), outer_pts)
            pygame.draw.polygon(low, (0, 216, 255, 240), outer_pts, 1)
            pygame.draw.polygon(low, (10, 10, 26, 245), mid_pts)
            pygame.draw.polygon(low, (115, 235, 255, 245), mid_pts, 1)
            pygame.draw.polygon(low, (235, 252, 255, 235), core_pts)
            # Crisp diagonal Yamato slash-crack lines cutting across the tear
            pygame.draw.line(low, (0, 216, 255, 225), (lcx - 14, lcy + 10), (lcx + 14, lcy - 12), 1)
            pygame.draw.line(low, (165, 115, 255, 200), (lcx - 11, lcy - 14), (lcx + 12, lcy + 9), 1)

        hi = pygame.transform.scale(low, (low_w * 2, low_h * 2))
        screen.blit(hi, (sx - hi.get_width() // 2, by - hi.get_height()))

        # Orbiting electric-cyan & silver pixel slash motes
        n_motes = 4 if calm else 8
        for i in range(n_motes):
            ang = t * (1.8 if calm else 3.6) + i * (math.tau / n_motes)
            mx = sx + int(math.cos(ang) * (24 + 8 * math.sin(t * 2.0 + i)))
            my = by - 66 + int(math.sin(ang) * 46)
            col = (180, 225, 255) if calm else ((235, 252, 255) if i % 3 == 0 else ((0, 216, 255) if i % 2 == 0 else (150, 95, 255)))
            pygame.draw.rect(screen, col, (mx - 1, my - 1, 3, 3))

    def draw_prompt(self, screen, camera_x, camera_y, font, boss=None, player_rect=None):
        """
        Render floating interaction prompt strictly in WORLD coordinates (subtracts camera_y
        exactly once!) and ABOVE darkness overlays. Shares the exact same can_trigger()
        predicate as pressing [E] so visibility and interaction are 100% single-source-of-truth.
        """
        if not self.unlocked:
            return
        if player_rect is not None:
            in_range = self.can_trigger(player_rect, boss=boss)
        else:
            in_range = self.can_interact and not self.is_locked(boss)
        if not in_range:
            return

        cx = self.rect.centerx
        if self.trigger_mode == "hole_jump":
            draw_floating_prompt_box(
                screen,
                cx,
                self.rect.top - 18,
                camera_x,
                camera_y,
                "[S + SPACE]",
                font,
                border_color=(255, 210, 90),
                text_color=(255, 248, 220),
            )
            return

        if self.hidden or self.trigger_mode != "interact":
            return

        if self.portal_style == "waygate":
            draw_floating_prompt_box(
                screen,
                cx,
                self.rect.top - 14,
                camera_x,
                camera_y,
                "[E] ENTER",
                font,
                border_color=(200, 168, 107),
                text_color=(250, 240, 216),
            )
            return

        if self.portal_style == "waygate_return":
            draw_floating_prompt_box(
                screen,
                cx,
                self.rect.top - 14,
                camera_x,
                camera_y,
                "[E] RETURN",
                font,
                border_color=(230, 46, 77),
                text_color=(250, 236, 224),
            )
            return

        if self.portal_style == "return_1f":
            draw_floating_prompt_box(
                screen,
                cx,
                self.rect.top - 14,
                camera_x,
                camera_y,
                "[E] RETURN TO 1F",
                font,
                border_color=(0, 216, 255),
                text_color=(238, 252, 255),
            )
            return

        if self.portal_style == "vergil_rift":
            draw_floating_prompt_box(
                screen,
                cx,
                self.rect.top - 14,
                camera_x,
                camera_y,
                "[E] ENTER",
                font,
                border_color=(0, 216, 255),
                text_color=(238, 252, 255),
            )
            return

        if self.portal_style == "vergil_return":
            draw_floating_prompt_box(
                screen,
                cx,
                self.rect.top - 14,
                camera_x,
                camera_y,
                "[E] RETURN",
                font,
                border_color=(0, 216, 255),
                text_color=(238, 252, 255),
            )
            return

        reveal = min(1.0, self.unlock_anim_timer / 0.65)
        if reveal >= 0.45:
            prompt_y = min(self.rect.top, self.rect.bottom - 76) - 8
            draw_floating_prompt_box(
                screen,
                cx,
                prompt_y,
                camera_x,
                camera_y,
                "[E]",
                font,
                border_color=(140, 225, 255),
                text_color=(245, 252, 255),
            )

    def _draw_waygate(self, screen, camera_x, camera_y, font, boss=None):
        """
        Elden Ring–inspired Blood-Stained Sending Gate (Waygate):
        Uses pre-baked 1x->3x NEAREST carved rune stone sprite sheets (zero per-frame pixel loops!)
        plus drifting crimson embers & blood mist particles.
        """
        cx = self.rect.centerx
        sx = int(round(cx - camera_x))
        by = int(round(self.rect.bottom - camera_y))
        sw, sh = screen.get_size()
        if sx < -140 or sx > sw + 140 or by < -40 or by > sh + 180:
            return

        locked = self.is_locked(boss)
        t = self.anim_timer
        is_return = self.portal_style == "waygate_return"

        frames = _get_waygate_frames(dormant=(self.dormant or locked))
        arch_top = by - 144
        if frames:
            fps = 2.0 if (self.dormant or locked) else 7.5
            idx = max(0, min(len(frames) - 1, int(t * fps) % len(frames)))
            img = frames[idx]
            arch_top = by - img.get_height()
            screen.blit(img, (sx - img.get_width() // 2, arch_top))
        else:
            pygame.draw.rect(screen, (62, 54, 68), (sx - 40, by - 126, 80, 126), 4)
            arch_top = by - 126

        # Drifting crimson embers & blood-mist wisps around the stone arch
        if not locked:
            ember_count = 3 if self.dormant else 8
            for i in range(ember_count):
                phase = (t * 0.55 + i * 0.37) % 1.0
                ex = sx + int(math.sin(t * 2.1 + i * 1.9) * 38)
                ey = by - 14 - int(phase * 134)
                col = (255, 86, 98) if i % 2 == 0 else (200, 32, 52)
                sz = 3 if phase < 0.7 else 2
                pygame.draw.rect(screen, col, (ex - sz // 2, ey - sz // 2, sz, sz))

    def draw_debug(self, screen, camera_x, camera_y, boss=None):
        """Draw portal bounds in Debug Mode (dim gray when hidden/locked, bright green when unlocked)."""
        screen_rect = self.rect.move(-camera_x, -camera_y)
        ir = self.interaction_rect.move(-camera_x, -camera_y)
        if self.trigger_mode == "hole_jump":
            pygame.draw.rect(screen, (255, 190, 50), screen_rect, 2)
        elif not self.unlocked:
            pygame.draw.rect(screen, (110, 110, 130), screen_rect, 1)
        else:
            color = (255, 80, 80) if self.is_locked(boss) else (80, 255, 160)
            pygame.draw.rect(screen, color, screen_rect, 2)
            if self.trigger_mode == "interact":
                pygame.draw.rect(screen, (180, 120, 255), ir, 1)


def find_interactable_portal(player, triggers, boss=None):
    """
    尋找玩家當前所處互動範圍內的傳送門 (供按下 E 鍵時觸發)
    """
    player_rect = getattr(player, "collision_rect", player.rect)
    for trigger in triggers:
        if trigger.trigger_mode == "interact" and trigger.can_trigger(player_rect, boss):
            return trigger
    return None


def find_collision_portal(player, triggers, boss=None):
    """Find an unlocked collision-triggered portal currently overlapping the player."""
    player_rect = getattr(player, "collision_rect", player.rect)
    for trigger in triggers:
        if trigger.trigger_mode == "collision" and trigger.can_trigger(player_rect, boss):
            return trigger
    return None


def find_hole_interact_trigger(player, triggers, boss=None):
    """Find an unlocked sewer/hole trigger currently overlapping the player (for S + SPACE)."""
    player_rect = getattr(player, "collision_rect", player.rect)
    for trigger in triggers:
        if trigger.trigger_mode == "hole_jump" and trigger.can_trigger(player_rect, boss):
            return trigger
    return None


def find_hole_jump_trigger(player, triggers, boss=None, jump_pressed=False):
    """Find a hidden hole trigger when the player overlaps it and jumps (is_jumping / velocity_y < 0)."""
    player_rect = getattr(player, "collision_rect", player.rect)
    vy = getattr(player, "velocity_y", 0.0)
    is_jumping_up = (
        (bool(getattr(player, "is_jumping", False)) and vy < 0.0)
        or (jump_pressed and vy < 0.0)
    )
    if not is_jumping_up:
        return None
    for trigger in triggers:
        if trigger.trigger_mode == "hole_jump" and trigger.can_trigger(player_rect, boss):
            return trigger
    return None


def check_map_transitions(player, triggers, boss=None):
    """相容舊版輔助函式名稱"""
    return find_interactable_portal(player, triggers, boss)


class TransitionManager:
    """
    處理傳送門切換與死亡重生時的過場動畫：
    - mode="PORTAL"：像素風圓形遮罩收縮 (Pixelated Iris Wipe) + 淡出淡入，同時鎖定玩家控制
    - mode="RESPAWN"：類魂 (Soul-like) 死亡淡出黑幕 + 提示文字 -> 重置關卡與檢查點重生
    """

    # FALL mode (basement hole drop) timings, seconds
    FALL_OUT_TIME = 0.35
    FALL_HOLD_TIME = 0.90
    FALL_IN_TIME = 0.15

    def __init__(self, fade_speed=460.0):
        self.fade_speed = fade_speed
        self.alpha = 0.0
        self.state = "IDLE"  # IDLE, FADING_OUT, HOLD (FALL only), FADING_IN
        self.hold_timer = 0.0
        rng = random.Random(7)
        self._fall_streaks = [  # [x, y, length, upward speed px/s]
            [rng.randrange(WIDTH), rng.randrange(HEIGHT), rng.randint(14, 60), rng.randint(380, 820)]
            for _ in range(28)
        ]
        self.mode = "PORTAL"
        self.banner_text = ""
        self.pending_trigger = None
        self.focus_screen_pos = (WIDTH // 2, HEIGHT // 2)
        self.overlay = pygame.Surface((WIDTH, HEIGHT))
        self.overlay.fill((0, 0, 0))
        self._waygate_veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._waygate_ring = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.iris_low_w = WIDTH // 4
        self.iris_low_h = HEIGHT // 4
        self.iris_low_surf = pygame.Surface(
            (self.iris_low_w, self.iris_low_h), pygame.SRCALPHA
        )
        self._banner_font = get_pixel_font(33)

    @property
    def is_transitioning(self):
        return self.state != "IDLE"

    @property
    def isTransitioning(self):
        return self.state != "IDLE"

    def start(
        self,
        trigger,
        mode="PORTAL",
        focus_screen_pos=None,
        banner_text="",
    ):
        """開始轉場"""
        if self.state == "IDLE":
            self.pending_trigger = trigger
            self.mode = mode
            self.banner_text = banner_text
            if focus_screen_pos is not None:
                self.focus_screen_pos = (
                    int(focus_screen_pos[0]),
                    int(focus_screen_pos[1]),
                )
            else:
                self.focus_screen_pos = (WIDTH // 2, HEIGHT // 2)
            self.state = "FADING_OUT"

    def update(self, raw_dt, on_map_switch):
        """
        更新轉場進度
        """
        if self.mode == "FALL":
            self._update_fall(raw_dt, on_map_switch)
            return
        speed =self.fade_speed if self.mode == "PORTAL" else (self.fade_speed * 0.78)
        if self.state == "FADING_OUT":
            self.alpha += speed * raw_dt
            if self.alpha >= 255.0:
                self.alpha = 255.0
                if self.pending_trigger is not None:
                    on_map_switch(self.pending_trigger)
                    self.pending_trigger = None
                self.state = "FADING_IN"

        elif self.state == "FADING_IN":
            self.alpha -= speed * raw_dt
            if self.alpha <= 0.0:
                self.alpha = 0.0
                self.state = "IDLE"
                self.banner_text = ""

    def _update_fall(self, raw_dt, on_map_switch):
        """FALL：黑幕從上往下蓋 -> 全黑掉落 (HOLD) -> 快速退黑幕，交給手電筒打開"""
        if self.state == "FADING_OUT":
            self.alpha += 255.0 / self.FALL_OUT_TIME * raw_dt
            if self.alpha >= 255.0:
                self.alpha = 255.0
                if self.pending_trigger is not None:
                    on_map_switch(self.pending_trigger)
                    self.pending_trigger = None
                self.hold_timer = 0.0
                self.state = "HOLD"
        elif self.state == "HOLD":
            self.hold_timer += raw_dt
            for s in self._fall_streaks:
                s[1] -= s[3] * raw_dt
                if s[1] + s[2] < 0:
                    s[1] += HEIGHT + s[2]
            if self.hold_timer >= self.FALL_HOLD_TIME:
                self.state = "FADING_IN"
        elif self.state == "FADING_IN":
            self.alpha -= 255.0 / self.FALL_IN_TIME * raw_dt
            if self.alpha <= 0.0:
                self.alpha = 0.0
                self.state = "IDLE"
                self.banner_text = ""

    def _draw_fall(self, screen):
        if self.state == "FADING_OUT":
            # 黑色矩形從頂端往下長 (easeIn 加速，像往下掉)
            p = max(0.0, min(1.0, self.alpha / 255.0))
            h = int(HEIGHT * (p * p))
            if h > 0:
                pygame.draw.rect(screen, (0, 0, 0), (0, 0, WIDTH, h))
            return
        if self.state == "HOLD":
            screen.fill((0, 0, 0))
            for x, y, length, _spd in self._fall_streaks:
                pygame.draw.line(
                    screen, (150, 150, 160), (int(x), int(y)), (int(x), int(y + length)), 1
                )
            # 中央淡淡的 B1
            fade = max(
                0.0,
                min(1.0, self.hold_timer / 0.3)
                * min(1.0, (self.FALL_HOLD_TIME - self.hold_timer) / 0.3),
            )
            if fade > 0.0:
                txt = self._banner_font.render("B1", False, (200, 200, 210))
                txt.set_alpha(max(0, min(255, int(150 * fade))))
                screen.blit(txt, txt.get_rect(center=(WIDTH // 2, HEIGHT // 2)))
            return
        self.overlay.set_alpha(max(0, min(255, int(self.alpha))))
        screen.blit(self.overlay, (0, 0))

    def draw(self, screen):
        """在畫面最上層繪製像素風圓形收縮遮罩 (Iris Wipe) 或淡出黑幕"""
        if self.mode == "FALL" and self.state != "IDLE":
            self._draw_fall(screen)
            return
        if self.alpha <= 0.0:
            return

        progress = max(0.0, min(1.0, self.alpha / 255.0))

        if self.mode == "PORTAL":
            # 像素風圓形遮罩收縮 (Pixelated Iris Wipe)
            self.iris_low_surf.fill((6, 8, 18, int(min(255, progress * 270))))
            max_r = int(math.hypot(self.iris_low_w, self.iris_low_h) * 0.65)
            cur_r = max(0, int(max_r * (1.0 - progress)))

            cx = max(
                0, min(self.iris_low_w, int(self.focus_screen_pos[0] // 4))
            )
            cy = max(
                0, min(self.iris_low_h, int(self.focus_screen_pos[1] // 4))
            )

            if cur_r > 1:
                pygame.draw.circle(
                    self.iris_low_surf, (0, 0, 0, 0), (cx, cy), cur_r
                )
                pygame.draw.circle(
                    self.iris_low_surf,
                    (95, 235, 255, int(220 * math.sin(progress * math.pi))),
                    (cx, cy),
                    cur_r,
                    2,
                )

            scaled_iris = pygame.transform.scale(
                self.iris_low_surf, (WIDTH, HEIGHT)
            )
            screen.blit(scaled_iris, (0, 0))
        elif self.mode == "WAYGATE":
            # Deep black-crimson Waygate dimensional fade (reuses pre-allocated Surfaces!)
            r_val = max(0, min(255, int(42 * math.sin(progress * math.pi))))
            a_val = max(0, min(255, int(self.alpha)))
            self._waygate_veil.fill((r_val, 4, 10, a_val))
            screen.blit(self._waygate_veil, (0, 0))
            if 0.08 < progress < 0.92:
                ring_r = max(12, int(max(WIDTH, HEIGHT) * 0.55 * (1.0 - progress * 0.85)))
                ring_a = max(0, min(255, int(150 * math.sin(progress * math.pi))))
                self._waygate_ring.fill((0, 0, 0, 0))
                pygame.draw.circle(
                    self._waygate_ring,
                    (200, 29, 50, ring_a),
                    self.focus_screen_pos,
                    ring_r,
                    4,
                )
                screen.blit(self._waygate_ring, (0, 0))
        else:
            # 死亡重生黑幕淡入淡出
            self.overlay.set_alpha(max(0, min(255, int(self.alpha))))
            screen.blit(self.overlay, (0, 0))

        if self.banner_text and progress > 0.35:
            txt_color = (
                (255, 95, 95)
                if "DIED" in self.banner_text or "死亡" in self.banner_text
                else (120, 240, 255)
            )
            txt_surf = self._banner_font.render(self.banner_text, False, txt_color)
            screen.blit(
                txt_surf, txt_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2))
            )


def change_map(game, trigger, map_class):
    """
    執行實際的地圖切換、清場與玩家重新定位。
    先建立新地圖；若建立失敗會直接丟出例外，且不會改動 game 的任何狀態
    (current_map_path / game_map / vfx_group / triggers / 玩家位置都保持原樣)。
    """
    resolved = (
        game.resolve_map_path(trigger.target_map)
        if hasattr(game, "resolve_map_path")
        else trigger.target_map
    )
    new_map = map_class(resolved)  # 可能丟例外：此時尚未修改任何狀態

    game.current_map_path = resolved
    game.game_map = new_map
    game.player.game_map = game.game_map

    new_floor_y = game.get_floor_y() if hasattr(game, "get_floor_y") else 576
    game.player.ground_y = float(new_floor_y)

    spawn_x = float(trigger.spawn_pos[0])
    spawn_y = trigger.spawn_pos[1]
    if spawn_y is None:
        # 傳送門沒設 spawn_y：用目標地圖在 spawn_x 的地面高度
        spawn_y = (
            game.get_floor_y_at(spawn_x) if hasattr(game, "get_floor_y_at") else new_floor_y
        )
    spawn_y = float(spawn_y)

    if hasattr(game.player, "teleport"):
        game.player.teleport(spawn_x, spawn_y)
    else:
        game.player.pos_x, game.player.pos_y = spawn_x, spawn_y
        if hasattr(game.player, "sync_boxes"):
            game.player.sync_boxes()

    game.active_hitboxes.clear()
    game.vfx_group.empty()
    game.triggers = []
