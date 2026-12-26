"""
畫面特效統一管理：震動 (shake)、閃光 (flash)、壓暗 (dim)、頓幀 (hitstop)。

全部用 raw_dt 計時（不受慢動作 time_scale 影響），所以頓幀、慢動作時震動照常繼續。

用法（在 Main.py 的 Game 裡是 self.fx）：
    self.fx.shake(4.0, 0.12)                  # 強度 px、秒數；多個震動同時存在時取最強的
    self.fx.flash((255, 255, 255), 0.05)      # 閃光顏色、秒數（線性淡出）
    self.fx.dim(140, fade_in=0.2, hold=0.6, fade_out=0.3)   # 背景壓暗（蓋在背景與角色之間）
    self.fx.hitstop(0.08)                     # 頓幀：遊戲邏輯暫停，震動與特效照跑

Boss 端：設定 pending_screen_shake（秒數），可另外設定 pending_shake_intensity（強度 px），
不設定強度時用 SHAKE_DEFAULT_INTENSITY。
"""

import random

import pygame

from Settings import WIDTH, HEIGHT

SHAKE_DEFAULT_INTENSITY = 7.0   # 沒指定強度時的震動強度（px），與原本的預設值相同
SHAKE_FALLOFF = 2.5             # 最後 1/2.5 = 0.4 秒內線性減弱（與原本公式相同）
MAX_ACTIVE_SHAKES = 8
FLASH_MAX_ALPHA = 200           # 閃光不使用滿版 255 純色，比較不刺眼


class ScreenFX:
    def __init__(self):
        self._dim_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._flash_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        # 之後可以接到設定選單（0 = 關閉, 1 = 原本強度）
        self.shake_scale = 1.0
        self.flash_scale = 1.0
        self.reset()

    def reset(self):
        """清掉所有進行中的效果（開新遊戲時呼叫）。"""
        self._shakes = []           # 每個元素是 [強度, 剩餘秒數]
        self.hitstop_timer = 0.0
        self._flash_color = (255, 255, 255)
        self._flash_alpha = 0
        self._flash_timer = 0.0
        self._flash_duration = 0.0
        self._dim_color = (0, 0, 0)
        self._dim_start = 0.0
        self._dim_target = 0.0
        self._dim_fade_in = 0.0
        self._dim_hold = 0.0
        self._dim_fade_out = 0.0
        self._dim_t = 0.0
        self._dim_active = False

    # ------------------------------------------------------------------
    # 震動
    # ------------------------------------------------------------------
    def shake(self, intensity, duration):
        """加入一個震動；和現有震動並存，實際強度取當下最強的那一個。"""
        if intensity <= 0.0 or duration <= 0.0:
            return
        self._shakes.append([float(intensity), float(duration)])
        if len(self._shakes) > MAX_ACTIVE_SHAKES:
            # 只留下剩餘時間最長的幾個
            self._shakes.sort(key=lambda s: s[1], reverse=True)
            del self._shakes[MAX_ACTIVE_SHAKES:]

    def set_shake(self, intensity, duration):
        """取代所有進行中的震動（過場動畫用來精確控制）。"""
        self._shakes = []
        self.shake(intensity, duration)

    def shake_remaining(self):
        return max((s[1] for s in self._shakes), default=0.0)

    def shake_magnitude(self):
        mag = 0
        for intensity, remaining in self._shakes:
            m = int(round(intensity * min(1.0, remaining * SHAKE_FALLOFF)))
            if m > mag:
                mag = m
        return int(round(mag * self.shake_scale))

    def get_shake_offset(self):
        mag = self.shake_magnitude()
        if mag <= 0:
            return 0, 0
        return random.randint(-mag, mag), random.randint(-mag, mag)

    def apply_shake(self, surface, enabled=True):
        """把已經畫好的畫面整張平移（世界一起晃，HUD 之後再畫所以不受影響）。"""
        if not enabled:
            return
        dx, dy = self.get_shake_offset()
        if dx or dy:
            surface.scroll(dx, dy)

    # ------------------------------------------------------------------
    # 閃光
    # ------------------------------------------------------------------
    def flash(self, color=(255, 255, 255), duration=0.05, alpha=FLASH_MAX_ALPHA):
        if duration <= 0.0:
            return
        self._flash_color = tuple(color[:3])
        self._flash_alpha = max(0, min(FLASH_MAX_ALPHA, int(alpha)))
        self._flash_timer = float(duration)
        self._flash_duration = float(duration)

    def draw_flash(self, surface):
        if self._flash_timer <= 0.0 or self._flash_duration <= 0.0:
            return
        a = int(self._flash_alpha * (self._flash_timer / self._flash_duration) * self.flash_scale)
        if a <= 0:
            return
        self._flash_surf.fill((*self._flash_color, a))
        surface.blit(self._flash_surf, (0, 0))

    # ------------------------------------------------------------------
    # 壓暗
    # ------------------------------------------------------------------
    def dim(self, alpha=140, fade_in=0.2, hold=0.5, fade_out=0.3, color=(0, 0, 0)):
        """從目前的暗度漸變到 alpha，維持 hold 秒，再淡出。重複呼叫會從當下暗度接續。"""
        self._dim_start = self.dim_alpha()
        self._dim_target = float(max(0, min(255, alpha)))
        self._dim_fade_in = max(0.0, float(fade_in))
        self._dim_hold = max(0.0, float(hold))
        self._dim_fade_out = max(0.0, float(fade_out))
        self._dim_color = tuple(color[:3])
        self._dim_t = 0.0
        self._dim_active = True

    def dim_alpha(self):
        if not self._dim_active:
            return 0.0
        t = self._dim_t
        if t < self._dim_fade_in:
            k = t / self._dim_fade_in
            return self._dim_start + (self._dim_target - self._dim_start) * k
        t -= self._dim_fade_in
        if t < self._dim_hold:
            return self._dim_target
        t -= self._dim_hold
        if t < self._dim_fade_out:
            return self._dim_target * (1.0 - t / self._dim_fade_out)
        return 0.0

    def draw_dim(self, surface):
        a = int(self.dim_alpha())
        if a <= 0:
            return
        self._dim_surf.fill((*self._dim_color, a))
        surface.blit(self._dim_surf, (0, 0))

    # ------------------------------------------------------------------
    # 頓幀
    # ------------------------------------------------------------------
    def hitstop(self, duration):
        self.hitstop_timer = max(self.hitstop_timer, float(duration))

    def consume_hitstop(self, raw_dt):
        """頓幀中回傳 True（呼叫端這一幀跳過遊戲邏輯），並扣掉時間。"""
        if self.hitstop_timer > 0.0:
            self.hitstop_timer = max(0.0, self.hitstop_timer - raw_dt)
            return True
        return False

    # ------------------------------------------------------------------
    # 每幀更新（震動、閃光、壓暗；頓幀由 consume_hitstop 處理）
    # ------------------------------------------------------------------
    def update(self, raw_dt):
        if self._shakes:
            for s in self._shakes:
                s[1] -= raw_dt
            self._shakes = [s for s in self._shakes if s[1] > 0.0]
        if self._flash_timer > 0.0:
            self._flash_timer = max(0.0, self._flash_timer - raw_dt)
        if self._dim_active:
            self._dim_t += raw_dt
            if self._dim_t >= self._dim_fade_in + self._dim_hold + self._dim_fade_out:
                self._dim_active = False
