"""
INDIE CROSS — Three Endings System (`NORMAL`, `BLOOD KINGDOM`, `TRUE ENDING`).

Ending Priority Truth Table (evaluated when returning home after defeating Vergil):
  1. `throne_room_unlocked_by == "flesh_key"` AND `"true_soul" in owned_charms` (owned counts even if unequipped)
       -> "true"          (Space tears -> Mohg ambush -> Sans teleports to block -> Final Battle -> TRUE ENDING)
  2. `throne_room_unlocked_by == "flesh_key"` AND `"true_soul" not in owned_charms`
       -> "blood_kingdom" (Space tears -> Mohg fatal strike -> crimson puppet strings -> BLOOD KINGDOM ENDING)
  3. Otherwise (e.g. `throne_room_unlocked_by == "throne_key"` or normal clear)
       -> "normal"        (Protagonist steps through radiant return portal -> NORMAL ENDING)

Rendering & Polish Guarantees:
  - Exact explicit frame counts for EVERY sprite sheet (NEVER aspect-ratio guessing -> zero neighbor bleed
    and zero truncated Mohg wings/trident!).
  - Strict integer NEAREST scaling & bottom-row `midbottom` 0px grounding on every frame.
  - +64px overscan pre-baked backdrops (zero screen-shake edge bleed or ghost bars!).
  - Cinema letterbox bars, pre-baked vignette, beat-based epic timelines (17.5s - 25.0s),
    valid AudioManager SFX keys only, and Hold-[ESC] 1.0s skip protection.
"""

import math
import os
import random
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from audio_manager import get_audio

VALID_ENDINGS = ("normal", "blood_kingdom", "true")
OVERSCAN = 32  # Extra backdrop margin on all 4 sides so screen shake NEVER exposes edge bars!


def _clamp_byte(val):
    return max(0, min(255, int(round(val))))


def _smoothstep(edge0, edge1, x):
    if edge1 <= edge0:
        return 1.0 if x >= edge1 else 0.0
    t = max(0.0, min(1.0, (float(x) - float(edge0)) / float(edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def determine_ending_route(throne_room_unlocked_by, owned_charms):
    """Single canonical Three-Endings route resolver (independent of `mohg_defeated`)."""
    key_used = str(throne_room_unlocked_by or "none").strip().lower()
    has_true_soul = "true_soul" in (owned_charms or ())
    if key_used == "flesh_key":
        return "true" if has_true_soul else "blood_kingdom"
    return "normal"


def _load_exact_strip_frames(path, n_frames, int_scale=1, flip_x=False, fallback_size=(64, 96), fallback_color=(140, 210, 255)):
    """
    Slice a horizontal sprite sheet using its EXACT frame count (`n_frames`), trim each frame
    cleanly so the lowest opaque pixel rests on the bottom row (0px floating/sinking on `midbottom`),
    and upscale with STRICT INTEGER `NEAREST` scaling (zero mixels, zero neighbor-frame bleed!).
    """
    frames = []
    n_frames = max(1, int(n_frames))
    int_scale = max(1, int(int_scale))
    if path and os.path.exists(path):
        sheet = pygame.image.load(path).convert_alpha()
        sw, sh = sheet.get_size()
        fw = max(1, sw // n_frames)
        # First pass: compute shared horizontal/bottom framing across the strip so animations never jitter!
        raw_frames = []
        max_h = 1
        max_w = 1
        for i in range(n_frames):
            x0 = i * fw
            if x0 + fw > sw:
                break
            sub = sheet.subsurface(pygame.Rect(x0, 0, fw, sh)).copy()
            bbox = sub.get_bounding_rect(min_alpha=12)
            if bbox.width > 0 and bbox.height > 0:
                cropped = sub.subsurface(bbox).copy()
            else:
                cropped = sub
            if flip_x:
                cropped = pygame.transform.flip(cropped, True, False).convert_alpha()
            raw_frames.append(cropped)
            max_w = max(max_w, cropped.get_width())
            max_h = max(max_h, cropped.get_height())

        # Normalize each frame onto a uniform bottom-centered canvas so midbottom stays 100% locked!
        for rf in raw_frames:
            canvas = pygame.Surface((max_w, max_h), pygame.SRCALPHA)
            canvas.blit(rf, rf.get_rect(midbottom=(max_w // 2, max_h)))
            if int_scale > 1:
                canvas = pygame.transform.scale(canvas, (max_w * int_scale, max_h * int_scale)).convert_alpha()
            frames.append(canvas)

    if not frames:
        fb = pygame.Surface(fallback_size, pygame.SRCALPHA)
        pygame.draw.rect(fb, fallback_color, fb.get_rect(), border_radius=4)
        frames.append(fb)
    return frames


def _prebake_overscan_stage(bg_top, bg_bot, floor_top, floor_line, floor_y=548, with_mountains=False, star_seed=None):
    """
    Pre-bake a sharp layered pixel cutscene backdrop with +OVERSCAN margin on all 4 sides
    so heavy screen shake NEVER reveals black edges or un-cleared frame residue.
    """
    bw = WIDTH + OVERSCAN * 2
    bh = HEIGHT + OVERSCAN * 2
    fy = floor_y + OVERSCAN
    surf = pygame.Surface((bw, bh))

    # Discrete retro pixel gradient bands (zero per-frame gradient loops)
    bands = 28
    band_h = max(1, math.ceil(fy / float(bands)))
    for i in range(bands):
        t = i / max(1.0, bands - 1.0)
        col = (
            _clamp_byte(bg_top[0] + (bg_bot[0] - bg_top[0]) * t),
            _clamp_byte(bg_top[1] + (bg_bot[1] - bg_top[1]) * t),
            _clamp_byte(bg_top[2] + (bg_bot[2] - bg_top[2]) * t),
        )
        pygame.draw.rect(surf, col, (0, i * band_h, bw, band_h + 1))

    if star_seed is not None:
        rng = random.Random(star_seed)
        for _ in range(72):
            sx = rng.randint(12, bw - 12)
            sy = rng.randint(18, fy - 70)
            col = rng.choice(((190, 220, 255), (120, 185, 240), (255, 240, 200)))
            sz = rng.choice((2, 2, 3))
            pygame.draw.rect(surf, col, (sx, sy, sz, sz))

    if with_mountains:
        # Layered far & near pixel mountain silhouettes for Overworld Dawn epilogue
        far_pts = [
            (0, fy),
            (0, fy - 115),
            (180, fy - 175),
            (370, fy - 120),
            (610, fy - 210),
            (840, fy - 138),
            (1080, fy - 196),
            (bw, fy - 130),
            (bw, fy),
        ]
        near_pts = [
            (0, fy),
            (0, fy - 62),
            (240, fy - 105),
            (480, fy - 64),
            (740, fy - 122),
            (980, fy - 72),
            (1210, fy - 112),
            (bw, fy - 68),
            (bw, fy),
        ]
        pygame.draw.polygon(surf, (44, 62, 102), far_pts)
        pygame.draw.polygon(surf, (28, 38, 66), near_pts)

    # Obsidian / stone sanctum floor anchored cleanly at fy
    pygame.draw.rect(surf, floor_top, (0, fy, bw, bh - fy))
    pygame.draw.rect(surf, floor_line, (0, fy, bw, 3))
    for y in range(fy + 20, bh, 22):
        pygame.draw.line(surf, (16, 18, 28), (0, y), (bw, y), 1)
    for x in range(0, bw, 48):
        pygame.draw.line(surf, (16, 18, 28), (x, fy + 3), (x, bh), 1)
    return surf


def _prebake_vignette(strength=130):
    """Pre-bake a subtle stepped cinematic corner/edge vignette once."""
    v = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    steps = 12
    for i in range(steps):
        k = 1.0 - (i / float(steps))
        a = _clamp_byte(strength * (k ** 2) * 0.28)
        if a <= 0:
            continue
        pad = i * 20
        pygame.draw.rect(v, (4, 4, 10, a), (pad, pad, max(2, WIDTH - pad * 2), max(2, HEIGHT - pad * 2)), 20)
    return v


class EndingCutsceneController:
    """
    Epic Beat-Based Pixel Cutscene Director for all 4 INDIE CROSS sequences:
      - "normal"        (~20.5s): Return Portal blooms -> Hero walks & pauses to look back -> Overworld Dawn -> NORMAL ENDING
      - "blood_kingdom" (~25.0s): Calm return -> Sudden silence & crack -> Cataclysmic Rift -> Winged Mohg -> Fatal Strike -> Puppet Strings -> BLOOD KINGDOM ENDING
      - "true_intro"    (~17.5s + Dialogue): Rift tear -> Mohg slow-mo lunge -> Sans blink + Cyan Bone Wall parry -> Dialogue -> FINAL BATTLE
      - "true_outro"    (~23.0s): Mohg dissolves to ash -> Rift heals into Dawn -> Sans quiet farewell -> Hero steps into Dawn Portal -> TRUE ENDING
    """

    FLOOR_Y = 548
    SKIP_HOLD_REQUIRED = 1.0

    def __init__(self):
        self.active = False
        self.mode = "normal"
        self.timer = 0.0
        self.player_name = "TRAVELER"
        self.dialogue_started = False
        self.dialogue_done = False
        self.hitstop = 0.0
        self.shake_timer = 0.0
        self.shake_mag = 0.0
        self.flash_alpha = 0.0
        self.flash_color = (255, 255, 255)
        self.skip_hold_timer = 0.0
        self._fired_cues = set()
        self._particles = []
        self._shockwaves = []  # [cx, cy, age, dur, max_r, col]
        self._rift_pts = self._build_rift_polyline()

        # Pre-baked overscan backdrops (zero shake edge bleed!)
        self._bg_void = _prebake_overscan_stage(
            (7, 8, 15), (18, 22, 42), (22, 24, 38), (74, 98, 138), self.FLOOR_Y, star_seed=101
        )
        self._bg_dawn = _prebake_overscan_stage(
            (28, 46, 88), (206, 174, 152), (30, 34, 48), (222, 198, 156), self.FLOOR_Y, with_mountains=True, star_seed=202
        )
        self._bg_blood = _prebake_overscan_stage(
            (18, 4, 10), (54, 10, 22), (22, 12, 18), (156, 34, 56), self.FLOOR_Y, star_seed=None
        )
        self._vignette = _prebake_vignette(150)

        # Cached exact-strip NEAREST animations (lazy-loaded once)
        self._sprites_loaded = False
        self._hero_idle_r = []
        self._hero_idle_l = []
        self._hero_run_r = []
        self._mohg_emerge = []
        self._mohg_swing = []
        self._mohg_idle = []
        self._mohg_death = []
        self._sans_idle = []
        self._sans_cast = []

        self._font_tag = get_pixel_font(18)
        self._font_sub = get_pixel_font(20)
        self._font_big = get_pixel_font(44)
        self._font_hint = get_pixel_font(14)
        self._overlay_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

    @staticmethod
    def _build_rift_polyline():
        rng = random.Random(2026)
        pts = []
        y_base = 204
        for x in range(120, WIDTH - 100, 40):
            jitter = rng.randint(-22, 22)
            pts.append((x, y_base + jitter))
        return pts

    def _ensure_sprites(self, player=None):
        if self._sprites_loaded:
            return
        self._sprites_loaded = True

        # Exact frame counts verified against actual sprite sheet pixel widths!
        hero_idle_path = os.path.join("asset", "Legacy-Fantasy - High Forest 2.3", "Character", "Idle", "Idle-Sheet.png")
        hero_run_path = os.path.join("asset", "Legacy-Fantasy - High Forest 2.3", "Character", "Run", "Run-Sheet.png")
        self._hero_idle_r = _load_exact_strip_frames(hero_idle_path, n_frames=4, int_scale=2, flip_x=False, fallback_size=(64, 96))
        self._hero_idle_l = [pygame.transform.flip(f, True, False).convert_alpha() for f in self._hero_idle_r]
        self._hero_run_r = _load_exact_strip_frames(hero_run_path, n_frames=8, int_scale=2, flip_x=False, fallback_size=(64, 96))

        # Mohg P2 sheets: strictly 6 frames (1584x216 -> 264x216 each), native 1x (already 3x pixel art!)
        self._mohg_emerge = _load_exact_strip_frames(
            os.path.join("assets", "sprites", "mohg", "mohg_p2_intro_emerge.png"), n_frames=6, int_scale=1, flip_x=True, fallback_size=(140, 180), fallback_color=(180, 32, 48)
        )
        self._mohg_swing = _load_exact_strip_frames(
            os.path.join("assets", "sprites", "mohg", "mohg_p2_swing.png"), n_frames=6, int_scale=1, flip_x=True, fallback_size=(150, 180), fallback_color=(210, 36, 56)
        )
        self._mohg_idle = _load_exact_strip_frames(
            os.path.join("assets", "sprites", "mohg", "mohg_p2_idle.png"), n_frames=6, int_scale=1, flip_x=True, fallback_size=(140, 180), fallback_color=(175, 28, 46)
        )
        self._mohg_death = _load_exact_strip_frames(
            os.path.join("assets", "sprites", "mohg", "mohg_p2_death.png"), n_frames=6, int_scale=1, flip_x=True, fallback_size=(140, 180), fallback_color=(140, 24, 42)
        )

        # Sans sheets: strictly 4 frames (336x102 -> 84x102 each), native 1x (matches Hero 2x height cleanly!)
        self._sans_idle = _load_exact_strip_frames(
            os.path.join("assets", "sprites", "sans", "sans_idle.png"), n_frames=4, int_scale=1, flip_x=False, fallback_size=(64, 96), fallback_color=(95, 230, 255)
        )
        self._sans_cast = _load_exact_strip_frames(
            os.path.join("assets", "sprites", "sans", "sans_cast.png"), n_frames=4, int_scale=1, flip_x=False, fallback_size=(64, 96), fallback_color=(95, 230, 255)
        )

    @staticmethod
    def _pick_frame(frames, idx):
        if not frames:
            return None
        clamped = max(0, min(len(frames) - 1, int(idx)))
        return frames[clamped]

    def start(self, mode, player=None, player_name="TRAVELER"):
        self._ensure_sprites(player)
        self.active = True
        self.mode = str(mode or "normal")
        self.timer = 0.0
        self.player_name = str(player_name or "TRAVELER")
        self.dialogue_started = False
        self.dialogue_done = False
        self.hitstop = 0.0
        self.shake_timer = 0.0
        self.shake_mag = 0.0
        self.flash_alpha = 0.0
        self.flash_color = (255, 255, 255)
        self.skip_hold_timer = 0.0
        self._fired_cues.clear()
        self._particles.clear()
        self._shockwaves.clear()
        get_audio().stop_bgm(fadeout_ms=900)

    def _finish_event_for_mode(self):
        if self.mode == "normal":
            return "ENDING_NORMAL"
        if self.mode == "blood_kingdom":
            return "ENDING_BLOOD_KINGDOM"
        if self.mode == "true_intro":
            return "START_FINAL_BATTLE"
        return "ENDING_TRUE"

    def _cue(self, key):
        if key in self._fired_cues:
            return False
        self._fired_cues.add(key)
        return True

    def _spawn_burst(self, cx, cy, count, colors, speed_range=(90, 360), gravity=160.0):
        for _ in range(count):
            ang = random.uniform(0.0, math.tau)
            spd = random.uniform(*speed_range)
            self._particles.append([
                float(cx),
                float(cy),
                math.cos(ang) * spd,
                math.sin(ang) * spd,
                0.0,
                random.uniform(0.55, 1.35),
                random.choice(colors),
                random.choice((3, 4, 5)),
                float(gravity),
            ])

    def _spawn_shockwave(self, cx, cy, max_r=380.0, dur=0.65, col=(0, 232, 255)):
        self._shockwaves.append([float(cx), float(cy), 0.0, max(0.1, float(dur)), float(max_r), col])

    def update(self, raw_dt, dialogue_box=None):
        """
        Advance beat-based epic cutscene.
        Returns None | "ENDING_NORMAL" | "ENDING_BLOOD_KINGDOM" | "START_FINAL_BATTLE" | "ENDING_TRUE".
        """
        if not self.active:
            return None
        dt = max(0.0, min(0.05, float(raw_dt)))

        # Hold [ESC] for 1.0s to safely skip cutscene without accidental single-tap skips
        if not (dialogue_box is not None and dialogue_box.active):
            keys = pygame.key.get_pressed()
            if keys[pygame.K_ESCAPE]:
                self.skip_hold_timer += dt
                if self.skip_hold_timer >= self.SKIP_HOLD_REQUIRED:
                    self.active = False
                    return self._finish_event_for_mode()
            else:
                self.skip_hold_timer = max(0.0, self.skip_hold_timer - dt * 2.5)

        if self.flash_alpha > 0.0:
            self.flash_alpha = max(0.0, self.flash_alpha - 280.0 * dt)
        if self.shake_timer > 0.0:
            self.shake_timer = max(0.0, self.shake_timer - dt)

        # Update particles & shockwaves
        alive_p = []
        for p in self._particles:
            p[4] += dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[2] *= max(0.0, 1.0 - 1.5 * dt)
            p[3] += p[8] * dt
            if p[4] < p[5]:
                alive_p.append(p)
        self._particles = alive_p[-220:]

        alive_sw = []
        for sw in self._shockwaves:
            sw[2] += dt
            if sw[2] < sw[3]:
                alive_sw.append(sw)
        self._shockwaves = alive_sw

        if self.hitstop > 0.0:
            self.hitstop = max(0.0, self.hitstop - dt)
            return None

        # Pause timeline while Sans intercept dialogue is active in true_intro
        if self.mode == "true_intro" and self.dialogue_started and not self.dialogue_done:
            if dialogue_box is not None and dialogue_box.active:
                dialogue_box.update(dt)
                return None
            self.dialogue_done = True
            self.active = False
            return "START_FINAL_BATTLE"

        self.timer += dt
        t = self.timer
        audio = get_audio()

        # ---------------- 1. NORMAL ENDING (~20.5s) ----------------
        if self.mode == "normal":
            if t >= 0.4 and self._cue("n_portal"):
                audio.play_sfx("portal_warp")
            if t >= 7.8 and self._cue("n_step_in"):
                audio.play_sfx("checkpoint_heal")
                self._spawn_burst(920, self.FLOOR_Y - 56, 36, ((0, 216, 255), (255, 240, 195), (240, 252, 255)), (40, 180), gravity=-40.0)
            if t >= 12.2 and self._cue("n_dawn"):
                audio.play_sfx("level_clear")
                self.flash_color = (255, 248, 230)
                self.flash_alpha = 185.0
            # Gentle rising dawn motes
            if random.random() < dt * (20.0 if t >= 12.0 else 12.0):
                self._particles.append([
                    random.uniform(90, WIDTH - 90),
                    random.uniform(self.FLOOR_Y - 45, self.FLOOR_Y + 4),
                    random.uniform(-14, 14),
                    random.uniform(-65, -22),
                    0.0,
                    random.uniform(1.6, 2.8),
                    random.choice(((255, 232, 160), (165, 230, 255), (255, 250, 235))),
                    random.choice((2, 3)),
                    -8.0,
                ])
            if t >= 20.5:
                self.active = False
                return "ENDING_NORMAL"
            return None

        # ---------------- 2. BLOOD KINGDOM ENDING (~25.0s) ----------------
        if self.mode == "blood_kingdom":
            if t >= 0.3 and self._cue("bk_portal"):
                audio.play_sfx("portal_warp")
            if t >= 3.9 and self._cue("bk_crack"):
                audio.play_sfx("sheathe")
                self.shake_timer = 0.22
                self.shake_mag = 4.0
            if t >= 6.8 and self._cue("bk_tear"):
                audio.play_sfx("jce_shatter")
                audio.play_sfx("encounter")
                self.flash_color = (255, 224, 230)
                self.flash_alpha = 240.0
                self.shake_timer = 0.72
                self.shake_mag = 12.0
                self._spawn_shockwave(WIDTH // 2, 206, max_r=520.0, dur=0.75, col=(230, 46, 77))
                self._spawn_burst(WIDTH // 2, 206, 62, ((230, 46, 77), (155, 16, 36), (255, 175, 185)), (110, 420), gravity=220.0)
            if t >= 10.5 and self._cue("bk_mohg"):
                audio.play_sfx("vergil_teleport")
                self.shake_timer = 0.40
                self.shake_mag = 7.0
                self._spawn_burst(835, self.FLOOR_Y - 110, 42, ((215, 28, 52), (110, 14, 30), (225, 178, 102)), (70, 260), gravity=-40.0)
            if t >= 13.4 and self._cue("bk_charge"):
                audio.play_sfx("blaster_charge")
            if t >= 15.4 and self._cue("bk_strike"):
                audio.play_sfx("yamato_slash")
                audio.play_sfx("jce_shatter")
                audio.play_sfx("player_hurt")
                self.flash_color = (235, 24, 48)
                self.flash_alpha = 248.0
                self.hitstop = 0.24
                self.shake_timer = 0.65
                self.shake_mag = 14.0
                self._spawn_shockwave(485, self.FLOOR_Y - 62, max_r=340.0, dur=0.55, col=(245, 42, 68))
                self._spawn_burst(485, self.FLOOR_Y - 62, 54, ((240, 42, 68), (255, 195, 195), (125, 12, 28)), (120, 420), gravity=200.0)
            if t >= 17.6 and self._cue("bk_strings"):
                audio.play_sfx("sheathe")
            if t >= 6.8 and random.random() < dt * 16.0:
                self._particles.append([
                    random.uniform(80, WIDTH - 80),
                    random.uniform(self.FLOOR_Y - 25, self.FLOOR_Y + 8),
                    random.uniform(-16, 16),
                    random.uniform(-78, -28),
                    0.0,
                    random.uniform(1.2, 2.2),
                    random.choice(((230, 46, 77), (150, 16, 36), (225, 178, 105))),
                    random.choice((2, 3)),
                    -12.0,
                ])
            if t >= 25.0:
                self.active = False
                return "ENDING_BLOOD_KINGDOM"
            return None

        # ---------------- 3A. TRUE ENDING INTRO (~17.5s + Dialogue) ----------------
        if self.mode == "true_intro":
            if t >= 0.3 and self._cue("ti_portal"):
                audio.play_sfx("portal_warp")
            if t >= 3.3 and self._cue("ti_crack"):
                audio.play_sfx("sheathe")
                self.shake_timer = 0.20
                self.shake_mag = 4.0
            if t >= 6.2 and self._cue("ti_tear"):
                audio.play_sfx("jce_shatter")
                audio.play_sfx("encounter")
                self.flash_color = (255, 224, 232)
                self.flash_alpha = 235.0
                self.shake_timer = 0.68
                self.shake_mag = 12.0
                self._spawn_shockwave(WIDTH // 2, 204, max_r=500.0, dur=0.70, col=(230, 46, 77))
                self._spawn_burst(WIDTH // 2, 204, 56, ((230, 46, 77), (155, 18, 38), (255, 175, 185)), (110, 400), gravity=200.0)
            if t >= 9.5 and self._cue("ti_mohg"):
                audio.play_sfx("vergil_teleport")
                self._spawn_burst(855, self.FLOOR_Y - 110, 38, ((215, 28, 52), (110, 14, 30), (225, 178, 102)), (70, 250), gravity=-35.0)
            if t >= 12.2 and self._cue("ti_lunge_slow"):
                audio.play_sfx("blaster_charge")
            if t >= 13.8 and self._cue("ti_sans_block"):
                # SANS TELEPORTS IN & PARRIES MOHG'S FATAL TRIDENT STRIKE!
                audio.play_sfx("vergil_teleport")
                audio.play_sfx("perfect_parry")
                audio.play_sfx("blue_soul_slam")
                self.flash_color = (165, 248, 255)
                self.flash_alpha = 246.0
                self.hitstop = 0.28
                self.shake_timer = 0.65
                self.shake_mag = 14.0
                self._spawn_shockwave(668, self.FLOOR_Y - 76, max_r=440.0, dur=0.68, col=(0, 232, 255))
                self._spawn_shockwave(668, self.FLOOR_Y - 76, max_r=260.0, dur=0.45, col=(255, 255, 255))
                self._spawn_burst(
                    668,
                    self.FLOOR_Y - 76,
                    72,
                    ((0, 216, 255), (255, 255, 255), (230, 46, 77), (255, 230, 125)),
                    speed_range=(130, 480),
                    gravity=140.0,
                )
            if t >= 15.9 and self._cue("ti_eye_ignite"):
                audio.play_sfx("sans_dodge")
            if t >= 6.2 and random.random() < dt * 15.0:
                col_pool = ((0, 216, 255), (230, 46, 77), (255, 235, 180)) if t >= 13.8 else ((230, 46, 77), (150, 16, 36))
                self._particles.append([
                    random.uniform(90, WIDTH - 90),
                    random.uniform(self.FLOOR_Y - 30, self.FLOOR_Y + 6),
                    random.uniform(-16, 16),
                    random.uniform(-72, -26),
                    0.0,
                    random.uniform(1.2, 2.2),
                    random.choice(col_pool),
                    random.choice((2, 3)),
                    -12.0,
                ])
            if t >= 17.5 and not self.dialogue_started:
                self.dialogue_started = True
                if dialogue_box is not None:
                    dialogue_box.start(
                        [
                            f"* heya, {self.player_name}.",
                            "* thought i'd let a blood pact wreck a true soul? not on my watch.",
                            "* stay sharp... let's finish this together.",
                        ],
                        on_complete=None,
                        speaker="sans",
                        voice="sans_blip",
                    )
                else:
                    self.dialogue_done = True
                    self.active = False
                    return "START_FINAL_BATTLE"
            return None

        # ---------------- 3B. TRUE ENDING OUTRO (~23.0s) ----------------
        if self.mode == "true_outro":
            if t >= 0.2 and self._cue("to_dissolve"):
                audio.play_sfx("jce_shatter")
            if t >= 4.6 and self._cue("to_heal_sky"):
                audio.play_sfx("checkpoint_heal")
                self.flash_color = (220, 248, 255)
                self.flash_alpha = 180.0
                self._spawn_shockwave(WIDTH // 2, 204, max_r=520.0, dur=0.85, col=(255, 232, 140))
            if t >= 13.6 and self._cue("to_sans_bye"):
                audio.play_sfx("sans_dodge")
                self._spawn_burst(330, self.FLOOR_Y - 54, 30, ((0, 216, 255), (210, 248, 255), (255, 255, 255)), (30, 140), gravity=-45.0)
            if t >= 15.8 and self._cue("to_dawn_portal"):
                audio.play_sfx("level_clear")
            # Dissolving Mohg ash in B1, golden-cyan dawn motes afterwards
            if t < 4.5 and random.random() < dt * 32.0:
                self._particles.append([
                    random.uniform(790, 930),
                    random.uniform(self.FLOOR_Y - 175, self.FLOOR_Y - 12),
                    random.uniform(-28, 28),
                    random.uniform(-110, -40),
                    0.0,
                    random.uniform(0.8, 1.5),
                    random.choice(((225, 34, 58), (150, 18, 36), (225, 180, 102), (96, 86, 98))),
                    random.choice((3, 4)),
                    -18.0,
                ])
            elif t >= 4.5 and random.random() < dt * 22.0:
                self._particles.append([
                    random.uniform(80, WIDTH - 80),
                    random.uniform(self.FLOOR_Y - 35, self.FLOOR_Y + 6),
                    random.uniform(-16, 16),
                    random.uniform(-82, -28),
                    0.0,
                    random.uniform(1.4, 2.4),
                    random.choice(((0, 216, 255), (255, 230, 109), (255, 252, 240))),
                    random.choice((2, 3, 4)),
                    -10.0,
                ])
            if t >= 23.0:
                self.active = False
                return "ENDING_TRUE"
            return None

        return None

    def _draw_return_portal(self, screen, cx, floor_y, t, accent=(0, 216, 255), scale=1.0, flicker=1.0):
        sc = max(0.0, float(scale)) * max(0.0, float(flicker))
        if sc <= 0.03:
            return
        h = max(12, int(162 * sc))
        w = max(8, int(88 * sc))
        cy = floor_y - h // 2 - 8
        pulse = 0.90 + 0.10 * math.sin(t * 4.2)
        # Soft vertical dawn light pillar behind portal
        pillar_w = max(12, int(w * 1.45))
        pillar = pygame.Surface((pillar_w, floor_y), pygame.SRCALPHA)
        pygame.draw.rect(pillar, (*accent, _clamp_byte(24 * min(1.0, sc))), (0, 0, pillar_w, floor_y))
        screen.blit(pillar, (cx - pillar_w // 2, 0))
        for rad_scale, alpha in ((1.42, 38), (1.16, 86), (0.86, 178)):
            rw = max(6, int(w * rad_scale * pulse))
            rh = max(10, int(h * rad_scale * pulse))
            s = pygame.Surface((rw, rh), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (*accent, _clamp_byte(alpha * min(1.0, flicker))), s.get_rect())
            screen.blit(s, s.get_rect(center=(cx, cy)))
        core_r = pygame.Rect(0, 0, max(4, int(w * 0.42)), max(8, int(h * 0.64)))
        core_r.center = (cx, cy)
        pygame.draw.ellipse(screen, (244, 252, 255), core_r)

    def _draw_crimson_tear(self, screen, t, open_ratio, crack_only=False, dx=0, dy=0):
        k = max(0.0, min(1.0, float(open_ratio)))
        if k <= 0.01:
            return
        mid = len(self._rift_pts) // 2
        half_span = max(1, int(round(mid * k)))
        lo = max(0, mid - half_span)
        hi = min(len(self._rift_pts), mid + half_span + 1)
        pts = [(px + dx, py + dy) for (px, py) in self._rift_pts[lo:hi]]
        if len(pts) < 2:
            return
        if crack_only:
            pygame.draw.lines(screen, (150, 18, 36), False, pts, 5)
            pygame.draw.lines(screen, (255, 86, 110), False, pts, 2)
            return
        pygame.draw.lines(screen, (88, 10, 22), False, pts, max(6, int(40 * k)))
        pygame.draw.lines(screen, (218, 32, 56), False, pts, max(3, int(18 * k)))
        pygame.draw.lines(screen, (255, 214, 220), False, pts, max(1, int(4 * k)))
        for idx, (rx, ry) in enumerate(pts[::2]):
            oy = int(math.sin(t * 3.8 + idx) * 6)
            pygame.draw.rect(screen, (235, 48, 78), (rx - 4, ry + oy - 22, 6, 6))

    def _draw_cyan_bone_wall(self, screen, cx, floor_y, t, intensity=1.0):
        """Glowing cyan Undertale bone barrier raised by Sans to deflect Mohg's trident."""
        k = max(0.0, min(1.0, float(intensity)))
        if k <= 0.02:
            return
        pulse = (0.86 + 0.14 * math.sin(t * 14.0)) * k
        wall_h = int(158 * min(1.0, k * 1.4))
        glow = pygame.Surface((64, wall_h + 24), pygame.SRCALPHA)
        glow.fill((0, 216, 255, _clamp_byte(82 * pulse)))
        screen.blit(glow, (cx - 32, floor_y - wall_h - 12))
        for bdx in (-14, 0, 14):
            bx = cx + bdx
            pygame.draw.rect(screen, (0, 216, 255), (bx - 4, floor_y - wall_h, 8, wall_h))
            pygame.draw.rect(screen, (235, 252, 255), (bx - 2, floor_y - wall_h + 4, 4, max(2, wall_h - 8)))
            pygame.draw.circle(screen, (235, 252, 255), (bx - 3, floor_y - wall_h), 5)
            pygame.draw.circle(screen, (235, 252, 255), (bx + 3, floor_y - wall_h), 5)

    def _draw_sans_eye_glow(self, screen, sans_rect, t, alpha_k=1.0):
        """Precise cyan eye glow aligned to the exact trimmed `sans_idle` skull eye socket."""
        if alpha_k <= 0.04:
            return
        ex = sans_rect.centerx + 6
        ey = sans_rect.top + 19
        pulse = 0.85 + 0.15 * math.sin(t * 12.0)
        glow = pygame.Surface((26, 26), pygame.SRCALPHA)
        pygame.draw.circle(glow, (0, 216, 255, _clamp_byte(115 * pulse * alpha_k)), (13, 13), 11)
        pygame.draw.circle(glow, (0, 232, 255, _clamp_byte(230 * alpha_k)), (13, 13), 5)
        pygame.draw.circle(glow, (255, 255, 255, _clamp_byte(255 * alpha_k)), (13, 13), 2)
        screen.blit(glow, (ex - 13, ey - 13))

    def _draw_cinematic_title_card(self, screen, tag_txt, title_txt, sub_txt, alpha_k, col_tag, col_l, col_r, col_main, col_sub):
        a = max(0.0, min(1.0, float(alpha_k)))
        if a <= 0.02:
            return
        self._overlay_surf.fill((6, 6, 12, _clamp_byte(145 * a)))
        screen.blit(self._overlay_surf, (0, 0))
        cx, cy = WIDTH // 2, HEIGHT // 2 - 12

        for txt, font, col, pos in (
            (tag_txt, self._font_tag, col_tag, (cx, cy - 52)),
            (title_txt, self._font_big, col_l, (cx - 3, cy + 2)),
            (title_txt, self._font_big, col_r, (cx + 3, cy + 2)),
            (title_txt, self._font_big, col_main, (cx, cy)),
            (sub_txt, self._font_sub, col_sub, (cx, cy + 56)),
        ):
            s = font.render(txt, False, col)
            s.set_alpha(_clamp_byte(255 * a))
            screen.blit(s, s.get_rect(center=pos))

    def _draw_dawn_clouds(self, screen, t, alpha_k, dx, dy):
        a = max(0.0, min(1.0, float(alpha_k)))
        if a <= 0.04:
            return
        cloud_layer = pygame.Surface((WIDTH, 320), pygame.SRCALPHA)
        for idx, (base_x, cy, cw, ch, spd) in enumerate((
            (180, 128, 170, 18, 9.0),
            (540, 166, 220, 20, 6.5),
            (920, 118, 190, 16, 11.0),
            (1140, 194, 150, 14, 7.5),
        )):
            cx = int((base_x + t * spd) % (WIDTH + cw)) - cw
            pygame.draw.rect(cloud_layer, (255, 228, 198, _clamp_byte(75 * a)), (cx, cy, cw, ch))
            pygame.draw.rect(cloud_layer, (255, 245, 228, _clamp_byte(95 * a)), (cx + 18, cy - 8, max(24, cw - 36), 10))
        screen.blit(cloud_layer, (dx, dy))

    def draw(self, screen, dialogue_box=None):
        if not self.active:
            return
        t = self.timer
        mag = min(20, max(0, int(self.shake_mag)))
        dx = random.randint(-mag, mag) if (self.shake_timer > 0.0 and mag > 0) else 0
        dy = random.randint(-mag, mag) if (self.shake_timer > 0.0 and mag > 0) else 0
        bg_pos = (-OVERSCAN + dx, -OVERSCAN + dy)

        # Always clear full framebuffer first (zero ghost pixels even under extreme shake!)
        screen.fill((7, 8, 15))

        # ==================== 1. NORMAL ENDING ====================
        if self.mode == "normal":
            # Gentle horizontal camera pan feel (bounded safely inside OVERSCAN!)
            pan_x = int(round(-10 * _smoothstep(0.0, 12.0, t)))
            screen.blit(self._bg_void, (bg_pos[0] + pan_x, bg_pos[1]))
            dawn_k = _smoothstep(10.2, 14.8, t)
            if dawn_k > 0.01:
                dawn = self._bg_dawn.copy()
                dawn.set_alpha(_clamp_byte(255 * dawn_k))
                screen.blit(dawn, (bg_pos[0] + pan_x, bg_pos[1]))
                self._draw_dawn_clouds(screen, t, dawn_k, dx, dy)

            # Radiant portal blooms smoothly from 0.4s..3.2s and stays calm until dawn swallows it
            portal_scale = _smoothstep(0.4, 3.2, t) * (1.0 - 0.85 * _smoothstep(12.0, 15.2, t))
            self._draw_return_portal(screen, 920 + dx + pan_x, self.FLOOR_Y + dy, t, accent=(0, 216, 255), scale=portal_scale * 1.15)

            # Hero walk -> pause & glance back -> step into portal
            if t < 11.4:
                if t < 3.5:
                    hero_x = 300
                    spr = self._pick_frame(self._hero_idle_r, int(t * 5.0) % len(self._hero_idle_r))
                elif t < 5.8:
                    p = (t - 3.5) / 2.3
                    hero_x = int(300 + p * 270)
                    spr = self._pick_frame(self._hero_run_r, int(t * 10.0) % len(self._hero_run_r))
                elif t < 7.5:
                    hero_x = 570
                    # Turns back to look over the worlds crossed
                    spr = self._pick_frame(self._hero_idle_l, int(t * 5.0) % len(self._hero_idle_l))
                else:
                    p = min(1.0, (t - 7.5) / 3.4)
                    hero_x = int(570 + p * 350)
                    spr = self._pick_frame(self._hero_run_r, int(t * 9.0) % len(self._hero_run_r))

                fade_h = 1.0 - _smoothstep(9.5, 11.2, t)
                if spr is not None and fade_h > 0.02:
                    hr = spr.get_rect(midbottom=(hero_x + dx + pan_x, self.FLOOR_Y + dy))
                    if fade_h < 0.99:
                        spr = spr.copy()
                        spr.set_alpha(_clamp_byte(255 * fade_h))
                    screen.blit(spr, hr)

            if t >= 16.2:
                card_a = _smoothstep(16.2, 17.8, t)
                self._draw_cinematic_title_card(
                    screen,
                    "NORMAL ENDING",
                    "THE RIFT CLOSES",
                    "AT LAST, YOU STEP BACK INTO YOUR OWN WORLD.",
                    card_a,
                    (236, 210, 134),
                    (200, 168, 107),
                    (0, 216, 255),
                    (255, 252, 242),
                    (200, 232, 255),
                )

        # ==================== 2. BLOOD KINGDOM ENDING ====================
        elif self.mode == "blood_kingdom":
            if t < 6.8:
                screen.blit(self._bg_void, bg_pos)
                flicker = 1.0 if t < 3.8 else (0.25 + 0.55 * abs(math.sin(t * 28.0))) * (1.0 - _smoothstep(4.6, 6.4, t))
                self._draw_return_portal(screen, 940 + dx, self.FLOOR_Y + dy, t, accent=(0, 216, 255), scale=_smoothstep(0.2, 2.5, t), flicker=flicker)
                if t >= 3.8:
                    self._draw_crimson_tear(screen, t, _smoothstep(3.8, 6.4, t) * 0.45, crack_only=True, dx=dx, dy=dy)
            else:
                screen.blit(self._bg_blood, bg_pos)
                self._draw_crimson_tear(screen, t, _smoothstep(6.8, 8.2, t), crack_only=False, dx=dx, dy=dy)

            # Hero walks calmly until 3.8s, halts in alarm, gets struck at 15.4s, becomes puppet at 17.5s
            if t < 3.8:
                hero_x = int(310 + (t / 3.8) * 175)
                h_spr = self._pick_frame(self._hero_run_r, int(t * 9.0) % len(self._hero_run_r))
            else:
                hero_x = 485
                h_spr = self._pick_frame(self._hero_idle_r, int(t * 4.5) % len(self._hero_idle_r))

            # Winged Mohg emerges & strikes
            if t >= 10.5:
                if t < 13.4:
                    ep = _smoothstep(10.5, 13.2, t)
                    m_spr = self._pick_frame(self._mohg_emerge, int(ep * 5.99))
                    mx = 855
                elif t < 15.4:
                    # Slow-motion dread windup & lunge
                    wp = _smoothstep(13.4, 15.4, t)
                    m_spr = self._pick_frame(self._mohg_swing, 0 if wp < 0.55 else 1)
                    mx = int(855 - wp * 195)
                elif t < 16.6:
                    sp = (t - 15.4) / 1.2
                    m_spr = self._pick_frame(self._mohg_swing, 2 + int(min(3.99, sp * 4.0)))
                    mx = 650
                else:
                    m_spr = self._pick_frame(self._mohg_idle, int(t * 5.0) % len(self._mohg_idle))
                    mx = 755
                if m_spr is not None:
                    screen.blit(m_spr, m_spr.get_rect(midbottom=(mx + dx, self.FLOOR_Y + dy)))

                # Blazing crimson slash arc on strike
                if 15.38 <= t <= 16.05:
                    arc_a = _clamp_byte(245 * (1.0 - (t - 15.38) / 0.67))
                    arc_s = pygame.Surface((280, 190), pygame.SRCALPHA)
                    pygame.draw.arc(arc_s, (240, 34, 60, arc_a), (10, 10, 260, 170), 0.3, 2.8, 14)
                    pygame.draw.arc(arc_s, (255, 215, 215, arc_a), (20, 20, 240, 150), 0.4, 2.7, 4)
                    screen.blit(arc_s, (hero_x - 55 + dx, self.FLOOR_Y - 172 + dy))

            # Draw Hero (or crimson-bound puppet after 17.5s)
            if h_spr is not None:
                hr = h_spr.get_rect(midbottom=(hero_x + dx, self.FLOOR_Y + dy))
                if t >= 17.5:
                    slump = int(_smoothstep(17.5, 19.0, t) * 10)
                    puppet = h_spr.copy()
                    puppet.fill((185, 96, 112), special_flags=pygame.BLEND_RGB_MULT)
                    screen.blit(puppet, hr.move(0, slump))
                    # Descending crimson rune puppet strings from the sky rift
                    anchors = (
                        (hr.left + 12, hr.top + 48 + slump),
                        (hr.right - 12, hr.top + 48 + slump),
                        (hr.centerx - 12, hr.top + 30 + slump),
                        (hr.centerx + 12, hr.top + 30 + slump),
                        (hr.centerx, hr.top + 14 + slump),
                        (hr.left + 18, hr.bottom - 14 + slump),
                        (hr.right - 18, hr.bottom - 14 + slump),
                    )
                    for idx, (ax, ay) in enumerate(anchors):
                        s_prog = _smoothstep(17.5 + idx * 0.28, 18.6 + idx * 0.28, t)
                        if s_prog <= 0.01:
                            continue
                        top_x = ax + (idx - 3) * 26
                        top_y = 204 + dy
                        cur_y = int(top_y + (ay - top_y) * s_prog)
                        pygame.draw.line(screen, (135, 14, 34), (top_x, top_y), (ax, cur_y), 3)
                        pygame.draw.line(screen, (255, 76, 102), (top_x, top_y), (ax, cur_y), 1)
                    # Eyes ignite bright crimson once strings bind the head
                    eye_a = _smoothstep(19.6, 21.0, t)
                    if eye_a > 0.05:
                        ec = (_clamp_byte(255 * eye_a), _clamp_byte(32 * eye_a), _clamp_byte(56 * eye_a))
                        ex = hr.centerx + 4
                        ey = hr.top + 22 + slump
                        pygame.draw.rect(screen, ec, (ex - 4, ey, 3, 3))
                        pygame.draw.rect(screen, ec, (ex + 3, ey, 3, 3))
                elif t < 15.65:
                    screen.blit(h_spr, hr)

            # Brief dramatic blood-blackout right after fatal strike (15.65..17.35s)
            if 15.65 <= t <= 17.45:
                bo_a = 1.0 - abs((t - 16.55) / 0.90)
                self._overlay_surf.fill((12, 2, 6, _clamp_byte(240 * max(0.0, min(1.0, bo_a * 1.4)))))
                screen.blit(self._overlay_surf, (0, 0))

            if t >= 21.6:
                self._draw_cinematic_title_card(
                    screen,
                    "BLOOD KINGDOM ENDING",
                    "VESSEL OF THE DYNASTY",
                    "BOUND BY THE FLESH KEY. A NEW PUPPET SERVES THE LORD OF BLOOD.",
                    _smoothstep(21.6, 23.2, t),
                    (235, 52, 82),
                    (145, 16, 36),
                    (230, 46, 77),
                    (255, 224, 226),
                    (235, 152, 166),
                )

        # ==================== 3A. TRUE ENDING INTRO (SANS INTERCEPT) ====================
        elif self.mode == "true_intro":
            if t < 6.2:
                screen.blit(self._bg_void, bg_pos)
                flicker = 1.0 if t < 3.2 else (0.25 + 0.55 * abs(math.sin(t * 28.0))) * (1.0 - _smoothstep(4.2, 5.8, t))
                self._draw_return_portal(screen, 940 + dx, self.FLOOR_Y + dy, t, accent=(0, 216, 255), scale=_smoothstep(0.2, 2.2, t), flicker=flicker)
                if t >= 3.2:
                    self._draw_crimson_tear(screen, t, _smoothstep(3.2, 5.8, t) * 0.45, crack_only=True, dx=dx, dy=dy)
            else:
                screen.blit(self._bg_blood, bg_pos)
                self._draw_crimson_tear(screen, t, _smoothstep(6.2, 7.6, t), crack_only=False, dx=dx, dy=dy)

            hero_x = int(310 + min(1.0, t / 3.2) * 145)
            h_spr = (
                self._pick_frame(self._hero_run_r, int(t * 9.0) % len(self._hero_run_r))
                if t < 3.2
                else self._pick_frame(self._hero_idle_r, int(t * 4.5) % len(self._hero_idle_r))
            )
            if h_spr is not None:
                screen.blit(h_spr, h_spr.get_rect(midbottom=(hero_x + dx, self.FLOOR_Y + dy)))

            # Winged Mohg emerges, performs suffocating slow-mo lunge, then recoils from Sans's parry!
            if t >= 9.5:
                if t < 12.2:
                    ep = _smoothstep(9.5, 12.0, t)
                    m_spr = self._pick_frame(self._mohg_emerge, int(ep * 5.99))
                    mx = 865
                elif t < 13.8:
                    # Deliberate slow-motion lunge toward the Hero
                    lp = _smoothstep(12.2, 13.8, t)
                    m_spr = self._pick_frame(self._mohg_swing, 0 if lp < 0.45 else (1 if lp < 0.85 else 2))
                    mx = int(865 - lp * 135)
                elif t < 15.2:
                    # Recoils backward off Sans's Cyan Bone Wall!
                    rp = _smoothstep(13.8, 15.2, t)
                    m_spr = self._pick_frame(self._mohg_swing, 3 if rp < 0.45 else 4)
                    mx = int(730 + rp * 115)
                else:
                    m_spr = self._pick_frame(self._mohg_idle, int(t * 5.0) % len(self._mohg_idle))
                    mx = 845
                if m_spr is not None:
                    screen.blit(m_spr, m_spr.get_rect(midbottom=(mx + dx, self.FLOOR_Y + dy)))

            # Sans blinks in at 13.8s between Hero (455) and Mohg (730..845)!
            if t >= 13.8:
                if t < 15.6:
                    s_spr = self._pick_frame(self._sans_cast, int((t - 13.8) * 7.0) % len(self._sans_cast))
                else:
                    s_spr = self._pick_frame(self._sans_idle, int(t * 5.0) % len(self._sans_idle))
                if s_spr is not None:
                    sr = s_spr.get_rect(midbottom=(604 + dx, self.FLOOR_Y + dy))
                    screen.blit(s_spr, sr)
                    # Cyan bone wall holds fiercely then fades smoothly before dialogue
                    wall_k = 1.0 - _smoothstep(15.4, 16.3, t)
                    if wall_k > 0.02:
                        self._draw_cyan_bone_wall(screen, 668 + dx, self.FLOOR_Y + dy, t, intensity=wall_k)
                    # `sans_cast` already has Sans's native pixel cyan eye flame; ignite glow smoothly on `sans_idle`!
                    if t >= 15.6:
                        self._draw_sans_eye_glow(screen, sr, t, alpha_k=_smoothstep(15.65, 16.35, t))

        # ==================== 3B. TRUE ENDING OUTRO (DAWN) ====================
        elif self.mode == "true_outro":
            screen.blit(self._bg_blood, bg_pos)
            dawn_k = _smoothstep(4.5, 9.8, t)
            if dawn_k > 0.01:
                dawn = self._bg_dawn.copy()
                dawn.set_alpha(_clamp_byte(255 * dawn_k))
                screen.blit(dawn, bg_pos)
                self._draw_dawn_clouds(screen, t, dawn_k, dx, dy)

            # Crimson sky tear stitches closed from both ends as dawn breaks!
            rift_rem = 1.0 - _smoothstep(4.5, 9.0, t)
            if rift_rem > 0.02:
                self._draw_crimson_tear(screen, t, rift_rem, crack_only=False, dx=dx, dy=dy)

            # B1 (0..4.5s): Mohg dissolves cleanly through all 6 death frames into ash
            if t < 4.5:
                dp = min(0.999, t / 4.2)
                m_spr = self._pick_frame(self._mohg_death, int(dp * 6.0))
                if m_spr is not None:
                    ma = _clamp_byte(255 * (1.0 - _smoothstep(2.2, 4.4, t)))
                    if ma > 4:
                        ms = m_spr.copy()
                        ms.set_alpha(ma)
                        screen.blit(ms, ms.get_rect(midbottom=(860 + dx, self.FLOOR_Y + dy)))

            # Peaceful golden-cyan Dawn Portal blooms at t >= 9.8s
            if t >= 9.5:
                self._draw_return_portal(
                    screen,
                    935 + dx,
                    self.FLOOR_Y + dy,
                    t,
                    accent=(255, 230, 109),
                    scale=_smoothstep(9.5, 13.0, t) * 1.20 * (1.0 - 0.75 * _smoothstep(18.8, 21.0, t)),
                )

            # Sans watches dawn then bids quiet farewell & fades into cyan starlight (10.0..14.5s)
            if t < 14.6:
                s_spr = self._pick_frame(self._sans_idle, int(t * 4.5) % len(self._sans_idle))
                if s_spr is not None:
                    sa = 1.0 - _smoothstep(13.4, 14.5, t)
                    sr = s_spr.get_rect(midbottom=(330 + dx, self.FLOOR_Y + dy))
                    if sa < 0.99:
                        s_spr = s_spr.copy()
                        s_spr.set_alpha(_clamp_byte(255 * sa))
                    screen.blit(s_spr, sr)
                if 10.4 <= t <= 14.2:
                    sub_a = _smoothstep(10.4, 11.1, t) * (1.0 - _smoothstep(13.4, 14.2, t))
                    bye = self._font_sub.render("* see ya on the other side, kid.", False, (190, 242, 255))
                    bye.set_alpha(_clamp_byte(255 * sub_a))
                    screen.blit(bye, bye.get_rect(center=(WIDTH // 2, self.FLOOR_Y + 52)))

            # Hero stands beside Sans, then walks peacefully into the Dawn Portal (14.5..19.0s)
            if t < 18.8:
                if t < 14.5:
                    hero_x = 465
                    h_spr = self._pick_frame(self._hero_idle_r, int(t * 5.0) % len(self._hero_idle_r))
                else:
                    wp = min(1.0, (t - 14.5) / 3.8)
                    hero_x = int(465 + wp * 470)
                    h_spr = self._pick_frame(self._hero_run_r, int(t * 9.0) % len(self._hero_run_r))
                ha = 1.0 - _smoothstep(17.2, 18.7, t)
                if h_spr is not None and ha > 0.02:
                    hr = h_spr.get_rect(midbottom=(hero_x + dx, self.FLOOR_Y + dy))
                    if ha < 0.99:
                        h_spr = h_spr.copy()
                        h_spr.set_alpha(_clamp_byte(255 * ha))
                    screen.blit(h_spr, hr)

            if t >= 19.0:
                self._draw_cinematic_title_card(
                    screen,
                    "TRUE ENDING  -  SHATTERED COVENANT",
                    "SOUL UNBOUND",
                    "THE BLOOD PACT IS BROKEN. WITH A TRUE SOUL, YOU STEP HOME FREE.",
                    _smoothstep(19.0, 20.6, t),
                    (255, 230, 109),
                    (255, 230, 109),
                    (0, 216, 255),
                    (255, 254, 244),
                    (200, 242, 255),
                )

        # Crisp expanding radial shockwaves
        for sx, sy, age, dur, max_r, col in self._shockwaves:
            p = max(0.0, min(1.0, age / dur))
            ease = 1.0 - (1.0 - p) ** 3
            rad = max(6, int(18 + max_r * ease))
            a = _clamp_byte(220 * (1.0 - p))
            if a > 4:
                sw_s = pygame.Surface((rad * 2 + 12, rad * 2 + 12), pygame.SRCALPHA)
                pygame.draw.circle(sw_s, (*col, a), (rad + 6, rad + 6), rad, max(2, int(8 * (1.0 - p * 0.65))))
                screen.blit(sw_s, (int(sx - rad - 6 + dx), int(sy - rad - 6 + dy)))

        # Crisp pixel particles
        for px, py, _vx, _vy, age, life, col, sz, _grav in self._particles:
            fade = max(0.0, 1.0 - age / max(0.01, life))
            c = (_clamp_byte(col[0] * fade), _clamp_byte(col[1] * fade), _clamp_byte(col[2] * fade))
            pygame.draw.rect(screen, c, (int(px) + dx, int(py) + dy, sz, sz))

        # Pre-baked cinematic vignette
        screen.blit(self._vignette, (0, 0))

        # Smoothly closing cinema letterbox bars (0 -> 64px over 1.4s)
        bar_h = int(round(64 * _smoothstep(0.0, 1.4, t)))
        if bar_h > 0:
            pygame.draw.rect(screen, (0, 0, 0), (0, 0, WIDTH, bar_h))
            pygame.draw.rect(screen, (0, 0, 0), (0, HEIGHT - bar_h, WIDTH, bar_h))

        # Impact flash overlay
        if self.flash_alpha > 1.0:
            self._overlay_surf.fill((*self.flash_color, _clamp_byte(self.flash_alpha)))
            screen.blit(self._overlay_surf, (0, 0))

        # DialogueBox overlay (Sans intercept speech)
        if dialogue_box is not None and dialogue_box.active:
            dialogue_box.draw(screen)
        elif t >= 1.5:
            # Subtle low-profile Hold-[ESC] skip indicator inside bottom letterbox bar
            hint_a = 215 if self.skip_hold_timer > 0.01 else 82
            lbl = self._font_hint.render("HOLD [ESC] TO SKIP", False, (185, 196, 218))
            lbl.set_alpha(hint_a)
            pos = (WIDTH - lbl.get_width() - 24, HEIGHT - 34)
            screen.blit(lbl, pos)
            if self.skip_hold_timer > 0.01:
                prog = min(1.0, self.skip_hold_timer / self.SKIP_HOLD_REQUIRED)
                bar_w = lbl.get_width()
                pygame.draw.rect(screen, (40, 48, 66), (pos[0], HEIGHT - 16, bar_w, 4))
                pygame.draw.rect(screen, (0, 216, 255), (pos[0], HEIGHT - 16, int(bar_w * prog), 4))


_ENDING_VEIL_SURF = None


def _get_ending_veil_surf():
    global _ENDING_VEIL_SURF
    if _ENDING_VEIL_SURF is None:
        _ENDING_VEIL_SURF = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    return _ENDING_VEIL_SURF


def draw_ending_screen(screen, variant, main_menu, hud, font_title_sub, endings_unlocked=()):
    """Render the dedicated pixel-crisp Ending Card for all 3 INDIE CROSS Endings."""
    main_menu.draw_void_background(screen)
    cx, cy = WIDTH // 2, HEIGHT // 2 + 22
    v = str(variant or "normal").lower()
    if v == "sacrifice":
        v = "blood_kingdom"
    elif v == "polish":
        v = "normal"

    veil = _get_ending_veil_surf()
    if v == "true":
        veil.fill((12, 24, 46, 80))
        pygame.draw.rect(veil, (0, 216, 255, 140), (0, 0, WIDTH, HEIGHT), 8)
        pygame.draw.rect(veil, (255, 230, 109, 180), (10, 10, WIDTH - 20, HEIGHT - 20), 2)
        screen.blit(veil, (0, 0))
        tag_text = "TRUE ENDING  -  SHATTERED COVENANT"
        title_text = "SOUL UNBOUND"
        epilogue_text = "THE BLOOD PACT IS BROKEN. WITH A TRUE SOUL, YOU STEP HOME FREE."
        accent_l = (255, 230, 109)
        accent_r = (0, 216, 255)
        title_col = (255, 254, 244)
        sub_col = (195, 240, 255)
        tag_col = (255, 230, 109)
    elif v == "blood_kingdom":
        veil.fill((40, 4, 14, 105))
        pygame.draw.rect(veil, (230, 46, 77, 150), (0, 0, WIDTH, HEIGHT), 8)
        screen.blit(veil, (0, 0))
        tag_text = "BLOOD KINGDOM ENDING  -  PUPPET OF BLOOD"
        title_text = "VESSEL OF THE DYNASTY"
        epilogue_text = "BOUND BY THE FLESH KEY. A NEW PUPPET SERVES THE LORD OF BLOOD."
        accent_l = (145, 16, 36)
        accent_r = (230, 46, 77)
        title_col = (255, 224, 226)
        sub_col = (235, 148, 162)
        tag_col = (230, 46, 77)
    else:
        veil.fill((14, 20, 38, 70))
        pygame.draw.rect(veil, (165, 215, 255, 120), (0, 0, WIDTH, HEIGHT), 6)
        screen.blit(veil, (0, 0))
        tag_text = "NORMAL ENDING  -  RETURN HOME"
        title_text = "THE RIFT CLOSES"
        epilogue_text = "THE JOURNEY ENDS. AT LAST, YOU STEP BACK INTO YOUR OWN WORLD."
        accent_l = (200, 168, 107)
        accent_r = (0, 216, 255)
        title_col = (255, 252, 242)
        sub_col = (182, 224, 255)
        tag_col = (232, 204, 124)

    hud.draw_text(screen, tag_text, hud.font_small, tag_col, (cx, cy - 54))
    hud.draw_text(screen, title_text, font_title_sub, accent_l, (cx - 3, cy + 2))
    hud.draw_text(screen, title_text, font_title_sub, accent_r, (cx + 3, cy + 2))
    hud.draw_text(screen, title_text, font_title_sub, title_col, (cx, cy))
    hud.draw_text(screen, epilogue_text, hud.font_small, sub_col, (cx, cy + 56))

    discovered = len({e for e in (endings_unlocked or ()) if e in VALID_ENDINGS})
    hud.draw_text(
        screen,
        f"ENDINGS DISCOVERED: {discovered} / 3",
        hud.font_hud,
        (215, 224, 240),
        (cx, cy + 108),
    )
    hud.draw_text(
        screen,
        "Press ENTER or SPACE to Return to Menu",
        hud.font_hud,
        (165, 176, 202),
        (cx, cy + 150),
    )
