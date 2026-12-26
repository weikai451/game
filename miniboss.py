"""
Sanctum Vestibule Miniboss — RIFT ENFORCER (Finalized INDIE CROSS Sentinel).

Low-HP, high-tempo, telegraph-driven sentinel positioned in map/vestibule.tmx
between Tutorial and Main World 1F (Sans Judgement Hall):
  1. Rift Dash Thrust: thin cyan (#00D8FF) lock-on telegraph line + parry-timing glint
     -> high-speed horizontal dash thrust (counterable via [Q] Dash i-frames or Right-Click Parry).
  2. Boomerang Rift Blades: spinning horizontal crescent blade that travels to the edge
     and returns along the same path with a vivid crimson (#E62E4D) warning trail.
  3. Half-HP Overdrive (HP <= 50%): shifts to crimson rift aura; every Rift Dash Thrust
     leaves a translucent afterimage along the path that telegraphs for 0.48s and
     executes a delayed follow-up cross-slash.
"""

import math
import os
import random
import pygame
from bosses.base_boss import BaseBoss, BossState, AttackPhase
from VFX import BaseVFX, Hitbox
from difficulty import DEFAULT_DIFFICULTY, get_difficulty_config, scale_hp, scale_damage
from audio_manager import get_audio

_ENFORCER_SPRITE_CACHE = {}   # (tag, state_name) -> (right_frames, left_frames)
_RIFT_BLADE_CACHE = {}        # tag -> [frames]

_ENFORCER_STATE_FRAMES = {
    "idle": 4,
    "dash_telegraph": 3,
    "dash_thrust": 3,
    "blade_throw": 3,
    "half_hp_enrage": 3,
    "delayed_afterimage_slash": 3,
    "stagger": 2,
    "hurt": 2,
    "death": 4,
}


def _clamp_byte(v):
    return max(0, min(255, int(round(v))))


def _load_enforcer_frames(overdrive, state_name):
    tag = "crimson" if overdrive else "cyan"
    key = (tag, state_name)
    cached = _ENFORCER_SPRITE_CACHE.get(key)
    if cached is not None:
        return cached
    n_frames = _ENFORCER_STATE_FRAMES.get(state_name, 4)
    path = os.path.join("assets", "sprites", "rift_enforcer", f"enforcer_{tag}_{state_name}.png")
    right_frames = []
    left_frames = []
    if os.path.exists(path):
        sheet = pygame.image.load(path).convert_alpha()
        sw, sh = sheet.get_size()
        fw = max(1, sw // max(1, n_frames))
        for i in range(n_frames):
            if i * fw + fw <= sw:
                rf = sheet.subsurface(pygame.Rect(i * fw, 0, fw, sh)).copy()
                right_frames.append(rf)
                left_frames.append(pygame.transform.flip(rf, True, False).convert_alpha())
    if not right_frames:
        fb = pygame.Surface((132, 114), pygame.SRCALPHA)
        pygame.draw.rect(fb, (0, 216, 255), (46, 24, 40, 90), 2)
        right_frames = [fb]
        left_frames = [fb]
    _ENFORCER_SPRITE_CACHE[key] = (right_frames, left_frames)
    return right_frames, left_frames


def _load_rift_blade_frames(crimson=False):
    tag = "crimson" if crimson else "cyan"
    cached = _RIFT_BLADE_CACHE.get(tag)
    if cached is not None:
        return cached
    path = os.path.join("assets", "sprites", "rift_enforcer", f"rift_blade_{tag}.png")
    frames = []
    if os.path.exists(path):
        sheet = pygame.image.load(path).convert_alpha()
        sw, sh = sheet.get_size()
        fw = max(1, sw // 4)
        for i in range(4):
            if i * fw + fw <= sw:
                frames.append(sheet.subsurface(pygame.Rect(i * fw, 0, fw, sh)).copy())
    _RIFT_BLADE_CACHE[tag] = frames
    return frames


# ======================================================================
# Rift Enforcer Attack VFX & Projectiles (Crisp Pixel Art, antialias=False)
# ======================================================================
class RiftBoomerangVFX(BaseVFX):
    """
    Spinning horizontal boomerang rift blade:
    - Outbound pass: crisp cyan/crimson crescent blade.
    - Return pass: reverses smoothly along the exact same horizontal path with a clear
      crimson (#E62E4D) warning trail & afterimage rings so return positioning is unmistakable.
    """

    def __init__(
        self,
        x,
        y,
        direction,
        speed=520.0,
        out_dist=460.0,
        damage=13,
        owner_entity=None,
        hitbox_list=None,
        arena_bounds=(568.0, 1852.0),
    ):
        half_t = max(0.38, float(out_dist) / max(120.0, float(speed)) * 1.40)
        super().__init__(x, y, duration=half_t * 2.15, hitbox=None)
        self.direction = 1 if direction >= 0 else -1
        self.max_speed = abs(float(speed))
        self.half_time = half_t
        self.owner_entity = owner_entity
        self.arena_left = float(arena_bounds[0]) + 28.0
        self.arena_right = float(arena_bounds[1]) - 28.0
        self.returning = False
        self.spin_angle = 0.0
        self.trail = []  # [(x, y, alpha)]

        hb_rect = pygame.Rect(0, 0, 44, 24)
        hb_rect.center = (int(round(x)), int(round(y)))
        hb = Hitbox(
            owner="boss",
            rect=hb_rect,
            damage=damage,
            knockback_x=self.direction * 190.0,
            lifetime=None,
            tag="rift_blade",
        )
        hb.source_entity = owner_entity
        hb.vfx_owner = self
        self.bind_hitbox(hb)
        if hitbox_list is not None:
            hitbox_list.append(hb)

    def _begin_return(self):
        if self.returning:
            return
        self.returning = True
        self.elapsed = max(self.elapsed, self.half_time)
        if self.hitbox is not None:
            self.hitbox.hit_targets.clear()
            self.hitbox.knockback_x = -self.direction * 190.0
        get_audio().play_sfx("mirage_blade")

    def update(self, dt=1 / 60):
        super().update(dt)
        if not self.alive():
            return
        self.spin_angle += dt * (24.0 if self.returning else 18.0)

        if not self.returning:
            if self.elapsed >= self.half_time:
                self._begin_return()
            else:
                t = self.elapsed / self.half_time
                vx = self.direction * self.max_speed * max(0.10, 1.0 - t * 0.90)
                self.pos_x += vx * dt
                if self.pos_x <= self.arena_left or self.pos_x >= self.arena_right:
                    self.pos_x = max(self.arena_left, min(self.arena_right, self.pos_x))
                    self._begin_return()
        if self.returning:
            t = min(1.0, (self.elapsed - self.half_time) / max(0.1, self.half_time))
            vx = -self.direction * self.max_speed * (0.28 + 0.92 * t)
            self.pos_x += vx * dt
            # Leave vivid crimson (#E62E4D) return warning afterimages
            self.trail.append([self.pos_x, self.pos_y, 200.0])
            if len(self.trail) > 9:
                self.trail = self.trail[-9:]

        self.trail = [[tx, ty, a - 540.0 * dt] for (tx, ty, a) in self.trail if a - 540.0 * dt > 12.0]

        if self.hitbox and self.hitbox.active:
            self.hitbox.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))

    def draw(self, screen, camera_x=0, camera_y=0):
        # Return-pass crimson warning trail using cached blade ghosts
        frames = _load_rift_blade_frames(crimson=self.returning)
        if frames:
            idx = max(0, min(len(frames) - 1, int(self.spin_angle * 0.65) % len(frames)))
            base_blade = frames[idx]
            for tx, ty, alpha in self.trail:
                a_b = _clamp_byte(alpha * 0.72)
                if a_b <= 10:
                    continue
                ghost = base_blade.copy()
                ghost.set_alpha(a_b)
                tsx = int(round(tx - camera_x))
                tsy = int(round(ty - camera_y))
                screen.blit(ghost, ghost.get_rect(center=(tsx, tsy)))
            sx = int(round(self.pos_x - camera_x))
            sy = int(round(self.pos_y - camera_y))
            screen.blit(base_blade, base_blade.get_rect(center=(sx, sy)))
            return

        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        col = (230, 46, 77) if self.returning else (0, 216, 255)
        pygame.draw.circle(screen, col, (sx, sy), 18, 3)


class RiftAfterimageVFX(BaseVFX):
    """
    Half-HP Overdrive delayed afterimage slash left along Rift Dash Thrust's path:
    - Telegraphs clearly for `delay` seconds (0.48s) with translucent silhouette + warning line.
    - Unleashes a sharp cyan/crimson cross-slash hitbox.
    """

    def __init__(self, x, ground_y, direction, damage=12, delay=0.48, owner_entity=None, hitbox_list=None):
        super().__init__(x, ground_y, duration=delay + 0.24, hitbox=None)
        self.ground_y = float(ground_y)
        self.direction = 1 if direction >= 0 else -1
        self.delay = float(delay)
        self.damage = damage
        self.owner_entity = owner_entity
        self.hitbox_list = hitbox_list
        self.slashed = False

    def update(self, dt=1 / 60):
        super().update(dt)
        if not self.alive():
            return
        if not self.slashed and self.elapsed >= self.delay:
            self.slashed = True
            get_audio().play_sfx("yamato_slash")
            hb_rect = pygame.Rect(0, 0, 122, 66)
            hb_rect.center = (
                int(round(self.pos_x + self.direction * 32)),
                int(round(self.ground_y - 38)),
            )
            hb = Hitbox(
                owner="boss",
                rect=hb_rect,
                damage=self.damage,
                knockback_x=self.direction * 215.0,
                lifetime=0.14,
                tag="rift_afterimage",
            )
            hb.source_entity = self.owner_entity
            self.bind_hitbox(hb)
            if self.hitbox_list is not None:
                self.hitbox_list.append(hb)

    def draw(self, screen, camera_x=0, camera_y=0):
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.ground_y - camera_y))
        rf, lf = _load_enforcer_frames(True, "delayed_afterimage_slash")
        frames = lf if self.direction < 0 else rf
        if not self.slashed:
            p = max(0.0, min(1.0, self.elapsed / max(0.05, self.delay)))
            alpha = _clamp_byte(95 + 145 * p)
            idx = max(0, min(len(frames) - 1, int(p * 2)))
            ghost = frames[idx].copy()
            ghost.set_alpha(alpha)
            screen.blit(ghost, ghost.get_rect(midbottom=(sx, sy)))
            # Crisp expanding jagged rift crack warning line (cyan -> crimson just before strike)
            line_col = (230, 46, 77) if p > 0.62 else (0, 216, 255)
            x1 = sx - 16 * self.direction
            x2 = sx + int(98 * self.direction * p)
            pygame.draw.line(screen, line_col, (x1, sy - 42), (x2, sy - 42), 3)
            pygame.draw.line(screen, (255, 240, 245), (x1, sy - 42), (x2, sy - 42), 1)
            if p > 0.70:
                pygame.draw.line(screen, (255, 245, 248), (sx - 12, sy - 42), (sx + 12, sy - 42), 2)
                pygame.draw.line(screen, (230, 46, 77), (sx, sy - 54), (sx, sy - 30), 2)
        else:
            t = max(0.0, min(1.0, (self.elapsed - self.delay) / 0.22))
            a = _clamp_byte(245 * (1.0 - t))
            if a <= 8:
                return
            ghost = frames[-1].copy()
            ghost.set_alpha(_clamp_byte(a * 0.7))
            screen.blit(ghost, ghost.get_rect(midbottom=(sx, sy)))
            slash = pygame.Surface((136, 76), pygame.SRCALPHA)
            pygame.draw.line(slash, (230, 46, 77, a), (8, 60), (128, 16), 9)
            pygame.draw.line(slash, (0, 216, 255, a), (8, 16), (128, 60), 6)
            pygame.draw.line(slash, (255, 250, 252, a), (14, 56), (122, 20), 2)
            screen.blit(slash, (sx + self.direction * 32 - 68, sy - 76))


# ======================================================================
# Shared BaseMiniboss Class
# ======================================================================
class BaseMiniboss(BaseBoss):
    """
    Shared Miniboss base inheriting BaseBoss physics, collision, HP HUD, and hitboxes.
    - Integrates difficulty.py cleanly (HP / damage / projectile speed / cooldown).
    - Starts dormant until player crosses the arena trigger line.
    - Renders crisp procedural pixel-art silhouettes (antialias=False).
    """

    def __init__(
        self,
        boss_name,
        target_player,
        start_x=1460,
        ground_y=640,
        game_map=None,
        base_hp=150,
        move_speed=205.0,
        collision_size=(40, 84),
        hurtbox_size=(38, 80),
        difficulty_id=DEFAULT_DIFFICULTY,
        arena_bounds=(568.0, 1852.0),
    ):
        self.difficulty_id = difficulty_id
        self.diff_cfg = get_difficulty_config(difficulty_id)
        self.base_hp = float(base_hp)
        scaled_hp = scale_hp(base_hp, difficulty_id)

        super().__init__(
            target_player=target_player,
            boss_name=boss_name,
            start_x=start_x,
            ground_y=ground_y,
            game_map=game_map,
            max_hp=scaled_hp,
            move_speed=move_speed,
            collision_size=collision_size,
            hurtbox_size=hurtbox_size,
        )
        self.arena_left_x = float(arena_bounds[0])
        self.arena_right_x = float(arena_bounds[1])

        self.dormant = True
        self.intro_progress = 0.0
        self.stagger_timer = 0.0
        self.anim_timer = 0.0
        self.telegraph_ratio = 0.0
        self.dying_duration = 0.78
        self._bgm_started_this_fight = False
        self._last_vfx_group = None

        self.image = pygame.Surface((collision_size[0] + 56, collision_size[1] + 22), pygame.SRCALPHA)
        self.rect = self.image.get_rect(midbottom=(int(start_x), int(ground_y)))
        self._rebuild_visual()
        self.sync_boxes()

    @property
    def waiting_for_dialogue(self):
        """Hide Boss HP bar while dormant before player crosses the trigger line."""
        return self.dormant

    def _dmg(self, base):
        return scale_damage(base, self.difficulty_id)

    def _cd(self, base):
        return round(float(base) * float(self.diff_cfg["cooldown_mult"]), 3)

    def _pspd(self, base):
        return float(base) * float(self.diff_cfg["boss_speed_mult"])

    def activate_encounter(self):
        if not self.dormant:
            return
        self.dormant = False
        self.state = BossState.IDLE
        self.attack_phase = AttackPhase.NONE
        self.state_timer = 0.0
        self.intro_progress = 0.05
        self.face_target()
        get_audio().play_sfx("encounter")
        if not self._bgm_started_this_fight:
            self._bgm_started_this_fight = True
            get_audio().play_bgm("bgm_rift_enforcer", loops=-1)

    def sync_boxes(self):
        anchor_x = int(round(self.pos_x))
        anchor_y = int(round(self.pos_y))
        self.collision_rect.midbottom = (anchor_x, anchor_y)
        self.hurtbox.midbottom = (anchor_x, anchor_y - 2)
        self.hitbox = self.hurtbox
        self.rect = self.image.get_rect()
        self.rect.midbottom = (anchor_x, anchor_y)

    def _clamp_to_arena(self):
        margin = max(24.0, self.collision_rect.width * 0.5 + 4.0)
        if self.pos_x < self.arena_left_x + margin:
            self.pos_x = self.arena_left_x + margin
        elif self.pos_x > self.arena_right_x - margin:
            self.pos_x = self.arena_right_x - margin

    def begin_death_sequence(self):
        super().begin_death_sequence()
        self.pending_death_hitstop = 0.12
        self.pending_screen_shake = 0.35
        self._bgm_started_this_fight = False
        if get_audio().current_bgm == "bgm_rift_enforcer":
            get_audio().stop_bgm(fadeout_ms=900)
        get_audio().play_sfx("jce_shatter")
        get_audio().play_sfx("level_clear")

    def take_damage(self, damage=12):
        if self.dormant or self.invincible or self.state == BossState.DYING:
            return
        if self.hit_invuln_timer <= 0.0 and self.hp > 0:
            dmg = max(1.0, float(damage))
            if self.stagger_timer > 0.0:
                dmg = round(dmg * 1.25, 2)
            self.hp = max(0.0, round(self.hp - dmg, 2))
            self.hit_flash_timer = 0.18
            self.hit_invuln_timer = 0.14
            if self.hp <= 0.0:
                self.begin_death_sequence()

    def reset(self):
        super().reset()
        self.dormant = True
        self.intro_progress = 0.0
        self.stagger_timer = 0.0
        self.telegraph_ratio = 0.0
        self._bgm_started_this_fight = False
        self._rebuild_visual()
        self.sync_boxes()

    def _rebuild_visual(self):
        self.image.fill((0, 0, 0, 0))

    def _update_ai(self, dt, active_hitboxes, vfx_group, map_width):
        pass

    def draw_extras(self, screen, camera_x=0, camera_y=0):
        pass

    def update(self, dt=1 / 60, active_hitboxes=None, vfx_group=None, map_width=2304):
        if vfx_group is not None:
            self._last_vfx_group = vfx_group
        self.anim_timer += dt
        self._tick_common_timers(dt)

        if self.state == BossState.DYING:
            self.telegraph_ratio = 0.0
            self._rebuild_visual()
            fade = max(0.0, min(1.0, 1.0 - self.state_timer / max(0.05, self.dying_duration)))
            img = self.image.copy()
            img.set_alpha(_clamp_byte(255 * fade))
            self.image = img
            self.sync_boxes()
            if self.state_timer >= self.dying_duration:
                self.finish_death_sequence()
            return

        old_x = self.pos_x
        if self.dormant:
            self.face_target()
            self.apply_physics_and_collisions(dt, old_x, map_width)
            self._clamp_to_arena()
            self._rebuild_visual()
            self.sync_boxes()
            return

        if self.intro_progress < 1.0:
            self.intro_progress = min(1.0, self.intro_progress + dt * 2.2)

        if self.stagger_timer > 0.0:
            self.stagger_timer = max(0.0, self.stagger_timer - dt)
            self._clear_melee_hitbox()
            self.telegraph_ratio = 0.0
            if self.stagger_timer <= 0.0:
                self.state = BossState.COOLDOWN
                self.state_timer = 0.0
                self.cooldown_duration = self._cd(0.32)
        else:
            self._update_ai(dt, active_hitboxes, vfx_group, map_width)

        self.apply_physics_and_collisions(dt, old_x, map_width)
        self._clamp_to_arena()
        self._rebuild_visual()
        if self.hit_flash_timer > 0.0:
            flashed = self.image.copy()
            flashed.fill((255, 110, 95), special_flags=pygame.BLEND_RGB_ADD)
            self.image = flashed
        self.sync_boxes()


# ======================================================================
# Finalized Miniboss: RIFT ENFORCER
# ======================================================================
class RiftEnforcer(BaseMiniboss):
    """
    Finalized INDIE CROSS Sentinel Miniboss:
    - Base HP: 150 (HELL: 150 / HARD: 120 / NORMAL: 90)
    - Moveset:
      1. Rift Dash Thrust: thin cyan (#00D8FF) lock-on line + parry glint -> blink thrust
      2. Boomerang Rift Blades: outbound cyan crescent -> crimson (#E62E4D) warning return
      3. Half-HP Overdrive (HP <= 50%): crimson rift aura + 0.48s delayed afterimage slash
    """

    def __init__(self, target_player, start_x=1460, ground_y=640, game_map=None, **kwargs):
        self.thrust_dir = -1
        self.thrust_line = None  # (x1, y1, x2, y2)
        self.afterimage_spawned = False
        self.overdrive_triggered = False
        self.enrage_anim_timer = 0.0
        self.dash_ghosts = []   # [(surf, rect, alpha)]
        self.aura_particles = []  # [[x, y, vx, vy, life]]

        super().__init__(
            boss_name="RIFT ENFORCER",
            target_player=target_player,
            start_x=start_x,
            ground_y=ground_y,
            game_map=game_map,
            base_hp=150,
            move_speed=205.0,
            collision_size=(40, 84),
            hurtbox_size=(38, 80),
            **kwargs,
        )

    @property
    def is_overdrive(self):
        return self.hp > 0.0 and self.hp <= self.max_hp * 0.50

    def reset(self):
        self.thrust_line = None
        self.afterimage_spawned = False
        self.overdrive_triggered = False
        self.dash_ghosts.clear()
        self.aura_particles.clear()
        super().reset()

    def on_parried(self):
        super().on_parried()
        # Reward Right-Click Perfect Parry with a crisp 1.35s guard-break stagger window
        self.stagger_timer = 1.35
        self.thrust_line = None
        self.state = BossState.IDLE
        self.attack_phase = AttackPhase.NONE
        self.state_timer = 0.0
        self.pending_screen_shake = 0.20
        get_audio().play_sfx("perfect_parry")

    def _update_ai(self, dt, active_hitboxes, vfx_group, map_width):
        if self.target is None or not self.target.alive():
            return

        # Half-HP crimson rift overdrive burst (keep BGM seamless + slight intensity boost!)
        if not self.overdrive_triggered and self.is_overdrive:
            self.overdrive_triggered = True
            self.enrage_anim_timer = 0.42
            self.pending_screen_shake = max(self.pending_screen_shake, 0.28)
            get_audio().play_sfx("vergil_teleport")
            if get_audio().current_bgm == "bgm_rift_enforcer":
                get_audio().set_current_bgm_base_volume(0.45)
        if self.enrage_anim_timer > 0.0:
            self.enrage_anim_timer = max(0.0, self.enrage_anim_timer - dt)

        # Update decaying dash ghosts & overdrive crimson rift particles
        self.dash_ghosts = [
            [g, r, a - 520.0 * dt]
            for (g, r, a) in self.dash_ghosts[-10:]
            if a - 520.0 * dt > 14.0
        ]
        if self.is_overdrive and len(self.aura_particles) < 28 and random.random() < 0.45:
            self.aura_particles.append([
                self.pos_x + random.uniform(-22, 22),
                self.pos_y - random.uniform(6, 78),
                random.uniform(-16, 16),
                random.uniform(-62, -26),
                0.48,
            ])
        self.aura_particles = [
            [x + vx * dt, y + vy * dt, vx, vy, lf - dt]
            for (x, y, vx, vy, lf) in self.aura_particles
            if lf - dt > 0.0
        ]

        dx = self.target.pos_x - self.pos_x
        dist = abs(dx)

        if self.state == BossState.IDLE:
            self.face_target()
            self.thrust_line = None
            if self.state_timer >= self._cd(0.26):
                self.state = BossState.CHASE
                self.state_timer = 0.0

        elif self.state == BossState.CHASE:
            self.face_target()
            move_dir = 1 if dx >= 0 else -1
            if dist > 175.0:
                self.pos_x += move_dir * self.boss_speed * dt
            if self.state_timer >= self._cd(0.40):
                self.state = random.choice((BossState.ATTACK_1, BossState.ATTACK_1, BossState.ATTACK_2))
                self.attack_phase = AttackPhase.WINDUP
                self.state_timer = 0.0
                self.afterimage_spawned = False
                get_audio().play_sfx("blaster_charge")

        elif self.state == BossState.ATTACK_1:
            # 1. Rift Dash Thrust: 0.50s thin CYAN (#00D8FF) telegraph line + parry glint -> rapid thrust
            if self.attack_phase == AttackPhase.WINDUP:
                if self.state_timer < 0.30:
                    self.face_target()
                    self.thrust_dir = self.facing_dir
                self.telegraph_ratio = min(1.0, self.state_timer / 0.50)
                dest_x = max(
                    self.arena_left_x + 48.0,
                    min(self.arena_right_x - 48.0, self.pos_x + self.thrust_dir * 380.0),
                )
                self.thrust_line = (self.pos_x, self.pos_y - 38.0, dest_x, self.pos_y - 38.0)
                if self.state_timer >= 0.50:
                    self.attack_phase = AttackPhase.ACTIVE
                    self.state_timer = 0.0
                    self.telegraph_ratio = 0.0
                    get_audio().play_sfx("yamato_slash")
                    hb_rect = pygame.Rect(0, 0, 76, 54)
                    hb_rect.center = (
                        int(round(self.pos_x + self.thrust_dir * 26)),
                        int(round(self.pos_y - 38)),
                    )
                    hb = Hitbox(
                        owner="boss",
                        rect=hb_rect,
                        damage=self._dmg(16),
                        knockback_x=self.thrust_dir * 250.0,
                        lifetime=None,
                        tag="rift_thrust",
                    )
                    hb.source_entity = self
                    self.current_melee_hitbox = self.register_hitbox(hb, active_hitboxes)
                    if self.is_overdrive and not self.afterimage_spawned:
                        self.afterimage_spawned = True
                        mid_x = (self.pos_x + dest_x) * 0.5
                        aft = RiftAfterimageVFX(
                            x=mid_x,
                            ground_y=self.pos_y,
                            direction=self.thrust_dir,
                            damage=self._dmg(12),
                            delay=0.48,
                            owner_entity=self,
                            hitbox_list=active_hitboxes,
                        )
                        self.register_vfx(aft, vfx_group)
            elif self.attack_phase == AttackPhase.ACTIVE:
                dash_spd = 980.0 * (0.78 + 0.22 * float(self.diff_cfg["boss_speed_mult"]))
                self.pos_x += self.thrust_dir * dash_spd * dt
                if int(self.state_timer * 45.0) % 2 == 0 and self.image is not None:
                    ghost = self.image.copy()
                    tint = (230, 46, 77) if self.is_overdrive else (0, 216, 255)
                    ghost.fill(tint, special_flags=pygame.BLEND_RGB_ADD)
                    self.dash_ghosts.append([ghost, self.rect.copy(), 175.0])
                if self.current_melee_hitbox and self.current_melee_hitbox.active:
                    self.current_melee_hitbox.rect.center = (
                        int(round(self.pos_x + self.thrust_dir * 26)),
                        int(round(self.pos_y - 38)),
                    )
                if self.state_timer >= 0.34:
                    self._clear_melee_hitbox()
                    self.thrust_line = None
                    self.attack_phase = AttackPhase.RECOVERY
                    self.state_timer = 0.0
            else:
                if self.state_timer >= self._cd(0.34):
                    self.state = BossState.COOLDOWN
                    self.attack_phase = AttackPhase.NONE
                    self.state_timer = 0.0
                    self.cooldown_duration = self._cd(0.48)

        elif self.state == BossState.ATTACK_2:
            # 2. Boomerang Rift Blades: outbound cyan crescent -> return crimson warning trail
            if self.attack_phase == AttackPhase.WINDUP:
                self.face_target()
                self.telegraph_ratio = min(1.0, self.state_timer / 0.40)
                if self.state_timer >= 0.40:
                    self.attack_phase = AttackPhase.ACTIVE
                    self.state_timer = 0.0
                    self.telegraph_ratio = 0.0
                    get_audio().play_sfx("mirage_blade")
                    blade = RiftBoomerangVFX(
                        x=self.pos_x + self.facing_dir * 34.0,
                        y=self.pos_y - 38.0,
                        direction=self.facing_dir,
                        speed=self._pspd(520.0),
                        out_dist=460.0,
                        damage=self._dmg(13),
                        owner_entity=self,
                        hitbox_list=active_hitboxes,
                        arena_bounds=(self.arena_left_x, self.arena_right_x),
                    )
                    self.register_vfx(blade, vfx_group)
            elif self.attack_phase == AttackPhase.ACTIVE:
                if self.state_timer >= 0.22:
                    self.attack_phase = AttackPhase.RECOVERY
                    self.state_timer = 0.0
            else:
                if self.state_timer >= self._cd(0.40):
                    self.state = BossState.COOLDOWN
                    self.attack_phase = AttackPhase.NONE
                    self.state_timer = 0.0
                    self.cooldown_duration = self._cd(0.54)

        elif self.state == BossState.COOLDOWN:
            self.face_target()
            if self.state_timer >= self.cooldown_duration:
                self.state = BossState.CHASE
                self.state_timer = 0.0

    def _select_anim_and_frame(self):
        t = self.anim_timer
        if self.state == BossState.DYING:
            idx = max(0, min(3, int((self.state_timer / max(0.05, self.dying_duration)) * 4)))
            return "death", idx
        if self.stagger_timer > 0.0:
            return "stagger", int(t * 6.0) % 2
        if self.enrage_anim_timer > 0.0:
            return "half_hp_enrage", max(0, min(2, int((1.0 - self.enrage_anim_timer / 0.42) * 3)))
        if self.hit_flash_timer > 0.08:
            return "hurt", 0
        if self.state == BossState.ATTACK_1:
            if self.attack_phase == AttackPhase.WINDUP:
                idx = max(0, min(2, int(self.telegraph_ratio * 3)))
                return "dash_telegraph", idx
            if self.attack_phase == AttackPhase.ACTIVE:
                return "dash_thrust", int(t * 18.0) % 3
            return "idle", int(t * 7.0) % 4
        if self.state == BossState.ATTACK_2:
            if self.attack_phase == AttackPhase.WINDUP:
                return "blade_throw", 0
            if self.attack_phase == AttackPhase.ACTIVE:
                return "blade_throw", 1
            return "blade_throw", 2
        return "idle", int(t * 7.0) % 4

    def _rebuild_visual(self):
        st_name, raw_idx = self._select_anim_and_frame()
        right_frames, left_frames = _load_enforcer_frames(self.is_overdrive, st_name)
        frames = left_frames if self.facing_dir < 0 else right_frames
        idx = max(0, min(len(frames) - 1, int(raw_idx)))
        self.image = frames[idx]

    def draw_extras(self, screen, camera_x=0, camera_y=0):
        # 1. Dash afterimages (strictly 0..255 alpha clamped)
        for ghost, rect, alpha in self.dash_ghosts:
            a_b = _clamp_byte(alpha)
            if a_b <= 10:
                continue
            img = ghost.copy()
            img.set_alpha(a_b)
            screen.blit(img, rect.move(-camera_x, -camera_y))

        # 2. Half-HP crimson rift aura particles
        for px, py, _, _, lf in self.aura_particles:
            a = max(0, min(255, int(240 * (lf / 0.48))))
            ps = pygame.Surface((4, 4), pygame.SRCALPHA)
            ps.fill((230, 46, 77, a))
            screen.blit(ps, (int(px - camera_x), int(py - camera_y)))

        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))

        # 3. Thin CYAN (#00D8FF) lock-on telegraph line + parry-timing glint before Dash Thrust
        if self.thrust_line is not None:
            x1, y1, x2, y2 = self.thrust_line
            sx1, sy1 = int(round(x1 - camera_x)), int(round(y1 - camera_y))
            sx2, sy2 = int(round(x2 - camera_x)), int(round(y2 - camera_y))
            line_col = (230, 46, 77) if self.attack_phase == AttackPhase.ACTIVE else (0, 216, 255)
            w_thick = 4 if self.attack_phase == AttackPhase.ACTIVE else 2
            pygame.draw.line(screen, line_col, (sx1, sy1), (sx2, sy2), w_thick)
            pygame.draw.line(screen, (235, 252, 255), (sx1, sy1), (sx2, sy2), 1)
            # Cross-star destination reticle
            pygame.draw.line(screen, (0, 216, 255), (sx2 - 9, sy2), (sx2 + 9, sy2), 2)
            pygame.draw.line(screen, (0, 216, 255), (sx2, sy2 - 9), (sx2, sy2 + 9), 2)
            # Crisp parry-timing glint during final 0.15s of windup (telegraph_ratio >= 0.70)
            if self.attack_phase == AttackPhase.WINDUP and self.telegraph_ratio >= 0.70:
                gx, gy = sx + self.thrust_dir * 26, sy - 40
                r = int(12 + 10 * ((self.telegraph_ratio - 0.70) / 0.30))
                pygame.draw.line(screen, (255, 255, 255), (gx - r, gy), (gx + r, gy), 3)
                pygame.draw.line(screen, (0, 216, 255), (gx, gy - r), (gx, gy + r), 3)

        # 4. Staggered guard-break cue after player lands a Perfect Parry
        if self.stagger_timer > 0.0:
            p = int(3 * math.sin(self.anim_timer * 16.0))
            pygame.draw.ellipse(screen, (0, 216, 255), (sx - 22, sy - 96 + p, 44, 10), 2)
