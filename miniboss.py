"""
Sanctum Vestibule Miniboss Prototype Architecture (Data-Driven & Switchable).

Switch the active prototype cleanly via the single constant below, or cycle
live in DEBUG_MODE inside map/vestibule.tmx with the [F2] hotkey:
  - "warden"        : ASHEN WARDEN      (Parry & Backstab Check)
  - "slime_king"    : GILDED SLIME KING (Jump, Pogo & Deflect Check + 50% Slimer Split)
  - "rift_enforcer" : RIFT ENFORCER     (Telegraph Line, Dash i-Frame & Afterimage Check)
"""

import math
import random
import pygame
from Settings import GROUND_Y, GRAVITY
from bosses.base_boss import BaseBoss, BossState, AttackPhase
from VFX import BaseVFX, Hitbox
from difficulty import DEFAULT_DIFFICULTY, get_difficulty_config, scale_hp, scale_damage
from audio_manager import get_audio

# ----------------------------------------------------------------------
# Single-Constant Prototype Selector
# ----------------------------------------------------------------------
MINIBOSS_PROTOTYPE = "warden"  # "warden" | "slime_king" | "rift_enforcer"
MINIBOSS_PROTOTYPE_ORDER = ("warden", "slime_king", "rift_enforcer")


# ======================================================================
# Shared Miniboss Attack VFX & Projectiles (Crisp Pixel Geometry)
# ======================================================================
class GroundWaveVFX(BaseVFX):
    """Low ground-hugging shockwave / slime wave that travels horizontally."""

    def __init__(
        self,
        x,
        ground_y,
        direction,
        speed=340.0,
        max_dist=280.0,
        damage=14,
        color_outer=(245, 195, 70),
        color_inner=(255, 245, 195),
        tag="miniboss_wave",
        owner_entity=None,
        hitbox_list=None,
        height=30,
    ):
        duration = max(0.25, float(max_dist) / max(80.0, abs(float(speed))))
        super().__init__(x, ground_y, duration=duration, hitbox=None)
        self.ground_y = float(ground_y)
        self.direction = 1 if direction >= 0 else -1
        self.vx = self.direction * abs(float(speed))
        self.color_outer = color_outer
        self.color_inner = color_inner
        self.wave_h = int(height)
        self.wave_w = 34

        hb_rect = pygame.Rect(0, 0, self.wave_w, self.wave_h)
        hb_rect.midbottom = (int(round(x)), int(round(ground_y)))
        hb = Hitbox(
            owner="boss",
            rect=hb_rect,
            damage=damage,
            knockback_x=self.direction * 210.0,
            lifetime=None,
            tag=tag,
        )
        hb.source_entity = owner_entity
        hb.vfx_owner = self
        self.bind_hitbox(hb)
        if hitbox_list is not None:
            hitbox_list.append(hb)

    def update(self, dt=1 / 60):
        super().update(dt)
        if not self.alive():
            return
        self.pos_x += self.vx * dt
        if self.hitbox and self.hitbox.active:
            self.hitbox.rect.midbottom = (int(round(self.pos_x)), int(round(self.ground_y)))

    def draw(self, screen, camera_x=0, camera_y=0):
        fade = max(0.15, 1.0 - max(0.0, (self.progress - 0.70) / 0.30))
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.ground_y - camera_y))
        h = max(8, int(round(self.wave_h * (0.75 + 0.25 * math.sin(self.progress * math.pi)))))
        w = self.wave_w
        surf = pygame.Surface((w + 8, h + 8), pygame.SRCALPHA)
        if self.direction > 0:
            pts = [(4, h + 4), (w - 2, h + 4), (w + 4, 6), (w // 2, 10), (4, h - 4)]
        else:
            pts = [(w + 4, h + 4), (10, h + 4), (4, 6), (w // 2 + 4, 10), (w + 4, h - 4)]
        a_out = int(230 * fade)
        a_in = int(245 * fade)
        pygame.draw.polygon(surf, (*self.color_outer, a_out), pts)
        pygame.draw.polygon(surf, (*self.color_inner, a_in), pts, 2)
        screen.blit(surf, (sx - (w + 8) // 2, sy - (h + 4)))


class GildedCoreVFX(BaseVFX):
    """
    Parryable Gilded Core orb fired by Gilded Slime King.
    When Perfect Parried, reflect() reverses it into a player-owned projectile that
    slams back into the Slime King!
    """

    def __init__(
        self,
        x,
        y,
        vx,
        vy,
        damage=12,
        reflect_damage=16,
        owner_entity=None,
        hitbox_list=None,
        arena_bounds=(540.0, 1860.0),
    ):
        super().__init__(x, y, duration=3.2, hitbox=None)
        self.vx = float(vx)
        self.vy = float(vy)
        self.reflect_damage = float(reflect_damage)
        self.owner_entity = owner_entity
        self.arena_left, self.arena_right = float(arena_bounds[0]), float(arena_bounds[1])
        self.reflected = False

        hb_rect = pygame.Rect(0, 0, 28, 28)
        hb_rect.center = (int(round(x)), int(round(y)))
        hb = Hitbox(
            owner="boss",
            rect=hb_rect,
            damage=damage,
            knockback_x=(180.0 if vx >= 0 else -180.0),
            lifetime=None,
            tag="slime_king_core",
        )
        hb.source_entity = owner_entity
        hb.vfx_owner = self
        self.bind_hitbox(hb)
        if hitbox_list is not None:
            hitbox_list.append(hb)

    def reflect(self):
        """Reverse projectile toward the Slime King as a player-owned counter orb!"""
        if self.reflected or not self.alive():
            return False
        self.reflected = True
        self.elapsed = 0.0
        self.duration = 2.4
        if self.owner_entity is not None and self.owner_entity.alive():
            tx = self.owner_entity.hurtbox.centerx
            ty = self.owner_entity.hurtbox.centery
            dx = tx - self.pos_x
            dy = ty - self.pos_y
            dist = max(1.0, math.hypot(dx, dy))
            spd = max(560.0, math.hypot(self.vx, self.vy) * 1.55)
            self.vx = (dx / dist) * spd
            self.vy = (dy / dist) * spd
        else:
            self.vx = -self.vx * 1.5
            self.vy = -self.vy * 0.5
        if self.hitbox is not None and self.hitbox.active:
            self.hitbox.owner = "player"
            self.hitbox.damage = self.reflect_damage
            self.hitbox.tag = "reflected_gilded_core"
            self.hitbox.hit_targets.clear()
        return True

    def update(self, dt=1 / 60):
        super().update(dt)
        if not self.alive():
            return
        self.pos_x += self.vx * dt
        self.pos_y += self.vy * dt
        if self.hitbox and self.hitbox.active:
            self.hitbox.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))
            # Destroy once reflected orb has struck the boss
            if self.reflected and self.owner_entity in self.hitbox.hit_targets:
                self.destroy()
                return
        if self.pos_x < self.arena_left - 20 or self.pos_x > self.arena_right + 20 or self.pos_y > 650:
            self.destroy()

    def draw(self, screen, camera_x=0, camera_y=0):
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        pulse = int(2 * math.sin(self.elapsed * 22.0))
        r = 12 + pulse
        outer = (0, 225, 255) if self.reflected else (235, 175, 40)
        core = (235, 255, 255) if self.reflected else (255, 245, 170)
        pygame.draw.circle(screen, outer, (sx, sy), r)
        pygame.draw.circle(screen, (30, 22, 14), (sx, sy), r, 2)
        pygame.draw.circle(screen, core, (sx, sy), max(4, r // 2))


class RiftBoomerangVFX(BaseVFX):
    """Spinning horizontal cyan/crimson crescent blade that flies out and boomerangs back."""

    def __init__(
        self,
        x,
        y,
        direction,
        speed=520.0,
        out_dist=440.0,
        damage=13,
        owner_entity=None,
        hitbox_list=None,
    ):
        half_t = max(0.35, float(out_dist) / max(120.0, float(speed)) * 1.45)
        super().__init__(x, y, duration=half_t * 2.15, hitbox=None)
        self.direction = 1 if direction >= 0 else -1
        self.max_speed = abs(float(speed))
        self.half_time = half_t
        self.owner_entity = owner_entity
        self.returning = False
        self.spin_angle = 0.0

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

    def update(self, dt=1 / 60):
        super().update(dt)
        if not self.alive():
            return
        self.spin_angle += dt * 18.0
        if self.elapsed < self.half_time:
            t = self.elapsed / self.half_time
            vx = self.direction * self.max_speed * max(0.08, 1.0 - t * 0.92)
        else:
            if not self.returning:
                self.returning = True
                if self.hitbox is not None:
                    self.hitbox.hit_targets.clear()  # Can threaten on return pass too
                    self.hitbox.knockback_x = -self.direction * 190.0
            t = min(1.0, (self.elapsed - self.half_time) / self.half_time)
            vx = -self.direction * self.max_speed * (0.20 + 0.95 * t)
        self.pos_x += vx * dt
        if self.hitbox and self.hitbox.active:
            self.hitbox.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))

    def draw(self, screen, camera_x=0, camera_y=0):
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        surf = pygame.Surface((52, 52), pygame.SRCALPHA)
        cx, cy = 26, 26
        for i in range(4):
            ang = self.spin_angle + i * (math.pi * 0.5)
            x2 = int(cx + math.cos(ang) * 21)
            y2 = int(cy + math.sin(ang) * 14)
            col = (0, 216, 255, 240) if i % 2 == 0 else (230, 46, 77, 240)
            pygame.draw.line(surf, col, (cx, cy), (x2, y2), 4)
        pygame.draw.circle(surf, (240, 252, 255, 245), (cx, cy), 6)
        screen.blit(surf, (sx - 26, sy - 26))


class RiftAfterimageVFX(BaseVFX):
    """50% HP delayed cyan-crimson afterimage slash spawned behind Rift Enforcer's Blink Thrust."""

    def __init__(self, x, ground_y, direction, damage=12, delay=0.42, owner_entity=None, hitbox_list=None):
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
            hb_rect = pygame.Rect(0, 0, 118, 64)
            hb_rect.center = (
                int(round(self.pos_x + self.direction * 34)),
                int(round(self.ground_y - 36)),
            )
            hb = Hitbox(
                owner="boss",
                rect=hb_rect,
                damage=self.damage,
                knockback_x=self.direction * 210.0,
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
        if not self.slashed:
            p = min(1.0, self.elapsed / max(0.05, self.delay))
            alpha = int(90 + 130 * p)
            ghost = pygame.Surface((46, 78), pygame.SRCALPHA)
            pygame.draw.rect(ghost, (0, 216, 255, alpha), (12, 16, 22, 58), 2)
            pygame.draw.polygon(ghost, (230, 46, 77, alpha), [(23, 2), (35, 18), (11, 18)])
            screen.blit(ghost, (sx - 23, sy - 76))
            # Thin horizontal slash warning line
            x1 = sx - 12 * self.direction
            x2 = sx + int(92 * self.direction * p)
            pygame.draw.line(screen, (0, 216, 255), (x1, sy - 36), (x2, sy - 36), 2)
        else:
            t = min(1.0, (self.elapsed - self.delay) / 0.22)
            a = int(240 * (1.0 - t))
            slash = pygame.Surface((132, 72), pygame.SRCALPHA)
            pygame.draw.line(slash, (0, 216, 255, a), (8, 56), (124, 16), 8)
            pygame.draw.line(slash, (230, 46, 77, a), (8, 16), (124, 56), 6)
            pygame.draw.line(slash, (255, 255, 255, a), (14, 52), (118, 20), 2)
            screen.blit(slash, (sx + self.direction * 34 - 66, sy - 72))


# ======================================================================
# Shared BaseMiniboss Class
# ======================================================================
class BaseMiniboss(BaseBoss):
    """
    Shared Miniboss base inheriting BaseBoss physics, collision, HP HUD, and hitboxes.
    - Integrates difficulty.py cleanly (HP / damage / projectile speed / cooldown).
    - Starts dormant until player crosses the Vestibule trigger line.
    - Renders crisp procedural pixel-art silhouettes (antialias=False) for rapid prototyping.
    """

    def __init__(
        self,
        prototype_id,
        boss_name,
        target_player,
        start_x=1460,
        ground_y=640,
        game_map=None,
        base_hp=160,
        move_speed=175.0,
        collision_size=(46, 84),
        hurtbox_size=(44, 80),
        difficulty_id=DEFAULT_DIFFICULTY,
        arena_bounds=(568.0, 1852.0),
        spawn_minion_cb=None,
    ):
        self.prototype_id = str(prototype_id)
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
        self.spawn_minion_cb = spawn_minion_cb

        self.dormant = True
        self.intro_progress = 0.0
        self.stagger_timer = 0.0
        self.anim_timer = 0.0
        self.telegraph_ratio = 0.0
        self.telegraph_color = (255, 215, 75)
        self.shield_flash_timer = 0.0
        self.dying_duration = 0.72
        self._last_vfx_group = None

        self.image = pygame.Surface((collision_size[0] + 40, collision_size[1] + 24), pygame.SRCALPHA)
        self.rect = self.image.get_rect(midbottom=(int(start_x), int(ground_y)))
        self._rebuild_visual()
        self.sync_boxes()

    @property
    def waiting_for_dialogue(self):
        """Reuse HUD's hidden-bar convention while dormant before crossing the trigger line."""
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
        get_audio().play_sfx("boss_death")

    def take_damage(self, damage=12):
        if self.dormant or self.invincible or self.state == BossState.DYING:
            return
        if self.hit_invuln_timer <= 0.0 and self.hp > 0:
            dmg = max(1.0, float(damage))
            if self.stagger_timer > 0.0:
                dmg = round(dmg * 1.35, 2)
            self.hp = max(0.0, round(self.hp - dmg, 2))
            self.hit_flash_timer = 0.20
            self.hit_invuln_timer = 0.14
            if self.hp <= 0.0:
                self.begin_death_sequence()

    def reset(self):
        super().reset()
        self.dormant = True
        self.intro_progress = 0.0
        self.stagger_timer = 0.0
        self.telegraph_ratio = 0.0
        self.shield_flash_timer = 0.0
        self._rebuild_visual()
        self.sync_boxes()

    def _rebuild_visual(self):
        """Override in subclasses to render crisp pixel art onto self.image."""
        self.image.fill((0, 0, 0, 0))
        w, h = self.image.get_size()
        pygame.draw.rect(self.image, (120, 120, 145), (w // 2 - 20, h - 80, 40, 80))

    def _update_ai(self, dt, active_hitboxes, vfx_group, map_width):
        pass

    def draw_extras(self, screen, camera_x=0, camera_y=0):
        pass

    def update(self, dt=1 / 60, active_hitboxes=None, vfx_group=None, map_width=2304):
        if vfx_group is not None:
            self._last_vfx_group = vfx_group
        self.anim_timer += dt
        self._tick_common_timers(dt)
        if self.shield_flash_timer > 0.0:
            self.shield_flash_timer = max(0.0, self.shield_flash_timer - dt)

        # Dying dissolve animation
        if self.state == BossState.DYING:
            self.telegraph_ratio = 0.0
            self._rebuild_visual()
            fade = max(0.0, 1.0 - self.state_timer / self.dying_duration)
            img = self.image.copy()
            img.set_alpha(int(255 * fade))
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
                self.cooldown_duration = self._cd(0.35)
        else:
            self._update_ai(dt, active_hitboxes, vfx_group, map_width)

        self.apply_physics_and_collisions(dt, old_x, map_width)
        self._clamp_to_arena()
        self._rebuild_visual()
        if self.hit_flash_timer > 0.0:
            flashed = self.image.copy()
            flashed.fill((255, 110, 90), special_flags=pygame.BLEND_RGB_ADD)
            self.image = flashed
        self.sync_boxes()


# ======================================================================
# Prototype 1: ASHEN WARDEN (Parry & Backstab Check)
# ======================================================================
class AshenWarden(BaseMiniboss):
    """
    Front-shielded dark-iron knight:
    - Frontal attacks reduced by 55% (metallic spark); backstabs via [Q] Dash deal 100%.
    - Perfect Parrying Gilded Cleave shatters guard for 2.2s stagger (1.35x damage taken).
    - Moveset: Gilded Cleave, Shield Charge, Earthshatter Dual Shockwave.
    """

    def __init__(self, target_player, start_x=1460, ground_y=640, game_map=None, **kwargs):
        super().__init__(
            prototype_id="warden",
            boss_name="ASHEN WARDEN",
            target_player=target_player,
            start_x=start_x,
            ground_y=ground_y,
            game_map=game_map,
            base_hp=160,
            move_speed=155.0,
            collision_size=(50, 92),
            hurtbox_size=(48, 88),
            **kwargs,
        )
        self.charge_dir = -1
        self.spawned_wave_this_attack = False

    def take_damage(self, damage=12):
        if self.dormant or self.invincible or self.state == BossState.DYING:
            return
        if self.hit_invuln_timer > 0.0 or self.hp <= 0:
            return
        dmg = max(1.0, float(damage))
        is_frontal = False
        if self.stagger_timer <= 0.0 and self.target is not None:
            dx = self.target.pos_x - self.pos_x
            # Player is in front of Warden's shield
            is_frontal = (dx * self.facing_dir) > -4.0

        if is_frontal:
            dmg = max(1.0, round(dmg * 0.45, 2))
            self.shield_flash_timer = 0.24
            get_audio().play_sfx("block")
        elif self.stagger_timer > 0.0:
            dmg = round(dmg * 1.35, 2)

        self.hp = max(0.0, round(self.hp - dmg, 2))
        self.hit_flash_timer = 0.16 if not is_frontal else 0.08
        self.hit_invuln_timer = 0.14
        if self.hp <= 0.0:
            self.begin_death_sequence()

    def on_parried(self):
        super().on_parried()
        # Guard break! Huge punish window rewarding Perfect Parry
        self.stagger_timer = 2.2
        self.state = BossState.IDLE
        self.attack_phase = AttackPhase.NONE
        self.state_timer = 0.0
        self.pending_screen_shake = 0.22
        get_audio().play_sfx("perfect_parry")

    def _choose_attack(self, dist):
        if dist <= 135.0:
            return random.choice((BossState.ATTACK_1, BossState.ATTACK_1, BossState.ATTACK_3))
        if dist <= 310.0:
            return random.choice((BossState.ATTACK_1, BossState.ATTACK_2, BossState.ATTACK_3))
        return random.choice((BossState.ATTACK_2, BossState.ATTACK_3))

    def _update_ai(self, dt, active_hitboxes, vfx_group, map_width):
        if self.target is None or not self.target.alive():
            return
        dx = self.target.pos_x - self.pos_x
        dist = abs(dx)

        if self.state == BossState.IDLE:
            self.face_target()
            if self.state_timer >= self._cd(0.35):
                self.state = BossState.CHASE
                self.state_timer = 0.0

        elif self.state == BossState.CHASE:
            self.face_target()
            move_dir = 1 if dx >= 0 else -1
            if dist > 95.0:
                self.pos_x += move_dir * self.boss_speed * dt
            if dist <= 340.0 and self.state_timer >= self._cd(0.45):
                self.state = self._choose_attack(dist)
                self.attack_phase = AttackPhase.WINDUP
                self.state_timer = 0.0
                self.charge_dir = self.facing_dir
                self.spawned_wave_this_attack = False
                get_audio().play_sfx("blaster_charge")

        elif self.state == BossState.ATTACK_1:
            # Gilded Cleave: 0.55s bright gold telegraph -> 0.18s heavy cleave -> 0.38s recovery
            if self.attack_phase == AttackPhase.WINDUP:
                self.face_target()
                self.telegraph_ratio = min(1.0, self.state_timer / 0.55)
                self.telegraph_color = (255, 220, 75)
                if self.state_timer >= 0.55:
                    self.attack_phase = AttackPhase.ACTIVE
                    self.state_timer = 0.0
                    self.telegraph_ratio = 0.0
                    get_audio().play_sfx("heavy_slash")
                    hb_rect = pygame.Rect(0, 0, 108, 76)
                    hb_rect.center = (
                        int(round(self.pos_x + self.facing_dir * 52)),
                        int(round(self.pos_y - 42)),
                    )
                    hb = Hitbox(
                        owner="boss",
                        rect=hb_rect,
                        damage=self._dmg(18),
                        knockback_x=self.facing_dir * 260.0,
                        lifetime=0.18,
                        tag="warden_cleave",
                    )
                    hb.source_entity = self
                    self.current_melee_hitbox = self.register_hitbox(hb, active_hitboxes)
            elif self.attack_phase == AttackPhase.ACTIVE:
                if self.state_timer >= 0.18:
                    self._clear_melee_hitbox()
                    self.attack_phase = AttackPhase.RECOVERY
                    self.state_timer = 0.0
            else:
                if self.state_timer >= self._cd(0.38):
                    self.state = BossState.COOLDOWN
                    self.attack_phase = AttackPhase.NONE
                    self.state_timer = 0.0
                    self.cooldown_duration = self._cd(0.55)

        elif self.state == BossState.ATTACK_2:
            # Shield Charge: 0.48s crouch telegraph -> 0.52s horizontal rush -> 0.34s recovery
            if self.attack_phase == AttackPhase.WINDUP:
                self.face_target()
                self.charge_dir = self.facing_dir
                self.telegraph_ratio = min(1.0, self.state_timer / 0.48)
                self.telegraph_color = (255, 170, 50)
                if self.state_timer >= 0.48:
                    self.attack_phase = AttackPhase.ACTIVE
                    self.state_timer = 0.0
                    self.telegraph_ratio = 0.0
                    get_audio().play_sfx("dash")
                    hb_rect = pygame.Rect(0, 0, 62, 74)
                    hb_rect.midbottom = (int(round(self.pos_x + self.charge_dir * 24)), int(round(self.pos_y)))
                    hb = Hitbox(
                        owner="boss",
                        rect=hb_rect,
                        damage=self._dmg(15),
                        knockback_x=self.charge_dir * 300.0,
                        lifetime=None,
                        tag="warden_charge",
                    )
                    hb.source_entity = self
                    self.current_melee_hitbox = self.register_hitbox(hb, active_hitboxes)
            elif self.attack_phase == AttackPhase.ACTIVE:
                rush_spd = 460.0 * (0.85 + 0.15 * float(self.diff_cfg["boss_speed_mult"]))
                self.pos_x += self.charge_dir * rush_spd * dt
                if self.current_melee_hitbox and self.current_melee_hitbox.active:
                    self.current_melee_hitbox.rect.midbottom = (
                        int(round(self.pos_x + self.charge_dir * 24)),
                        int(round(self.pos_y)),
                    )
                if self.state_timer >= 0.52:
                    self._clear_melee_hitbox()
                    self.attack_phase = AttackPhase.RECOVERY
                    self.state_timer = 0.0
            else:
                if self.state_timer >= self._cd(0.34):
                    self.state = BossState.COOLDOWN
                    self.attack_phase = AttackPhase.NONE
                    self.state_timer = 0.0
                    self.cooldown_duration = self._cd(0.60)

        elif self.state == BossState.ATTACK_3:
            # Earthshatter Slam: 0.52s windup -> dual short shockwaves left & right
            if self.attack_phase == AttackPhase.WINDUP:
                self.face_target()
                self.telegraph_ratio = min(1.0, self.state_timer / 0.52)
                self.telegraph_color = (255, 200, 65)
                if self.state_timer >= 0.52:
                    self.attack_phase = AttackPhase.ACTIVE
                    self.state_timer = 0.0
                    self.telegraph_ratio = 0.0
                    self.pending_screen_shake = 0.25
                    get_audio().play_sfx("heavy_slash")
                    for side in (-1, 1):
                        wave = GroundWaveVFX(
                            x=self.pos_x + side * 34.0,
                            ground_y=self.pos_y,
                            direction=side,
                            speed=self._pspd(320.0),
                            max_dist=270.0,
                            damage=self._dmg(14),
                            color_outer=(240, 185, 65),
                            color_inner=(255, 248, 200),
                            tag="warden_wave",
                            owner_entity=self,
                            hitbox_list=active_hitboxes,
                        )
                        self.register_vfx(wave, vfx_group)
            elif self.attack_phase == AttackPhase.ACTIVE:
                if self.state_timer >= 0.20:
                    self.attack_phase = AttackPhase.RECOVERY
                    self.state_timer = 0.0
            else:
                if self.state_timer >= self._cd(0.42):
                    self.state = BossState.COOLDOWN
                    self.attack_phase = AttackPhase.NONE
                    self.state_timer = 0.0
                    self.cooldown_duration = self._cd(0.60)

        elif self.state == BossState.COOLDOWN:
            self.face_target()
            if self.state_timer >= self.cooldown_duration:
                self.state = BossState.CHASE
                self.state_timer = 0.0

    def _rebuild_visual(self):
        w, h = 112, 116
        if self.image.get_size() != (w, h):
            self.image = pygame.Surface((w, h), pygame.SRCALPHA)
        self.image.fill((0, 0, 0, 0))
        cx = w // 2
        by = h
        f = self.facing_dir
        bob = int(math.sin(self.anim_timer * 5.0) * 2) if self.stagger_timer <= 0 else 8

        # Cloak & heavy dark-iron armor torso
        pygame.draw.rect(self.image, (34, 34, 46), (cx - 19, by - 64 + bob, 38, 60))
        pygame.draw.rect(self.image, (58, 56, 72), (cx - 22, by - 72 + bob, 44, 34))
        pygame.draw.rect(self.image, (22, 20, 28), (cx - 22, by - 72 + bob, 44, 34), 2)
        # Helm & glowing ash-gold visor slit
        pygame.draw.rect(self.image, (72, 70, 86), (cx - 14, by - 94 + bob, 28, 24))
        pygame.draw.rect(self.image, (22, 20, 28), (cx - 14, by - 94 + bob, 28, 24), 2)
        visor_col = (140, 140, 155) if self.stagger_timer > 0 else (255, 208, 72)
        pygame.draw.rect(self.image, visor_col, (cx + f * 3 - 6, by - 84 + bob, 12, 4))

        # Heavy kite shield on front side (lowered during stagger)
        if self.stagger_timer <= 0.0:
            sh_x = cx + f * 22
            sh_col = (255, 238, 170) if self.shield_flash_timer > 0 else (175, 142, 72)
            sh_pts = [
                (sh_x - 8, by - 66 + bob),
                (sh_x + 8, by - 66 + bob),
                (sh_x + 10, by - 26 + bob),
                (sh_x, by - 12 + bob),
                (sh_x - 10, by - 26 + bob),
            ]
            pygame.draw.polygon(self.image, (68, 60, 52), sh_pts)
            pygame.draw.polygon(self.image, sh_col, sh_pts, 3)

        # Greatsword (raised on windup, swung forward on active)
        sw_col = (255, 225, 105) if self.telegraph_ratio > 0 else (188, 194, 210)
        if self.state in (BossState.ATTACK_1, BossState.ATTACK_3) and self.attack_phase == AttackPhase.WINDUP:
            pygame.draw.line(self.image, sw_col, (cx - f * 10, by - 62), (cx - f * 18, by - 110), 6)
        elif self.state == BossState.ATTACK_1 and self.attack_phase == AttackPhase.ACTIVE:
            pygame.draw.line(self.image, (255, 240, 145), (cx + f * 4, by - 52), (cx + f * 52, by - 22), 7)
        else:
            pygame.draw.line(self.image, sw_col, (cx - f * 14, by - 46 + bob), (cx - f * 34, by - 86 + bob), 5)

    def draw_extras(self, screen, camera_x=0, camera_y=0):
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        if self.telegraph_ratio > 0.0:
            # Bright golden flash glint above weapon (unmistakable Parry cue!)
            r = int(10 + 18 * math.sin(self.telegraph_ratio * math.pi))
            gx, gy = sx + self.facing_dir * 12, sy - 98
            pygame.draw.line(screen, self.telegraph_color, (gx - r, gy), (gx + r, gy), 3)
            pygame.draw.line(screen, self.telegraph_color, (gx, gy - r), (gx, gy + r), 3)
            pygame.draw.circle(screen, (255, 252, 235), (gx, gy), max(3, r // 4))
        if self.stagger_timer > 0.0:
            # Pulsing broken-guard ring around head
            p = int(4 * math.sin(self.anim_timer * 14.0))
            pygame.draw.ellipse(screen, (255, 225, 85), (sx - 24, sy - 102 + p, 48, 12), 2)


# ======================================================================
# Prototype 2: GILDED SLIME KING (Jump, Pogo & Parry Deflect + 50% Split)
# ======================================================================
class GildedSlimeKing(BaseMiniboss):
    """
    Oversized corrupted-gold Slime Monarch:
    - High Leap Slam with ground shadow telegraph + twin slime waves.
    - Tri-Core Volley: 3 consecutive gilded orbs; Perfect Parrying reflects them back!
    - 50% HP Split: Summons 2 regular Slimers (directly testing the fixed Slimer death chain!).
    """

    def __init__(self, target_player, start_x=1460, ground_y=640, game_map=None, **kwargs):
        from enemies.slimer import _load_slimer_frames

        self.king_left_frames, self.king_right_frames = self._build_gilded_frames(_load_slimer_frames(scale=3.4))
        self.leap_target_x = float(start_x)
        self.leap_shadow_active = False
        self.volley_shots_fired = 0
        self.volley_shot_timer = 0.0
        self.split_triggered = False

        super().__init__(
            prototype_id="slime_king",
            boss_name="GILDED SLIME KING",
            target_player=target_player,
            start_x=start_x,
            ground_y=ground_y,
            game_map=game_map,
            base_hp=180,
            move_speed=145.0,
            collision_size=(76, 66),
            hurtbox_size=(80, 68),
            **kwargs,
        )

    @staticmethod
    def _build_gilded_frames(raw_pair):
        left_raw, right_raw = raw_pair
        out_l, out_r = [], []
        for frames, target in ((left_raw, out_l), (right_raw, out_r)):
            for fr in frames:
                fw, fh = fr.get_size()
                surf = pygame.Surface((fw, fh + 22), pygame.SRCALPHA)
                tinted = fr.copy()
                # Shift emerald slime palette toward corrupted amber-gold
                tinted.fill((175, 115, 25), special_flags=pygame.BLEND_RGB_ADD)
                tinted.fill((255, 210, 95), special_flags=pygame.BLEND_RGB_MULT)
                surf.blit(tinted, (0, 22))
                # Crisp pixel golden crown perched atop the Slime King
                cx = fw // 2
                crown = [
                    (cx - 18, 22),
                    (cx - 22, 6),
                    (cx - 9, 14),
                    (cx, 2),
                    (cx + 9, 14),
                    (cx + 22, 6),
                    (cx + 18, 22),
                ]
                pygame.draw.polygon(surf, (250, 200, 55), crown)
                pygame.draw.polygon(surf, (62, 38, 12), crown, 2)
                pygame.draw.rect(surf, (230, 46, 77), (cx - 3, 13, 6, 5))
                target.append(surf)
        return out_l, out_r

    def on_parried(self):
        super().on_parried()
        # Reflect the nearest incoming GildedCoreVFX straight back at the Slime King!
        best_core = None
        best_dist = 1e9
        px = self.target.pos_x if self.target else self.pos_x
        py = self.target.hurtbox.centery if self.target else self.pos_y - 30
        for v in self.owned_vfx:
            if isinstance(v, GildedCoreVFX) and v.alive() and not v.reflected:
                d = math.hypot(v.pos_x - px, v.pos_y - py)
                if d < best_dist:
                    best_dist = d
                    best_core = v
        if best_core is not None:
            best_core.reflect()

    def reset(self):
        self.split_triggered = False
        self.leap_shadow_active = False
        self.volley_shots_fired = 0
        super().reset()

    def _trigger_split_summon(self, vfx_group):
        self.split_triggered = True
        self.pending_screen_shake = 0.25
        get_audio().play_sfx("slime_hop")
        if self.spawn_minion_cb is not None:
            left_x = max(self.arena_left_x + 56.0, self.pos_x - 110.0)
            right_x = min(self.arena_right_x - 56.0, self.pos_x + 110.0)
            self.spawn_minion_cb(left_x, self.ground_y)
            self.spawn_minion_cb(right_x, self.ground_y)

    def _update_ai(self, dt, active_hitboxes, vfx_group, map_width):
        if self.target is None or not self.target.alive():
            return

        # 50% HP Split Summon (once per fight)
        if not self.split_triggered and self.hp <= self.max_hp * 0.50:
            self._trigger_split_summon(vfx_group)

        dx = self.target.pos_x - self.pos_x
        dist = abs(dx)

        if self.state == BossState.IDLE:
            self.face_target()
            if self.state_timer >= self._cd(0.35):
                self.state = BossState.CHASE
                self.state_timer = 0.0

        elif self.state == BossState.CHASE:
            self.face_target()
            move_dir = 1 if dx >= 0 else -1
            if dist > 110.0:
                self.pos_x += move_dir * self.boss_speed * dt
            if self.state_timer >= self._cd(0.55):
                self.state = random.choice((BossState.ATTACK_1, BossState.ATTACK_2, BossState.ATTACK_2))
                self.attack_phase = AttackPhase.WINDUP
                self.state_timer = 0.0
                self.leap_shadow_active = False
                self.volley_shots_fired = 0
                self.volley_shot_timer = 0.0
                get_audio().play_sfx("slime_hop")

        elif self.state == BossState.ATTACK_1:
            # High Leap Slam with ground shadow telegraph + twin slime waves
            if self.attack_phase == AttackPhase.WINDUP:
                self.telegraph_ratio = min(1.0, self.state_timer / 0.36)
                self.telegraph_color = (255, 205, 55)
                if self.state_timer >= 0.36:
                    self.attack_phase = AttackPhase.ACTIVE
                    self.state_timer = 0.0
                    self.telegraph_ratio = 0.0
                    self.leap_shadow_active = True
                    self.leap_target_x = max(
                        self.arena_left_x + 70.0,
                        min(self.arena_right_x - 70.0, float(self.target.pos_x)),
                    )
                    self.velocity_y = -820.0
                    self.on_ground = False
            elif self.attack_phase == AttackPhase.ACTIVE:
                # Track player X gently during first half of leap, then drop straight down!
                if self.state_timer < 0.42:
                    tx = max(
                        self.arena_left_x + 70.0,
                        min(self.arena_right_x - 70.0, float(self.target.pos_x)),
                    )
                    self.leap_target_x += (tx - self.leap_target_x) * min(1.0, dt * 4.5)
                self.pos_x += (self.leap_target_x - self.pos_x) * min(1.0, dt * 6.5)
                if self.state_timer >= 0.25 and self.on_ground:
                    self.leap_shadow_active = False
                    self.pending_screen_shake = 0.30
                    get_audio().play_sfx("heavy_slash")
                    # Impact body hitbox + twin ground slime waves
                    slam_hb = Hitbox(
                        owner="boss",
                        rect=pygame.Rect(int(self.pos_x - 62), int(self.pos_y - 54), 124, 54),
                        damage=self._dmg(18),
                        knockback_x=self.facing_dir * 240.0,
                        lifetime=0.14,
                        tag="slime_king_slam",
                    )
                    slam_hb.source_entity = self
                    self.register_hitbox(slam_hb, active_hitboxes)
                    for side in (-1, 1):
                        wave = GroundWaveVFX(
                            x=self.pos_x + side * 42.0,
                            ground_y=self.pos_y,
                            direction=side,
                            speed=self._pspd(310.0),
                            max_dist=360.0,
                            damage=self._dmg(13),
                            color_outer=(225, 175, 42),
                            color_inner=(255, 245, 165),
                            tag="slime_king_wave",
                            owner_entity=self,
                            hitbox_list=active_hitboxes,
                            height=24,
                        )
                        self.register_vfx(wave, vfx_group)
                    self.attack_phase = AttackPhase.RECOVERY
                    self.state_timer = 0.0
            else:
                if self.state_timer >= self._cd(0.45):
                    self.state = BossState.COOLDOWN
                    self.attack_phase = AttackPhase.NONE
                    self.state_timer = 0.0
                    self.cooldown_duration = self._cd(0.60)

        elif self.state == BossState.ATTACK_2:
            # Tri-Core Volley: 3 consecutive parryable Gilded Cores
            if self.attack_phase == AttackPhase.WINDUP:
                self.face_target()
                self.telegraph_ratio = min(1.0, self.state_timer / 0.45)
                self.telegraph_color = (255, 225, 85)
                if self.state_timer >= 0.45:
                    self.attack_phase = AttackPhase.ACTIVE
                    self.state_timer = 0.0
                    self.telegraph_ratio = 0.0
                    self.volley_shots_fired = 0
                    self.volley_shot_timer = 0.0
            elif self.attack_phase == AttackPhase.ACTIVE:
                self.face_target()
                self.volley_shot_timer -= dt
                if self.volley_shots_fired < 3 and self.volley_shot_timer <= 0.0:
                    self.volley_shots_fired += 1
                    self.volley_shot_timer = self._cd(0.32)
                    get_audio().play_sfx("mirage_blade")
                    sx = self.pos_x + self.facing_dir * 38.0
                    sy = self.pos_y - 44.0
                    tx = self.target.hurtbox.centerx
                    ty = self.target.hurtbox.centery
                    ddx, ddy = tx - sx, ty - sy
                    ddist = max(1.0, math.hypot(ddx, ddy))
                    spd = self._pspd(375.0)
                    core = GildedCoreVFX(
                        x=sx,
                        y=sy,
                        vx=(ddx / ddist) * spd,
                        vy=(ddy / ddist) * spd * 0.55,
                        damage=self._dmg(12),
                        reflect_damage=16.0,
                        owner_entity=self,
                        hitbox_list=active_hitboxes,
                        arena_bounds=(self.arena_left_x, self.arena_right_x),
                    )
                    self.register_vfx(core, vfx_group)
                if self.volley_shots_fired >= 3 and self.volley_shot_timer <= -0.15:
                    self.attack_phase = AttackPhase.RECOVERY
                    self.state_timer = 0.0
            else:
                if self.state_timer >= self._cd(0.40):
                    self.state = BossState.COOLDOWN
                    self.attack_phase = AttackPhase.NONE
                    self.state_timer = 0.0
                    self.cooldown_duration = self._cd(0.55)

        elif self.state == BossState.COOLDOWN:
            self.face_target()
            if self.state_timer >= self.cooldown_duration:
                self.state = BossState.CHASE
                self.state_timer = 0.0

    def _rebuild_visual(self):
        frames = self.king_right_frames if self.facing_dir > 0 else self.king_left_frames
        idx = int(self.anim_timer * 7.5) % len(frames)
        self.image = frames[idx]

    def draw_extras(self, screen, camera_x=0, camera_y=0):
        if self.leap_shadow_active:
            sx = int(round(self.leap_target_x - camera_x))
            sy = int(round(self.ground_y - camera_y))
            pulse = int(8 * abs(math.sin(self.anim_timer * 14.0)))
            sh_w = 110 + pulse
            sh_surf = pygame.Surface((sh_w, 20), pygame.SRCALPHA)
            pygame.draw.ellipse(sh_surf, (255, 195, 45, 115), (0, 0, sh_w, 20))
            pygame.draw.ellipse(sh_surf, (255, 240, 140, 220), (0, 0, sh_w, 20), 2)
            screen.blit(sh_surf, (sx - sh_w // 2, sy - 10))
        if self.telegraph_ratio > 0.0:
            sx = int(round(self.pos_x - camera_x))
            sy = int(round(self.pos_y - 96 - camera_y))
            r = max(4, int(18 * (1.0 - self.telegraph_ratio) + 6))
            pygame.draw.circle(screen, self.telegraph_color, (sx, sy), r, 2)


# ======================================================================
# Prototype 3: RIFT ENFORCER (Telegraph Line, Dash i-Frames & Afterimage)
# ======================================================================
class RiftEnforcer(BaseMiniboss):
    """
    INDIE CROSS cyan (#00D8FF) & crimson (#E62E4D) high-speed executioner:
    - Blink Thrust: locks a thin crimson targeting line -> rapid dash-thrust across arena.
    - Rift Boomerang Blade: spinning horizontal crescent that flies out & returns.
    - 50% HP Overdrive: every Blink Thrust leaves a delayed cyan afterimage follow-up slash!
    """

    def __init__(self, target_player, start_x=1460, ground_y=640, game_map=None, **kwargs):
        super().__init__(
            prototype_id="rift_enforcer",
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
        self.thrust_dir = -1
        self.thrust_line = None  # (x1, y1, x2, y2)
        self.afterimage_spawned = False

    def on_parried(self):
        super().on_parried()
        self.stagger_timer = 1.15
        self.thrust_line = None
        self.state = BossState.IDLE
        self.attack_phase = AttackPhase.NONE
        self.state_timer = 0.0
        get_audio().play_sfx("perfect_parry")

    def _update_ai(self, dt, active_hitboxes, vfx_group, map_width):
        if self.target is None or not self.target.alive():
            return
        dx = self.target.pos_x - self.pos_x
        dist = abs(dx)
        is_overdrive = self.hp <= self.max_hp * 0.50

        if self.state == BossState.IDLE:
            self.face_target()
            self.thrust_line = None
            if self.state_timer >= self._cd(0.28):
                self.state = BossState.CHASE
                self.state_timer = 0.0

        elif self.state == BossState.CHASE:
            self.face_target()
            move_dir = 1 if dx >= 0 else -1
            if dist > 180.0:
                self.pos_x += move_dir * self.boss_speed * dt
            if self.state_timer >= self._cd(0.42):
                self.state = random.choice((BossState.ATTACK_1, BossState.ATTACK_1, BossState.ATTACK_2))
                self.attack_phase = AttackPhase.WINDUP
                self.state_timer = 0.0
                self.afterimage_spawned = False
                get_audio().play_sfx("blaster_charge")

        elif self.state == BossState.ATTACK_1:
            # Blink Thrust: lock thin crimson line (0.50s) -> high-speed blink-thrust
            if self.attack_phase == AttackPhase.WINDUP:
                if self.state_timer < 0.30:
                    self.face_target()
                    self.thrust_dir = self.facing_dir
                self.telegraph_ratio = min(1.0, self.state_timer / 0.50)
                self.telegraph_color = (230, 46, 77)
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
                    hb_rect = pygame.Rect(0, 0, 74, 52)
                    hb_rect.center = (int(round(self.pos_x + self.thrust_dir * 26)), int(round(self.pos_y - 38)))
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
                    if is_overdrive and not self.afterimage_spawned:
                        self.afterimage_spawned = True
                        mid_x = (self.pos_x + dest_x) * 0.5
                        aft = RiftAfterimageVFX(
                            x=mid_x,
                            ground_y=self.pos_y,
                            direction=self.thrust_dir,
                            damage=self._dmg(12),
                            delay=0.42,
                            owner_entity=self,
                            hitbox_list=active_hitboxes,
                        )
                        self.register_vfx(aft, vfx_group)
            elif self.attack_phase == AttackPhase.ACTIVE:
                dash_spd = 980.0 * (0.78 + 0.22 * float(self.diff_cfg["boss_speed_mult"]))
                self.pos_x += self.thrust_dir * dash_spd * dt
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
                if self.state_timer >= self._cd(0.32):
                    self.state = BossState.COOLDOWN
                    self.attack_phase = AttackPhase.NONE
                    self.state_timer = 0.0
                    self.cooldown_duration = self._cd(0.48)

        elif self.state == BossState.ATTACK_2:
            # Rift Boomerang Blade
            if self.attack_phase == AttackPhase.WINDUP:
                self.face_target()
                self.telegraph_ratio = min(1.0, self.state_timer / 0.40)
                self.telegraph_color = (0, 216, 255)
                if self.state_timer >= 0.40:
                    self.attack_phase = AttackPhase.ACTIVE
                    self.state_timer = 0.0
                    self.telegraph_ratio = 0.0
                    get_audio().play_sfx("mirage_blade")
                    blade = RiftBoomerangVFX(
                        x=self.pos_x + self.facing_dir * 34.0,
                        y=self.pos_y - 38.0,
                        direction=self.facing_dir,
                        speed=self._pspd(510.0),
                        out_dist=450.0,
                        damage=self._dmg(13),
                        owner_entity=self,
                        hitbox_list=active_hitboxes,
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
                    self.cooldown_duration = self._cd(0.55)

        elif self.state == BossState.COOLDOWN:
            self.face_target()
            if self.state_timer >= self.cooldown_duration:
                self.state = BossState.CHASE
                self.state_timer = 0.0

    def _rebuild_visual(self):
        w, h = 96, 102
        if self.image.get_size() != (w, h):
            self.image = pygame.Surface((w, h), pygame.SRCALPHA)
        self.image.fill((0, 0, 0, 0))
        cx = w // 2
        by = h
        f = self.facing_dir
        bob = int(math.sin(self.anim_timer * 7.0) * 3)
        is_overdrive = self.hp <= self.max_hp * 0.50

        # Flowing crimson rift scarf trailing behind
        scarf_pts = [
            (cx - f * 6, by - 64 + bob),
            (cx - f * 30, by - 58 + bob * 2),
            (cx - f * 38, by - 46 + bob),
            (cx - f * 12, by - 50 + bob),
        ]
        pygame.draw.polygon(self.image, (230, 46, 77), scarf_pts)

        # Sleek dark-void hooded cloak & cyan core rift line
        cloak = [(cx, by - 88 + bob), (cx + 18, by - 10), (cx - 18, by - 10)]
        pygame.draw.polygon(self.image, (16, 18, 30), cloak)
        pygame.draw.polygon(self.image, (0, 216, 255) if is_overdrive else (90, 120, 165), cloak, 2)
        pygame.draw.line(self.image, (0, 216, 255), (cx, by - 62 + bob), (cx, by - 26 + bob), 3)
        # Twin glowing cyan eyes
        pygame.draw.rect(self.image, (0, 230, 255), (cx + f * 4 - 4, by - 74 + bob, 8, 3))
        # Twin rift daggers
        pygame.draw.line(self.image, (230, 46, 77), (cx + f * 8, by - 46 + bob), (cx + f * 32, by - 38 + bob), 4)
        pygame.draw.line(self.image, (255, 240, 245), (cx + f * 10, by - 46 + bob), (cx + f * 30, by - 38 + bob), 1)

    def draw_extras(self, screen, camera_x=0, camera_y=0):
        if self.thrust_line is not None:
            x1, y1, x2, y2 = self.thrust_line
            sx1, sy1 = int(round(x1 - camera_x)), int(round(y1 - camera_y))
            sx2, sy2 = int(round(x2 - camera_x)), int(round(y2 - camera_y))
            w_thick = 4 if self.attack_phase == AttackPhase.ACTIVE else 2
            pygame.draw.line(screen, (230, 46, 77), (sx1, sy1), (sx2, sy2), w_thick)
            pygame.draw.line(screen, (255, 220, 230), (sx1, sy1), (sx2, sy2), 1)
            # Small 4-point cross-star lock reticle at end of line
            pygame.draw.line(screen, (0, 216, 255), (sx2 - 8, sy2), (sx2 + 8, sy2), 2)
            pygame.draw.line(screen, (0, 216, 255), (sx2, sy2 - 8), (sx2, sy2 + 8), 2)


# ======================================================================
# Factory Function
# ======================================================================
MINIBOSS_CLASSES = {
    "warden": AshenWarden,
    "slime_king": GildedSlimeKing,
    "rift_enforcer": RiftEnforcer,
}


def normalize_miniboss_prototype(proto_id):
    key = str(proto_id or "").strip().lower()
    return key if key in MINIBOSS_CLASSES else MINIBOSS_PROTOTYPE


def create_miniboss(
    prototype_id,
    target_player,
    start_x=1460,
    ground_y=640,
    game_map=None,
    difficulty_id=DEFAULT_DIFFICULTY,
    arena_bounds=(568.0, 1852.0),
    spawn_minion_cb=None,
):
    key = normalize_miniboss_prototype(prototype_id)
    cls = MINIBOSS_CLASSES[key]
    return cls(
        target_player=target_player,
        start_x=start_x,
        ground_y=ground_y,
        game_map=game_map,
        difficulty_id=difficulty_id,
        arena_bounds=arena_bounds,
        spawn_minion_cb=spawn_minion_cb,
    )
