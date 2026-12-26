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
        self._body_surf = pygame.Surface((max(1, self.rect.width), max(1, self.rect.height)), pygame.SRCALPHA)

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

        # 1. Translucent deep toxic-green liquid body (#1F7A2E) + darker bottom depth band (reused buffer)
        body = self._body_surf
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
        self._veil_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._veil_surf.fill((6, 4, 8, 178))
        self._panel_surf = pygame.Surface((560, 252), pygame.SRCALPHA)
        self._panel_surf.fill((12, 8, 14, 238))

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

        # 1. Solemn full-screen dim veil (cached buffer)
        screen.blit(self._veil_surf, (0, 0))

        # 2. Central horizontal Elden Ring–style dark strip panel (cached buffer)
        pw, ph = 560, 252
        px = (WIDTH - pw) // 2
        py = (HEIGHT - ph) // 2
        screen.blit(self._panel_surf, (px, py))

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


# ======================================================================
# Mohg Arena Central Blood Altar Dual-Branch Choice Modal & Pedestal
# ======================================================================
MOHG_ALTAR_POS = (800, 656)  # Exact horizontal center of map/mohg_arena.tmx (1600 x 768)


class AltarChoiceModal:
    """
    Minimalist pixel ritual modal at Mohg's Central Blood Altar:
      - Option 0: SACRIFICE YOURSELF (#E62E4D) -> MAX HP -15 | HEAL -5% | GAIN FLESH KEY
      - Option 1: POLISH THE KEY (#00D8FF / #C8A86B) -> NO PENALTY | GAIN THRONE KEY
      - Full keyboard (W/S, Up/Down, Enter/Space, ESC -> cancel without consuming key) & mouse support.
    """

    def __init__(self):
        self.active = False
        self.selected = 1  # Default highlight on POLISH THE KEY to prevent accidental sacrifice
        self.elapsed = 0.0
        self.option_rects = [pygame.Rect(0, 0, 520, 74), pygame.Rect(0, 0, 520, 74)]
        self.title_font = get_pixel_font(30)
        self.opt_font = get_pixel_font(24)
        self.sub_font = get_pixel_font(15)
        self.hint_font = get_pixel_font(14)
        self._veil_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._veil_surf.fill((7, 5, 11, 188))
        self._panel_surf = pygame.Surface((620, 326), pygame.SRCALPHA)
        self._panel_surf.fill((12, 9, 16, 242))

    def open(self):
        self.active = True
        self.selected = 1
        self.elapsed = 0.0
        get_audio().play_sfx("prompt_pop")

    def close(self):
        self.active = False

    def update(self, raw_dt):
        if self.active:
            self.elapsed += raw_dt

    def handle_event(self, event):
        """
        Returns:
          - ("SACRIFICE", None)
          - ("POLISH", None)
          - ("CANCEL", None) on ESC (does NOT consume ??? KEY)
          - None while choosing
        """
        if not self.active:
            return None

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % 2
                get_audio().play_sfx("prompt_pop")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % 2
                get_audio().play_sfx("prompt_pop")
            elif event.key == pygame.K_ESCAPE:
                self.close()
                get_audio().play_sfx("prompt_pop")
                return ("CANCEL", None)
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                choice = "SACRIFICE" if self.selected == 0 else "POLISH"
                self.close()
                return (choice, None)

        elif event.type == pygame.MOUSEMOTION:
            for idx, rect in enumerate(self.option_rects):
                if rect.collidepoint(event.pos):
                    if self.selected != idx:
                        self.selected = idx
                        get_audio().play_sfx("prompt_pop")
                    break

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for idx, rect in enumerate(self.option_rects):
                if rect.collidepoint(event.pos):
                    choice = "SACRIFICE" if idx == 0 else "POLISH"
                    self.close()
                    return (choice, None)

        return None

    def draw(self, screen):
        if not self.active:
            return

        screen.blit(self._veil_surf, (0, 0))
        pw, ph = 620, 326
        px = (WIDTH - pw) // 2
        py = (HEIGHT - ph) // 2
        screen.blit(self._panel_surf, (px, py))

        gold = (200, 168, 107)
        crimson = (230, 46, 77)
        cyan = (0, 216, 255)
        pygame.draw.line(screen, gold, (px, py), (px + pw, py), 2)
        pygame.draw.line(screen, gold, (px, py + ph), (px + pw, py + ph), 2)
        pygame.draw.line(screen, crimson, (px + 28, py + 6), (px + pw - 28, py + 6), 1)
        pygame.draw.line(screen, crimson, (px + 28, py + ph - 6), (px + pw - 28, py + ph - 6), 1)

        title = self.title_font.render("BLOOD ALTAR", False, gold)
        screen.blit(title, title.get_rect(center=(WIDTH // 2, py + 42)))

        entries = (
            (
                "SACRIFICE YOURSELF",
                "MAX HP -15  |  HEAL -5%  |  GAIN FLESH KEY",
                crimson,
                (44, 14, 22),
            ),
            (
                "POLISH THE KEY",
                "NO PENALTY  |  GAIN THRONE KEY",
                cyan,
                (14, 26, 40),
            ),
        )
        pulse = 0.5 + 0.5 * math.sin(self.elapsed * 5.0)
        for idx, (label, sub, accent, sel_bg) in enumerate(entries):
            rect = pygame.Rect(px + 48, py + 84 + idx * 92, pw - 96, 76)
            self.option_rects[idx] = rect
            is_sel = self.selected == idx
            pygame.draw.rect(screen, sel_bg if is_sel else (18, 16, 26), rect, border_radius=3)
            pygame.draw.rect(screen, accent if is_sel else (64, 62, 80), rect, 2 if is_sel else 1, border_radius=3)

            if is_sel:
                dx = rect.left + 18
                dy = rect.centery
                mcol = (255, int(115 + 65 * pulse), int(125 + 65 * pulse)) if idx == 0 else (160, 242, 255)
                pygame.draw.polygon(screen, mcol, [(dx, dy - 6), (dx + 6, dy), (dx, dy + 6), (dx - 6, dy)])

            lbl_surf = self.opt_font.render(label, False, accent if is_sel else (195, 198, 212))
            sub_surf = self.sub_font.render(sub, False, (238, 232, 236) if is_sel else (128, 130, 148))
            screen.blit(lbl_surf, (rect.left + 38, rect.top + 14))
            screen.blit(sub_surf, (rect.left + 38, rect.top + 46))

        hint = self.hint_font.render(
            "[W/S] SELECT   [ENTER] CONFIRM   [ESC] CANCEL",
            False,
            (142, 148, 172),
        )
        screen.blit(hint, hint.get_rect(center=(WIDTH // 2, py + ph - 24)))


class BloodAltar:
    """
    Central Blood Chalice Altar in Mohg's Arena (x=800, floor y=656):
      - Dormant & non-interactable while Mohg is undefeated.
      - Once Mohg is defeated & player holds ??? KEY ('unknown'): pulses with crimson/gold
        embers and shows [E] BLOOD ALTAR (opens AltarChoiceModal).
      - Supports two rituals:
          * mode='sacrifice': crimson blood-drain ritual -> grants FLESH KEY ('flesh_key')
          * mode='polish':    golden-white purify ritual -> grants THRONE KEY ('throne_key')
      - Once transformed ('throne_key' or 'flesh_key'): quiet ambient glow, no prompt or replay.
      - If Mohg defeated with 'none' key: shows [E] EXAMINE safely without crashing.
    """

    _SPRITE_CACHE = None

    def __init__(self, x=MOHG_ALTAR_POS[0], ground_y=MOHG_ALTAR_POS[1]):
        self.pos_x = float(x)
        self.pos_y = float(ground_y)
        self.sprite = self._get_pedestal_sprite()
        w, h = self.sprite.get_size()
        self.rect = pygame.Rect(0, 0, w, h)
        self.rect.midbottom = (int(round(self.pos_x)), int(round(self.pos_y)))
        self.interaction_rect = self.rect.inflate(76, 32)
        self.can_interact = False
        self.anim_timer = 0.0

        self.ritual_active = False
        self.ritual_mode = "polish"  # "polish" | "sacrifice"
        self.ritual_timer = 0.0
        self.ritual_duration = 1.35
        self._ritual_flashed = False
        self._ritual_callback = None
        self.embers = []

    @classmethod
    def _get_pedestal_sprite(cls):
        if cls._SPRITE_CACHE is not None:
            return cls._SPRITE_CACHE
        # Crisp 1x -> 3x NEAREST obsidian & antique-gold Blood Chalice Pedestal (24x28 -> 72x84)
        low = pygame.Surface((24, 28), pygame.SRCALPHA)
        out = (12, 6, 14)
        obs_d = (26, 14, 24)
        obs_m = (48, 26, 38)
        obs_h = (74, 42, 56)
        gold_d = (118, 82, 36)
        gold_m = (188, 148, 78)
        gold_h = (242, 212, 138)
        crim = (186, 26, 48)
        crim_h = (240, 68, 88)

        # Stepped obsidian base strictly grounded at y = 27
        pygame.draw.rect(low, obs_d, (2, 24, 20, 4))
        pygame.draw.rect(low, obs_m, (4, 21, 16, 3))
        pygame.draw.rect(low, gold_d, (4, 21, 16, 1))
        # Fluted pillar column
        pygame.draw.rect(low, obs_d, (7, 11, 10, 10))
        pygame.draw.rect(low, obs_m, (8, 11, 8, 10))
        pygame.draw.rect(low, obs_h, (9, 12, 2, 8))
        pygame.draw.rect(low, crim, (11, 13, 2, 6))
        # Ornate gold ritual basin / chalice top
        pygame.draw.polygon(low, gold_d, [(3, 6), (21, 6), (17, 11), (7, 11)])
        pygame.draw.polygon(low, gold_m, [(4, 6), (20, 6), (16, 10), (8, 10)])
        pygame.draw.line(low, gold_h, (4, 6), (19, 6), 1)
        # Blood reservoir inside basin
        pygame.draw.rect(low, crim, (6, 5, 12, 2))
        pygame.draw.rect(low, crim_h, (9, 4, 6, 1))
        # Crisp 1px silhouette outline around bottom edge
        pygame.draw.rect(low, out, (2, 24, 20, 4), 1)

        cls._SPRITE_CACHE = pygame.transform.scale(low, (72, 84))
        return cls._SPRITE_CACHE

    def is_interactable(self, mohg_defeated, key_state):
        if not mohg_defeated or self.ritual_active:
            return False
        return str(key_state) in ("unknown", "none")

    def start_ritual(self, on_complete, mode="polish"):
        if self.ritual_active:
            return
        self.ritual_active = True
        self.ritual_mode = "sacrifice" if str(mode) == "sacrifice" else "polish"
        self.ritual_timer = 0.0
        self._ritual_flashed = False
        self._ritual_callback = on_complete
        self.can_interact = False
        get_audio().play_sfx("blaster_charge")

    def update(self, dt, player, mohg_defeated, key_state):
        self.anim_timer += dt

        active_glow = bool(mohg_defeated) and (str(key_state) == "unknown" or self.ritual_active)
        rate = 38.0 if self.ritual_active else (14.0 if active_glow else 0.0)
        if rate > 0.0 and random.random() < min(1.0, dt * rate):
            if self.ritual_active and self.ritual_mode == "sacrifice":
                palette = ((230, 46, 77), (165, 16, 40), (255, 112, 128))
            elif self.ritual_active:
                palette = ((255, 240, 185), (228, 188, 102), (110, 232, 255))
            else:
                palette = ((230, 46, 77), (240, 198, 108), (255, 118, 132))
            self.embers.append([
                self.pos_x + random.uniform(-34.0, 34.0),
                self.pos_y - random.uniform(52.0, 76.0),
                random.uniform(-16.0, 16.0),
                random.uniform(-92.0, -40.0),
                random.uniform(0.45, 0.90),
                random.choice(palette),
            ])
        alive_e = []
        for e in self.embers:
            e[0] += e[2] * dt
            e[1] += e[3] * dt
            e[4] -= dt
            if e[4] > 0.0:
                alive_e.append(e)
        self.embers = alive_e

        if self.ritual_active:
            self.ritual_timer += dt
            if not self._ritual_flashed and self.ritual_timer >= 0.78:
                self._ritual_flashed = True
                if self.ritual_mode == "sacrifice":
                    get_audio().play_sfx("boss_hit")
                    get_audio().play_sfx("encounter")
                else:
                    get_audio().play_sfx("checkpoint_heal")
                    get_audio().play_sfx("level_clear")
            if self.ritual_timer >= self.ritual_duration:
                self.ritual_active = False
                cb = self._ritual_callback
                self._ritual_callback = None
                if callable(cb):
                    cb()
            return

        if not self.is_interactable(mohg_defeated, key_state) or player is None or not player.alive():
            self.can_interact = False
            return
        prect = getattr(player, "collision_rect", player.rect)
        was_in = self.can_interact
        self.can_interact = self.interaction_rect.colliderect(prect)
        if not was_in and self.can_interact:
            get_audio().play_sfx("prompt_pop")

    def draw(self, surface, camera_x, camera_y, font, mohg_defeated, key_state):
        sx = int(round(self.pos_x - camera_x))
        by = int(round(self.pos_y - camera_y))
        sw, sh = surface.get_size()
        if sx < -140 or sx > sw + 140 or by < -80 or by > sh + 160:
            return

        if mohg_defeated:
            pulse = 0.5 + 0.5 * math.sin(self.anim_timer * (7.5 if self.ritual_active else 3.8))
            if str(key_state) == "unknown" or self.ritual_active:
                rad = int(52 + 16 * pulse + (24 if self.ritual_active else 0))
                aura = pygame.Surface((rad * 2 + 8, rad * 2 + 8), pygame.SRCALPHA)
                ac = (rad + 4, rad + 4)
                if self.ritual_active and self.ritual_mode == "sacrifice":
                    pygame.draw.circle(aura, (215, 22, 48, int(92 + 56 * pulse)), ac, rad)
                    pygame.draw.circle(aura, (255, 92, 114, int(96 + 56 * pulse)), ac, max(10, int(rad * 0.58)), 3)
                elif self.ritual_active:
                    pygame.draw.circle(aura, (228, 198, 120, int(86 + 52 * pulse)), ac, rad)
                    pygame.draw.circle(aura, (120, 236, 255, int(92 + 52 * pulse)), ac, max(10, int(rad * 0.58)), 3)
                else:
                    pygame.draw.circle(aura, (190, 22, 46, int(68 + 52 * pulse)), ac, rad)
                    pygame.draw.circle(aura, (228, 188, 102, int(72 + 54 * pulse)), ac, max(10, int(rad * 0.58)), 3)
                surface.blit(aura, (sx - rad - 4, by - 66 - rad - 4))
            elif str(key_state) == "throne_key":
                rad = 34
                aura = pygame.Surface((rad * 2 + 4, rad * 2 + 4), pygame.SRCALPHA)
                pygame.draw.circle(aura, (200, 168, 107, 42), (rad + 2, rad + 2), rad)
                surface.blit(aura, (sx - rad - 2, by - 64 - rad - 2))
            elif str(key_state) == "flesh_key":
                rad = 36
                aura = pygame.Surface((rad * 2 + 4, rad * 2 + 4), pygame.SRCALPHA)
                pygame.draw.circle(aura, (220, 36, 62, 52), (rad + 2, rad + 2), rad)
                surface.blit(aura, (sx - rad - 2, by - 64 - rad - 2))

        surface.blit(self.sprite, self.rect.move(-camera_x, -camera_y))

        for px, py, _, _, life, col in self.embers:
            sz = 4 if life > 0.35 else 3
            pygame.draw.rect(surface, col, (int(px - camera_x) - sz // 2, int(py - camera_y) - sz // 2, sz, sz))

        if self.ritual_active:
            from charms import draw_key_icon
            p = min(1.0, self.ritual_timer / max(0.05, self.ritual_duration))
            rise = math.sin(min(1.0, p / 0.78) * math.pi * 0.5) * 44.0
            ky = by - 92 - int(round(rise))
            target_key = "flesh_key" if self.ritual_mode == "sacrifice" else "throne_key"
            cur_state = target_key if self._ritual_flashed else "unknown"
            k_rect = pygame.Rect(0, 0, 44, 44)
            k_rect.center = (sx, ky)
            if 0.65 <= self.ritual_timer <= 1.15:
                fp = (self.ritual_timer - 0.65) / 0.50
                fr = int(16 + 76 * fp)
                fa = max(0, min(255, int(235 * (1.0 - fp))))
                ring = pygame.Surface((fr * 2 + 8, fr * 2 + 8), pygame.SRCALPHA)
                if self.ritual_mode == "sacrifice":
                    pygame.draw.circle(ring, (230, 46, 77, fa), (fr + 4, fr + 4), fr, 4)
                    pygame.draw.circle(ring, (255, 160, 172, fa), (fr + 4, fr + 4), max(4, fr - 8), 2)
                else:
                    pygame.draw.circle(ring, (255, 224, 152, fa), (fr + 4, fr + 4), fr, 4)
                    pygame.draw.circle(ring, (110, 232, 255, fa), (fr + 4, fr + 4), max(4, fr - 8), 2)
                surface.blit(ring, (sx - fr - 4, ky - fr - 4))
            draw_key_icon(surface, cur_state, k_rect, elapsed=self.anim_timer * 2.0)
            return

        if self.can_interact and mohg_defeated:
            if str(key_state) == "unknown":
                draw_floating_prompt_box(
                    surface,
                    self.pos_x,
                    self.rect.top - 18,
                    camera_x,
                    camera_y,
                    "[E] BLOOD ALTAR",
                    font,
                    border_color=(228, 188, 102),
                    text_color=(255, 242, 212),
                )
            elif str(key_state) == "none":
                draw_floating_prompt_box(
                    surface,
                    self.pos_x,
                    self.rect.top - 18,
                    camera_x,
                    camera_y,
                    "[E] EXAMINE",
                    font,
                    border_color=(180, 74, 92),
                    text_color=(235, 220, 222),
                )
