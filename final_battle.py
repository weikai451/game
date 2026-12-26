"""
INDIE CROSS — True Ending Final Battle (`MOHG, VESSEL OF THE BLOOD RIFT` + `Sans` Co-Op Ally).

Features:
  - Dedicated pre-baked "Shattered Rift x Blood Sanctum" arena (1600 x 768, floor y=656,
    strictly clamped bounds [180, 1420] x [64, 656], zero sewer darkness).
  - Reuses real `Mohg` entity (`mohg.py`) enhanced for the Final Battle (starts Ascended,
    scaled cleanly via `difficulty.py` 0.6x / 0.8x / 1.0x, FLESH KEY -15 Max HP / -5% heal
    and True Soul / equipped charms all active without double-deduction).
  - `SansAlly` co-op AI using `assets/sprites/sans/`:
      1. Cyan Bone Volley assist (~6.2s cooldown, owner="player" homing bones).
      2. Blue-Soul Gravity Stagger (~12.0s cooldown, opens a 1.25s punish window on Mohg).
      3. Protective Cyan Bone Dome during Mohg's `NIHIL!` chant (-70% damage & bleed block inside dome).
  - Instant `RETRY FINAL BATTLE` / `RETURN TO MENU` modal on defeat (never forces replaying Sewer/Vergil!).
  - Full `DEBUG_MODE` support: 3x damage, [G] Fly, [K] Kill Boss.
"""

import math
import os
import random
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from Animator import AnimatedSprite
from collision import CollisionSystem
from difficulty import scale_hp, normalize_difficulty, DEFAULT_DIFFICULTY
from audio_manager import get_audio
from mohg import Mohg
from VFX import HomingBoneVFX, BlueSoulHeartVFX, FloatingTextVFX, HealVFX

FINAL_ARENA_W = 1600
FINAL_ARENA_H = 768
FINAL_ARENA_LEFT_X = 180.0
FINAL_ARENA_RIGHT_X = 1420.0
FINAL_ARENA_CEILING_Y = 64.0
FINAL_ARENA_FLOOR_Y = 656


def _clamp_byte(val):
    return max(0, min(255, int(round(val))))


class FinalArenaMap:
    """Lightweight map object compatible with Player, Mohg, CollisionSystem, Camera & Minimap."""

    def __init__(self):
        self.map_path = "final_battle_arena"
        self.width = FINAL_ARENA_W
        self.height = FINAL_ARENA_H
        self.collisions = [
            # Solid obsidian sanctum floor
            pygame.Rect(0, FINAL_ARENA_FLOOR_Y, FINAL_ARENA_W, FINAL_ARENA_H - FINAL_ARENA_FLOOR_Y),
            # Solid ceiling
            pygame.Rect(0, 0, FINAL_ARENA_W, int(FINAL_ARENA_CEILING_Y)),
            # Solid left & right boundary walls
            pygame.Rect(0, 0, int(FINAL_ARENA_LEFT_X), FINAL_ARENA_H),
            pygame.Rect(int(FINAL_ARENA_RIGHT_X), 0, FINAL_ARENA_W - int(FINAL_ARENA_RIGHT_X), FINAL_ARENA_H),
        ]
        self.collision_rects = self.collisions
        # Two crisp floating obsidian platforms for weaving aerial bloodflame waves
        self.platforms = [
            pygame.Rect(380, 528, 200, 16),
            pygame.Rect(1020, 528, 200, 16),
        ]
        self.polygons = []
        self.polygon_bboxes = []
        self.portals = []
        self.lifts_data = []
        self.enemies_data = []
        self.npcs_data = []
        self.chests_data = []
        self.zones_data = []
        self.last_on_one_way = False
        self._collision_sys = CollisionSystem(self)
        self._bg_surf = self._bake_background()

    def _bake_background(self):
        """Pre-bake the Shattered Rift x Blood Sanctum pixel background once (zero per-frame loops)."""
        s = pygame.Surface((FINAL_ARENA_W, FINAL_ARENA_H))
        # Abyssal crimson-indigo sky gradient (discrete pixel bands)
        bands = 26
        bh = max(1, math.ceil(FINAL_ARENA_FLOOR_Y / float(bands)))
        for i in range(bands):
            t = i / max(1.0, bands - 1.0)
            col = (
                _clamp_byte(10 + 36 * t),
                _clamp_byte(6 + 6 * t),
                _clamp_byte(18 + 14 * t),
            )
            pygame.draw.rect(s, col, (0, i * bh, FINAL_ARENA_W, bh + 1))

        # Distant ruined sanctum columns
        for x in range(220, 1400, 180):
            pygame.draw.rect(s, (24, 14, 24), (x, 96, 44, FINAL_ARENA_FLOOR_Y - 96))
            pygame.draw.rect(s, (42, 22, 34), (x + 6, 96, 10, FINAL_ARENA_FLOOR_Y - 96))
            pygame.draw.rect(s, (74, 34, 48), (x - 6, 96, 56, 16))
            pygame.draw.rect(s, (74, 34, 48), (x - 6, FINAL_ARENA_FLOOR_Y - 18, 56, 18))

        # Massive jagged crimson dimensional tear spanning the upper sky
        rng = random.Random(99)
        pts = [(x, 186 + rng.randint(-26, 26)) for x in range(240, 1380, 52)]
        pygame.draw.lines(s, (88, 12, 24), False, pts, 42)
        pygame.draw.lines(s, (200, 28, 52), False, pts, 18)
        pygame.draw.lines(s, (255, 200, 210), False, pts, 4)

        # Floating cyan & crimson rift star motes
        for _ in range(90):
            sx = rng.randint(190, 1410)
            sy = rng.randint(80, FINAL_ARENA_FLOOR_Y - 40)
            col = (0, 216, 255) if rng.random() < 0.35 else (230, 46, 77)
            sz = rng.choice((2, 3))
            pygame.draw.rect(s, col, (sx, sy, sz, sz))

        # Obsidian sanctum floor with gold-crimson trim
        pygame.draw.rect(s, (22, 16, 26), (0, FINAL_ARENA_FLOOR_Y, FINAL_ARENA_W, FINAL_ARENA_H - FINAL_ARENA_FLOOR_Y))
        pygame.draw.rect(s, (150, 36, 56), (0, FINAL_ARENA_FLOOR_Y, FINAL_ARENA_W, 4))
        pygame.draw.rect(s, (220, 174, 92), (0, FINAL_ARENA_FLOOR_Y + 4, FINAL_ARENA_W, 2))
        for y in range(FINAL_ARENA_FLOOR_Y + 22, FINAL_ARENA_H, 22):
            pygame.draw.line(s, (14, 10, 18), (0, y), (FINAL_ARENA_W, y), 1)
        for x in range(0, FINAL_ARENA_W, 48):
            pygame.draw.line(s, (14, 10, 18), (x, FINAL_ARENA_FLOOR_Y + 6), (x, FINAL_ARENA_H), 1)

        # Two elevated one-way obsidian platforms
        for plat in self.platforms:
            pygame.draw.rect(s, (34, 24, 42), plat)
            pygame.draw.rect(s, (0, 216, 255), (plat.x, plat.y, plat.width, 3))
            pygame.draw.rect(s, (120, 46, 68), plat, 2)

        # Left & right rift pillar borders
        pygame.draw.rect(s, (14, 10, 18), (0, 0, int(FINAL_ARENA_LEFT_X), FINAL_ARENA_H))
        pygame.draw.rect(s, (14, 10, 18), (int(FINAL_ARENA_RIGHT_X), 0, FINAL_ARENA_W - int(FINAL_ARENA_RIGHT_X), FINAL_ARENA_H))
        pygame.draw.line(s, (215, 42, 68), (int(FINAL_ARENA_LEFT_X), 0), (int(FINAL_ARENA_LEFT_X), FINAL_ARENA_FLOOR_Y), 3)
        pygame.draw.line(s, (215, 42, 68), (int(FINAL_ARENA_RIGHT_X), 0), (int(FINAL_ARENA_RIGHT_X), FINAL_ARENA_FLOOR_Y), 3)
        return s

    def move_with_collisions(self, entity_rect, dx, dy, drop_through=False):
        res = self._collision_sys.move_with_collisions(entity_rect, dx, dy, drop_through=drop_through)
        self.last_on_one_way = self._collision_sys.last_on_one_way
        return res

    def get_camera_offset(self, target_rect, screen_w, screen_h):
        cam_x = target_rect.centerx - screen_w // 2
        cam_y = target_rect.bottom - int(screen_h * 0.78)
        cam_x = max(0, min(max(0, self.width - screen_w), cam_x))
        cam_y = max(0, min(max(0, self.height - screen_h), cam_y))
        return int(cam_x), int(cam_y)

    def draw(self, surface, camera_x, camera_y):
        surface.blit(self._bg_surf, (-int(camera_x), -int(camera_y)))


class SansAlly:
    """
    Co-op Undertale Sans support AI fighting alongside the Player in the True Ending Final Battle:
      - Invincible, grounded strictly inside [FINAL_ARENA_LEFT_X+48, FINAL_ARENA_RIGHT_X-48].
      - Periodically fires cyan HomingBoneVFX (`owner='player'`) to pressure Mohg.
      - Periodically triggers Blue-Soul Gravity Stagger on Mohg, opening a 1.25s punish window.
      - During Mohg's `NIHIL!` chant, teleports beside the Player and projects a Protective Cyan
        Bone Dome (`shield_radius = 132px`) reducing NIHIL damage by 70% & blocking bleed!
    """

    SHIELD_RADIUS = 132.0

    def __init__(self, start_x=360.0, floor_y=FINAL_ARENA_FLOOR_Y):
        self.pos_x = float(start_x)
        self.pos_y = float(floor_y)
        self.floor_y = float(floor_y)
        self.flip = False
        self.animator = AnimatedSprite()
        self.animator.load_animation("idle", "assets/sprites/sans/sans_idle.png", 4, 1.0)
        self.animator.load_animation("cast", "assets/sprites/sans/sans_cast.png", 4, 1.0)
        self.animator.load_animation("dodge", "assets/sprites/sans/sans_dodge.png", 4, 1.0)
        self.animator.play("idle")
        self.image = self.animator.update_get_image(0.08)
        self.rect = self.image.get_rect(midbottom=(int(self.pos_x), int(self.pos_y)))

        self.volley_cd = 3.2
        self.stagger_cd = 9.5
        self.cast_timer = 0.0
        self.shield_active = False
        self.shield_center = (self.pos_x, self.pos_y - 42.0)
        self.afterimages = []
        self.t = 0.0

    def reset(self, start_x=360.0):
        self.pos_x = float(start_x)
        self.pos_y = float(self.floor_y)
        self.flip = False
        self.volley_cd = 3.2
        self.stagger_cd = 9.5
        self.cast_timer = 0.0
        self.shield_active = False
        self.afterimages.clear()
        self.animator.play("idle", force_reset=True)
        self.rect.midbottom = (int(self.pos_x), int(self.pos_y))

    def _blink_to(self, target_x):
        if self.image is not None:
            ghost = self.image.copy()
            ghost.fill((40, 215, 255), special_flags=pygame.BLEND_RGB_ADD)
            self.afterimages.append([ghost, self.rect.copy(), 180.0])
        lo = FINAL_ARENA_LEFT_X + 52.0
        hi = FINAL_ARENA_RIGHT_X - 52.0
        self.pos_x = max(lo, min(hi, float(target_x)))
        self.pos_y = self.floor_y
        self.rect.midbottom = (int(round(self.pos_x)), int(round(self.pos_y)))
        get_audio().play_sfx("sans_dodge")

    def is_player_in_shield(self, player):
        if not self.shield_active or player is None:
            return False
        pr = getattr(player, "hurtbox", player.rect)
        d = math.hypot(pr.centerx - self.shield_center[0], pr.centery - self.shield_center[1])
        return d <= self.SHIELD_RADIUS

    def update(self, dt, player, boss, active_hitboxes, vfx_group):
        dt = max(0.0, min(0.05, float(dt)))
        self.t += dt
        for ai in self.afterimages:
            ai[2] -= 520.0 * dt
        self.afterimages = [ai for ai in self.afterimages if ai[2] > 8.0]

        if self.cast_timer > 0.0:
            self.cast_timer = max(0.0, self.cast_timer - dt)

        boss_alive = boss is not None and boss.alive() and getattr(boss, "state", "") != "DYING"
        if boss_alive:
            self.flip = boss.pos_x < self.pos_x

        # 1. Protective Cyan Bone Dome during Mohg's NIHIL! chant
        if boss_alive and getattr(boss, "state", "") == Mohg.STATE_NIHIL:
            if not self.shield_active:
                self._blink_to(player.pos_x - (44.0 if boss.pos_x >= player.pos_x else -44.0))
                self.shield_active = True
                self.cast_timer = 1.6
                get_audio().play_sfx("checkpoint_heal")
                if vfx_group is not None:
                    vfx_group.add(
                        FloatingTextVFX(
                            self.pos_x,
                            self.rect.top - 16,
                            text="GET IN HERE!",
                            color=(0, 232, 255),
                            outline_color=(8, 12, 26),
                            font_size=20,
                            duration=1.1,
                            rise_speed=36.0,
                        )
                    )
            self.shield_center = (self.pos_x, self.pos_y - 44.0)
        else:
            self.shield_active = False

        # 2. Offensive & Stagger Co-op Assists while Mohg is active
        if boss_alive and not self.shield_active and getattr(boss, "state", "") not in ("INTRO", Mohg.STATE_CURSE_CAST):
            self.volley_cd -= dt
            self.stagger_cd -= dt

            # Blue-Soul Gravity Stagger (~12s) -> pulls Mohg down & creates a 1.25s punish window!
            if self.stagger_cd <= 0.0 and getattr(boss, "state", "") != Mohg.STATE_STAGGER:
                self.stagger_cd = 12.0
                self.cast_timer = 0.70
                side = -1 if boss.pos_x > 800.0 else 1
                self._blink_to(boss.pos_x + side * 260.0)
                if hasattr(boss, "on_parried"):
                    boss.on_parried()
                    boss.stagger_timer = 1.25
                else:
                    boss.state = Mohg.STATE_STAGGER
                    boss.stagger_timer = 1.25
                    boss.fly_offset_y = 0.0
                    boss.pose = "STAGGER"
                if hasattr(boss, "_clear_melee_hitbox"):
                    boss._clear_melee_hitbox()
                get_audio().play_sfx("blue_soul_slam")
                if vfx_group is not None:
                    vfx_group.add(BlueSoulHeartVFX(boss, duration=0.85))
                    vfx_group.add(
                        FloatingTextVFX(
                            boss.pos_x,
                            boss.hurtbox.top - 20,
                            text="OPENING!",
                            color=(0, 232, 255),
                            outline_color=(8, 14, 28),
                            font_size=22,
                            duration=0.95,
                            rise_speed=40.0,
                        )
                    )

            # Cyan Bone Volley (~6.2s) -> fires 3 player-owned homing bones at Mohg
            elif self.volley_cd <= 0.0:
                self.volley_cd = 6.2
                self.cast_timer = 0.55
                side = -1 if boss.pos_x >= player.pos_x else 1
                self._blink_to(player.pos_x + side * 140.0)
                get_audio().play_sfx("bone_shoot")
                bx_t = float(boss.hurtbox.centerx)
                by_t = float(boss.hurtbox.centery)
                for idx, (ox, oy) in enumerate(((-28, -96), (0, -118), (28, -96))):
                    bone = HomingBoneVFX(
                        x=self.pos_x + ox,
                        y=self.pos_y + oy,
                        target_x=bx_t,
                        target_y=by_t,
                        windup=0.18 + idx * 0.08,
                        speed=640.0,
                        duration=1.35,
                        cyan=True,
                        damage=6,
                        hitbox_list=active_hitboxes,
                        owner="player",
                    )
                    if vfx_group is not None:
                        vfx_group.add(bone)

        # Keep SansAlly strictly inside arena bounds, crisp & grounded
        self.pos_x = max(FINAL_ARENA_LEFT_X + 52.0, min(FINAL_ARENA_RIGHT_X - 52.0, float(self.pos_x)))
        self.pos_y = self.floor_y
        anim = "cast" if self.cast_timer > 0.0 or self.shield_active else "idle"
        self.animator.play(anim)
        img = self.animator.update_get_image(0.10, dt_scale=dt * 60.0)
        if self.flip:
            img = pygame.transform.flip(img, True, False).convert_alpha()
        self.image = img
        self.rect = self.image.get_rect(midbottom=(int(round(self.pos_x)), int(round(self.pos_y))))

    def draw(self, surface, camera_x, camera_y):
        for ghost, rect, alpha in self.afterimages:
            g = ghost.copy()
            g.set_alpha(_clamp_byte(alpha))
            surface.blit(g, rect.move(-int(camera_x), -int(camera_y)))

        if self.image is not None:
            surface.blit(self.image, self.rect.move(-int(camera_x), -int(camera_y)))

        # Glowing cyan Sans eye
        ex = int(round(self.pos_x + (-5 if self.flip else 5) - camera_x))
        ey = int(round(self.rect.top + 22 - camera_y))
        pygame.draw.circle(surface, (0, 224, 255), (ex, ey), 4)
        pygame.draw.circle(surface, (255, 255, 255), (ex, ey), 2)

        # Protective Cyan Bone Dome during Mohg NIHIL!
        if self.shield_active:
            sx = int(round(self.shield_center[0] - camera_x))
            sy = int(round(self.shield_center[1] - camera_y))
            r = int(self.SHIELD_RADIUS)
            dome = pygame.Surface((r * 2 + 8, r * 2 + 8), pygame.SRCALPHA)
            pulse = 0.78 + 0.22 * math.sin(self.t * 10.0)
            pygame.draw.circle(dome, (0, 216, 255, _clamp_byte(44 * pulse)), (r + 4, r + 4), r)
            pygame.draw.circle(dome, (140, 245, 255, _clamp_byte(210 * pulse)), (r + 4, r + 4), r, 3)
            surface.blit(dome, (sx - r - 4, sy - r - 4))


class FinalBattleRetryModal:
    """Instant Retry / Return to Menu modal if the player falls in the True Ending Final Battle."""

    def __init__(self):
        self.active = False
        self.selected = 0  # 0 = RETRY FINAL BATTLE, 1 = RETURN TO MENU
        self.elapsed = 0.0
        self.title_font = get_pixel_font(34)
        self.btn_font = get_pixel_font(22)
        self.small_font = get_pixel_font(15)
        self._shade_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

    def open(self):
        self.active = True
        self.selected = 0
        self.elapsed = 0.0

    def close(self):
        self.active = False

    def _rects(self):
        box = pygame.Rect((WIDTH - 520) // 2, 226, 520, 248)
        r0 = pygame.Rect(box.x + 70, box.y + 108, box.width - 140, 48)
        r1 = pygame.Rect(box.x + 70, box.y + 168, box.width - 140, 48)
        return box, r0, r1

    def update(self, dt):
        self.elapsed += max(0.0, float(dt))

    def handle_event(self, event):
        if not self.active:
            return None
        _, r0, r1 = self._rects()
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
                self.selected = 1 - self.selected
                get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.active = False
                get_audio().play_sfx("sheathe")
                return "RETRY" if self.selected == 0 else "MENU"
            elif event.key == pygame.K_ESCAPE:
                self.active = False
                get_audio().play_sfx("prompt_pop")
                return "MENU"
        elif event.type == pygame.MOUSEMOTION:
            if r0.collidepoint(event.pos):
                self.selected = 0
            elif r1.collidepoint(event.pos):
                self.selected = 1
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if r0.collidepoint(event.pos):
                self.active = False
                get_audio().play_sfx("sheathe")
                return "RETRY"
            if r1.collidepoint(event.pos):
                self.active = False
                get_audio().play_sfx("prompt_pop")
                return "MENU"
        return None

    def draw(self, screen):
        if not self.active:
            return
        self._shade_surf.fill((7, 4, 10, 195))
        screen.blit(self._shade_surf, (0, 0))
        box, r0, r1 = self._rects()
        pygame.draw.rect(screen, (10, 12, 22), box, border_radius=4)
        pygame.draw.rect(screen, (230, 46, 77), box, 3, border_radius=4)
        title = self.title_font.render("FALLEN IN THE RIFT", False, (255, 220, 226))
        screen.blit(title, title.get_rect(center=(box.centerx, box.top + 52)))
        for idx, (lbl, rect, accent) in enumerate((
            ("RETRY FINAL BATTLE", r0, (0, 216, 255)),
            ("RETURN TO MENU", r1, (230, 46, 77)),
        )):
            hot = idx == self.selected
            pygame.draw.rect(screen, (20, 28, 46) if hot else (14, 16, 28), rect, border_radius=3)
            pygame.draw.rect(screen, accent if hot else (66, 74, 98), rect, 2, border_radius=3)
            s = self.btn_font.render(lbl, False, (245, 250, 255) if hot else (130, 140, 164))
            screen.blit(s, s.get_rect(center=rect.center))


def spawn_ascended_mohg(player, arena_map, difficulty_id=DEFAULT_DIFFICULTY):
    """Spawn the Final Battle enhanced Mohg cleanly scaled by difficulty.py."""
    diff = normalize_difficulty(difficulty_id)
    boss = Mohg(
        target_player=player,
        start_x=1140.0,
        ground_y=FINAL_ARENA_FLOOR_Y,
        game_map=arena_map,
        difficulty_id=diff,
        arena_bounds=(
            FINAL_ARENA_LEFT_X,
            FINAL_ARENA_RIGHT_X,
            FINAL_ARENA_CEILING_Y,
            FINAL_ARENA_FLOOR_Y,
        ),
    )
    boss.boss_name = "MOHG, VESSEL OF THE BLOOD RIFT"
    boss.bgm_track = "bgm_final_battle"
    boss.max_health = float(scale_hp(290, diff))
    boss.boss_health = boss.max_health
    boss.hp = boss.max_health
    boss.max_hp = boss.max_health
    boss.dormant = False
    boss.waiting_for_dialogue = False
    # Snappy emerge + unified title card straight into Ascended Final Battle (no repeated sewer intro dialogue!)
    boss.intro_duration = 1.45
    boss.begin_intro_cutscene(quick_retry=True, skip_dialogue=True)
    return boss
