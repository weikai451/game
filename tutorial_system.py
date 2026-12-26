"""
INDIE CROSS — Redesigned Progressive Pacifist-Safe Tutorial Level (4864 x 768)
=============================================================================
Matches all latest live keybindings & systems:
  - Zone 1 (0..620):     [A/D] Move, [SPACE] Jump, [S + SPACE] Drop Down + Switch Crystal -> Gate 1
  - Zone 2 (620..1240):  [Q] Invincible Dash across Chasm & through Laser Barrier
  - Zone 3 (1240..1760): [Left Click] Melee Dummy + [Hold Right Click] Low/High Bow Targets -> Gate 2
  - Zone 4 (1760..2120): Aerial [S + Left Click] Pogo x2 across Pit
  - Zone 5 (2120..2860): [Hold F] Guard & Tap [F] Perfect Parry vs Parry Turret -> Gate 3
  - Zone 6 (2860..3480): Low-Ceiling Test Spikes + [R] Drink Healing Flask -> Gate 4
  - Zone 7 (3480..4864): Dual Rift Training Constructs (NON-SLIMER, 100% Pacifist-Safe for True Soul!)
                         -> Gate 5 -> Demo Gold Coins -> [E] Checkpoint -> [B] Inventory & [M] Map hints
                         -> Invisible Dimensional Rift Trigger!
"""

import math
import os
import pygame
from Settings import get_pixel_font
from VFX import BaseVFX, Hitbox, FloatingTextVFX
from audio_manager import get_audio
from difficulty import DEFAULT_DIFFICULTY, scale_damage

_TUTORIAL_SPRITE_CACHE = {}


def _clamp_byte(val):
    return max(0, min(255, int(round(val))))


def _load_tut_sprite(filename, fallback_size=(48, 48)):
    if filename in _TUTORIAL_SPRITE_CACHE:
        return _TUTORIAL_SPRITE_CACHE[filename]
    path = os.path.join("assets", "sprites", "tutorial", filename)
    if os.path.exists(path):
        surf = pygame.image.load(path).convert_alpha()
    else:
        surf = pygame.Surface(fallback_size, pygame.SRCALPHA)
        pygame.draw.rect(surf, (90, 225, 255), surf.get_rect(), 2)
    _TUTORIAL_SPRITE_CACHE[filename] = surf
    return surf


def _build_bow_target_surface(charged_tier=False):
    """Pre-bake a sharp 1x->2x NEAREST pixel archery target crystal."""
    key = "bow_target_high" if charged_tier else "bow_target_low"
    if key in _TUTORIAL_SPRITE_CACHE:
        return _TUTORIAL_SPRITE_CACHE[key]
    low = pygame.Surface((24, 24), pygame.SRCALPHA)
    outer = (0, 216, 255) if charged_tier else (110, 220, 255)
    inner = (255, 232, 118) if charged_tier else (235, 250, 255)
    rim = (18, 28, 48)
    # Concentric pixel bullseye diamond
    pts_outer = [(12, 1), (22, 12), (12, 22), (1, 12)]
    pts_mid = [(12, 4), (19, 12), (12, 19), (4, 12)]
    pts_core = [(12, 8), (15, 12), (12, 15), (8, 12)]
    pygame.draw.polygon(low, rim, pts_outer)
    pygame.draw.polygon(low, outer, pts_mid)
    pygame.draw.polygon(low, inner, pts_core)
    if charged_tier:
        # 4-point cross-star emblem indicating Full-Charge bonus shot!
        pygame.draw.line(low, (255, 250, 220), (12, 2), (12, 21), 1)
        pygame.draw.line(low, (255, 250, 220), (2, 12), (21, 12), 1)
    surf = pygame.transform.scale(low, (48, 48)).convert_alpha()
    _TUTORIAL_SPRITE_CACHE[key] = surf
    return surf


def _build_construct_surface():
    """Pre-bake a sharp 1x->2x NEAREST Rift Training Construct (non-Slimer combat mannequin)."""
    key = "rift_construct"
    if key in _TUTORIAL_SPRITE_CACHE:
        return _TUTORIAL_SPRITE_CACHE[key]
    low = pygame.Surface((28, 38), pygame.SRCALPHA)
    # Obsidian base pedestal anchored strictly to bottom row (y=37 -> 0px grounding)
    pygame.draw.rect(low, (26, 30, 44), (6, 33, 16, 5))
    pygame.draw.rect(low, (70, 88, 118), (8, 33, 12, 2))
    # Iron post & dark-slate armored core
    pygame.draw.rect(low, (46, 52, 72), (12, 14, 4, 19))
    pygame.draw.rect(low, (24, 28, 44), (6, 11, 16, 14))
    pygame.draw.rect(low, (0, 216, 255), (6, 11, 16, 14), 1)
    # Glowing cyan rift core + horned training crest
    pygame.draw.rect(low, (0, 216, 255), (11, 15, 6, 6))
    pygame.draw.rect(low, (235, 252, 255), (13, 17, 2, 2))
    # Head helmet silhouette
    pygame.draw.rect(low, (34, 40, 60), (9, 3, 10, 8))
    pygame.draw.rect(low, (120, 232, 255), (9, 3, 10, 8), 1)
    pygame.draw.rect(low, (230, 46, 77), (11, 6, 6, 2))
    # Crossbar arms
    pygame.draw.rect(low, (54, 62, 86), (2, 14, 4, 3))
    pygame.draw.rect(low, (54, 62, 86), (22, 14, 4, 3))
    surf = pygame.transform.scale(low, (56, 76)).convert_alpha()
    _TUTORIAL_SPRITE_CACHE[key] = surf
    return surf


def _draw_diegetic_keycap_prompt(
    surface,
    wx,
    wy,
    camera_x,
    camera_y,
    key_text,
    desc_text,
    font_key,
    font_desc,
    alpha_ratio,
    done=False,
):
    """
    Minimalist diegetic in-world keycap prompt (Pixel Font, antialias=False):
    fades in smoothly when the player approaches, fades cleanly when completed.
    """
    a = max(0.0, min(1.0, float(alpha_ratio)))
    if a <= 0.04:
        return
    sx = int(round(wx - camera_x))
    sy = int(round(wy - camera_y))
    sw, sh = surface.get_size()
    if sx < -220 or sx > sw + 220 or sy < -100 or sy > sh + 100:
        return

    key_col = (110, 255, 170) if done else (0, 232, 255)
    desc_col = (140, 235, 175) if done else (235, 242, 252)
    border_col = (85, 240, 155) if done else (0, 200, 240)

    k_surf = font_key.render(key_text, False, key_col)
    d_surf = font_desc.render(desc_text, False, desc_col)
    kw, kh = k_surf.get_size()
    dw, dh = d_surf.get_size()
    pad_x, pad_y = 8, 4
    pill_w = kw + pad_x * 2
    pill_h = kh + pad_y * 2
    total_w = max(pill_w + dw + 18, 40)
    total_h = max(pill_h, dh) + 8

    box = pygame.Surface((total_w, total_h), pygame.SRCALPHA)
    pygame.draw.rect(box, (8, 10, 20, _clamp_byte(196 * a)), (0, 0, total_w, total_h), border_radius=3)
    pygame.draw.rect(box, (*border_col, _clamp_byte(210 * a)), (0, 0, total_w, total_h), 1, border_radius=3)

    pill_rect = pygame.Rect(5, (total_h - pill_h) // 2, pill_w, pill_h)
    pygame.draw.rect(box, (18, 24, 42, _clamp_byte(235 * a)), pill_rect, border_radius=2)
    pygame.draw.rect(box, (*border_col, _clamp_byte(235 * a)), pill_rect, 1, border_radius=2)

    k_copy = k_surf.copy()
    d_copy = d_surf.copy()
    k_copy.set_alpha(_clamp_byte(255 * a))
    d_copy.set_alpha(_clamp_byte(255 * a))
    box.blit(k_copy, k_copy.get_rect(center=pill_rect.center))
    box.blit(d_copy, (pill_rect.right + 8, (total_h - dh) // 2))
    surface.blit(box, box.get_rect(midbottom=(sx, sy)))


class TrainingDummy(pygame.sprite.Sprite):
    """Zone 3 Melee Training Dummy (not a Slimer; never affects slimes_killed)."""

    def __init__(self, x, ground_y):
        super().__init__()
        self.pos_x = float(x)
        self.pos_y = float(ground_y)
        self.max_health = 30
        self.boss_health = 30
        self.hit_flash_timer = 0.0
        self.wobble_timer = 0.0

        self.base_img = _load_tut_sprite("dummy.png", (56, 80))
        self.image = self.base_img
        self.collision_rect = pygame.Rect(0, 0, 36, 72)
        self.collision_rect.midbottom = (int(x), int(ground_y))
        self.hurtbox = self.collision_rect.inflate(10, 4)
        self.rect = self.image.get_rect(midbottom=(int(x), int(ground_y)))

    def be_attacked(self, damage=10):
        if self.boss_health <= 0:
            return
        self.boss_health = max(0, self.boss_health - max(1, int(round(damage))))
        self.hit_flash_timer = 0.20
        self.wobble_timer = 0.32
        if self.boss_health <= 0:
            self.kill()

    def update(self, dt):
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        if self.wobble_timer > 0.0:
            self.wobble_timer = max(0.0, self.wobble_timer - dt)

        wobble_dx = int(math.sin(self.wobble_timer * 42.0) * 4) if self.wobble_timer > 0 else 0
        self.rect = self.base_img.get_rect(midbottom=(int(self.pos_x) + wobble_dx, int(self.pos_y)))
        if self.hit_flash_timer > 0.0:
            flashed = self.base_img.copy()
            flashed.fill((255, 85, 85), special_flags=pygame.BLEND_RGB_ADD)
            self.image = flashed
        else:
            self.image = self.base_img

    def draw_ui(self, screen, camera_x, camera_y, font):
        if not self.alive():
            return
        sx = int(self.pos_x - camera_x)
        sy = int(self.rect.top - 14 - camera_y)
        bw, bh = 54, 6
        ratio = max(0.0, self.boss_health / max(1, self.max_health))
        pygame.draw.rect(screen, (20, 22, 34), (sx - bw // 2, sy, bw, bh))
        pygame.draw.rect(screen, (235, 80, 80), (sx - bw // 2, sy, int(bw * ratio), bh))
        pygame.draw.rect(screen, (230, 235, 245), (sx - bw // 2, sy, bw, bh), 1)


class BowTargetCrystal(pygame.sprite.Sprite):
    """
    Zone 3 Archery Practice Crystal (Low quick-shot target & High full-charge target).
    Added to `game.enemies` so `PlayerArrow.step_and_collide()` hits it natively;
    never added to `regular_enemies` and never counts toward `slimes_killed`.
    """

    def __init__(self, x, y, hp=4, charged_tier=False):
        super().__init__()
        self.base_x = float(x)
        self.base_y = float(y)
        self.pos_x = float(x)
        self.pos_y = float(y)
        self.charged_tier = bool(charged_tier)
        self.max_health = int(hp)
        self.boss_health = int(hp)
        self.timer = 0.0
        self.hit_flash_timer = 0.0

        self.base_img = _build_bow_target_surface(charged_tier=self.charged_tier)
        self.image = self.base_img
        self.rect = self.image.get_rect(center=(int(x), int(y)))
        self.collision_rect = pygame.Rect(0, 0, 36, 36)
        self.collision_rect.center = (int(x), int(y))
        self.hurtbox = pygame.Rect(0, 0, 52, 52)
        self.hurtbox.center = (int(x), int(y))

    def be_attacked(self, damage=4):
        if self.boss_health <= 0:
            return
        self.boss_health = max(0, self.boss_health - max(1, int(round(damage))))
        self.hit_flash_timer = 0.22
        if self.boss_health <= 0:
            get_audio().play_sfx("pogo_bounce")
            self.kill()

    def update(self, dt):
        if not self.alive():
            return
        self.timer += dt
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        bob = math.sin(self.timer * 3.4 + (1.4 if self.charged_tier else 0.0)) * 4.0
        self.pos_y = self.base_y + bob
        self.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))
        self.collision_rect.center = self.rect.center
        self.hurtbox.center = self.rect.center
        if self.hit_flash_timer > 0.0:
            bright = self.base_img.copy()
            bright.fill((120, 230, 255), special_flags=pygame.BLEND_RGB_ADD)
            self.image = bright
        else:
            self.image = self.base_img

    def draw_ui(self, screen, camera_x, camera_y, font):
        if not self.alive():
            return
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.rect.top - 14 - camera_y))
        if self.charged_tier:
            lbl = font.render("HOLD RMB", False, (255, 232, 118))
        else:
            lbl = font.render("AIM RMB", False, (120, 232, 255))
        screen.blit(lbl, lbl.get_rect(center=(sx, sy)))


class TrainingConstruct(pygame.sprite.Sprite):
    """
    Zone 7 Pacifist-Safe Rift Combat Construct:
    Replaces real Slimers so the player practices Melee + Bow combos freely
    WITHOUT killing any real Slimers (strictly preserving `slimes_killed == 0` for True Soul!).
    """

    def __init__(self, x, ground_y, hp=20):
        super().__init__()
        self.pos_x = float(x)
        self.pos_y = float(ground_y)
        self.max_health = int(hp)
        self.boss_health = int(hp)
        self.hit_flash_timer = 0.0
        self.wobble_timer = 0.0
        self.timer = 0.0

        self.base_img = _build_construct_surface()
        self.image = self.base_img
        self.collision_rect = pygame.Rect(0, 0, 36, 72)
        self.collision_rect.midbottom = (int(x), int(ground_y))
        self.hurtbox = self.collision_rect.inflate(10, 4)
        self.rect = self.image.get_rect(midbottom=(int(x), int(ground_y)))

    def be_attacked(self, damage=10):
        if self.boss_health <= 0:
            return
        self.boss_health = max(0, self.boss_health - max(1, int(round(damage))))
        self.hit_flash_timer = 0.20
        self.wobble_timer = 0.28
        if self.boss_health <= 0:
            get_audio().play_sfx("pogo_bounce")
            self.kill()

    def update(self, dt):
        if not self.alive():
            return
        self.timer += dt
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        if self.wobble_timer > 0.0:
            self.wobble_timer = max(0.0, self.wobble_timer - dt)
        wobble_dx = int(math.sin(self.wobble_timer * 44.0) * 4) if self.wobble_timer > 0 else 0
        self.rect = self.base_img.get_rect(midbottom=(int(self.pos_x) + wobble_dx, int(self.pos_y)))
        if self.hit_flash_timer > 0.0:
            flashed = self.base_img.copy()
            flashed.fill((0, 190, 240), special_flags=pygame.BLEND_RGB_ADD)
            self.image = flashed
        else:
            self.image = self.base_img

    def draw_ui(self, screen, camera_x, camera_y, font):
        if not self.alive():
            return
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.rect.top - 14 - camera_y))
        bw, bh = 52, 6
        ratio = max(0.0, self.boss_health / max(1, self.max_health))
        pygame.draw.rect(screen, (20, 22, 34), (sx - bw // 2, sy, bw, bh))
        pygame.draw.rect(screen, (0, 216, 255), (sx - bw // 2, sy, int(bw * ratio), bh))
        pygame.draw.rect(screen, (220, 240, 255), (sx - bw // 2, sy, bw, bh), 1)


class TutorialDemoCoin:
    """Persistent demonstration coin in Zone 7 teaching currency pickup (never despawns)."""

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.collected = False
        self.timer = 0.0
        self.rect = pygame.Rect(0, 0, 20, 20)
        self.rect.center = (int(x), int(y))

    def update(self, dt, player, vfx_group=None):
        if self.collected:
            return False
        self.timer += dt
        if player is not None and player.alive():
            if self.rect.inflate(14, 14).colliderect(player.collision_rect):
                self.collected = True
                player.coins = getattr(player, "coins", 0) + 1
                get_audio().play_sfx("prompt_pop")
                if vfx_group is not None:
                    vfx_group.add(
                        FloatingTextVFX(
                            self.x,
                            self.y - 12,
                            text="+1G",
                            color=(255, 228, 108),
                            outline_color=(24, 18, 8),
                            font_size=16,
                            duration=0.75,
                            rise_speed=36.0,
                        )
                    )
                return True
        return False

    def draw(self, surface, camera_x, camera_y):
        if self.collected:
            return
        bob = math.sin(self.timer * 4.5 + self.x * 0.03) * 3.0
        sx = int(round(self.x - camera_x))
        sy = int(round(self.y + bob - camera_y))
        w = max(4, int(round(abs(math.cos(self.timer * 5.0)) * 12)))
        r = pygame.Rect(sx - w // 2, sy - 6, w, 12)
        pygame.draw.ellipse(surface, (70, 45, 10), r.inflate(2, 2))
        pygame.draw.ellipse(surface, (240, 190, 50), r)
        if w >= 6:
            pygame.draw.rect(surface, (255, 245, 195), (sx - 1, sy - 3, 2, 6))


class PogoTargetOrb(pygame.sprite.Sprite):
    """Indestructible floating crystal orb (pogo_orb.png) for 2x Aerial Downward Slash practice."""

    def __init__(self, x, y):
        super().__init__()
        self.base_x = float(x)
        self.base_y = float(y)
        self.pos_x = float(x)
        self.pos_y = float(y)
        self.timer = 0.0
        self.flash_timer = 0.0

        self.base_img = _load_tut_sprite("pogo_orb.png", (48, 48))
        self.image = self.base_img
        self.rect = self.image.get_rect(center=(int(x), int(y)))
        self.collision_rect = pygame.Rect(0, 0, 38, 38)
        self.collision_rect.center = (int(x), int(y))
        self.hurtbox = pygame.Rect(0, 0, 50, 50)
        self.hurtbox.center = (int(x), int(y))

    def be_attacked(self, damage=10):
        self.flash_timer = 0.25

    def update(self, dt):
        self.timer += dt
        if self.flash_timer > 0.0:
            self.flash_timer = max(0.0, self.flash_timer - dt)
        bob = math.sin(self.timer * 3.8 + self.base_x * 0.02) * 5.0
        self.pos_y = self.base_y + bob
        self.rect.center = (int(self.pos_x), int(self.pos_y))
        self.collision_rect.center = self.rect.center
        self.hurtbox.center = self.rect.center
        if self.flash_timer > 0.0:
            bright = self.base_img.copy()
            bright.fill((90, 220, 255), special_flags=pygame.BLEND_RGB_ADD)
            self.image = bright
        else:
            self.image = self.base_img


class ParryBoltVFX(BaseVFX):
    """Slow, crisp glowing test energy bolt fired by ParryTurret for Perfect Parry practice."""

    def __init__(self, x, y, speed=-340.0, damage=12, turret=None, hitbox_list=None):
        super().__init__(x, y, duration=4.5, hitbox=None)
        self.vx = float(speed)
        self.turret = turret
        self.img = _load_tut_sprite("parry_bolt.png", (36, 28))
        hb_rect = pygame.Rect(0, 0, 36, 30)
        hb_rect.center = (int(x), int(y))
        hb = Hitbox(
            owner="boss",
            rect=hb_rect,
            damage=damage,
            knockback_x=-180.0,
            lifetime=None,
            tag="tutorial_bolt",
        )
        hb.source_entity = turret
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
            self.hitbox.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))
        if self.pos_x < 2110.0 or self.pos_x > 2860.0:
            self.destroy()

    def draw(self, screen, camera_x=0, camera_y=0):
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        screen.blit(self.img, self.img.get_rect(center=(sx, sy)))


class ParryTurret(pygame.sprite.Sprite):
    """
    Zone 5 Ancient Rune Parry Turret (parry_turret.png):
    - Periodically charges with a pulsing telegraph ring and fires a parryable ParryBoltVFX.
    - Landing 2 Perfect Parries with [F] shatters the turret and opens Gate 3!
    """

    def __init__(self, target_player, x, ground_y, difficulty_id=DEFAULT_DIFFICULTY):
        super().__init__()
        self.target = target_player
        self.difficulty_id = difficulty_id
        self.pos_x = float(x)
        self.pos_y = float(ground_y)
        self.facing_dir = -1
        self.flip = True

        self.max_health = 40
        self.boss_health = 40
        self.parries_required = 2
        self.parry_count = 0
        self.shield_active = True

        self.state = "IDLE"
        self.state_timer = 0.0
        self.hit_flash_timer = 0.0
        self.owned_vfx = []

        self.base_img = _load_tut_sprite("parry_turret.png", (64, 84))
        self.image = self.base_img
        self.collision_rect = pygame.Rect(0, 0, 44, 78)
        self.collision_rect.midbottom = (int(x), int(ground_y))
        self.hurtbox = self.collision_rect.inflate(6, 4)
        self.rect = self.image.get_rect(midbottom=(int(x), int(ground_y)))

    def get_active_hitboxes(self):
        self.owned_vfx[:] = [v for v in self.owned_vfx if v.alive()]
        return [v.hitbox for v in self.owned_vfx if getattr(v, "hitbox", None) and v.hitbox.active]

    def clear_owned_attacks(self):
        for v in self.owned_vfx:
            v.destroy()
        self.owned_vfx.clear()

    def be_attacked(self, damage=10):
        if self.boss_health <= 0:
            return
        if self.shield_active:
            if self.target:
                self.target.status_text = "SHIELDED! PARRY THE BOLT [F]"
                self.target.status_timer = 0.9
            return
        self.boss_health = max(0, self.boss_health - damage)
        self.hit_flash_timer = 0.22
        if self.boss_health <= 0:
            self.clear_owned_attacks()
            self.kill()

    def on_parried(self):
        self.parry_count += 1
        self.hit_flash_timer = 0.30
        if self.parry_count >= self.parries_required:
            self.shield_active = False
            self.clear_owned_attacks()
            if self.target:
                self.target.status_text = "PARRY MASTERED! PROCEED RIGHT >>"
                self.target.status_timer = 1.2
            self.boss_health = 0
            self.kill()
        elif self.target:
            self.target.status_text = f"PERFECT PARRY! ({self.parry_count}/{self.parries_required})"
            self.target.status_timer = 1.0

    def update(self, dt=1 / 60, active_hitboxes=None, vfx_group=None, map_width=2720):
        self.state_timer += dt
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)

        player_in_zone = (
            self.target is not None
            and self.target.alive()
            and 2140 <= self.target.pos_x <= 2740
        )

        if self.state == "IDLE":
            if player_in_zone and self.state_timer >= 0.85:
                self.state = "CHARGE"
                self.state_timer = 0.0
                get_audio().play_sfx("blaster_charge")
        elif self.state == "CHARGE":
            if self.state_timer >= 0.65:
                self.state = "COOLDOWN"
                self.state_timer = 0.0
                get_audio().play_sfx("mirage_blade")
                bolt = ParryBoltVFX(
                    x=self.pos_x - 32.0,
                    y=self.pos_y - 44.0,
                    speed=-340.0,
                    damage=scale_damage(12, self.difficulty_id),
                    turret=self,
                    hitbox_list=active_hitboxes,
                )
                self.owned_vfx.append(bolt)
                if vfx_group is not None:
                    vfx_group.add(bolt)
        elif self.state == "COOLDOWN":
            if self.state_timer >= 1.15:
                self.state = "IDLE"
                self.state_timer = 0.0

        if self.hit_flash_timer > 0.0:
            flashed = self.base_img.copy()
            flashed.fill((255, 210, 80), special_flags=pygame.BLEND_RGB_ADD)
            self.image = flashed
        else:
            self.image = self.base_img

    def draw_ui(self, screen, camera_x, camera_y, font):
        if not self.alive():
            return
        sx = int(self.pos_x - camera_x)
        sy = int(self.rect.top - 18 - camera_y)

        if self.state == "CHARGE":
            cp = min(1.0, self.state_timer / 0.65)
            r = max(6, int(36 * (1.0 - cp)))
            pygame.draw.circle(
                screen, (80, 240, 255), (sx - 28, int(self.pos_y - 44 - camera_y)), r, 2
            )
            warn = font.render("TAP [F] PARRY!", False, (80, 245, 255))
            screen.blit(warn, warn.get_rect(center=(sx, sy - 14)))
        else:
            lbl = font.render(
                f"PARRY {self.parry_count}/{self.parries_required}",
                False,
                (170, 235, 255),
            )
            screen.blit(lbl, lbl.get_rect(center=(sx, sy - 14)))


class SwitchCrystal:
    """Zone 1 floating glowing switch crystal above the One-Way Platform."""

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.activated = False
        self.timer = 0.0
        self.rect = pygame.Rect(0, 0, 36, 44)
        self.rect.center = (int(x), int(y))

    def update(self, dt, player):
        self.timer += dt
        if not self.activated and player is not None and player.alive():
            if self.rect.colliderect(player.collision_rect):
                self.activated = True
                get_audio().play_sfx("level_clear")
                return True
        return False

    def draw(self, surface, camera_x, camera_y, font):
        bob = math.sin(self.timer * 4.5) * 4.0
        sx = int(round(self.x - camera_x))
        sy = int(round(self.y + bob - camera_y))
        pts = [(sx, sy - 18), (sx + 13, sy), (sx, sy + 18), (sx - 13, sy)]
        fill_col = (85, 255, 165) if self.activated else (70, 220, 255)
        edge_col = (235, 255, 245)
        pygame.draw.polygon(surface, fill_col, pts)
        pygame.draw.polygon(surface, edge_col, pts, 2)
        if not self.activated:
            t_surf = font.render("TOUCH", False, fill_col)
            surface.blit(t_surf, t_surf.get_rect(center=(sx, sy - 26)))


class LaserBarrier:
    """
    Zone 2 continuous vertical laser barrier:
    - Walking into it knocks player back & deals safe low HP (min 30 HP).
    - Pressing [Q] Dash (i-frames) phases cleanly straight through!
    """

    def __init__(self, x, top_y, bottom_y):
        self.x = float(x)
        self.top_y = float(top_y)
        self.bottom_y = float(bottom_y)
        self.rect = pygame.Rect(int(x - 10), int(top_y), 20, int(bottom_y - top_y))
        self.hit_cooldown = 0.0
        self.timer = 0.0

    def update(self, dt, player):
        self.timer += dt
        if self.hit_cooldown > 0.0:
            self.hit_cooldown = max(0.0, self.hit_cooldown - dt)
        if player is None or not player.alive():
            return
        if self.rect.colliderect(player.hurtbox):
            if getattr(player, "is_dashing", False) or getattr(player, "is_flying", False):
                return
            if self.hit_cooldown <= 0.0:
                self.hit_cooldown = 0.55
                if not getattr(player, "god_mode", False):
                    player.player_hp = max(30, player.player_hp - 10)
                push_dir = -1 if player.pos_x < self.x else 1
                player.knockback_vel_x = push_dir * 320.0
                player.pos_x = (self.x - 28.0) if push_dir < 0 else (self.x + 28.0)
                player.sync_boxes()
                player.status_text = "PRESS [Q] TO DASH THROUGH LASER"
                player.status_timer = 1.1
                get_audio().play_sfx("player_hurt")

    def draw(self, surface, camera_x, camera_y, font):
        sx = int(round(self.x - camera_x))
        ty = int(round(self.top_y - camera_y))
        by = int(round(self.bottom_y - camera_y))
        pulse = int(4 + 3 * abs(math.sin(self.timer * 14.0)))
        pygame.draw.rect(surface, (75, 78, 95), (sx - 14, ty - 10, 28, 12))
        pygame.draw.rect(surface, (75, 78, 95), (sx - 14, by - 4, 28, 10))
        pygame.draw.line(surface, (235, 35, 65), (sx, ty), (sx, by), 10 + pulse)
        pygame.draw.line(surface, (255, 165, 80), (sx, ty), (sx, by), 5)
        pygame.draw.line(surface, (255, 248, 240), (sx, ty), (sx, by), 2)


class TestHazardSpikes:
    """
    Zone 6 retractable test spikes:
    - Deals 1 safe test hit (clamped >= 30 HP) so player practices [R] Flask,
      then immediately retracts into the floor!
    """

    def __init__(self, start_x, end_x, ground_y, difficulty_id=DEFAULT_DIFFICULTY):
        self.start_x = int(start_x)
        self.end_x = int(end_x)
        self.ground_y = int(ground_y)
        self.spike_damage = scale_damage(25, difficulty_id)
        self.triggered = False
        self.retract_ratio = 0.0
        self.rect = pygame.Rect(self.start_x, self.ground_y - 20, self.end_x - self.start_x, 20)

    def update(self, dt, player):
        if self.triggered:
            self.retract_ratio = min(1.0, self.retract_ratio + dt * 2.6)
            return False
        if (
            player is not None
            and player.alive()
            and not getattr(player, "is_flying", False)
            and (self.rect.colliderect(player.collision_rect) or self.rect.colliderect(player.hurtbox))
        ):
            self.triggered = True
            if getattr(player, "is_dashing", False):
                player.is_dashing = False
                player.dash_timer = 0.0
            if not getattr(player, "god_mode", False):
                player.player_hp = max(30, min(player.player_hp - self.spike_damage, player.max_hp - self.spike_damage))
            else:
                player.player_hp = min(player.player_hp, player.max_hp - self.spike_damage)
            player.invincible_timer = 0.45
            player.status_text = "STAND STILL & PRESS [R] TO HEAL"
            player.status_timer = 1.6
            get_audio().play_sfx("player_hurt")
            return True
        return False

    def draw(self, surface, camera_x, camera_y):
        h = int(round(18 * (1.0 - self.retract_ratio)))
        if h <= 1:
            return
        for wx in range(self.start_x, self.end_x, 16):
            sx = int(wx - camera_x)
            sy = int(self.ground_y - camera_y)
            pygame.draw.polygon(surface, (225, 55, 75), [(sx, sy), (sx + 8, sy - h), (sx + 16, sy)])
            pygame.draw.polygon(
                surface, (255, 200, 205), [(sx + 3, sy), (sx + 8, sy - max(2, h - 4)), (sx + 13, sy)], 1
            )


class GuidedTutorialManager:
    """
    Redesigned 7-Zone Progressive Pacifist-Safe Tutorial Level (4864 x 768):
    - ZERO real Slimers spawned -> `slimes_killed` stays strictly 0 (100% True Soul pacifist-safe).
    - Adds dedicated Right-Click Bow Aim & Charge targets (Low + High).
    - Adds Demo Gold Coins + non-blocking `[B]` Inventory & `[M]` Full Map diegetic hints.
    - Uses proximity-fading diegetic pixel keycap prompts (`antialias=False`).
    """

    def __init__(self, game):
        self.game = game
        self.font = get_pixel_font(15)
        self.font_key = get_pixel_font(14)
        self.sign_img = _load_tut_sprite("signpost.png", (48, 56))
        self.elapsed = 0.0

        diff_id = getattr(game, "difficulty", DEFAULT_DIFFICULTY)

        # Zone 1..7 interactive mechanisms & non-Slimer targets
        self.crystal = SwitchCrystal(x=430, y=472)
        self.laser = LaserBarrier(x=1120, top_y=440, bottom_y=640)
        self.dummy = TrainingDummy(x=1395, ground_y=640)
        self.bow_target_low = BowTargetCrystal(x=1565, y=542, hp=4, charged_tier=False)
        self.bow_target_high = BowTargetCrystal(x=1650, y=428, hp=12, charged_tier=True)
        self.orb_1 = PogoTargetOrb(x=1860, y=572)
        self.orb_2 = PogoTargetOrb(x=2000, y=508)
        self.turret = ParryTurret(target_player=game.player, x=2680, ground_y=544, difficulty_id=diff_id)
        self.test_spikes = TestHazardSpikes(start_x=2990, end_x=3294, ground_y=544, difficulty_id=diff_id)
        self.flask_practiced = False
        self._last_flask_count = getattr(game.player, "flasks", 3)

        # Zone 7: Pacifist-Safe Rift Training Constructs (NOT Slimers!)
        self.construct_1 = TrainingConstruct(x=3740, ground_y=544, hp=20)
        self.construct_2 = TrainingConstruct(x=3990, ground_y=544, hp=20)
        # Backward-compat aliases in case any test checks slimer_1/slimer_2 attributes safely
        self.slimer_1 = self.construct_1
        self.slimer_2 = self.construct_2

        # Zone 7 Post-Gate Demo Coins & One-Time Interface Hints ([B] Inventory, [M] Map)
        self.demo_coins = [
            TutorialDemoCoin(4235, 514),
            TutorialDemoCoin(4272, 514),
            TutorialDemoCoin(4309, 514),
        ]
        self.bag_hint_done = False
        self.map_hint_done = False
        self._prompt_alphas = {}

        # 5 Sequential Energy Gates
        self.gate1_rect = pygame.Rect(590, 440, 28, 200)
        self.gate1_open = False
        self.gate2_rect = pygame.Rect(1710, 440, 28, 200)
        self.gate2_open = False
        self.gate3_rect = pygame.Rect(2810, 344, 28, 200)
        self.gate3_open = False
        self.gate4_rect = pygame.Rect(3420, 344, 28, 200)
        self.gate4_open = False
        self.gate5_rect = pygame.Rect(4180, 344, 28, 200)
        self.gate5_open = False

        for g in (self.gate1_rect, self.gate2_rect, self.gate3_rect, self.gate4_rect, self.gate5_rect):
            self.game.game_map.collisions.append(g)

        # Notice: ZERO entities added to `game.regular_enemies` (no Slimers!)
        for ent in (
            self.dummy,
            self.bow_target_low,
            self.bow_target_high,
            self.orb_1,
            self.orb_2,
            self.turret,
            self.construct_1,
            self.construct_2,
        ):
            self.game.enemies.add(ent)
            self.game.all_sprites.add(ent)

        # Bind ParryTurret as game.boss so Perfect Parry / Block resolution works natively
        self.game.boss = self.turret

    def mark_inventory_opened(self):
        self.bag_hint_done = True

    def mark_map_opened(self):
        self.map_hint_done = True

    def export_state(self):
        """Serialize all tutorial progress, targets, coins & hints for JSON save."""
        return {
            "crystal_activated": bool(self.crystal.activated or self.gate1_open),
            "dummy_broken": bool(not self.dummy.alive() or self.gate2_open),
            "bow_low_broken": bool(not self.bow_target_low.alive() or self.gate2_open),
            "bow_high_broken": bool(not self.bow_target_high.alive() or self.gate2_open),
            "turret_cleared": bool(not self.turret.alive() or self.gate3_open),
            "spikes_triggered": bool(self.test_spikes.triggered or self.gate4_open),
            "flask_practiced": bool(self.flask_practiced or self.gate4_open),
            "construct_0_dead": bool(not self.construct_1.alive() or self.gate5_open),
            "construct_1_dead": bool(not self.construct_2.alive() or self.gate5_open),
            # Legacy keys retained for seamless backward compatibility
            "slimer_0_dead": bool(not self.construct_1.alive() or self.gate5_open),
            "slimer_1_dead": bool(not self.construct_2.alive() or self.gate5_open),
            "coins_collected": [bool(c.collected) for c in self.demo_coins],
            "bag_hint_done": bool(self.bag_hint_done),
            "map_hint_done": bool(self.map_hint_done),
            "gate1_open": bool(self.gate1_open),
            "gate2_open": bool(self.gate2_open),
            "gate3_open": bool(self.gate3_open),
            "gate4_open": bool(self.gate4_open),
            "gate5_open": bool(self.gate5_open),
            "tutorial_completed": bool(getattr(self.game, "tutorial_completed", False)),
        }

    def apply_state(self, state):
        """Restore saved tutorial zone progress (idempotent & safe with partial/legacy dicts)."""
        if not isinstance(state, dict) or not state:
            return
        tut_completed = bool(state.get("tutorial_completed", False))

        def _remove_gate(rect):
            if rect in self.game.game_map.collisions:
                self.game.game_map.collisions.remove(rect)

        if tut_completed or state.get("crystal_activated") or state.get("gate1_open"):
            self.crystal.activated = True
            self.gate1_open = True
            _remove_gate(self.gate1_rect)

        if tut_completed or state.get("dummy_broken") or state.get("gate2_open"):
            self.dummy.boss_health = 0
            self.dummy.kill()
        if tut_completed or state.get("bow_low_broken") or state.get("gate2_open"):
            self.bow_target_low.boss_health = 0
            self.bow_target_low.kill()
        if tut_completed or state.get("bow_high_broken") or state.get("gate2_open"):
            self.bow_target_high.boss_health = 0
            self.bow_target_high.kill()
        if tut_completed or state.get("gate2_open") or (
            not self.dummy.alive() and not self.bow_target_low.alive() and not self.bow_target_high.alive()
        ):
            self.gate2_open = True
            _remove_gate(self.gate2_rect)

        if tut_completed or state.get("turret_cleared") or state.get("gate3_open"):
            self.turret.parry_count = self.turret.parries_required
            self.turret.shield_active = False
            self.turret.boss_health = 0
            self.turret.clear_owned_attacks()
            self.turret.kill()
            self.gate3_open = True
            _remove_gate(self.gate3_rect)
            if self.game.boss is self.turret:
                self.game.boss = None

        if tut_completed or state.get("spikes_triggered") or state.get("gate4_open"):
            self.test_spikes.triggered = True
            self.test_spikes.retract_ratio = 1.0
        if tut_completed or state.get("flask_practiced") or state.get("gate4_open"):
            self.flask_practiced = True
        if tut_completed or state.get("gate4_open") or (self.test_spikes.triggered and self.flask_practiced):
            self.gate4_open = True
            _remove_gate(self.gate4_rect)

        c0_dead = tut_completed or state.get("construct_0_dead") or state.get("slimer_0_dead") or state.get("gate5_open")
        c1_dead = tut_completed or state.get("construct_1_dead") or state.get("slimer_1_dead") or state.get("gate5_open")
        if c0_dead:
            self.construct_1.boss_health = 0
            self.construct_1.kill()
        if c1_dead:
            self.construct_2.boss_health = 0
            self.construct_2.kill()
        if tut_completed or state.get("gate5_open") or (c0_dead and c1_dead):
            self.gate5_open = True
            _remove_gate(self.gate5_rect)

        saved_coins = state.get("coins_collected")
        if isinstance(saved_coins, list):
            for idx, c in enumerate(self.demo_coins):
                if idx < len(saved_coins) and saved_coins[idx]:
                    c.collected = True
        self.bag_hint_done = bool(state.get("bag_hint_done", False) or tut_completed)
        self.map_hint_done = bool(state.get("map_hint_done", False) or tut_completed)

    def _open_gate(self, gate_rect, status_msg):
        if gate_rect in self.game.game_map.collisions:
            self.game.game_map.collisions.remove(gate_rect)
        get_audio().play_sfx("level_clear")
        self.game.player.status_text = status_msg
        self.game.player.status_timer = 1.4

    def update(self, scaled_dt):
        self.elapsed += scaled_dt
        player = self.game.player
        if player.player_hp < 30:
            player.player_hp = 30

        self.dummy.update(scaled_dt)
        self.bow_target_low.update(scaled_dt)
        self.bow_target_high.update(scaled_dt)
        self.orb_1.update(scaled_dt)
        self.orb_2.update(scaled_dt)
        self.construct_1.update(scaled_dt)
        self.construct_2.update(scaled_dt)
        self.laser.update(scaled_dt, player)
        self.test_spikes.update(scaled_dt, player)

        for coin in self.demo_coins:
            coin.update(scaled_dt, player, vfx_group=self.game.vfx_group)

        # Zone 1: Switch Crystal -> Gate 1
        if self.crystal.update(scaled_dt, player) and not self.gate1_open:
            self.gate1_open = True
            self._open_gate(self.gate1_rect, "CRYSTAL ACTIVATED! [S+SPACE] DROP DOWN >>")

        # Zone 2: Dash Chasm safety reset (never soft-locks)
        if 792 <= player.pos_x <= 1008 and player.pos_y >= 695:
            player.teleport(740, 640)
            player.status_text = "TRY AGAIN: JUMP + [Q] DASH ACROSS!"
            player.status_timer = 1.3

        # Zone 3: Training Dummy + Low/High Bow Targets -> Gate 2
        if (
            not self.gate2_open
            and not self.dummy.alive()
            and not self.bow_target_low.alive()
            and not self.bow_target_high.alive()
        ):
            self.gate2_open = True
            self._open_gate(self.gate2_rect, "SLASH & BOW MASTERED! ADVANCE TO POGO >>")

        # Zone 4: Pogo Pit safety reset (never soft-locks)
        if 1762 <= player.pos_x <= 2115 and player.pos_y >= 695:
            player.teleport(1720, 640)
            player.status_text = "TRY AGAIN: IN AIR [S + LEFT CLICK] ON ORBS!"
            player.status_timer = 1.3

        # Zone 5: Parry Turret (2 Perfect Parries with [F]) -> Gate 3
        if not self.gate3_open and not self.turret.alive():
            self.gate3_open = True
            self._open_gate(self.gate3_rect, "PARRY MASTERED! ADVANCE TO FLASK ZONE >>")

        # Zone 6: Detect drinking a Healing Flask [R] -> Gate 4
        cur_flasks = getattr(player, "flasks", 3)
        if player.pos_x >= 2860:
            if (cur_flasks < self._last_flask_count and getattr(player, "drink_healed", False)) or (
                getattr(player, "drink_healed", False) and not self.flask_practiced
            ):
                self.flask_practiced = True
            if self.test_spikes.triggered and self.flask_practiced and not self.gate4_open:
                self.gate4_open = True
                self._open_gate(self.gate4_rect, "FLASK HEAL COMPLETE! FINAL TRIAL >>")
        self._last_flask_count = cur_flasks

        # Zone 7: Both Pacifist-Safe Training Constructs cleared -> Gate 5
        if not self.gate5_open and not self.construct_1.alive() and not self.construct_2.alive():
            self.gate5_open = True
            self._open_gate(self.gate5_rect, "TRIAL COMPLETE! REST AT SHRINE [E] >>")

        # Smoothly update proximity fade alphas for diegetic keycap prompts
        px = float(player.pos_x)
        for pid, wx, done_flag, radius in self._get_prompt_specs_meta():
            near = abs(px - wx) <= radius
            target_a = 0.0 if (done_flag and not near) else (0.35 if (done_flag and near) else (1.0 if near else 0.0))
            cur = self._prompt_alphas.get(pid, 0.0)
            step = scaled_dt * 4.5
            if cur < target_a:
                cur = min(target_a, cur + step)
            else:
                cur = max(target_a, cur - step)
            self._prompt_alphas[pid] = cur

    def _get_prompt_specs_meta(self):
        return (
            ("move", 145, self.gate1_open, 250),
            ("drop", 430, self.gate1_open, 220),
            ("dash", 730, self.game.player.pos_x > 1030, 220),
            ("laser", 1075, self.game.player.pos_x > 1170, 210),
            ("melee", 1365, not self.dummy.alive(), 220),
            ("bow", 1560, (not self.bow_target_low.alive() and not self.bow_target_high.alive()), 250),
            ("pogo", 1740, self.game.player.pos_x > 2130, 240),
            ("parry", 2380, self.gate3_open, 290),
            ("flask", 3340, self.gate4_open, 250),
            ("combo", 3610, self.gate5_open, 250),
            ("shrine", 4360, False, 210),
            ("bag", 4465, self.bag_hint_done, 190),
            ("map", 4555, self.map_hint_done, 190),
        )

    def get_current_stage_info(self, player_x):
        if player_x < 620:
            return (
                "ZONE 1 / 7 : MOVEMENT & DROP-THROUGH",
                "[A / D] Move  |  [SPACE] Jump  |  [S + SPACE] Drop Down",
                "Touch the floating crystal above the one-way platform to open Gate 1.",
                self.gate1_open,
            )
        if player_x < 1240:
            return (
                "ZONE 2 / 7 : INVINCIBLE DASH",
                "Press [Q] to Dash Across the Chasm & Phase Through the Laser",
                "Dash grants brief invincibility frames to cross hazards cleanly.",
                player_x > 1135,
            )
        if player_x < 1760:
            return (
                "ZONE 3 / 7 : MELEE SLASH & BOW CHARGE",
                "[Left Click] Slash Dummy  |  [Hold Right Click] Aim & Shoot Crystals",
                "Hold RMB until the 4-point star flashes for a full-charge shot!",
                self.gate2_open,
            )
        if player_x < 2120:
            return (
                "ZONE 4 / 7 : AERIAL POGO",
                "In Air: [S + Left Click] to Bounce off Both Glowing Orbs",
                "Each Pogo bounce lifts you higher and refreshes Air Dash.",
                False,
            )
        if player_x < 2860:
            return (
                "ZONE 5 / 7 : GUARD & PERFECT PARRY",
                "[Hold F] Guard  |  Tap [F] Before Hit: PERFECT PARRY",
                f"Parry {self.turret.parries_required} bolts to shatter the turret.",
                self.gate3_open,
            )
        if player_x < 3480:
            return (
                "ZONE 6 / 7 : HEALING FLASK",
                "Stand Still & Press [R] to Drink Flask (+20% HP)",
                "Step through the test spikes, then press [R] to heal.",
                self.gate4_open,
            )
        if player_x < 4200:
            return (
                "ZONE 7 / 7 : COMBAT CONSTRUCT TRIAL",
                "Clear Both Rift Constructs Using Slash & Bow Combos!",
                "Training constructs never count against the True Soul pacifist route.",
                self.gate5_open,
            )
        return (
            "ZONE 7 / 7 : SHRINE, INVENTORY & MAP",
            "[E] Save & Refill  |  [B] Inventory  |  [M] Full Map",
            "Rest at the Shrine, then walk right into the unknown.",
            True,
        )

    def draw_world_elements(self, surface, camera_x, camera_y):
        # 1. Subtle grounded signposts + proximity-fading Diegetic Keycap Prompts (antialias=False)
        prompt_defs = (
            ("move", 145, 640, "[A/D] [SPACE]", "MOVE & JUMP", self.gate1_open, True),
            ("drop", 430, 512, "[S + SPACE]", "DROP THROUGH", self.gate1_open, False),
            ("dash", 730, 640, "[Q]", "DASH CHASM", self.game.player.pos_x > 1030, True),
            ("laser", 1075, 640, "[Q]", "PHASE LASER", self.game.player.pos_x > 1170, False),
            ("melee", 1365, 640, "[LMB]", "SLASH DUMMY", not self.dummy.alive(), True),
            (
                "bow",
                1560,
                640,
                "[HOLD RMB]",
                "AIM & CHARGE BOW",
                (not self.bow_target_low.alive() and not self.bow_target_high.alive()),
                False,
            ),
            ("pogo", 1740, 640, "[S + LMB]", "AIR POGO x2", self.game.player.pos_x > 2130, True),
            ("parry", 2380, 544, "[F]", "GUARD / TAP PARRY", self.gate3_open, True),
            ("flask", 3340, 544, "[R]", "DRINK FLASK", self.gate4_open, True),
            ("combo", 3610, 544, "[LMB / RMB]", "CLEAR CONSTRUCTS", self.gate5_open, True),
            ("shrine", 4360, 544, "[E]", "SAVE & REFILL", False, False),
            ("bag", 4465, 544, "[B]", "INVENTORY" + (" OK" if self.bag_hint_done else ""), self.bag_hint_done, False),
            ("map", 4555, 544, "[M]", "FULL MAP" + (" OK" if self.map_hint_done else ""), self.map_hint_done, False),
        )
        for pid, wx, wy, key_txt, desc_txt, done_flag, has_post in prompt_defs:
            if has_post:
                sx = int(wx - camera_x)
                sy = int(wy - camera_y)
                surface.blit(self.sign_img, self.sign_img.get_rect(midbottom=(sx, sy)))
            alpha_r = self._prompt_alphas.get(pid, 0.0)
            y_off = 64 if has_post else 78
            _draw_diegetic_keycap_prompt(
                surface,
                wx,
                wy - y_off,
                camera_x,
                camera_y,
                key_txt,
                desc_txt,
                self.font_key,
                self.font,
                alpha_r,
                done=done_flag,
            )

        # 2. Zone 1 Crystal, Zone 2 Laser Barrier, Zone 6 Retractable Test Spikes, Zone 7 Demo Coins
        self.crystal.draw(surface, camera_x, camera_y, self.font)
        self.laser.draw(surface, camera_x, camera_y, self.font)
        self.test_spikes.draw(surface, camera_x, camera_y)
        for coin in self.demo_coins:
            coin.draw(surface, camera_x, camera_y)

        # 3. Zone 2 Dash Chasm & Zone 4 Pogo Pit Hazard Spikes
        for spike_start, spike_end, spike_y in ((798, 1002, 728), (1768, 2112, 728)):
            for sx_w in range(spike_start, spike_end, 16):
                sx = int(sx_w - camera_x)
                sy = int(spike_y - camera_y)
                pygame.draw.polygon(
                    surface, (215, 55, 70), [(sx, sy), (sx + 8, sy - 16), (sx + 16, sy)]
                )
                pygame.draw.polygon(
                    surface, (255, 190, 195), [(sx + 3, sy), (sx + 8, sy - max(2, 11)), (sx + 13, sy)], 1
                )

        # 4. 5 Sequential Energy Gates (Zero Slimer Kill Requirements!)
        for gate_rect, is_open, lbl_txt in (
            (self.gate1_rect, self.gate1_open, "TOUCH CRYSTAL"),
            (self.gate2_rect, self.gate2_open, "SLASH & BOW"),
            (self.gate3_rect, self.gate3_open, "PARRY x2 [F]"),
            (self.gate4_rect, self.gate4_open, "HEAL [R]"),
            (self.gate5_rect, self.gate5_open, "CLEAR TARGETS"),
        ):
            if not is_open:
                gr = gate_rect.move(-camera_x, -camera_y)
                glow = pygame.Surface((gr.width, gr.height), pygame.SRCALPHA)
                glow.fill((255, 75, 85, 130))
                surface.blit(glow, gr.topleft)
                pygame.draw.rect(surface, (255, 130, 135), gr, 2)
                t_surf = self.font.render(lbl_txt, False, (255, 220, 220))
                surface.blit(t_surf, t_surf.get_rect(center=(gr.centerx, gr.top - 12)))

        # 5. Target UI overlays (End rift trigger at x>=4620 remains strictly INVISIBLE!)
        self.dummy.draw_ui(surface, camera_x, camera_y, self.font)
        self.bow_target_low.draw_ui(surface, camera_x, camera_y, self.font)
        self.bow_target_high.draw_ui(surface, camera_x, camera_y, self.font)
        self.turret.draw_ui(surface, camera_x, camera_y, self.font)
        self.construct_1.draw_ui(surface, camera_x, camera_y, self.font)
        self.construct_2.draw_ui(surface, camera_x, camera_y, self.font)

    def draw_hud_banner(self, screen, hud):
        # Intentionally disabled: proximity diegetic keycap prompts keep the HUD clean.
        return
