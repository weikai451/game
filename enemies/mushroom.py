"""
小怪 Mushroom（蘑菇怪）：在出生點附近走來走去，玩家靠近就走過去，
走到面前先舉爪預警，再往前揮爪；揮完喘一下才能再攻擊。介面跟 Slimer 一樣（Main.py 不用分開處理）。

Tiled：enemies 圖層，enemy=mushroom，點（或矩形底邊中央）＝腳底。patrol_range＝左右巡邏的距離。

圖：assets/sprites/mushroom/ 裡的 4x3 格圖（原圖朝右）：
  第 1 列＝走路 4 格、第 2 列＝攻擊 4 格（舉爪、往前、揮爪、收手）、第 3 列＝死亡 4 格。
資料夾裡第一張 .png 就用，不用另外切圖。
"""
import glob
import os

import pygame

from Settings import GRAVITY, GROUND_Y
from VFX import BaseVFX, Hitbox
from difficulty import DEFAULT_DIFFICULTY, scale_hp, scale_damage

MUSHROOM_DIR = os.path.join("assets", "sprites", "mushroom")
SHEET_COLS = 4
SHEET_ROWS = 3
FOOT_LINE = 0.945               # 腳底在每格高度的哪裡（288 格裡約 y=272）
MUSHROOM_SCALE = 0.40           # 一格 288 -> 約 115，角色本身約 95 高

# 動畫（格子編號＝列*4+欄）
ANIM_WALK = (0, 1, 2, 3)
FRAME_WINDUP = 4                # 舉爪
FRAME_LUNGE = 5                 # 往前
FRAME_SWIPE = 6                 # 揮爪（判定只在這格）
FRAME_RECOVER = 7               # 收手
ANIM_DIE = ((8, 0.12), (9, 0.12), (10, 0.16), (11, 0.55))   # (格, 秒)，最後一格停久一點
DIE_FADE_TIME = 0.35

# 數值
MUSHROOM_MAX_HP = 40            # 玩家一刀約 10～12：三刀死
MUSHROOM_DAMAGE = 8
PATROL_SPEED = 55.0
CHASE_SPEED = 95.0
AGGRO_X = 260.0
AGGRO_Y = 110.0
ATTACK_RANGE = 78.0             # 離玩家這麼近就開始舉爪
WINDUP_TIME = 0.42
LUNGE_TIME = 0.08
SWIPE_TIME = 0.16
RECOVER_TIME = 0.40
ATTACK_COOLDOWN = 1.0
LUNGE_SPEED = 220.0             # 揮爪時往前踏一小步
SWIPE_W, SWIPE_H = 62, 60       # 揮爪判定框（在身體前面）
CONTACT_COOLDOWN = 0.8          # 身體撞到玩家之後多久才能再撞
BODY_DAMAGE = 4                 # 身體碰撞傷害（比揮爪低）

_FRAME_CACHE = {}


def _sheet_path():
    files = sorted(glob.glob(os.path.join(MUSHROOM_DIR, "*.png")))
    return files[0] if files else None


def _clean_cell(cell):
    """拿掉生圖留下的半透明白色殘影（腳邊那團白霧）。牙齒是不透明的，不會被拿掉。"""
    w, h = cell.get_size()
    for y in range(h):
        for x in range(w):
            r, g, b, a = cell.get_at((x, y))
            if 0 < a < 230 and min(r, g, b) > 130 and max(r, g, b) - min(r, g, b) < 30:   # 半透明的白 / 淺灰
                cell.set_at((x, y), (0, 0, 0, 0))
    return cell


def _load_frames(scale=MUSHROOM_SCALE):
    """回傳 (right, left, foot_offset)：12 格圖（朝右 / 朝左）和腳底離圖下緣的距離。"""
    key = round(float(scale), 3)
    if key in _FRAME_CACHE:
        return _FRAME_CACHE[key]
    right, left = [], []
    path = _sheet_path()
    foot_offset = 0
    if path:
        sheet = pygame.image.load(path).convert_alpha()
        cw = sheet.get_width() // SHEET_COLS
        ch = sheet.get_height() // SHEET_ROWS
        foot = int(round(ch * FOOT_LINE))
        foot_offset = int(round((ch - foot) * scale))
        for row in range(SHEET_ROWS):
            for col in range(SHEET_COLS):
                cell = sheet.subsurface((col * cw, row * ch, cw, ch))
                img = _clean_cell(pygame.transform.scale(cell, (max(1, round(cw * scale)), max(1, round(ch * scale)))))
                right.append(img)
                left.append(pygame.transform.flip(img, True, False))
    else:
        print(f"[Mushroom] {MUSHROOM_DIR} 裡找不到 .png，目前用方塊代替。")
        img = pygame.Surface((60, 96), pygame.SRCALPHA)
        pygame.draw.ellipse(img, (110, 20, 35), (0, 0, 60, 34))
        pygame.draw.rect(img, (190, 175, 145), (14, 28, 32, 68))
        right = [img] * 12
        left = [pygame.transform.flip(img, True, False)] * 12
    _FRAME_CACHE[key] = (right, left, foot_offset)
    return _FRAME_CACHE[key]


def _place(img, x, foot_y, foot_offset):
    """圖的位置：格子中央對準 x，腳底那條線對準 foot_y。"""
    r = img.get_rect()
    r.midbottom = (int(round(x)), int(round(foot_y)) + foot_offset)
    return r


class MushroomDeathVFX(BaseVFX):
    """蘑菇怪死掉：播第 3 列（倒下、帽子掉下來），最後淡出。"""

    def __init__(self, x, foot_y, facing_right=True):
        super().__init__(x, foot_y, duration=99.0)
        right, left, self.foot_offset = _load_frames()
        self.frames = right if facing_right else left
        self.total = sum(t for _, t in ANIM_DIE) + DIE_FADE_TIME

    def update(self, dt=1 / 60):
        self.elapsed += dt
        if self.elapsed >= self.total:
            self.destroy()

    def draw(self, screen, camera_x=0, camera_y=0):
        t = self.elapsed
        idx = ANIM_DIE[-1][0]
        for i, sec in ANIM_DIE:
            if t < sec:
                idx = i
                break
            t -= sec
        img = self.frames[idx]
        left = self.total - self.elapsed
        if left < DIE_FADE_TIME:
            img = img.copy()
            img.set_alpha(int(255 * max(0.0, left / DIE_FADE_TIME)))
        screen.blit(img, _place(img, self.pos_x - camera_x, self.pos_y - camera_y, self.foot_offset))


class Mushroom(pygame.sprite.Sprite):
    STATE_PATROL = "PATROL"
    STATE_CHASE = "CHASE"
    STATE_WINDUP = "WINDUP"
    STATE_LUNGE = "LUNGE"
    STATE_SWIPE = "SWIPE"
    STATE_RECOVER = "RECOVER"
    STATE_STUNNED = "STUNNED"

    def __init__(self, target_player, start_x=560, ground_y=GROUND_Y, game_map=None,
                 patrol_range=110.0, max_hp=MUSHROOM_MAX_HP, attack_damage=MUSHROOM_DAMAGE,
                 difficulty_id=DEFAULT_DIFFICULTY):
        super().__init__()
        self.target = target_player
        self.game_map = game_map
        self.difficulty_id = difficulty_id
        self.spawn_x = float(start_x)
        self.spawn_y = float(ground_y)
        self.spawn_pos = (self.spawn_x, self.spawn_y)
        self.patrol_range = float(patrol_range)
        self.max_hp = scale_hp(max_hp, difficulty_id)
        self.hp = float(self.max_hp)
        self.is_dead = False
        self.attack_damage = scale_damage(attack_damage, difficulty_id)
        self.body_damage = scale_damage(BODY_DAMAGE, difficulty_id)

        self.pos_x = float(start_x)
        self.pos_y = float(ground_y)
        self.ground_y = float(ground_y)
        self.velocity_y = 0.0
        self.knockback_vx = 0.0
        self.on_ground = False
        self.on_one_way_platform = False
        self.facing_dir = -1

        self.state = self.STATE_PATROL
        self.state_timer = 0.0
        self.stun_timer = 0.0
        self.attack_cooldown = 0.0
        self.contact_cooldown = 0.0
        self.hit_flash_timer = 0.0
        self.hit_invuln_timer = 0.0

        self.right_frames, self.left_frames, self.foot_offset = _load_frames()
        self.anim_t = 0.0
        self._frame_idx = 0
        self.image = self.right_frames[0]

        self.collision_rect = pygame.Rect(0, 0, 40, 84)
        self.hurtbox = pygame.Rect(0, 0, 48, 88)
        self.hitbox = self.hurtbox
        self.rect = self.image.get_rect()
        self.contact_hitbox = None      # 身體碰撞
        self.swipe_hitbox = None        # 揮爪
        self._last_vfx_group = None
        self.sync_boxes()

    @property
    def flip(self):
        return self.facing_dir < 0

    @property
    def attacking(self):
        return self.state in (self.STATE_WINDUP, self.STATE_LUNGE, self.STATE_SWIPE, self.STATE_RECOVER)

    # ------------------------------------------------------------------
    # 判定框
    # ------------------------------------------------------------------
    def sync_boxes(self):
        ax, ay = int(round(self.pos_x)), int(round(self.pos_y))
        self.collision_rect.midbottom = (ax, ay)
        self.hurtbox.midbottom = (ax, ay)
        self.hitbox = self.hurtbox
        self.rect = _place(self.image, ax, ay, self.foot_offset)
        if self.contact_hitbox is not None and self.contact_hitbox.active:
            self.contact_hitbox.rect.midbottom = (ax, ay)
            self.contact_hitbox.knockback_x = self.facing_dir * 180.0
        if self.swipe_hitbox is not None and self.swipe_hitbox.active:
            self.swipe_hitbox.rect.midbottom = (ax + self.facing_dir * (20 + SWIPE_W // 2), ay - 6)

    def _clear_contact_hitbox(self):
        for name in ("contact_hitbox", "swipe_hitbox"):
            hb = getattr(self, name)
            if hb is not None:
                hb.destroy()
                setattr(self, name, None)

    def _make_hitbox(self, rect, damage, tag):
        hb = Hitbox(owner="enemy", rect=rect, damage=damage,
                    knockback_x=self.facing_dir * 260.0, lifetime=None, tag=tag)
        hb.source_entity = self
        return hb

    def _update_hitboxes(self):
        ax, ay = int(round(self.pos_x)), int(round(self.pos_y))
        # 揮爪：只有 SWIPE 那一下
        if self.state == self.STATE_SWIPE and self.hp > 0:
            if self.swipe_hitbox is None:
                r = pygame.Rect(0, 0, SWIPE_W, SWIPE_H)
                r.midbottom = (ax + self.facing_dir * (20 + SWIPE_W // 2), ay - 6)
                self.swipe_hitbox = self._make_hitbox(r, self.attack_damage, "mushroom_swipe")
        elif self.swipe_hitbox is not None:
            self.swipe_hitbox.destroy()
            self.swipe_hitbox = None
        # 身體碰撞：被打暈、冷卻中就沒有
        if self.state == self.STATE_STUNNED or self.contact_cooldown > 0 or self.hp <= 0:
            if self.contact_hitbox is not None:
                self.contact_hitbox.destroy()
                self.contact_hitbox = None
            return
        if self.contact_hitbox is not None and self.contact_hitbox.active:
            if self.target is not None and self.target in self.contact_hitbox.hit_targets:
                self.contact_hitbox.destroy()
                self.contact_hitbox = None
                self.contact_cooldown = CONTACT_COOLDOWN
            return
        r = pygame.Rect(0, 0, 38, 70)
        r.midbottom = (ax, ay)
        self.contact_hitbox = self._make_hitbox(r, self.body_damage, "mushroom_body")

    def get_active_hitboxes(self):
        if not self.alive():
            return []
        return [hb for hb in (self.swipe_hitbox, self.contact_hitbox) if hb is not None and hb.active]

    # ------------------------------------------------------------------
    # 被打
    # ------------------------------------------------------------------
    def take_damage(self, damage=12, vfx_group=None, ignore_invuln=False):
        if (not ignore_invuln and self.hit_invuln_timer > 0.0) or self.hp <= 0 or self.is_dead:
            return
        self.hp = max(0.0, round(self.hp - max(1.0, float(damage)), 2))
        self.hit_flash_timer = 0.20
        if not ignore_invuln:
            self.hit_invuln_timer = 0.16
        if vfx_group is None:
            vfx_group = self._last_vfx_group
        from audio_manager import get_audio

        if self.hp <= 0.0:
            self.is_dead = True
            self._clear_contact_hitbox()
            get_audio().play_sfx("slime_death")
            if vfx_group is not None:
                vfx_group.add(MushroomDeathVFX(self.pos_x, self.pos_y, self.facing_dir > 0))
            self.kill()
            return
        if not ignore_invuln:
            get_audio().play_sfx("slime_hit")
            # 舉爪中被打不會中斷（要玩家躲或格擋）；其他時候小退一下
            if self.state in (self.STATE_WINDUP, self.STATE_LUNGE, self.STATE_SWIPE):
                return
            self._stun(0.18, 90.0)

    def be_attacked(self, damage=12, vfx_group=None, ignore_invuln=False):
        self.take_damage(damage, vfx_group=vfx_group, ignore_invuln=ignore_invuln)

    def on_parried(self):
        """完美格擋：揮爪被彈開，暈比較久。"""
        self._stun(0.8, 200.0)
        self.attack_cooldown = max(self.attack_cooldown, ATTACK_COOLDOWN)
        self.hit_flash_timer = 0.25

    def _stun(self, seconds, push):
        self._clear_contact_hitbox()
        self.state = self.STATE_STUNNED
        self.stun_timer = max(self.stun_timer, seconds)
        if self.target is not None:
            self.knockback_vx = (1 if self.pos_x >= self.target.pos_x else -1) * push

    def reset(self):
        self._clear_contact_hitbox()
        self.hp = float(self.max_hp)
        self.is_dead = False
        self.pos_x, self.pos_y = self.spawn_x, self.spawn_y
        self.velocity_y = 0.0
        self.knockback_vx = 0.0
        self.on_ground = False
        self.facing_dir = -1
        self.state = self.STATE_PATROL
        self.state_timer = self.stun_timer = self.attack_cooldown = self.contact_cooldown = 0.0
        self.hit_flash_timer = self.hit_invuln_timer = 0.0
        self.anim_t = 0.0
        self.image = self.left_frames[0]
        self.sync_boxes()

    # ------------------------------------------------------------------
    # 移動 / AI
    # ------------------------------------------------------------------
    def _has_floor_ahead(self, direction):
        if self.game_map is None:
            return True
        if hasattr(self.game_map, "has_ground_ahead"):
            return self.game_map.has_ground_ahead(self.collision_rect, direction)
        probe = pygame.Rect(int(round(self.pos_x + direction * 28)) - 4, int(round(self.pos_y)) + 2, 8, 18)
        return any(probe.colliderect(r) for group in ("collisions", "platforms")
                   for r in getattr(self.game_map, group, ()))

    def _set_state(self, state):
        self.state = state
        self.state_timer = 0.0

    def _ai(self, dt):
        """回傳這一幀要走的 dx。"""
        self.state_timer += dt
        if self.state == self.STATE_STUNNED:
            self.stun_timer -= dt
            dx = self.knockback_vx * dt
            self.knockback_vx *= max(0.0, 1.0 - 7.5 * dt)
            if self.stun_timer <= 0:
                self.knockback_vx = 0.0
                self._set_state(self.STATE_PATROL)
            return dx
        if self.state == self.STATE_WINDUP:
            if self.state_timer >= WINDUP_TIME:
                self._set_state(self.STATE_LUNGE)
            return 0.0
        if self.state == self.STATE_LUNGE:
            if self.state_timer >= LUNGE_TIME:
                self._set_state(self.STATE_SWIPE)
                from audio_manager import get_audio
                get_audio().play_sfx("slash")
            return self.facing_dir * LUNGE_SPEED * dt if self._has_floor_ahead(self.facing_dir) else 0.0
        if self.state == self.STATE_SWIPE:
            if self.state_timer >= SWIPE_TIME:
                self._set_state(self.STATE_RECOVER)
            return self.facing_dir * LUNGE_SPEED * 0.5 * dt if self._has_floor_ahead(self.facing_dir) else 0.0
        if self.state == self.STATE_RECOVER:
            if self.state_timer >= RECOVER_TIME:
                self.attack_cooldown = ATTACK_COOLDOWN
                self._set_state(self.STATE_CHASE)
            return 0.0

        # 巡邏 / 追
        t = self.target
        if t is not None and t.alive():
            ddx = t.pos_x - self.pos_x
            if abs(ddx) <= AGGRO_X and abs(t.pos_y - self.pos_y) <= AGGRO_Y:
                self.state = self.STATE_CHASE
                if abs(ddx) > 6:
                    self.facing_dir = 1 if ddx > 0 else -1
                if abs(ddx) <= ATTACK_RANGE and self.attack_cooldown <= 0 and self.on_ground:
                    self._set_state(self.STATE_WINDUP)
                    return 0.0
                if abs(ddx) <= ATTACK_RANGE * 0.6 or not self._has_floor_ahead(self.facing_dir):
                    return 0.0      # 已經貼著了，或前面是懸崖：站著等
                return self.facing_dir * CHASE_SPEED * dt
        self.state = self.STATE_PATROL
        if self.pos_x <= self.spawn_x - self.patrol_range:
            self.facing_dir = 1
        elif self.pos_x >= self.spawn_x + self.patrol_range:
            self.facing_dir = -1
        elif self.on_ground and not self._has_floor_ahead(self.facing_dir):
            self.facing_dir *= -1
        return self.facing_dir * PATROL_SPEED * dt

    def _pick_frame(self, dt, moving):
        if self.state == self.STATE_WINDUP:
            return FRAME_WINDUP
        if self.state == self.STATE_LUNGE:
            return FRAME_LUNGE
        if self.state == self.STATE_SWIPE:
            return FRAME_SWIPE
        if self.state == self.STATE_RECOVER:
            return FRAME_RECOVER
        if self.state == self.STATE_STUNNED:
            return FRAME_RECOVER
        if moving:
            fps = 8.0 if self.state == self.STATE_CHASE else 6.0
            self.anim_t = (self.anim_t + fps * dt) % len(ANIM_WALK)
        return ANIM_WALK[int(self.anim_t)]

    def update(self, dt=1 / 60, vfx_group=None, map_width=3520, raw_dt=None):
        if self.is_dead or self.hp <= 0.0:
            self._clear_contact_hitbox()
            self.kill()
            return
        dt = max(0.0, min(float(dt), 0.05))
        inv_dt = max(0.0, min(float(raw_dt if raw_dt is not None else dt), 0.05))
        if vfx_group is not None:
            self._last_vfx_group = vfx_group
        self.hit_flash_timer = max(0.0, self.hit_flash_timer - inv_dt)
        self.hit_invuln_timer = max(0.0, self.hit_invuln_timer - inv_dt)
        self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
        self.contact_cooldown = max(0.0, self.contact_cooldown - dt)

        move_dx = self._ai(dt)

        self.velocity_y = min(self.velocity_y + GRAVITY * dt, 950.0)
        dy = self.velocity_y * dt
        has_geometry = bool(self.game_map and (getattr(self.game_map, "collisions", None)
                                               or getattr(self.game_map, "platforms", None)))
        if has_geometry:
            self.collision_rect.midbottom = (int(round(self.pos_x)), int(round(self.pos_y)))
            old_x = self.collision_rect.centerx
            on_ground_now, hit_ceiling = self.game_map.move_with_collisions(
                self.collision_rect, move_dx, dy, drop_through=False)
            self.on_one_way_platform = bool(getattr(self.game_map, "last_on_one_way", False))
            self.collision_rect.left = max(32, self.collision_rect.left)
            self.collision_rect.right = min(map_width - 32, self.collision_rect.right)
            self.pos_x = float(self.collision_rect.centerx)
            self.pos_y = float(self.collision_rect.bottom)
            if on_ground_now and self.velocity_y >= 0:
                self.velocity_y = 0.0
                self.on_ground = True
                self.ground_y = self.pos_y
            else:
                self.on_ground = on_ground_now
                if hit_ceiling and self.velocity_y < 0:
                    self.velocity_y = 0.0
            if (self.state == self.STATE_PATROL and abs(move_dx) > 0.5
                    and abs(self.pos_x - old_x) < abs(move_dx) * 0.25):
                self.facing_dir *= -1       # 撞牆就回頭
        else:
            self.pos_x = max(32.0, min(float(map_width - 32), self.pos_x + move_dx))
            self.pos_y += dy
            if self.pos_y >= self.ground_y:
                self.pos_y = float(self.ground_y)
                self.velocity_y = 0.0
                self.on_ground = True
            else:
                self.on_ground = False

        raw_idx = self._pick_frame(dt, abs(move_dx) > 0.01)
        frames = self.right_frames if self.facing_dir > 0 else self.left_frames
        self._frame_idx = max(0, min(len(frames) - 1, int(raw_idx)))
        img = frames[self._frame_idx]
        if self.hit_flash_timer > 0:
            img = img.copy()
            img.fill((255, 100, 100), special_flags=pygame.BLEND_RGB_ADD)
        elif self.state == self.STATE_WINDUP and int(self.state_timer * 14) % 2 == 0:
            img = img.copy()                # 舉爪預警：閃紅
            img.fill((90, 0, 0), special_flags=pygame.BLEND_RGB_ADD)
        self.image = img

        self._update_hitboxes()
        self.sync_boxes()

    def draw_hp_bar(self, surface, camera_x=0, camera_y=0):
        if not self.alive() or self.hp >= self.max_hp:
            return
        bar_w, bar_h = 42, 5
        sx = int(round(self.pos_x - camera_x)) - bar_w // 2
        sy = int(round(self.hurtbox.top - camera_y)) - 12
        ratio = max(0.0, min(1.0, self.hp / max(1, self.max_hp)))
        pygame.draw.rect(surface, (20, 20, 28), (sx - 1, sy - 1, bar_w + 2, bar_h + 2))
        pygame.draw.rect(surface, (75, 25, 35), (sx, sy, bar_w, bar_h))
        if ratio > 0:
            pygame.draw.rect(surface, (85, 235, 110), (sx, sy, max(1, int(bar_w * ratio)), bar_h))
