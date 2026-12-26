"""
小怪 Bat：在出生點附近盤旋（上下飄、左右巡邏），玩家靠近時先停住紅眼預警，
再朝玩家俯衝，衝完飛回原位。介面跟 Slimer 一樣（Main.py 不用分開處理）。

Tiled：enemies 圖層，enemy=bat，點＝蝙蝠盤旋時的身體中心（不是腳底，放在空中）。
patrol_range＝左右盤旋的距離。

圖：assets/sprites/bat/bat_frames.png（12 格，原圖朝右）、bat_die_frames.png（6 格死亡動畫），
都由 tools/make_bat_sheet.py 產生。眼睛會發光：每格自動找紅色瞳孔，畫在黑暗之上。
"""
import math
import os
import random

import pygame

from VFX import BaseVFX, Hitbox
from difficulty import DEFAULT_DIFFICULTY, scale_hp, scale_damage

BAT_SHEET_PATH = os.path.join("assets", "sprites", "bat", "bat_frames.png")
BAT_DIE_SHEET_PATH = os.path.join("assets", "sprites", "bat", "bat_die_frames.png")
BAT_FRAME_COUNT = 12
BAT_DIE_FRAME_COUNT = 6
BAT_SCALE = 0.42                 # 原圖一格約 187x141，縮成約 78x59

# 眼睛發光
EYE_RADIUS = 9                   # 紅色瞳孔周圍多遠內的白 / 紅像素算眼睛（縮放後 px）
EYE_GLOW_COLOR = (150, 20, 30)   # 光暈顏色（疊加）
EYE_GLOW_RADIUS = 16             # 平常的光暈半徑
EYE_GLOW_WINDUP_RADIUS = 28      # 紅眼預警時的光暈半徑

# 死亡動畫：前 3 格往下掉，落地後播後 3 格
DIE_FALL_FRAMES = (0, 1, 2)
DIE_GROUND_FRAMES = ((3, 0.28), (4, 0.14), (5, 0.30))   # (格, 秒)
DIE_FALL_FRAME_TIME = 0.09
DIE_GRAVITY = 1500.0
DIE_MAX_FALL_TIME = 1.5          # 下面一直沒有地板（例如掉進坑）就直接播完
DIE_FADE_TIME = 0.25             # 最後一格淡出

# 每個動作用哪幾格（0 開始數，對照 bat_frames.png）
ANIM_FLY = (0, 1, 10, 11)
ANIM_WINDUP = (9, 6)             # 紅眼那格閃爍
ANIM_DIVE = (2, 8)
ANIM_HURT = (7,)

# ---- 可調參數 ----
BAT_MAX_HP = 16                  # 玩家一刀約 10～12：兩刀死
BAT_DAMAGE = 6
BAT_HOVER_SPEED = 70.0           # 左右盤旋速度 (px/s)
BAT_BOB_HEIGHT = 10.0            # 上下飄動幅度 (px)
BAT_AGGRO_X = 320.0              # 玩家在左右這個距離內……
BAT_AGGRO_ABOVE = 80.0           # ……而且比蝙蝠高不超過這麼多……
BAT_AGGRO_BELOW = 360.0          # ……比蝙蝠低不超過這麼多，就會俯衝
BAT_WINDUP_TIME = 0.45           # 紅眼預警時間
BAT_DIVE_SPEED = 460.0
BAT_DIVE_MAX_TIME = 0.9
BAT_DIVE_OVERSHOOT = 60.0        # 衝過玩家位置再多衝一點
BAT_RETURN_SPEED = 180.0
BAT_DIVE_COOLDOWN = 1.6
BAT_CONTACT_COOLDOWN = 0.65      # 撞到玩家之後多久才能再撞

_BAT_FRAME_CACHE = {}
_BAT_EYE_CACHE = {}
_BAT_DIE_CACHE = {}
_EYE_GLOW_BASE = None
_EYE_GLOW_SIZES = {}


def _find_eye(frame):
    """找紅色瞳孔：回傳 (只有眼睛像素的圖, 眼睛中心)；找不到回傳 (None, None)。"""
    w, h = frame.get_size()
    red = []
    for y in range(h):
        for x in range(w):
            c = frame.get_at((x, y))
            if c.a >= 200 and c.r > 160 and c.g < 100 and c.b < 100:
                red.append((x, y))
    if not red:
        return None, None
    cx = sum(p[0] for p in red) / len(red)
    cy = sum(p[1] for p in red) / len(red)
    eye = pygame.Surface((w, h), pygame.SRCALPHA)
    eye.fill((0, 0, 0, 0))
    r2 = EYE_RADIUS * EYE_RADIUS
    for y in range(max(0, int(cy) - EYE_RADIUS), min(h, int(cy) + EYE_RADIUS + 1)):
        for x in range(max(0, int(cx) - EYE_RADIUS), min(w, int(cx) + EYE_RADIUS + 1)):
            if (x - cx) ** 2 + (y - cy) ** 2 > r2:
                continue
            c = frame.get_at((x, y))
            if c.a < 200:
                continue
            is_white = c.r > 200 and c.g > 200 and c.b > 200
            is_red = c.r > 160 and c.g < 100 and c.b < 100
            if is_white or is_red:
                eye.set_at((x, y), (c.r, c.g, c.b, 255))
    return eye, (int(round(cx)), int(round(cy)))


def _load_eye_data(right_frames):
    """每格的 (眼睛圖, 中心)：(朝右清單, 朝左清單)。"""
    key = id(right_frames[0]) if right_frames else 0
    if key in _BAT_EYE_CACHE:
        return _BAT_EYE_CACHE[key]
    right, left = [], []
    for f in right_frames:
        eye, center = _find_eye(f)
        right.append((eye, center))
        if eye is None:
            left.append((None, None))
        else:
            left.append((pygame.transform.flip(eye, True, False), (f.get_width() - 1 - center[0], center[1])))
    _BAT_EYE_CACHE[key] = (right, left)
    return right, left


def _eye_glow(radius):
    """紅色光暈（BLEND_RGB_ADD 用），中心最亮往外淡掉。"""
    global _EYE_GLOW_BASE
    if _EYE_GLOW_BASE is None:
        r = 48
        s = pygame.Surface((r * 2, r * 2))
        s.fill((0, 0, 0))
        for rr in range(r, 0, -1):
            k = (1.0 - rr / r) ** 2
            pygame.draw.circle(s, tuple(int(c * k) for c in EYE_GLOW_COLOR), (r, r), rr)
        _EYE_GLOW_BASE = s
    d = max(2, int(radius * 2) // 2 * 2)
    s = _EYE_GLOW_SIZES.get(d)
    if s is None:
        s = _EYE_GLOW_SIZES[d] = pygame.transform.scale(_EYE_GLOW_BASE, (d, d))
    return s


def _load_die_frames(scale=BAT_SCALE):
    """死亡動畫 (朝右, 朝左)；沒有圖時回傳 ([], [])，改用舊的爆炸特效。"""
    key = round(float(scale), 3)
    if key in _BAT_DIE_CACHE:
        return _BAT_DIE_CACHE[key]
    right, left = [], []
    if os.path.exists(BAT_DIE_SHEET_PATH):
        sheet = pygame.image.load(BAT_DIE_SHEET_PATH).convert_alpha()
        sw, sh = sheet.get_size()
        fw = sw // BAT_DIE_FRAME_COUNT
        for i in range(BAT_DIE_FRAME_COUNT):
            raw = sheet.subsurface(pygame.Rect(i * fw, 0, fw, sh))
            img = pygame.transform.scale(raw, (max(1, round(fw * scale)), max(1, round(sh * scale))))
            right.append(img)
            left.append(pygame.transform.flip(img, True, False))
    else:
        print(f"[Bat] 找不到 {BAT_DIE_SHEET_PATH}，請執行 python tools/make_bat_sheet.py。目前用史萊姆的爆炸特效。")
    _BAT_DIE_CACHE[key] = (right, left)
    return right, left


class BatDeathVFX(BaseVFX):
    """蝙蝠死掉：先往下掉（播前 3 格），落到地板後播後 3 格，最後淡出。"""

    def __init__(self, x, center_y, floor_y, facing_right=True):
        super().__init__(x, center_y, duration=99.0)
        right, left = _load_die_frames()
        self.frames = right if facing_right else left
        h = self.frames[0].get_height() if self.frames else 40
        self.bottom = float(center_y) + h / 2       # 圖的底邊（落地後＝地板）
        self.floor_y = float(floor_y)
        self.vy = -90.0                              # 被打中先往上彈一下
        self.landed = False
        self.ground_t = 0.0
        self.total_ground = sum(t for _, t in DIE_GROUND_FRAMES)

    def update(self, dt=1 / 60):
        self.elapsed += dt
        if not self.landed:
            self.vy += DIE_GRAVITY * dt
            self.bottom += self.vy * dt
            if self.bottom >= self.floor_y or self.elapsed >= DIE_MAX_FALL_TIME:
                self.bottom = min(self.bottom, self.floor_y)
                self.landed = True
        else:
            self.ground_t += dt
            if self.ground_t >= self.total_ground:
                self.destroy()

    def _frame(self):
        if not self.landed:
            i = min(len(DIE_FALL_FRAMES) - 1, int(self.elapsed / DIE_FALL_FRAME_TIME))
            return DIE_FALL_FRAMES[i], 255
        t = self.ground_t
        for idx, sec in DIE_GROUND_FRAMES:
            if t < sec:
                break
            t -= sec
        alpha = 255
        left = self.total_ground - self.ground_t
        if left < DIE_FADE_TIME:
            alpha = int(255 * max(0.0, left / DIE_FADE_TIME))
        return idx, alpha

    def draw(self, screen, camera_x=0, camera_y=0):
        if not self.frames:
            return
        idx, alpha = self._frame()
        img = self.frames[min(idx, len(self.frames) - 1)]
        if alpha < 255:
            img = img.copy()
            img.set_alpha(alpha)
        r = img.get_rect(midbottom=(int(round(self.pos_x - camera_x)), int(round(self.bottom - camera_y))))
        screen.blit(img, r)


def _load_bat_frames(scale=BAT_SCALE):
    """回傳 (朝右的格子, 朝左的格子)。圖不存在時用簡單畫的蝙蝠代替。"""
    key = round(float(scale), 3)
    if key in _BAT_FRAME_CACHE:
        return _BAT_FRAME_CACHE[key]
    right, left = [], []
    if os.path.exists(BAT_SHEET_PATH):
        sheet = pygame.image.load(BAT_SHEET_PATH).convert_alpha()
        sw, sh = sheet.get_size()
        fw = sw // BAT_FRAME_COUNT
        for i in range(BAT_FRAME_COUNT):
            raw = sheet.subsurface(pygame.Rect(i * fw, 0, fw, sh))
            img = pygame.transform.scale(raw, (max(1, round(fw * scale)), max(1, round(sh * scale))))
            right.append(img)
            left.append(pygame.transform.flip(img, True, False))
    else:
        print(f"[Bat] 找不到 {BAT_SHEET_PATH}，請執行 python tools/make_bat_sheet.py。目前用簡單圖形代替。")
        img = pygame.Surface((64, 40), pygame.SRCALPHA)
        pygame.draw.polygon(img, (110, 72, 40), [(0, 6), (24, 18), (32, 30), (40, 18), (64, 6), (44, 34), (20, 34)])
        pygame.draw.circle(img, (240, 240, 240), (36, 22), 6)
        pygame.draw.circle(img, (220, 30, 40), (37, 22), 2)
        right = [img] * BAT_FRAME_COUNT
        left = [pygame.transform.flip(img, True, False)] * BAT_FRAME_COUNT
    _BAT_FRAME_CACHE[key] = (right, left)
    return right, left


class Bat(pygame.sprite.Sprite):
    STATE_HOVER = "HOVER"
    STATE_WINDUP = "WINDUP"
    STATE_DIVE = "DIVE"
    STATE_RETURN = "RETURN"
    STATE_STUNNED = "STUNNED"

    def __init__(
        self,
        target_player,
        start_x=560,
        ground_y=400,
        game_map=None,
        patrol_range=90.0,
        max_hp=BAT_MAX_HP,
        attack_damage=BAT_DAMAGE,
        difficulty_id=DEFAULT_DIFFICULTY,
    ):
        super().__init__()
        self.target = target_player
        self.game_map = game_map
        self.difficulty_id = difficulty_id
        # ground_y 對蝙蝠來說是盤旋高度（身體中心），沿用同一個參數名，Main.py 不用分開處理
        self.spawn_x = float(start_x)
        self.spawn_y = float(ground_y)
        self.spawn_pos = (self.spawn_x, self.spawn_y)
        self.patrol_range = max(0.0, float(patrol_range))

        self.max_hp = scale_hp(max_hp, difficulty_id)
        self.hp = float(self.max_hp)
        self.is_dead = False
        self.attack_damage = scale_damage(attack_damage, difficulty_id)

        self.right_frames, self.left_frames = _load_bat_frames()
        self.eyes_right, self.eyes_left = _load_eye_data(self.right_frames)
        self._frame_idx = 0
        self.image = self.right_frames[0]
        self.collision_rect = pygame.Rect(0, 0, 40, 30)
        self.hurtbox = pygame.Rect(0, 0, 48, 36)
        self.hitbox = self.hurtbox
        self.rect = self.image.get_rect()
        self.contact_hitbox = None
        self._last_vfx_group = None
        self.reset()

    # ------------------------------------------------------------------
    @property
    def flip(self):
        return self.facing_dir < 0

    @property
    def pos_y(self):
        """跟其他小怪一樣，pos_y 是「腳底」（身體下緣），金幣、debug 會用到。"""
        return self.cy + self.hurtbox.height / 2

    def reset(self):
        self._clear_contact_hitbox()
        self.hp = float(self.max_hp)
        self.is_dead = False
        self.pos_x = self.spawn_x
        self.cy = self.spawn_y            # 身體中心 y
        self.home_x = self.spawn_x
        self.facing_dir = 1
        self.state = self.STATE_HOVER
        self.state_timer = 0.0
        self.dive_cooldown = 0.8
        self.attack_cooldown = 0.0
        self.stun_timer = 0.0
        self.knock_vx = 0.0
        self.knock_vy = 0.0
        self.dive_vx = 0.0
        self.dive_vy = 0.0
        self.hit_flash_timer = 0.0
        self.hit_invuln_timer = 0.0
        self.bob_t = random.uniform(0.0, math.tau)
        self.anim_t = 0.0
        self.sync_boxes()

    def sync_boxes(self):
        ax, ay = int(round(self.pos_x)), int(round(self.cy))
        self.collision_rect.center = (ax, ay)
        self.hurtbox.center = (ax, ay)
        self.hitbox = self.hurtbox
        self.rect = self.image.get_rect(center=(ax, ay))
        if self.contact_hitbox is not None and self.contact_hitbox.active:
            self.contact_hitbox.rect.center = (ax, ay)
            self.contact_hitbox.knockback_x = self.facing_dir * 200.0

    # ------------------------------------------------------------------
    # 攻擊判定（跟 Slimer 一樣：碰到就扣血，打中 / 被擋之後冷卻一下）
    # ------------------------------------------------------------------
    def _clear_contact_hitbox(self):
        if self.contact_hitbox is not None:
            self.contact_hitbox.destroy()
            self.contact_hitbox = None

    def _ensure_contact_hitbox(self):
        if self.state in (self.STATE_STUNNED, self.STATE_WINDUP) or self.attack_cooldown > 0.0 or self.hp <= 0:
            self._clear_contact_hitbox()
            return
        if self.contact_hitbox is not None and self.contact_hitbox.active:
            if self.target is not None and self.target in self.contact_hitbox.hit_targets:
                self._clear_contact_hitbox()
                self.attack_cooldown = BAT_CONTACT_COOLDOWN
                if self.state == self.STATE_DIVE:      # 撞到就收手飛回去
                    self._start_return()
            return
        hb_rect = pygame.Rect(0, 0, 44, 34)
        hb_rect.center = (int(round(self.pos_x)), int(round(self.cy)))
        hb = Hitbox(
            owner="enemy",
            rect=hb_rect,
            damage=self.attack_damage,
            knockback_x=self.facing_dir * 200.0,
            lifetime=None,
            tag="bat_dive",
        )
        hb.source_entity = self
        self.contact_hitbox = hb

    def get_active_hitboxes(self):
        if self.alive() and self.contact_hitbox is not None and self.contact_hitbox.active:
            return [self.contact_hitbox]
        return []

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
                if _load_die_frames()[0]:
                    vfx_group.add(BatDeathVFX(self.pos_x, self.cy, self._floor_below(), self.facing_dir > 0))
                else:
                    from VFX import SlimerDeathVFX
                    vfx_group.add(SlimerDeathVFX(self.hurtbox.centerx, self.hurtbox.centery, duration=0.46, scale=1.2))
            self.kill()
            return
        if not ignore_invuln:
            get_audio().play_sfx("slime_hit")
            self._stun(0.30, 160.0)

    def _floor_below(self):
        """正下方地板（含單向平台）的 y；找不到就回傳很下面，死亡動畫會自己播完。"""
        fallback = self.cy + 2000.0
        if self.game_map is None:
            return fallback
        left = self.pos_x - self.collision_rect.width / 2
        right = self.pos_x + self.collision_rect.width / 2
        bottom = self.cy + self.collision_rect.height / 2
        best = None
        for group in ("collisions", "platforms"):
            for r in getattr(self.game_map, group, ()) or ():
                if r.right > left and r.left < right and r.top >= bottom - 4:
                    if best is None or r.top < best:
                        best = r.top
        return float(best) if best is not None else fallback

    def draw_glow(self, surface, camera_x=0, camera_y=0):
        """發光的眼睛：在黑暗（地下室 / 二樓）之後畫，所以暗處也看得到。"""
        if not self.alive():
            return
        eyes = self.eyes_right if self.facing_dir > 0 else self.eyes_left
        eye, center = eyes[self._frame_idx] if self._frame_idx < len(eyes) else (None, None)
        if eye is None:
            return
        ox = self.rect.x - camera_x
        oy = self.rect.y - camera_y
        windup = self.state == self.STATE_WINDUP
        radius = EYE_GLOW_WINDUP_RADIUS if windup else EYE_GLOW_RADIUS
        radius *= 1.0 + 0.12 * math.sin(self.bob_t * 4.0)
        glow = _eye_glow(radius)
        gx, gy = ox + center[0], oy + center[1]
        surface.blit(glow, (gx - glow.get_width() // 2, gy - glow.get_height() // 2),
                     special_flags=pygame.BLEND_RGB_ADD)
        surface.blit(eye, (ox, oy))

    def be_attacked(self, damage=12, vfx_group=None, ignore_invuln=False):
        self.take_damage(damage, vfx_group=vfx_group, ignore_invuln=ignore_invuln)

    def on_parried(self):
        """完美格擋：被彈開、暈比較久。"""
        self.hit_flash_timer = 0.25
        self.attack_cooldown = 0.95
        self._stun(0.70, 280.0)

    def _stun(self, seconds, push):
        self._clear_contact_hitbox()
        self.state = self.STATE_STUNNED
        self.stun_timer = max(self.stun_timer, seconds)
        push_dir = 1
        if self.target is not None:
            push_dir = 1 if self.pos_x >= self.target.pos_x else -1
        self.knock_vx = push_dir * push
        self.knock_vy = -push * 0.4

    # ------------------------------------------------------------------
    # 狀態
    # ------------------------------------------------------------------
    def _player_in_aggro(self):
        t = self.target
        if t is None or not t.alive():
            return False
        dx = t.pos_x - self.pos_x
        dy = t.hurtbox.centery - self.cy          # 正數＝玩家在下面
        return abs(dx) <= BAT_AGGRO_X and -BAT_AGGRO_ABOVE <= dy <= BAT_AGGRO_BELOW

    def _start_windup(self):
        self.state = self.STATE_WINDUP
        self.state_timer = BAT_WINDUP_TIME
        self.facing_dir = 1 if self.target.pos_x >= self.pos_x else -1

    def _start_dive(self):
        tx = self.target.pos_x
        ty = self.target.hurtbox.centery
        dx, dy = tx - self.pos_x, ty - self.cy
        dist = max(1.0, math.hypot(dx, dy))
        self.dive_vx = dx / dist * BAT_DIVE_SPEED
        self.dive_vy = dy / dist * BAT_DIVE_SPEED
        self.facing_dir = 1 if dx >= 0 else -1
        self.state = self.STATE_DIVE
        self.state_timer = min(BAT_DIVE_MAX_TIME, (dist + BAT_DIVE_OVERSHOOT) / BAT_DIVE_SPEED)
        from audio_manager import get_audio

        get_audio().play_sfx("dash")

    def _start_return(self):
        self.state = self.STATE_RETURN
        self.dive_cooldown = BAT_DIVE_COOLDOWN

    def _move(self, dx, dy):
        """移動並擋牆；回傳 True 表示撞到東西（牆、地板、天花板）。"""
        if self.game_map is None or not hasattr(self.game_map, "move_with_collisions"):
            self.pos_x += dx
            self.cy += dy
            return False
        r = self.collision_rect
        r.center = (int(round(self.pos_x)), int(round(self.cy)))
        before = r.center
        on_ground, hit_ceiling = self.game_map.move_with_collisions(r, dx, dy, drop_through=True)
        self.pos_x = float(r.centerx)
        self.cy = float(r.centery)
        moved_x = r.centerx - before[0]
        blocked_x = abs(dx) >= 1.0 and abs(moved_x) < abs(dx) * 0.5
        return bool(on_ground or hit_ceiling or blocked_x)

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
        self.dive_cooldown = max(0.0, self.dive_cooldown - dt)
        self.bob_t += dt * 3.0
        self.anim_t += dt

        if self.state == self.STATE_STUNNED:
            self.stun_timer -= dt
            self._move(self.knock_vx * dt, self.knock_vy * dt)
            damp = max(0.0, 1.0 - 6.0 * dt)
            self.knock_vx *= damp
            self.knock_vy *= damp
            if self.stun_timer <= 0.0:
                self._start_return()

        elif self.state == self.STATE_HOVER:
            # 左右巡邏 + 上下飄
            if self.pos_x <= self.home_x - self.patrol_range:
                self.facing_dir = 1
            elif self.pos_x >= self.home_x + self.patrol_range:
                self.facing_dir = -1
            target_y = self.spawn_y + math.sin(self.bob_t) * BAT_BOB_HEIGHT
            if self._move(self.facing_dir * BAT_HOVER_SPEED * dt, (target_y - self.cy) * min(1.0, 6.0 * dt)):
                self.facing_dir *= -1
            if self.dive_cooldown <= 0.0 and self._player_in_aggro():
                self._start_windup()

        elif self.state == self.STATE_WINDUP:
            # 停住、往上縮一點（蓄力）、紅眼閃
            self.state_timer -= dt
            self._move(0.0, -30.0 * dt)
            if self.target is not None:
                self.facing_dir = 1 if self.target.pos_x >= self.pos_x else -1
            if self.state_timer <= 0.0:
                if self._player_in_aggro():
                    self._start_dive()
                else:
                    self._start_return()

        elif self.state == self.STATE_DIVE:
            self.state_timer -= dt
            hit_wall = self._move(self.dive_vx * dt, self.dive_vy * dt)
            if hit_wall or self.state_timer <= 0.0:
                self._start_return()

        elif self.state == self.STATE_RETURN:
            dx = self.home_x - self.pos_x
            dy = self.spawn_y - self.cy
            dist = math.hypot(dx, dy)
            step = BAT_RETURN_SPEED * dt
            if dist <= step:
                self.pos_x, self.cy = self.home_x, self.spawn_y
                self.state = self.STATE_HOVER
            else:
                if abs(dx) > 4.0:
                    self.facing_dir = 1 if dx > 0 else -1
                if self._move(dx / dist * step, dy / dist * step):
                    # 被地形卡住：直接穿過去回家，避免永遠卡在牆角
                    self.pos_x += dx / dist * step
                    self.cy += dy / dist * step

        self.pos_x = max(32.0, min(float(map_width - 32), self.pos_x))
        self._update_image()
        self._ensure_contact_hitbox()
        self.sync_boxes()

    def _update_image(self):
        if self.state == self.STATE_STUNNED:
            seq, fps = ANIM_HURT, 1.0
        elif self.state == self.STATE_WINDUP:
            seq, fps = ANIM_WINDUP, 10.0
        elif self.state == self.STATE_DIVE:
            seq, fps = ANIM_DIVE, 8.0
        else:
            seq, fps = ANIM_FLY, 10.0
        idx = seq[int(self.anim_t * fps) % len(seq)]
        frames = self.right_frames if self.facing_dir > 0 else self.left_frames
        idx = max(0, min(len(frames) - 1, int(idx)))
        self._frame_idx = idx
        img = frames[idx]
        if self.hit_flash_timer > 0.0:
            img = img.copy()
            img.fill((255, 100, 100), special_flags=pygame.BLEND_RGB_ADD)
        self.image = img

    def draw_hp_bar(self, surface, camera_x=0, camera_y=0):
        if not self.alive() or self.hp >= self.max_hp:
            return
        bar_w, bar_h = 38, 5
        sx = int(round(self.pos_x - camera_x)) - bar_w // 2
        sy = int(round(self.hurtbox.top - camera_y)) - 14
        ratio = max(0.0, min(1.0, self.hp / max(1, self.max_hp)))
        pygame.draw.rect(surface, (20, 20, 28), (sx - 1, sy - 1, bar_w + 2, bar_h + 2))
        pygame.draw.rect(surface, (75, 25, 35), (sx, sy, bar_w, bar_h))
        if ratio > 0:
            pygame.draw.rect(surface, (85, 235, 110), (sx, sy, max(1, int(bar_w * ratio)), bar_h))
