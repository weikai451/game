import math
import os
import pygame
from Settings import GROUND_Y, GRAVITY
from VFX import Hitbox, SlashVFX


class EnemyState:
    IDLE = "IDLE"
    PATROL = "PATROL"
    CHASE = "CHASE"
    ATTACK = "ATTACK"
    HURT = "HURT"
    DEAD = "DEAD"


class BaseEnemy(pygame.sprite.Sprite):
    """
    Base Enemy Class compatible with Main World collision, combat, and damage systems.
    Subclasses implement specific visuals and attack patterns.
    """

    def __init__(
        self,
        target_player,
        start_x=500.0,
        ground_y=GROUND_Y,
        game_map=None,
        patrol_left=None,
        patrol_right=None,
    ):
        super().__init__()
        self.target = target_player
        self.game_map = game_map

        # Ground & Physics Anchors
        self.spawn_x = float(start_x)
        self.spawn_y = float(ground_y)
        self.pos_x = float(start_x)
        self.pos_y = float(ground_y)
        self.ground_y = float(ground_y)
        self.velocity_x = 0.0
        self.velocity_y = 0.0
        self.gravity = GRAVITY
        self.on_ground = False
        self.on_one_way_platform = False
        self.flip = False  # False = facing Right, True = facing Left

        # Patrol bounds
        self.patrol_left = patrol_left if patrol_left is not None else (self.pos_x - 120.0)
        self.patrol_right = patrol_right if patrol_right is not None else (self.pos_x + 120.0)
        self.patrol_dir = 1  # 1: right, -1: left

        # Health & Combat Attributes (Subclasses can override)
        self.max_health = 40
        self.health = 40
        self.boss_health = 40  # Compatibility attribute with HUD/Boss hit checks
        self.move_speed = 70.0
        self.detection_range = 280.0
        self.attack_range = 60.0
        self.attack_damage = 15
        self.attack_cooldown = 1.8
        self.cooldown_timer = 0.0

        # State machine
        self.state = EnemyState.PATROL
        self.state_timer = 0.0

        # Flash & invulnerability
        self.hit_flash_timer = 0.0
        self.hit_invuln_timer = 0.0

        # Visuals
        self.frames = []
        self.frame_index = 0.0
        self.frame_speed = 6.0  # frames per second
        self.image = pygame.Surface((32, 32), pygame.SRCALPHA)
        self.rect = self.image.get_rect()

        # Bounding boxes
        self.collision_rect = pygame.Rect(0, 0, 32, 48)
        self.hurtbox = pygame.Rect(0, 0, 30, 46)

    @property
    def facing_dir(self):
        return -1 if self.flip else 1

    def face_target(self):
        if self.target and self.target.alive():
            self.flip = (self.target.pos_x < self.pos_x)

    def change_state(self, new_state):
        if self.state != new_state:
            self.state = new_state
            self.state_timer = 0.0

    def on_parried(self):
        """Called when player perfect-parries this enemy's attack"""
        if getattr(self, "current_attack_hitbox", None):
            self.current_attack_hitbox.destroy()
            self.current_attack_hitbox = None
        self.change_state(EnemyState.HURT)
        self.cooldown_timer = self.attack_cooldown

    def be_attacked(self, damage=12):
        if self.hit_invuln_timer <= 0.0 and self.health > 0:
            self.health = max(0, round(self.health - damage, 2))
            self.boss_health = self.health
            self.hit_flash_timer = 0.20
            self.hit_invuln_timer = 0.18
            if self.health <= 0:
                self.change_state(EnemyState.DEAD)
                self.kill()
            else:
                self.change_state(EnemyState.HURT)

    def reset(self):
        """Reset enemy to spawn state (called on checkpoint rest or death respawn)"""
        self.pos_x = float(self.spawn_x)
        self.pos_y = float(self.spawn_y)
        self.velocity_x = 0.0
        self.velocity_y = 0.0
        self.health = self.max_health
        self.boss_health = self.health
        self.cooldown_timer = 0.0
        self.state_timer = 0.0
        self.hit_flash_timer = 0.0
        self.hit_invuln_timer = 0.0
        self.state = EnemyState.PATROL
        self.sync_boxes()

    def sync_boxes(self):
        ax = int(round(self.pos_x))
        ay = int(round(self.pos_y))
        self.collision_rect.midbottom = (ax, ay)
        self.hurtbox.center = self.collision_rect.center
        self.rect.midbottom = (ax, ay)

    def resolve_map_physics(self, dt, old_pos_x, map_width=3520):
        intended_dx = self.pos_x - old_pos_x
        self.velocity_y = min(self.velocity_y + self.gravity * dt, 950.0)
        dy = self.velocity_y * dt

        has_map_geometry = bool(
            self.game_map
            and (
                getattr(self.game_map, "collisions", None)
                or getattr(self.game_map, "polygons", None)
                or getattr(self.game_map, "platforms", None)
            )
        )

        if has_map_geometry:
            self.collision_rect.midbottom = (round(old_pos_x), round(self.pos_y))
            on_ground_now, hit_ceiling = self.game_map.move_with_collisions(
                self.collision_rect,
                intended_dx,
                dy,
                drop_through=False,
            )
            self.on_one_way_platform = bool(
                getattr(self.game_map, "last_on_one_way", False)
            )

            # Map boundary clamp
            if self.collision_rect.left < 20:
                self.collision_rect.left = 20
                if self.state == EnemyState.PATROL:
                    self.patrol_dir = 1
            elif self.collision_rect.right > map_width - 20:
                self.collision_rect.right = map_width - 20
                if self.state == EnemyState.PATROL:
                    self.patrol_dir = -1

            actual_dx = self.collision_rect.centerx - round(old_pos_x)
            self.pos_x = float(self.collision_rect.centerx)
            self.pos_y = float(self.collision_rect.bottom)

            if on_ground_now and self.velocity_y >= 0.0:
                self.velocity_y = 0.0
                self.on_ground = True
                self.ground_y = self.pos_y
            else:
                self.on_ground = on_ground_now
                if hit_ceiling and self.velocity_y < 0.0:
                    self.velocity_y = 0.0

            # If walking against a solid obstacle during patrol, reverse direction
            if self.state == EnemyState.PATROL and self.on_ground:
                if abs(intended_dx) > 0.4 and abs(actual_dx) < 0.1:
                    self.patrol_dir *= -1
        else:
            self.pos_x = max(20.0, min(float(map_width - 20), self.pos_x))
            self.pos_y += dy
            self.on_one_way_platform = False
            if self.pos_y >= self.ground_y:
                self.pos_y = float(self.ground_y)
                self.velocity_y = 0.0
                self.on_ground = True
            else:
                self.on_ground = False


class Mummy(BaseEnemy):
    """
    Mummy Enemy:
    - Relatively slow, tanky, powerful melee strike with winding-up telegraph.
    - Patrols designated area, chases player on detection, strikes when in range.
    - Long attack cooldown.
    """

    def __init__(
        self,
        target_player,
        start_x=650.0,
        ground_y=GROUND_Y,
        game_map=None,
        patrol_left=None,
        patrol_right=None,
    ):
        super().__init__(
            target_player=target_player,
            start_x=start_x,
            ground_y=ground_y,
            game_map=game_map,
            patrol_left=patrol_left,
            patrol_right=patrol_right,
        )

        # Mummy Attributes (can be tuned)
        self.max_health = 50
        self.health = 50
        self.boss_health = 50
        self.move_speed = 55.0       # Slower movement speed
        self.detection_range = 260.0
        self.attack_range = 65.0     # Melee strike range
        self.attack_damage = 22      # Powerful attack damage
        self.attack_cooldown = 2.2   # Noticeable cooldown between attacks

        self.collision_rect = pygame.Rect(0, 0, 36, 68)
        self.hurtbox = pygame.Rect(0, 0, 32, 64)

        # Load Animation Frames (Mummy1..Mummy6)
        self.frames = []
        for i in range(1, 7):
            p = f"assets/mummy/Mummy{i}.png"
            if os.path.exists(p):
                img = pygame.image.load(p).convert_alpha()
                self.frames.append(img)
        if not self.frames:
            # Fallback placeholder
            surf = pygame.Surface((48, 70), pygame.SRCALPHA)
            surf.fill((160, 140, 100))
            self.frames = [surf]

        self.image = self.frames[0]
        self.rect = self.image.get_rect()
        self.sync_boxes()

        # Attack sub-phases
        self.attack_hitbox_spawned = False
        self.current_attack_hitbox = None

    def update(self, dt=1 / 60, active_hitboxes=None, vfx_group=None, map_width=3520):
        if not self.alive() or self.state == EnemyState.DEAD:
            return

        self.state_timer += dt
        if self.cooldown_timer > 0.0:
            self.cooldown_timer = max(0.0, self.cooldown_timer - dt)
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        if self.hit_invuln_timer > 0.0:
            self.hit_invuln_timer = max(0.0, self.hit_invuln_timer - dt)

        old_pos_x = self.pos_x

        has_target = bool(self.target and self.target.alive())
        player_x = self.target.pos_x if has_target else self.pos_x
        player_y = self.target.pos_y if has_target else self.pos_y
        dist_x = abs(self.pos_x - player_x)
        dist_y = abs(self.pos_y - player_y)
        dist_total = math.hypot(self.pos_x - player_x, self.pos_y - player_y)

        # State logic
        if self.state == EnemyState.HURT:
            if self.state_timer >= 0.25:
                self.change_state(EnemyState.CHASE if dist_x < self.detection_range else EnemyState.PATROL)

        elif self.state == EnemyState.PATROL:
            # Move towards patrol direction
            self.pos_x += self.patrol_dir * self.move_speed * dt
            self.flip = (self.patrol_dir < 0)

            if self.pos_x <= self.patrol_left:
                self.pos_x = self.patrol_left
                self.patrol_dir = 1
            elif self.pos_x >= self.patrol_right:
                self.pos_x = self.patrol_right
                self.patrol_dir = -1

            # Detect player
            if has_target and dist_x <= self.detection_range and dist_y <= 120.0:
                self.change_state(EnemyState.CHASE)

        elif self.state == EnemyState.CHASE:
            self.face_target()
            # If target out of range, return to patrol
            if not has_target or dist_x > (self.detection_range + 80.0) or dist_y > 200.0:
                self.change_state(EnemyState.PATROL)
            elif dist_x <= self.attack_range and dist_y <= 65.0:
                if self.cooldown_timer <= 0.0:
                    self.change_state(EnemyState.ATTACK)
                    self.attack_hitbox_spawned = False
            else:
                chase_dir = -1 if self.pos_x > player_x else 1
                self.pos_x += chase_dir * self.move_speed * dt
                self.flip = (chase_dir < 0)

        elif self.state == EnemyState.ATTACK:
            # Slow, heavy attack pattern:
            # 0.00s - 0.50s: Wind-up telegraph (flash yellow/orange, raising weapon/fists)
            # 0.50s - 0.75s: Active attack hitbox (heavy strike forward)
            # 0.75s - 1.10s: Recovery phase
            windup_end = 0.50
            active_end = 0.75
            recovery_end = 1.10

            if self.state_timer < windup_end:
                self.face_target()
                self.frame_index = 3.0  # Frame 4 (Mummy4)
            elif self.state_timer < active_end:
                self.frame_index = 4.0  # Frame 5 (Mummy5 strike)
                if not self.attack_hitbox_spawned:
                    self.attack_hitbox_spawned = True
                    hb_w, hb_h = 60, 50
                    hb_cx = int(round(self.pos_x + self.facing_dir * 38.0))
                    hb_cy = int(round(self.pos_y - 32.0))
                    hb_rect = pygame.Rect(0, 0, hb_w, hb_h)
                    hb_rect.center = (hb_cx, hb_cy)

                    hb = Hitbox(
                        owner="enemy",
                        rect=hb_rect,
                        damage=self.attack_damage,
                        knockback_x=self.facing_dir * 220.0,
                        lifetime=active_end - windup_end,
                        tag="mummy_strike",
                    )
                    hb.attacker = self
                    self.current_attack_hitbox = hb
                    if active_hitboxes is not None:
                        active_hitboxes.append(hb)

                    if vfx_group is not None:
                        slash_vfx = SlashVFX(
                            anchor_entity=self,
                            forward_offset=38.0,
                            vertical_offset=-32.0,
                            width=hb_w + 10,
                            height=hb_h + 10,
                            flip=self.flip,
                            duration=active_end - windup_end,
                            color_outer=(210, 160, 60),
                            color_inner=(255, 230, 140),
                            hitbox=hb,
                        )
                        vfx_group.add(slash_vfx)
            elif self.state_timer < recovery_end:
                self.frame_index = 5.0  # Frame 6 (Mummy6 recovery)
                if self.current_attack_hitbox:
                    self.current_attack_hitbox.destroy()
                    self.current_attack_hitbox = None
            else:
                if self.current_attack_hitbox:
                    self.current_attack_hitbox.destroy()
                    self.current_attack_hitbox = None
                self.cooldown_timer = self.attack_cooldown
                # Return to chase or patrol depending on player distance
                if has_target and dist_x <= self.detection_range and dist_y <= 120.0:
                    self.change_state(EnemyState.CHASE)
                else:
                    self.change_state(EnemyState.PATROL)

        # Physics & Map collisions
        self.resolve_map_physics(dt, old_pos_x, map_width)

        # Animation frame update for non-attack states
        if self.state in (EnemyState.PATROL, EnemyState.CHASE):
            self.frame_speed = 5.0 if self.state == EnemyState.PATROL else 7.5
            self.frame_index = (self.frame_index + self.frame_speed * dt) % len(self.frames)
        elif self.state == EnemyState.IDLE:
            self.frame_index = 0.0

        current_frame = self.frames[int(self.frame_index) % len(self.frames)]
        self.image = pygame.transform.flip(current_frame, self.flip, False).convert_alpha()

        # Visual feedback for wind-up and hit flash
        if self.state == EnemyState.ATTACK and self.state_timer < 0.50:
            pulse = int(abs(math.sin(self.state_timer * 20.0)) * 120)
            self.image = self.image.copy()
            self.image.fill((pulse, int(pulse * 0.7), 0), special_flags=pygame.BLEND_RGB_ADD)

        if self.hit_flash_timer > 0.0:
            if int(self.hit_flash_timer * 25) % 2 == 0:
                self.image = self.image.copy()
                self.image.fill((255, 50, 50), special_flags=pygame.BLEND_RGB_ADD)

        self.sync_boxes()


class Slime(BaseEnemy):
    """
    Slime Enemy:
    - Bouncy, agile, distinct jump attack with wind-up (flatten/squish), jump arc, and landing impact.
    - Moves around in the Main World.
    """

    def __init__(
        self,
        target_player,
        start_x=850.0,
        ground_y=GROUND_Y,
        game_map=None,
        patrol_left=None,
        patrol_right=None,
    ):
        super().__init__(
            target_player=target_player,
            start_x=start_x,
            ground_y=ground_y,
            game_map=game_map,
            patrol_left=patrol_left,
            patrol_right=patrol_right,
        )

        # Slime Attributes (can be tuned)
        self.max_health = 30
        self.health = 30
        self.boss_health = 30
        self.move_speed = 85.0       # Faster roaming speed
        self.detection_range = 300.0
        self.attack_range = 160.0    # Jumping attack range
        self.attack_damage = 14      # Moderate damage
        self.attack_cooldown = 2.0   # Cooldown between jumps

        self.collision_rect = pygame.Rect(0, 0, 48, 38)
        self.hurtbox = pygame.Rect(0, 0, 44, 34)

        # Load Animation Frames (slime1..slime4)
        self.frames = []
        for i in range(1, 5):
            p = f"assets/slime/slime{i}.png"
            if os.path.exists(p):
                img = pygame.image.load(p).convert_alpha()
                self.frames.append(img)
        if not self.frames:
            surf = pygame.Surface((48, 36), pygame.SRCALPHA)
            surf.fill((60, 200, 100))
            self.frames = [surf]

        self.image = self.frames[0]
        self.rect = self.image.get_rect()
        self.sync_boxes()

        # Jump attack state variables
        self.jump_dir = 1
        self.jump_speed_x = 220.0
        self.jump_attack_landed = False
        self.current_attack_hitbox = None

    def update(self, dt=1 / 60, active_hitboxes=None, vfx_group=None, map_width=3520):
        if not self.alive() or self.state == EnemyState.DEAD:
            return

        self.state_timer += dt
        if self.cooldown_timer > 0.0:
            self.cooldown_timer = max(0.0, self.cooldown_timer - dt)
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        if self.hit_invuln_timer > 0.0:
            self.hit_invuln_timer = max(0.0, self.hit_invuln_timer - dt)

        old_pos_x = self.pos_x

        has_target = bool(self.target and self.target.alive())
        player_x = self.target.pos_x if has_target else self.pos_x
        player_y = self.target.pos_y if has_target else self.pos_y
        dist_x = abs(self.pos_x - player_x)
        dist_y = abs(self.pos_y - player_y)

        # State logic
        if self.state == EnemyState.HURT:
            if self.state_timer >= 0.20:
                self.change_state(EnemyState.CHASE if dist_x < self.detection_range else EnemyState.PATROL)

        elif self.state == EnemyState.PATROL:
            self.pos_x += self.patrol_dir * self.move_speed * dt
            self.flip = (self.patrol_dir < 0)

            if self.pos_x <= self.patrol_left:
                self.pos_x = self.patrol_left
                self.patrol_dir = 1
            elif self.pos_x >= self.patrol_right:
                self.pos_x = self.patrol_right
                self.patrol_dir = -1

            if has_target and dist_x <= self.detection_range and dist_y <= 130.0:
                self.change_state(EnemyState.CHASE)

        elif self.state == EnemyState.CHASE:
            self.face_target()
            if not has_target or dist_x > (self.detection_range + 90.0) or dist_y > 220.0:
                self.change_state(EnemyState.PATROL)
            elif dist_x <= self.attack_range and dist_y <= 90.0 and self.on_ground:
                if self.cooldown_timer <= 0.0:
                    self.change_state(EnemyState.ATTACK)
                    self.jump_dir = -1 if self.pos_x > player_x else 1
                    self.flip = (self.jump_dir < 0)
                    self.jump_attack_landed = False
                    if self.current_attack_hitbox:
                        self.current_attack_hitbox.destroy()
                        self.current_attack_hitbox = None
            else:
                chase_dir = -1 if self.pos_x > player_x else 1
                self.pos_x += chase_dir * self.move_speed * dt
                self.flip = (chase_dir < 0)

        elif self.state == EnemyState.ATTACK:
            # Jumping attack with 3 clear phases:
            # Phase 1 (0.00s - 0.40s): Wind-up / Squish compression on ground
            # Phase 2 (0.40s - landing or 1.20s): Airborne leap towards player with active hitbox
            # Phase 3 (landing - +0.35s): Landing recovery / splat
            windup_duration = 0.40

            if self.state_timer < windup_duration:
                # Squish windup phase
                self.frame_index = 2.0  # slime3 (squished/compressed)
                self.face_target()
                self.jump_dir = -1 if self.pos_x > player_x else 1
                self.flip = (self.jump_dir < 0)
            elif self.state_timer >= windup_duration and not self.jump_attack_landed:
                # Airborne phase
                if self.on_ground and self.velocity_y >= 0.0 and self.state_timer < (windup_duration + 0.06):
                    # Launch jump
                    self.velocity_y = -520.0  # Upward leap
                    self.on_ground = False

                    # Active airborne hitbox
                    hb_rect = pygame.Rect(0, 0, 52, 42)
                    hb_rect.center = self.collision_rect.center
                    hb = Hitbox(
                        owner="enemy",
                        rect=hb_rect,
                        damage=self.attack_damage,
                        knockback_x=self.jump_dir * 180.0,
                        lifetime=1.0,
                        tag="slime_jump",
                    )
                    hb.attacker = self
                    self.current_attack_hitbox = hb
                    if active_hitboxes is not None:
                        active_hitboxes.append(hb)

                # Move horizontally while airborne
                self.pos_x += self.jump_dir * self.jump_speed_x * dt
                self.frame_index = 0.0  # slime1 (stretched / leaping)

                if self.current_attack_hitbox and self.current_attack_hitbox.active:
                    self.current_attack_hitbox.rect.center = self.collision_rect.center

                # Check if landed back on ground after initial launch
                if self.state_timer > (windup_duration + 0.15) and self.on_ground:
                    self.jump_attack_landed = True
                    self.landing_start_time = self.state_timer
                    if self.current_attack_hitbox:
                        self.current_attack_hitbox.destroy()
                        self.current_attack_hitbox = None
            else:
                # Landing phase
                self.frame_index = 2.0  # slime3 (compressed landing)
                if self.current_attack_hitbox:
                    self.current_attack_hitbox.destroy()
                    self.current_attack_hitbox = None

                # After 0.30s recovery on ground, return to state
                if (self.state_timer - getattr(self, "landing_start_time", self.state_timer)) >= 0.30:
                    self.cooldown_timer = self.attack_cooldown
                    if has_target and dist_x <= self.detection_range and dist_y <= 130.0:
                        self.change_state(EnemyState.CHASE)
                    else:
                        self.change_state(EnemyState.PATROL)

        # Physics & Map collisions
        self.resolve_map_physics(dt, old_pos_x, map_width)

        # Animation frames for non-attack states
        if self.state in (EnemyState.PATROL, EnemyState.CHASE):
            self.frame_speed = 6.0 if self.state == EnemyState.PATROL else 9.0
            self.frame_index = (self.frame_index + self.frame_speed * dt) % len(self.frames)
        elif self.state == EnemyState.IDLE:
            self.frame_index = 1.0

        current_frame = self.frames[int(self.frame_index) % len(self.frames)]
        self.image = pygame.transform.flip(current_frame, self.flip, False).convert_alpha()

        # Wind-up telegraph pulse & hit flash
        if self.state == EnemyState.ATTACK and self.state_timer < 0.40:
            pulse = int(abs(math.sin(self.state_timer * 22.0)) * 130)
            self.image = self.image.copy()
            self.image.fill((0, pulse, int(pulse * 0.4)), special_flags=pygame.BLEND_RGB_ADD)

        if self.hit_flash_timer > 0.0:
            if int(self.hit_flash_timer * 25) % 2 == 0:
                self.image = self.image.copy()
                self.image.fill((255, 50, 50), special_flags=pygame.BLEND_RGB_ADD)

        self.sync_boxes()
