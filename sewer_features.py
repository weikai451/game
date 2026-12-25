"""
Sewer Environmental Features:
  1. AcidPit: Pixel-art sunken toxic acid troughs in map/basement.tmx (B1 & B2)
     with animated neon-green waves, rising bubbles, ambient glow nodes, and
     difficulty-scaled independent DoT.
  2. TorchStand: Pre-sewer 1F pixel torch rack purchase point replacing the old
     Flask Refill entry, selling the 'torch' Charm once for 25 coins.
"""

import math
import random
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font
from VFX import draw_floating_prompt_box
from audio_manager import get_audio

# Exact sunken pit coordinates verified against map/basement.tmx (3680 x 1600):
#   - B1 Pit (id="15" Water Pit): x=1600..1900, floor lip y=576, bottom y=680 (depth 104px)
#   - B2 Pit (id="17" Poison Pit): x=2900..3200, floor lip y=1360, bottom y=1460 (depth 100px)
BASEMENT_ACID_PITS = (
    pygame.Rect(1600, 592, 300, 88),
    pygame.Rect(2900, 1376, 300, 84),
)

# Pre-sewer 1F Torch Stand position in map/main_world.tmx (between CP 2 x=4016 & Old Knight x=4250 / Hole x=4352)
TORCH_STAND_POS = (4150, 2704)
TORCH_PRICE = 25


class AcidPit:
    """Sunken toxic acid trough with pixel wave crest, bubbles, splash drops, and faint glow."""

    def __init__(self, rect, base_damage=8, tick_interval=0.50):
        self.rect = pygame.Rect(rect)
        self.base_damage = int(base_damage)
        self.tick_interval = float(tick_interval)
        self.timer = random.uniform(0.0, 6.0)
        self.bubbles = []   # [[wx, wy, vy, r, life]]
        self.splashes = []  # [[wx, wy, vx, vy, life]]

    def spawn_splash(self, wx, wy=None):
        sy = float(self.rect.top + 4) if wy is None else float(wy)
        for _ in range(7):
            self.splashes.append([
                float(wx) + random.uniform(-14.0, 14.0),
                sy,
                random.uniform(-95.0, 95.0),
                random.uniform(-180.0, -75.0),
                random.uniform(0.28, 0.48),
            ])
        if len(self.splashes) > 36:
            self.splashes = self.splashes[-36:]

    def update(self, dt):
        self.timer += dt
        # Spawn gentle rising pixel bubbles inside the acid trough
        if len(self.bubbles) < 14 and random.random() < min(1.0, dt * 6.5):
            self.bubbles.append([
                random.uniform(self.rect.left + 8, self.rect.right - 8),
                float(self.rect.bottom - 6),
                random.uniform(-34.0, -18.0),
                random.choice((2, 3, 4)),
                random.uniform(0.7, 1.4),
            ])

        alive_b = []
        for b in self.bubbles:
            b[1] += b[2] * dt
            b[4] -= dt
            if b[4] > 0.0 and b[1] >= self.rect.top + 2:
                alive_b.append(b)
        self.bubbles = alive_b

        alive_s = []
        for s in self.splashes:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[3] += 540.0 * dt
            s[4] -= dt
            if s[4] > 0.0:
                alive_s.append(s)
        self.splashes = alive_s

    def register_ambient_glow(self, lighting, camera_x, camera_y):
        """Register a seamless horizontal green glow band along the acid surface."""
        sr = self.rect.move(-camera_x, -camera_y)
        if sr.right < -80 or sr.left > 1360 or sr.bottom < -80 or sr.top > 800:
            return
        lighting.add_acid_rect(sr)

    def draw(self, surface, camera_x, camera_y):
        sr = self.rect.move(-camera_x, -camera_y)
        sw, sh = surface.get_size()
        if sr.right < 0 or sr.left > sw or sr.bottom < 0 or sr.top > sh:
            return

        # 1. Translucent deep toxic-green liquid body (#1F7A2E) + darker bottom depth band
        body = pygame.Surface((sr.width, sr.height), pygame.SRCALPHA)
        body.fill((31, 122, 46, 205))
        deep_h = max(8, sr.height // 3)
        pygame.draw.rect(body, (16, 74, 26, 230), (0, sr.height - deep_h, sr.width, deep_h))

        # 2. Stepped pixel wave crest in bright neon green (#6CFF3B) + lime highlight
        seg = 12
        for lx in range(0, sr.width, seg):
            w_w = min(seg, sr.width - lx)
            wave_off = int(round(math.sin(self.timer * 4.5 + (self.rect.left + lx) * 0.05) * 2.5))
            top_y = max(0, 3 + wave_off)
            pygame.draw.rect(body, (108, 255, 59, 240), (lx, top_y, w_w, 6))
            pygame.draw.rect(body, (195, 255, 160, 235), (lx + 1, top_y, max(2, w_w - 3), 2))

        surface.blit(body, sr.topleft)

        # 3. Rising pixel bubbles
        for bx, by, _, br, _ in self.bubbles:
            sx = int(round(bx - camera_x))
            sy = int(round(by - camera_y))
            pygame.draw.rect(surface, (108, 255, 59), (sx - br // 2, sy - br // 2, br, br))
            pygame.draw.rect(surface, (220, 255, 200), (sx - br // 2, sy - br // 2, max(1, br // 2), max(1, br // 2)))

        # 4. Splash droplets on player contact
        for px, py, _, _, life in self.splashes:
            sx = int(round(px - camera_x))
            sy = int(round(py - camera_y))
            sz = 4 if life > 0.2 else 3
            pygame.draw.rect(surface, (108, 255, 59), (sx - sz // 2, sy - sz // 2, sz, sz))


class TorchStand:
    """
    Pre-sewer 1F pixel torch stand where the player buys the 'torch' Charm once for 25 coins.
    Replaces the removed Flask Refill entry and turns into an empty rack once purchased.
    """

    def __init__(self, x, ground_y, price=TORCH_PRICE):
        self.pos_x = float(x)
        self.pos_y = float(ground_y)
        self.price = int(price)
        self.rect = pygame.Rect(0, 0, 42, 64)
        self.rect.midbottom = (int(round(x)), int(round(ground_y)))
        self.interaction_rect = self.rect.inflate(56, 24)
        self.can_interact = False
        self.anim_timer = 0.0
        self.fail_timer = 0.0

    @staticmethod
    def is_purchased(player):
        return player is not None and "torch" in getattr(player, "owned_charms", [])

    def update(self, raw_dt, player):
        self.anim_timer += raw_dt
        if self.fail_timer > 0.0:
            self.fail_timer = max(0.0, self.fail_timer - raw_dt)
        if player is None or not player.alive() or self.is_purchased(player):
            self.can_interact = False
            return
        prect = getattr(player, "collision_rect", player.rect)
        was_in = self.can_interact
        self.can_interact = self.interaction_rect.colliderect(prect)
        if not was_in and self.can_interact:
            get_audio().play_sfx("prompt_pop")

    def try_purchase(self, player):
        """
        Attempt to buy the TORCH charm:
        - Returns 'ALREADY_OWNED' if player already owns 'torch'
        - Returns 'NO_COINS' if player.coins < self.price (plays fail SFX, shows warning)
        - Returns 'BOUGHT_EQUIPPED' or 'BOUGHT_ONLY' on success
        """
        if player is None or self.is_purchased(player):
            return "ALREADY_OWNED"

        coins = int(getattr(player, "coins", 0))
        if coins < self.price:
            self.fail_timer = 1.45
            get_audio().play_sfx("block")
            return "NO_COINS"

        player.coins = coins - self.price
        player.grant_charm("torch")
        auto_equipped = False
        if len(getattr(player, "equipped_charms", [])) < int(getattr(player, "max_charm_slots", 3)):
            auto_equipped = bool(player.toggle_equip_charm("torch"))
        self.can_interact = False
        get_audio().play_sfx("checkpoint_heal")
        get_audio().play_sfx("level_clear")
        print(
            f"[TorchStand] Purchased TORCH for {self.price} coins "
            f"(coins left: {player.coins}, auto_equipped={auto_equipped})"
        )
        return "BOUGHT_EQUIPPED" if auto_equipped else "BOUGHT_ONLY"

    def draw(self, surface, camera_x, camera_y, font, player):
        bx = int(round(self.pos_x - camera_x))
        by = int(round(self.pos_y - camera_y))
        sw, sh = surface.get_size()
        if bx < -80 or bx > sw + 80 or by < -80 or by > sh + 80:
            return

        purchased = self.is_purchased(player)

        # 1. Pixel-art wrought-iron torch stand (midbottom aligned to floor)
        pygame.draw.rect(surface, (42, 44, 56), (bx - 16, by - 6, 32, 6))
        pygame.draw.rect(surface, (68, 72, 90), (bx - 12, by - 10, 24, 4))
        pygame.draw.rect(surface, (52, 56, 72), (bx - 3, by - 44, 6, 34))
        pygame.draw.rect(surface, (82, 88, 108), (bx - 9, by - 46, 18, 6))
        pygame.draw.rect(surface, (24, 24, 34), (bx - 9, by - 46, 18, 6), 1)

        if not purchased:
            # Torch shaft mounted in sconce + warm flickering orange pixel flame
            pygame.draw.rect(surface, (118, 72, 34), (bx - 3, by - 56, 6, 14))
            flick = int(round(math.sin(self.anim_timer * 10.5) * 2.0))
            glow_r = 26 + int(3 * math.sin(self.anim_timer * 6.5))
            glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (255, 158, 44, 52), (glow_r, glow_r), glow_r)
            pygame.draw.circle(glow, (255, 214, 90, 82), (glow_r, glow_r), glow_r // 2)
            surface.blit(glow, (bx - glow_r, by - 64 - glow_r))

            outer_pts = [
                (bx, by - 74 + flick),
                (bx + 8, by - 60),
                (bx + 5, by - 54),
                (bx - 5, by - 54),
                (bx - 8, by - 60),
            ]
            inner_pts = [
                (bx, by - 68 + flick),
                (bx + 4, by - 58),
                (bx - 4, by - 58),
            ]
            pygame.draw.polygon(surface, (255, 128, 32), outer_pts)
            pygame.draw.polygon(surface, (255, 224, 96), outer_pts, 1)
            pygame.draw.polygon(surface, (255, 250, 210), inner_pts)

        # 2. Floating pixel prompt or insufficient-coins feedback
        if self.fail_timer > 0.0:
            draw_floating_prompt_box(
                surface,
                self.pos_x,
                self.rect.top - 16,
                camera_x,
                camera_y,
                "NOT ENOUGH COINS",
                font,
                border_color=(245, 75, 85),
                text_color=(255, 185, 190),
            )
        elif not purchased and self.can_interact:
            afford = int(getattr(player, "coins", 0)) >= self.price
            draw_floating_prompt_box(
                surface,
                self.pos_x,
                self.rect.top - 16,
                camera_x,
                camera_y,
                f"[E] TORCH - {self.price}",
                font,
                border_color=(255, 178, 66) if afford else (185, 65, 75),
                text_color=(255, 245, 215) if afford else (230, 125, 130),
            )


class WaygateConfirmModal:
    """
    Elden Ring–inspired solemn confirmation modal before entering Mohg's Blood Waygate:
      - Translucent void-black panel with thin dark-gold (#C8A86B) & crimson (#E62E4D) rules
      - Title: WARNING
      - Concise 2-line prompt: POWERFUL FOE AHEAD / ENTER THE WAYGATE?
      - Options: YES / NO (defaults to NO = index 1 to prevent accidental entry)
      - Full keyboard (A/D, Left/Right, Enter/Space, ESC -> NO) & mouse click support
    """

    def __init__(self):
        self.active = False
        self.selected = 1  # 0 = YES, 1 = NO (default NO)
        self.pending_trigger = None
        self.elapsed = 0.0
        self.yes_rect = pygame.Rect(0, 0, 160, 44)
        self.no_rect = pygame.Rect(0, 0, 160, 44)
        self.title_font = get_pixel_font(30)
        self.body_font = get_pixel_font(20)
        self.btn_font = get_pixel_font(22)

    def open(self, trigger):
        self.active = True
        self.selected = 1  # Always default to NO
        self.pending_trigger = trigger
        self.elapsed = 0.0
        get_audio().play_sfx("prompt_pop")

    def close(self):
        self.active = False
        self.pending_trigger = None

    def update(self, raw_dt):
        if self.active:
            self.elapsed += raw_dt

    def handle_event(self, event):
        """
        Process input while modal is active.
        Returns:
          - ("YES", trigger) when confirmed
          - ("NO", None) when declined or cancelled
          - None while still choosing
        """
        if not self.active:
            return None

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_LEFT, pygame.K_a):
                if self.selected != 0:
                    self.selected = 0
                    get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                if self.selected != 1:
                    self.selected = 1
                    get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                trig = self.pending_trigger
                choice = "YES" if self.selected == 0 else "NO"
                self.close()
                return (choice, trig if choice == "YES" else None)
            elif event.key == pygame.K_ESCAPE:
                self.close()
                return ("NO", None)

        elif event.type == pygame.MOUSEMOTION:
            if self.yes_rect.collidepoint(event.pos):
                self.selected = 0
            elif self.no_rect.collidepoint(event.pos):
                self.selected = 1

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.yes_rect.collidepoint(event.pos):
                trig = self.pending_trigger
                self.close()
                return ("YES", trig)
            if self.no_rect.collidepoint(event.pos):
                self.close()
                return ("NO", None)

        return None

    def draw(self, screen):
        if not self.active:
            return

        # 1. Solemn full-screen dim veil
        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((6, 4, 8, 178))
        screen.blit(veil, (0, 0))

        # 2. Central horizontal Elden Ring–style dark strip panel
        pw, ph = 560, 252
        px = (WIDTH - pw) // 2
        py = (HEIGHT - ph) // 2
        panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
        panel.fill((12, 8, 14, 238))
        screen.blit(panel, (px, py))

        # Thin dark-gold (#C8A86B) outer top/bottom rules + inner crimson (#E62E4D) hairline
        gold = (200, 168, 107)
        crimson = (230, 46, 77)
        pygame.draw.line(screen, gold, (px, py), (px + pw, py), 2)
        pygame.draw.line(screen, gold, (px, py + ph), (px + pw, py + ph), 2)
        pygame.draw.line(screen, crimson, (px + 28, py + 6), (px + pw - 28, py + 6), 1)
        pygame.draw.line(screen, crimson, (px + 28, py + ph - 6), (px + pw - 28, py + ph - 6), 1)

        # 3. Title & 2-line concise warning (Pixel Font, antialias=False)
        t_surf = self.title_font.render("WARNING", False, crimson)
        screen.blit(t_surf, t_surf.get_rect(center=(WIDTH // 2, py + 44)))

        line1 = self.body_font.render("POWERFUL FOE AHEAD", False, (242, 232, 212))
        line2 = self.body_font.render("ENTER THE WAYGATE?", False, (200, 168, 107))
        screen.blit(line1, line1.get_rect(center=(WIDTH // 2, py + 94)))
        screen.blit(line2, line2.get_rect(center=(WIDTH // 2, py + 124)))

        # 4. YES / NO buttons (default NO)
        bw, bh, gap = 156, 44, 48
        btn_y = py + 174
        self.yes_rect = pygame.Rect(WIDTH // 2 - bw - gap // 2, btn_y, bw, bh)
        self.no_rect = pygame.Rect(WIDTH // 2 + gap // 2, btn_y, bw, bh)

        pulse = 0.5 + 0.5 * math.sin(self.elapsed * 5.0)
        for idx, (label, rect, active_border) in enumerate(
            (("YES", self.yes_rect, crimson), ("NO", self.no_rect, gold))
        ):
            is_sel = self.selected == idx
            bg = (48, 16, 24) if (is_sel and idx == 0) else ((36, 30, 22) if is_sel else (20, 16, 24))
            pygame.draw.rect(screen, bg, rect)
            border_col = active_border if is_sel else (78, 70, 82)
            pygame.draw.rect(screen, border_col, rect, 2 if is_sel else 1)
            if is_sel:
                # Tiny pixel diamond marker beside active option
                dx = rect.left + 16
                dy = rect.centery
                mcol = (255, int(120 + 60 * pulse), int(120 + 60 * pulse)) if idx == 0 else (245, 220, 155)
                pygame.draw.polygon(screen, mcol, [(dx, dy - 5), (dx + 5, dy), (dx, dy + 5), (dx - 5, dy)])
            txt_col = (255, 245, 235) if is_sel else (150, 144, 156)
            lbl = self.btn_font.render(label, False, txt_col)
            screen.blit(lbl, lbl.get_rect(center=rect.center))
