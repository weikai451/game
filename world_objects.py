"""
INDIE CROSS — Interactive World Objects, Special Traps & Crystals (Option C1).

Curated & adapted cleanly from GitHub origin/map (`world_objects.py` + TMX `zones`/`chests` layers):
  - Crystals (`crystal`), Breakable Walls (`breakable`, excluding conflicting 4F Throne Wall id=198),
    Treasure Chests (`chests`), Floor Spikes (`spike`), Crumble Platforms (`crumble`),
    Pendulum Blades (`pendulum`), Rockfalls & 4F Chandeliers (`rockfall`), 4F Pogo Orbs (`pogo_orb`),
    Wall Torches (`torch`), Glowing Bounce Mushrooms (`bounce`), Light Bridges (`light_bridge`),
    Ambush Rooms (`ambush`), 2F Shortcut Switch & Elevator (`switch` / `elevator`), and Shaft Sign (`sign`).
  - Strictly excludes overlapping/conflicting legacy zones (`door` id=108, `hidden_room` id=235,
    `breakable` id=198, 2F `dark` id=224, and `water`/`poison` overlapping local BASEMENT_ACID_PITS).
  - Full integration with `difficulty.py` (0.6x / 0.8x / 1.0x), `DEBUG_MODE` [G] Fly bypass,
    `save_manager.py` persistence, dark-sewer above-darkness readability, melee & swept bow arrows.
"""

import math
import os
import random
import pygame
from Settings import WIDTH, HEIGHT
from VFX import draw_floating_prompt_box, PortalTeleportVFX, HealVFX
from audio_manager import get_audio
from difficulty import scale_damage
from pickups import spawn_coin_burst

OUTLINE = (24, 18, 24)
WOOD = (140, 86, 44)
WOOD_LIGHT = (176, 114, 62)
WOOD_DARK = (98, 58, 30)
GOLD = (236, 186, 60)
GOLD_LIGHT = (255, 228, 130)
INSIDE = (38, 24, 20)
STONE = (84, 80, 96)
CRACK = (38, 30, 44)
SPIKE_METAL = (196, 200, 214)
SPIKE_DARK = (92, 96, 112)
CRYSTAL = (0, 216, 255)
CRYSTAL_DARK = (26, 108, 152)
CRYSTAL_LIGHT = (224, 250, 255)
CRUMBLE_WOOD = (128, 92, 58)
CRUMBLE_DARK = (80, 56, 36)
PENDULUM_ROD = (64, 60, 72)
ROCK = (112, 104, 118)
ROCK_DARK = (70, 64, 78)
CHANDELIER_GOLD = (214, 170, 70)
CHANDELIER_GOLD_DARK = (140, 100, 40)
CHANDELIER_CHAIN = (90, 80, 70)
CHANDELIER_GLASS = (200, 225, 240)
CHANDELIER_CANDLE = (235, 225, 200)
CHANDELIER_FLAME = (255, 170, 60)
GATE_IRON = (74, 76, 92)
GATE_TIP = (150, 154, 170)
TORCH_IRON = (60, 58, 70)
TORCH_WOOD = (110, 72, 40)
FLAME_OUT = (255, 120, 30)
FLAME_MID = (255, 190, 60)
FLAME_CORE = (255, 245, 190)
MUSHROOM_STEM = (210, 200, 180)
MUSHROOM_CAP = (70, 215, 205)
MUSHROOM_CAP_DARK = (26, 118, 120)
MUSHROOM_SPOT = (210, 255, 248)
BRIDGE_COLOR = (90, 215, 255)
BRIDGE_EDGE = (220, 248, 255)
ELEVATOR_LIT = (255, 215, 90)
ELEVATOR_DIM = (110, 104, 120)
SWITCH_OFF = (205, 62, 52)
SWITCH_ON = (80, 220, 110)

# Strictly excluded TMX zone types / IDs that conflict with local INDIE CROSS systems
EXCLUDED_ZONE_KINDS = frozenset(
    ("door", "hidden_room", "dark", "water", "poison", "cold", "leak", "corrupt", "storm", "flag", "dark_wall")
)
EXCLUDED_MAIN_WORLD_ZONE_IDS = frozenset((198,))  # Legacy 4F Throne Wall behind Old King

_POGO_ORB_SPRITE = None


def _get_pogo_orb_sprite():
    global _POGO_ORB_SPRITE
    if _POGO_ORB_SPRITE is not None:
        return _POGO_ORB_SPRITE
    path = os.path.join("assets", "sprites", "tutorial", "pogo_orb.png")
    if os.path.exists(path):
        try:
            raw = pygame.image.load(path).convert_alpha()
            _POGO_ORB_SPRITE = pygame.transform.scale(raw, (44, 44))
            return _POGO_ORB_SPRITE
        except (pygame.error, OSError) as exc:
            print(f"[WorldObjects] Warning: failed loading pogo orb sprite '{path}': {exc}")
    surf = pygame.Surface((44, 44), pygame.SRCALPHA)
    pygame.draw.circle(surf, (0, 216, 255), (22, 22), 18)
    pygame.draw.circle(surf, (230, 252, 255), (22, 22), 10)
    pygame.draw.circle(surf, (16, 28, 46), (22, 22), 18, 2)
    _POGO_ORB_SPRITE = surf
    return _POGO_ORB_SPRITE


# ----------------------------------------------------------------------
# Individual World Object Entities
# ----------------------------------------------------------------------
class WorldChest:
    def __init__(self, data, opened=False):
        self.chest_id = str(data["chest_id"])
        self.rect = pygame.Rect(data["rect"])
        self.coins = max(1, int(data.get("coins", 15)))
        self.opened = bool(opened)
        self.interaction_rect = self.rect.inflate(48, 24)
        self.can_interact = False
        self.reward_timer = 0.0

    def update(self, dt, player_rect):
        if self.reward_timer > 0.0:
            self.reward_timer = max(0.0, self.reward_timer - dt)
        self.can_interact = (not self.opened) and self.interaction_rect.colliderect(player_rect)

    def open(self):
        if self.opened:
            return 0
        self.opened = True
        self.can_interact = False
        self.reward_timer = 1.25
        return self.coins

    def draw(self, surface, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -40 or r.left > WIDTH + 40 or r.bottom < -40 or r.top > HEIGHT + 40:
            return
        split = r.y + r.height // 2
        body = pygame.Rect(r.x, split, r.width, r.bottom - split)
        if self.opened:
            lid = pygame.Rect(r.x, r.y, r.width, r.height // 4 + 2)
            inside = pygame.Rect(r.x + 2, lid.bottom - 2, r.width - 4, split - lid.bottom + 4)
            pygame.draw.rect(surface, INSIDE, inside)
            pygame.draw.rect(surface, OUTLINE, inside, 2)
            pygame.draw.rect(surface, WOOD_DARK, lid)
            pygame.draw.rect(surface, GOLD, (lid.x + 4, lid.y, 4, lid.height))
            pygame.draw.rect(surface, GOLD, (lid.right - 8, lid.y, 4, lid.height))
            pygame.draw.rect(surface, OUTLINE, lid, 2)
        else:
            top = r.y + r.height // 5
            lid = pygame.Rect(r.x, top, r.width, split - top + 2)
            pygame.draw.rect(surface, WOOD_LIGHT, lid)
            pygame.draw.rect(surface, GOLD, (lid.x + 4, lid.y, 4, lid.height))
            pygame.draw.rect(surface, GOLD, (lid.right - 8, lid.y, 4, lid.height))
            pygame.draw.rect(surface, OUTLINE, lid, 2)

        pygame.draw.rect(surface, WOOD, body)
        pygame.draw.rect(surface, WOOD_DARK, (body.x, body.bottom - 6, body.width, 6))
        pygame.draw.rect(surface, GOLD, (body.x + 4, body.y, 4, body.height))
        pygame.draw.rect(surface, GOLD, (body.right - 8, body.y, 4, body.height))
        pygame.draw.rect(surface, OUTLINE, body, 2)
        if not self.opened:
            lock = pygame.Rect(0, 0, 8, 10)
            lock.center = (r.centerx, split + 2)
            pygame.draw.rect(surface, GOLD_LIGHT, lock)
            pygame.draw.rect(surface, OUTLINE, lock, 1)

        if self.reward_timer > 0.0:
            draw_floating_prompt_box(
                surface, self.rect.centerx, self.rect.top - 10, camera_x, camera_y,
                f"+{self.coins} G", font, border_color=(255, 215, 90),
            )
        elif self.can_interact:
            draw_floating_prompt_box(
                surface, self.rect.centerx, self.rect.top - 10, camera_x, camera_y,
                "[E]", font, border_color=(255, 215, 90),
            )


class CrystalOre:
    """Glowing cyan sewer crystal ore (3 hits -> shatters into +6 coins, persists in save)."""

    def __init__(self, data, zone_key, broken=False):
        self.zone_key = str(zone_key)
        self.rect = pygame.Rect(data["rect"])
        self.hurtbox = self.rect.copy()
        self.max_hits = max(1, int(data.get("hits", 3)))
        self.hits_left = 0 if broken else self.max_hits
        self.coins = max(1, int(data.get("coins", 6)))
        self.broken = bool(broken)
        self.shake_timer = 0.0
        self.hit_cooldown = 0.0
        self.debris = []
        self.debris_timer = 0.0
        self.t = random.uniform(0.0, 6.0)

    def hit(self):
        if self.broken or self.hit_cooldown > 0.0:
            return False, False
        self.hit_cooldown = 0.14
        self.hits_left -= 1
        self.shake_timer = 0.15
        if self.hits_left > 0:
            get_audio().play_sfx("hit")
            return True, False
        self.broken = True
        self.debris_timer = 0.72
        self.debris = [
            [
                random.uniform(self.rect.left, self.rect.right),
                random.uniform(self.rect.top, self.rect.bottom),
                random.uniform(-160.0, 160.0),
                random.uniform(-310.0, -70.0),
                random.choice((4, 5, 6)),
            ]
            for _ in range(16)
        ]
        get_audio().play_sfx("jce_shatter")
        return True, True

    def update(self, dt):
        self.t += dt
        if self.shake_timer > 0.0:
            self.shake_timer = max(0.0, self.shake_timer - dt)
        if self.hit_cooldown > 0.0:
            self.hit_cooldown = max(0.0, self.hit_cooldown - dt)
        if self.debris_timer > 0.0:
            self.debris_timer = max(0.0, self.debris_timer - dt)
            for d in self.debris:
                d[3] += 900.0 * dt
                d[0] += d[2] * dt
                d[1] += d[3] * dt

    def draw(self, surface, camera_x, camera_y):
        r = self.rect.move(-camera_x, -camera_y)
        if not self.broken:
            if r.right < -30 or r.left > WIDTH + 30 or r.bottom < -30 or r.top > HEIGHT + 30:
                return
            if self.shake_timer > 0.0:
                r = r.move(random.choice((-2, 2)), 0)
            base = r.bottom
            for fx, fh, fw in ((0.2, 0.62, 0.36), (0.5, 1.0, 0.44), (0.8, 0.72, 0.36)):
                cx = r.x + int(r.width * fx)
                w = max(4, int(r.width * fw * 0.5))
                top = base - int(r.height * fh)
                pts = [(cx - w, base), (cx - w, top + w), (cx, top), (cx + w, top + w), (cx + w, base)]
                pygame.draw.polygon(surface, CRYSTAL, pts)
                pygame.draw.line(surface, CRYSTAL_LIGHT, (cx - w + 2, base - 2), (cx - w + 2, top + w), 1)
                pygame.draw.polygon(surface, CRYSTAL_DARK, pts, 1)
            taken = self.max_hits - self.hits_left
            for i in range(taken):
                x = r.left + (i + 1) * r.width // (self.max_hits + 1)
                pygame.draw.lines(surface, OUTLINE, False, [(x, r.top + 6), (x - 3, r.centery), (x + 2, r.bottom - 4)], 1)
        elif self.debris_timer > 0.0:
            for x, y, _, _, sz in self.debris:
                pygame.draw.rect(surface, CRYSTAL, (int(x - camera_x), int(y - camera_y), sz, sz))

    def draw_glow(self, surface, camera_x, camera_y):
        if self.broken:
            return
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -20 or r.left > WIDTH + 20 or r.bottom < -20 or r.top > HEIGHT + 20:
            return
        pulse = 0.65 + 0.35 * math.sin(self.t * 3.6)
        cx, cy = r.centerx, r.centery
        g = pygame.Surface((48, 48), pygame.SRCALPHA)
        pygame.draw.circle(g, (0, 216, 255, int(44 * pulse)), (24, 24), 22)
        pygame.draw.circle(g, (224, 250, 255, int(68 * pulse)), (24, 24), 9)
        surface.blit(g, (cx - 24, cy - 24))


class BreakableWall:
    """Cracked stone wall / floor (2F/3F secrets) broken in 2-3 hits by melee or bow."""

    def __init__(self, data, zone_key, broken=False):
        self.zone_key = str(zone_key)
        self.rect = pygame.Rect(data["rect"])
        self.max_hits = max(1, int(data.get("hits", 3)))
        self.hits_left = 0 if broken else self.max_hits
        self.broken = bool(broken)
        self.shake_timer = 0.0
        self.hit_cooldown = 0.0
        self.debris = []
        self.debris_timer = 0.0

    def hit(self):
        if self.broken or self.hit_cooldown > 0.0:
            return False, False
        self.hit_cooldown = 0.14
        self.hits_left -= 1
        self.shake_timer = 0.15
        if self.hits_left > 0:
            get_audio().play_sfx("block")
            return True, False
        self.broken = True
        self.debris_timer = 0.72
        self.debris = [
            [
                random.uniform(self.rect.left, self.rect.right),
                random.uniform(self.rect.top, self.rect.bottom),
                random.uniform(-160.0, 160.0),
                random.uniform(-300.0, -60.0),
                random.choice((4, 6, 8)),
            ]
            for _ in range(18)
        ]
        get_audio().play_sfx("jce_shatter")
        return True, True

    def update(self, dt):
        if self.shake_timer > 0.0:
            self.shake_timer = max(0.0, self.shake_timer - dt)
        if self.hit_cooldown > 0.0:
            self.hit_cooldown = max(0.0, self.hit_cooldown - dt)
        if self.debris_timer > 0.0:
            self.debris_timer = max(0.0, self.debris_timer - dt)
            for d in self.debris:
                d[3] += 900.0 * dt
                d[0] += d[2] * dt
                d[1] += d[3] * dt

    def draw(self, surface, camera_x, camera_y):
        r = self.rect.move(-camera_x, -camera_y)
        if not self.broken:
            if r.right < -20 or r.left > WIDTH + 20 or r.bottom < -20 or r.top > HEIGHT + 20:
                return
            if self.shake_timer > 0.0:
                r = r.move(random.choice((-2, 2)), 0)
            pygame.draw.rect(surface, STONE, r)
            for y in range(r.top + 16, r.bottom, 16):
                pygame.draw.line(surface, OUTLINE, (r.left, y), (r.right - 1, y), 1)
            pygame.draw.rect(surface, OUTLINE, r, 2)
            # Subtle baseline crack + deeper cracks per hit
            taken = max(1, self.max_hits - self.hits_left)
            for i in range(taken):
                x = r.left + (i + 1) * r.width // (self.max_hits + 1)
                pts = [(x, r.top + 6), (x - 5, r.centery - 10), (x + 4, r.centery + 8), (x - 2, r.bottom - 6)]
                pygame.draw.lines(surface, CRACK, False, pts, 2)
        elif self.debris_timer > 0.0:
            for x, y, _, _, sz in self.debris:
                piece = pygame.Rect(int(x - camera_x), int(y - camera_y), sz, sz)
                pygame.draw.rect(surface, STONE, piece)
                pygame.draw.rect(surface, OUTLINE, piece, 1)


class FloorSpike:
    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.damage = max(1, int(data.get("damage", 10)))

    def draw(self, surface, camera_x, camera_y):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < 0 or r.left > WIDTH or r.bottom < 0 or r.top > HEIGHT:
            return
        for x in range(r.left, r.right - 1, 16):
            w = min(16, r.right - x)
            tip = (x + w // 2, r.top)
            pygame.draw.polygon(surface, SPIKE_METAL, [(x, r.bottom), (x + w, r.bottom), tip])
            pygame.draw.line(surface, SPIKE_DARK, (x + w // 2, r.top + 3), (x + w - 1, r.bottom - 1), 2)
            pygame.draw.polygon(surface, OUTLINE, [(x, r.bottom), (x + w, r.bottom), tip], 1)


class CrumblePlatform:
    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.crumble_time = max(0.2, float(data.get("crumble_time", 0.5)))
        self.respawn_time = max(1.0, float(data.get("respawn_time", 3.0)))
        self.state = "solid"
        self.timer = 0.0
        self.debris = []

    def update(self, dt, player_rect, on_ground):
        if self.debris:
            alive = []
            for d in self.debris:
                d[3] += 900.0 * dt
                d[0] += d[2] * dt
                d[1] += d[3] * dt
                if d[1] < self.rect.bottom + 360:
                    alive.append(d)
            self.debris = alive

        if self.state == "solid":
            standing = (
                on_ground
                and abs(player_rect.bottom - self.rect.top) <= 3
                and player_rect.right > self.rect.left
                and player_rect.left < self.rect.right
            )
            if standing:
                self.state = "shaking"
                self.timer = self.crumble_time
                return "shake"
        elif self.state == "shaking":
            self.timer -= dt
            if self.timer <= 0.0:
                self.state = "broken"
                self.timer = self.respawn_time
                self.debris = [
                    [
                        random.uniform(self.rect.left, self.rect.right),
                        float(self.rect.top),
                        random.uniform(-60.0, 60.0),
                        random.uniform(-110.0, 0.0),
                        random.choice((4, 6, 8)),
                    ]
                    for _ in range(max(6, self.rect.width // 12))
                ]
                return "broke"
        else:
            self.timer -= dt
            if self.timer <= 0.0 and not self.rect.colliderect(player_rect):
                self.state = "solid"
                return "back"
        return None

    def draw(self, surface, camera_x, camera_y):
        for x, y, _, _, sz in self.debris:
            pygame.draw.rect(surface, CRUMBLE_WOOD, (int(x - camera_x), int(y - camera_y), sz, sz))
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -20 or r.left > WIDTH + 20 or r.bottom < -20 or r.top > HEIGHT + 20:
            return
        if self.state == "broken":
            for x in range(r.left, r.right, 12):
                pygame.draw.line(surface, CRUMBLE_DARK, (x, r.top), (min(x + 5, r.right), r.top), 1)
            return
        if self.state == "shaking":
            r = r.move(random.choice((-2, 0, 2)), random.choice((0, 1)))
        pygame.draw.rect(surface, CRUMBLE_WOOD, r)
        for x in range(r.left + 16, r.right, 16):
            pygame.draw.line(surface, CRUMBLE_DARK, (x, r.top), (x, r.bottom - 1), 1)
        if self.state == "shaking":
            for x in range(r.left + 8, r.right - 4, 24):
                pygame.draw.lines(surface, OUTLINE, False, [(x, r.top), (x + 4, r.centery), (x - 2, r.bottom - 1)], 1)
        pygame.draw.rect(surface, OUTLINE, r, 1)


class PendulumBlade:
    BLADE_R = 18

    def __init__(self, data):
        r = pygame.Rect(data["rect"])
        self.rect = r
        self.pivot = (r.centerx, r.top)
        self.length = max(24, r.height - self.BLADE_R)
        reach = max(0.0, r.width / 2.0 - self.BLADE_R)
        self.max_angle = min(math.asin(min(1.0, reach / self.length)), math.radians(80))
        self.period = max(0.8, float(data.get("swing_time", 2.2)))
        self.damage = max(1, int(data.get("damage", 10)))
        self.t = float(data.get("offset", 0.0))
        self.hit_rect = pygame.Rect(0, 0, self.BLADE_R * 2 - 6, self.BLADE_R * 2 - 6)
        self.angle = 0.0
        self.swing_dir = 1
        self.blade = self.pivot
        self._place()

    def _place(self):
        phase = math.tau * self.t / self.period
        self.angle = self.max_angle * math.sin(phase)
        self.swing_dir = 1 if math.cos(phase) >= 0 else -1
        self.blade = (
            self.pivot[0] + self.length * math.sin(self.angle),
            self.pivot[1] + self.length * math.cos(self.angle),
        )
        self.hit_rect.center = (int(round(self.blade[0])), int(round(self.blade[1])))

    def update(self, dt):
        self.t += dt
        self._place()

    def draw(self, surface, camera_x, camera_y):
        if self.rect.right - camera_x < -40 or self.rect.left - camera_x > WIDTH + 40:
            return
        if self.rect.bottom - camera_y < -40 or self.rect.top - camera_y > HEIGHT + 40:
            return
        px = int(round(self.pivot[0] - camera_x))
        py = int(round(self.pivot[1] - camera_y))
        bx = int(round(self.blade[0] - camera_x))
        by = int(round(self.blade[1] - camera_y))
        pygame.draw.line(surface, OUTLINE, (px, py), (bx, by), 5)
        pygame.draw.line(surface, PENDULUM_ROD, (px, py), (bx, by), 3)
        pygame.draw.circle(surface, OUTLINE, (px, py), 5)
        for i in range(8):
            a = i * math.pi / 4.0 + self.angle
            tip = (bx + math.cos(a) * (self.BLADE_R + 6), by + math.sin(a) * (self.BLADE_R + 6))
            s1 = (bx + math.cos(a - 0.3) * self.BLADE_R, by + math.sin(a - 0.3) * self.BLADE_R)
            s2 = (bx + math.cos(a + 0.3) * self.BLADE_R, by + math.sin(a + 0.3) * self.BLADE_R)
            pygame.draw.polygon(surface, SPIKE_METAL, [tip, s1, s2])
        pygame.draw.circle(surface, SPIKE_METAL, (bx, by), self.BLADE_R)
        pygame.draw.circle(surface, SPIKE_DARK, (bx, by), self.BLADE_R - 7)
        pygame.draw.circle(surface, OUTLINE, (bx, by), self.BLADE_R, 2)


class RockfallTrap:
    WARN_TIME = 0.60
    GRAVITY = 1500.0

    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        size = max(16, min(40, self.rect.width))
        self.rock = pygame.Rect(0, 0, size, size)
        self.interval = max(0.8, float(data.get("interval", 2.0)))
        self.damage = max(1, int(data.get("damage", 10)))
        self.timer = max(0.0, float(data.get("offset", 0.0)))
        self.state = "wait"
        self.y = float(self.rect.top)
        self.vy = 0.0
        self.debris = []
        self.pebbles = []
        self.style = str(data.get("style", "") or "").strip().lower()
        self.t = random.uniform(0.0, 6.0)

    @property
    def dangerous(self):
        return self.state == "fall"

    def _chandelier_hanging(self):
        return self.state == "warn" or (self.state == "wait" and not self.debris)

    def _crash_debris(self):
        if self.style == "chandelier":
            colors = (CHANDELIER_GLASS, CHANDELIER_GLASS, CHANDELIER_GOLD, CHANDELIER_FLAME)
            n = 14
        else:
            colors = (ROCK_DARK, ROCK)
            n = 10
        return [
            [
                random.uniform(self.rock.left, self.rock.right),
                float(self.rock.centery),
                random.uniform(-150.0, 150.0),
                random.uniform(-340.0, -110.0),
                random.choice((3, 4, 6)),
                random.choice(colors),
            ]
            for _ in range(n)
        ]

    def update(self, dt):
        self.t += dt
        alive_d = []
        for d in self.debris:
            d[3] += self.GRAVITY * dt
            d[0] += d[2] * dt
            d[1] = min(d[1] + d[3] * dt, self.rect.bottom - d[4])
            if d[3] < 1350.0:
                alive_d.append(d)
        self.debris = alive_d

        alive_p = []
        for p in self.pebbles:
            p[2] += self.GRAVITY * dt
            p[1] += p[2] * dt
            if p[1] < self.rect.bottom:
                alive_p.append(p)
        self.pebbles = alive_p

        if self.state == "wait":
            self.timer -= dt
            if self.timer <= 0.0:
                self.state = "warn"
                self.timer = self.WARN_TIME
                self.rock.midtop = (self.rect.centerx, self.rect.top)
                self.y = float(self.rock.top)
                self.vy = 0.0
        elif self.state == "warn":
            self.timer -= dt
            if random.random() < min(1.0, dt * 18.0):
                self.pebbles.append([random.uniform(self.rock.left, self.rock.right), float(self.rock.bottom), 0.0])
            if self.timer <= 0.0:
                self.state = "fall"
        else:
            self.vy += self.GRAVITY * dt
            self.y += self.vy * dt
            self.rock.top = int(round(self.y))
            if self.rock.bottom >= self.rect.bottom:
                self.rock.bottom = self.rect.bottom
                self.state = "wait"
                self.timer = self.interval
                self.debris = self._crash_debris()
                return "crash"
        return None

    def flame_points(self):
        """Return world (x, y) candle flame tips for 4F chandelier ambient glow."""
        if self.style != "chandelier" or self.state == "wait":
            return ()
        w = max(40, int(self.rock.width * 1.6))
        h = int(self.rock.height)
        top = float(self.rect.top) if self._chandelier_hanging() else float(self.rock.top)
        cx = float(self.rect.centerx) + math.sin(self.t * 1.6) * 2.0
        fy = top + h * 0.5 - 9.0
        half = w * 0.5 - 4.0
        return ((cx - half, fy), (cx, fy), (cx + half, fy))

    def _draw_chandelier(self, surface, cx, top, shaking):
        w = max(40, int(self.rock.width * 1.6))
        h = int(self.rock.height)
        if shaking:
            cx += random.choice((-2, 0, 2))
        cx += int(round(math.sin(self.t * 1.6) * 2.0))
        pygame.draw.line(surface, CHANDELIER_GOLD_DARK, (cx, top), (cx, top + h // 2), 3)
        bar = pygame.Rect(0, 0, w, 6)
        bar.midtop = (cx, top + h // 2)
        pygame.draw.ellipse(surface, CHANDELIER_GOLD, bar)
        pygame.draw.ellipse(surface, OUTLINE, bar, 1)
        bowl = pygame.Rect(0, 0, w // 2, 8)
        bowl.midtop = (cx, bar.bottom - 2)
        pygame.draw.ellipse(surface, CHANDELIER_GOLD_DARK, bowl)
        for i in range(5):
            x = bar.left + 4 + i * (w - 8) // 4
            pygame.draw.line(surface, CHANDELIER_GLASS, (x, bar.bottom), (x, bar.bottom + 4 + (i % 2) * 3), 1)
        for x in (bar.left + 4, cx, bar.right - 4):
            pygame.draw.rect(surface, CHANDELIER_CANDLE, (x - 2, bar.top - 7, 4, 7))
            flick = random.randint(0, 2) if shaking else int(1 + math.sin(self.t * 9.0 + x))
            flame = pygame.Rect(0, 0, 4, 5 + flick)
            flame.midbottom = (x, bar.top - 7)
            pygame.draw.ellipse(surface, CHANDELIER_FLAME, flame)
            surface.fill((255, 245, 200), (x - 1, flame.bottom - 3, 2, 2))

    def draw(self, surface, camera_x, camera_y):
        if self.rect.right - camera_x < -60 or self.rect.left - camera_x > WIDTH + 60:
            return
        if self.rect.bottom - camera_y < -60 or self.rect.top - camera_y > HEIGHT + 60:
            return
        if self.state in ("warn", "fall"):
            near = (self.rock.bottom - self.rect.top) / max(1, self.rect.height)
            sw = int(self.rock.width * (0.6 + 0.6 * near))
            shadow = pygame.Rect(0, 0, sw, 6)
            shadow.midbottom = (int(self.rect.centerx - camera_x), int(self.rect.bottom - camera_y))
            pygame.draw.ellipse(surface, OUTLINE, shadow)
        if self.style == "chandelier":
            cx = int(self.rect.centerx - camera_x)
            chain_top = int(max(0, self.rect.top - 120) - camera_y)
            if self._chandelier_hanging():
                top = int(self.rect.top - camera_y)
                pygame.draw.line(surface, CHANDELIER_CHAIN, (cx, chain_top), (cx, top), 2)
                self._draw_chandelier(surface, cx, top, self.state == "warn")
            elif self.state == "wait":
                pygame.draw.line(surface, CHANDELIER_CHAIN, (cx, chain_top), (cx, int(self.rect.top - camera_y - 30)), 2)
            else:
                pygame.draw.line(surface, CHANDELIER_CHAIN, (cx, chain_top), (cx + int(math.sin(self.t * 8) * 3), int(self.rect.top - camera_y - 6)), 2)
                self._draw_chandelier(surface, cx, int(self.rock.top - camera_y), False)
        elif self.state in ("warn", "fall"):
            r = self.rock.move(-camera_x, -camera_y)
            if self.state == "warn":
                r = r.move(random.choice((-2, 0, 2)), 0)
            pts = [
                (r.left + 6, r.top), (r.right - 4, r.top + 2), (r.right, r.centery),
                (r.right - 6, r.bottom), (r.left + 3, r.bottom - 2), (r.left, r.centery - 4),
            ]
            pygame.draw.polygon(surface, ROCK, pts)
            pygame.draw.line(surface, ROCK_DARK, (r.left + 8, r.centery), (r.centerx + 4, r.bottom - 6), 2)
            pygame.draw.polygon(surface, OUTLINE, pts, 2)
        pcol = CHANDELIER_FLAME if self.style == "chandelier" else ROCK
        for x, y, _ in self.pebbles:
            pygame.draw.rect(surface, pcol, (int(x - camera_x), int(y - camera_y), 3, 3))
        for x, y, _, _, sz, col in self.debris:
            pygame.draw.rect(surface, col, (int(x - camera_x), int(y - camera_y), sz, sz))


class WorldPogoOrb:
    def __init__(self, data):
        r = pygame.Rect(data["rect"])
        self.base_x = float(r.centerx)
        self.base_y = float(r.centery)
        self.sprite = _get_pogo_orb_sprite()
        self.rect = self.sprite.get_rect(center=(int(self.base_x), int(self.base_y)))
        self.hit_cooldown = 0.0
        self.flash_timer = 0.0
        self.t = random.uniform(0.0, 6.0)

    def update(self, dt):
        self.t += dt
        if self.hit_cooldown > 0.0:
            self.hit_cooldown = max(0.0, self.hit_cooldown - dt)
        if self.flash_timer > 0.0:
            self.flash_timer = max(0.0, self.flash_timer - dt)
        bob = math.sin(self.t * 3.2) * 4.0
        self.rect.center = (int(round(self.base_x)), int(round(self.base_y + bob)))

    def on_pogo_hit(self):
        self.hit_cooldown = 0.22
        self.flash_timer = 0.18

    def draw(self, surface, camera_x, camera_y):
        sr = self.rect.move(-camera_x, -camera_y)
        if sr.right < -20 or sr.left > WIDTH + 20 or sr.bottom < -20 or sr.top > HEIGHT + 20:
            return
        img = self.sprite
        if self.flash_timer > 0.0:
            img = self.sprite.copy()
            img.fill((120, 230, 255), special_flags=pygame.BLEND_RGB_ADD)
        surface.blit(img, sr)


class WallTorch:
    def __init__(self, data, zone_key, lit=False):
        self.zone_key = str(zone_key)
        self.rect = pygame.Rect(data["rect"])
        self.radius = float(data.get("radius", 160.0))
        self.lit = bool(lit)
        self.interaction_rect = self.rect.inflate(56, 48)
        self.can_interact = False
        self.t = random.uniform(0.0, 6.0)

    def update(self, dt, player_rect):
        self.t += dt
        self.can_interact = (not self.lit) and self.interaction_rect.colliderect(player_rect)

    def light(self):
        if self.lit:
            return False
        self.lit = True
        self.can_interact = False
        get_audio().play_sfx("checkpoint_heal")
        return True

    def draw(self, surface, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -30 or r.left > WIDTH + 30 or r.bottom < -30 or r.top > HEIGHT + 30:
            return
        cx = r.centerx
        pygame.draw.rect(surface, TORCH_WOOD, (cx - 3, r.centery - 2, 6, r.bottom - r.centery + 2))
        pygame.draw.rect(surface, TORCH_IRON, (cx - 8, r.centery - 4, 16, 6))
        pygame.draw.rect(surface, OUTLINE, (cx - 8, r.centery - 4, 16, 6), 1)
        top = r.centery - 4
        if self.lit:
            sway = math.sin(self.t * 9.0) * 2.0
            h = 16.0 + math.sin(self.t * 13.0) * 3.0
            for col, sc in ((FLAME_OUT, 1.0), (FLAME_MID, 0.7), (FLAME_CORE, 0.4)):
                w = 9.0 * sc
                pts = [(cx - w, top), (cx + w, top), (cx + sway * sc, top - h * sc)]
                pygame.draw.polygon(surface, col, pts)
        else:
            for i in range(3):
                y = top - 4 - ((self.t * 18.0 + i * 7.0) % 20.0)
                x = cx + math.sin(self.t * 2.0 + i) * 3.0
                pygame.draw.circle(surface, (90, 90, 100), (int(x), int(y)), 2)

    def draw_prompt_and_glow(self, surface, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -40 or r.left > WIDTH + 40 or r.bottom < -40 or r.top > HEIGHT + 40:
            return
        if self.can_interact:
            draw_floating_prompt_box(
                surface, self.rect.centerx, self.rect.top - 14, camera_x, camera_y,
                "[E]", font, border_color=(255, 165, 65),
            )


class BounceMushroom:
    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.power = float(data.get("power", 950.0))
        self.text = str(data.get("text", "") or "").strip()
        self.squash = 0.0
        self.t = random.uniform(0.0, 6.0)
        self.show_hint = False

    def update(self, dt, player_rect, on_ground):
        self.t += dt
        if self.squash > 0.0:
            self.squash = max(0.0, self.squash - dt)
        self.show_hint = bool(
            self.text
            and on_ground
            and abs(player_rect.centerx - self.rect.centerx) <= 220
            and abs(player_rect.bottom - self.rect.bottom) <= 120
        )

    def draw(self, surface, camera_x, camera_y):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -30 or r.left > WIDTH + 30 or r.bottom < -30 or r.top > HEIGHT + 30:
            return
        k = self.squash / 0.25
        cap_h = max(6, int(r.height * (0.75 - 0.3 * k)))
        cap = pygame.Rect(r.x - int(4 * k), r.bottom - cap_h - 6, r.width + int(8 * k), cap_h)
        pygame.draw.rect(surface, MUSHROOM_STEM, (r.centerx - 6, r.bottom - 8, 12, 8))
        pygame.draw.ellipse(surface, MUSHROOM_CAP, cap)
        pygame.draw.ellipse(surface, MUSHROOM_CAP_DARK, cap, 2)
        glow = 0.5 + 0.5 * math.sin(self.t * 3.0)
        spot = tuple(int(c * (0.7 + 0.3 * glow)) for c in MUSHROOM_SPOT)
        for fx in (0.25, 0.5, 0.75):
            pygame.draw.circle(surface, spot, (cap.x + int(cap.width * fx), cap.y + cap.height // 2), 3)
        pygame.draw.ellipse(surface, OUTLINE, cap, 1)

    def draw_above_darkness(self, surface, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -40 or r.left > WIDTH + 40 or r.bottom < -40 or r.top > HEIGHT + 40:
            return
        # Faint glowing cap dots above darkness
        for fx in (0.25, 0.5, 0.75):
            pygame.draw.circle(surface, MUSHROOM_SPOT, (r.x + int(r.width * fx), r.y + r.height // 2), 3)
        if self.show_hint:
            draw_floating_prompt_box(
                surface, self.rect.centerx, self.rect.top - 12, camera_x, camera_y,
                self.text, font, border_color=MUSHROOM_CAP,
            )


class LightBridge:
    FADE_SPEED = 6.0

    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.alpha = 0.0
        self.solid = False
        self.t = random.uniform(0.0, 6.0)
        self._surf = pygame.Surface(self.rect.size, pygame.SRCALPHA)

    def update(self, dt, lit):
        self.t += dt
        target = 1.0 if lit else 0.0
        step = self.FADE_SPEED * dt
        if self.alpha < target:
            self.alpha = min(target, self.alpha + step)
        else:
            self.alpha = max(target, self.alpha - step)
        was = self.solid
        self.solid = self.alpha > 0.5
        if self.solid and not was:
            return "on"
        if was and not self.solid:
            return "off"
        return None

    def draw(self, surface, camera_x, camera_y):
        if self.alpha <= 0.02:
            return
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -10 or r.left > WIDTH + 10 or r.bottom < -10 or r.top > HEIGHT + 10:
            return
        shimmer = 0.8 + 0.2 * math.sin(self.t * 5.0)
        a = int(200 * self.alpha * shimmer)
        self._surf.fill((*BRIDGE_COLOR, a // 2))
        pygame.draw.rect(self._surf, (*BRIDGE_EDGE, a), self._surf.get_rect(), 2)
        for x in range(6, r.width - 4, 14):
            pygame.draw.line(self._surf, (*BRIDGE_EDGE, a // 2), (x, 2), (x, r.height - 3), 1)
        surface.blit(self._surf, r.topleft)


class AmbushRoom:
    GATE_W = 16
    TRIGGER_MARGIN = 64

    def __init__(self, data, zone_key, cleared=False):
        r = pygame.Rect(data["rect"])
        self.rect = r
        self.zone_key = str(zone_key)
        self.state = "cleared" if cleared else "idle"
        self.gates = [
            pygame.Rect(r.left, r.top, self.GATE_W, r.height),
            pygame.Rect(r.right - self.GATE_W, r.top, self.GATE_W, r.height),
        ]
        self.mobs = []
        self.drop = 0.0

    def should_trigger(self, player_rect):
        inner = self.rect.inflate(-2 * self.TRIGGER_MARGIN, 0)
        return self.state == "idle" and inner.collidepoint(player_rect.center)

    def update(self, dt):
        if self.state == "active":
            self.drop = min(1.0, self.drop + dt * 4.0)
        else:
            self.drop = 0.0

    def draw(self, surface, camera_x, camera_y):
        if self.state != "active":
            return
        for g in self.gates:
            r = g.move(-camera_x, -camera_y)
            h = max(8, int(r.height * self.drop))
            pygame.draw.rect(surface, GATE_IRON, (r.x, r.y, r.width, 8))
            for x in range(r.x + 2, r.right - 1, 6):
                pygame.draw.line(surface, GATE_IRON, (x, r.y), (x, r.y + h), 3)
                pygame.draw.polygon(surface, GATE_TIP, [(x - 2, r.y + h - 4), (x + 2, r.y + h - 4), (x, r.y + h + 2)])
            pygame.draw.rect(surface, OUTLINE, (r.x, r.y, r.width, h), 1)


class ShortcutSwitch:
    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.flag = str(data.get("flag") or "elevator_on")
        self.text = str(data.get("text") or "ELEVATOR ACTIVATED")
        self.interaction_rect = self.rect.inflate(48, 24)
        self.is_on = False
        self.can_interact = False

    def update(self, player_rect, world_flags):
        self.is_on = bool(world_flags.get(self.flag, False))
        self.can_interact = (not self.is_on) and self.interaction_rect.colliderect(player_rect)

    def draw(self, surface, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -30 or r.left > WIDTH + 30 or r.bottom < -30 or r.top > HEIGHT + 30:
            return
        color = SWITCH_ON if self.is_on else SWITCH_OFF
        base = pygame.Rect(0, 0, 28, 10)
        base.midbottom = r.midbottom
        lean = 10 if self.is_on else -10
        tip = (base.centerx + lean, base.top - 20)
        pygame.draw.line(surface, OUTLINE, (base.centerx, base.top), tip, 6)
        pygame.draw.line(surface, (170, 170, 184), (base.centerx, base.top), tip, 2)
        knob = pygame.Rect(0, 0, 10, 10)
        knob.center = tip
        pygame.draw.rect(surface, color, knob)
        pygame.draw.rect(surface, OUTLINE, knob, 2)
        pygame.draw.rect(surface, STONE, base)
        pygame.draw.rect(surface, color, (base.centerx - 3, base.y + 3, 6, 4))
        pygame.draw.rect(surface, OUTLINE, base, 2)
        if self.can_interact:
            draw_floating_prompt_box(
                surface, self.rect.centerx, self.rect.top - 12, camera_x, camera_y,
                "[E]", font, border_color=(90, 255, 160),
            )


class ShortcutElevator:
    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.requires = str(data.get("requires") or "elevator_on")
        self.locked_text = str(data.get("locked_text") or "ELEVATOR IS OFF")
        self.spawn = data.get("spawn") or (4180.0, 2704.0)
        self.interaction_rect = self.rect.inflate(48, 24)
        self.is_on = False
        self.can_interact = False

    def update(self, player_rect, world_flags):
        self.is_on = bool(world_flags.get(self.requires, False))
        self.can_interact = self.interaction_rect.colliderect(player_rect)

    def draw(self, surface, camera_x, camera_y, font):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -30 or r.left > WIDTH + 30 or r.bottom < -30 or r.top > HEIGHT + 30:
            return
        pygame.draw.rect(surface, STONE, r)
        inner = r.inflate(-10, -18)
        inner.bottom = r.bottom
        pygame.draw.rect(surface, INSIDE, inner)
        pygame.draw.line(surface, STONE, (inner.centerx, inner.top), (inner.centerx, inner.bottom - 1), 2)
        pygame.draw.rect(surface, OUTLINE, inner, 2)
        pygame.draw.rect(surface, OUTLINE, r, 2)
        lamp = ELEVATOR_LIT if self.is_on else ELEVATOR_DIM
        cx, top = r.centerx, r.top + 3
        pygame.draw.polygon(surface, lamp, [(cx - 5, top), (cx + 5, top), (cx, top + 6)])
        if self.can_interact:
            draw_floating_prompt_box(
                surface, self.rect.centerx, self.rect.top - 12, camera_x, camera_y,
                "[E]" if self.is_on else "[E] OFF", font, border_color=lamp,
            )


class WorldSign:
    def __init__(self, data):
        self.rect = pygame.Rect(data["rect"])
        self.text = str(data.get("text") or "")
        self.near = False

    def update(self, player_rect):
        self.near = self.rect.inflate(160, 80).colliderect(player_rect)

    def draw(self, surface, camera_x, camera_y):
        r = self.rect.move(-camera_x, -camera_y)
        if r.right < -30 or r.left > WIDTH + 30 or r.bottom < -30 or r.top > HEIGHT + 30:
            return
        pygame.draw.rect(surface, CRUMBLE_DARK, (r.centerx - 2, r.top + 12, 4, r.height - 12))
        board = pygame.Rect(r.x, r.y, r.width, 18)
        pygame.draw.rect(surface, CRUMBLE_WOOD, board)
        pygame.draw.rect(surface, CRUMBLE_DARK, board, 1)

    def draw_prompt(self, surface, camera_x, camera_y, font):
        if self.near and self.text:
            draw_floating_prompt_box(
                surface, self.rect.centerx, self.rect.top - 10, camera_x, camera_y,
                self.text, font, border_color=(210, 175, 115),
            )


# ----------------------------------------------------------------------
# Unified World Object Manager
# ----------------------------------------------------------------------
class WorldObjectManager:
    """Manages all curated Option C1 interactive traps, crystals, chests & world objects per map."""

    def __init__(self):
        self.chests = []
        self.crystals = []
        self.breakables = []
        self.spikes = []
        self.crumbles = []
        self.pendulums = []
        self.rockfalls = []
        self.pogo_orbs = []
        self.torches = []
        self.bounces = []
        self.light_bridges = []
        self.ambushes = []
        self.switches = []
        self.elevators = []
        self.signs = []
        self._game_map = None
        self._added_collisions = []
        self._added_platforms = []
        self._hazard_cooldown = 0.0

    def clear(self):
        if self._game_map is not None:
            for r in self._added_collisions:
                if r in self._game_map.collisions:
                    self._game_map.collisions.remove(r)
            for r in self._added_platforms:
                if r in self._game_map.platforms:
                    self._game_map.platforms.remove(r)
        self._added_collisions.clear()
        self._added_platforms.clear()
        self._game_map = None
        self.chests.clear()
        self.crystals.clear()
        self.breakables.clear()
        self.spikes.clear()
        self.crumbles.clear()
        self.pendulums.clear()
        self.rockfalls.clear()
        self.pogo_orbs.clear()
        self.torches.clear()
        self.bounces.clear()
        self.light_bridges.clear()
        self.ambushes.clear()
        self.switches.clear()
        self.elevators.clear()
        self.signs.clear()
        self._hazard_cooldown = 0.0

    def _add_collision(self, rect):
        if self._game_map is not None and rect not in self._game_map.collisions:
            self._game_map.collisions.append(rect)
            self._added_collisions.append(rect)

    def _remove_collision(self, rect):
        if self._game_map is not None and rect in self._game_map.collisions:
            self._game_map.collisions.remove(rect)
        if rect in self._added_collisions:
            self._added_collisions.remove(rect)

    def _add_platform(self, rect):
        if self._game_map is not None and rect not in self._game_map.platforms:
            self._game_map.platforms.append(rect)
            self._added_platforms.append(rect)

    def _remove_platform(self, rect):
        if self._game_map is not None and rect in self._game_map.platforms:
            self._game_map.platforms.remove(rect)
        if rect in self._added_platforms:
            self._added_platforms.remove(rect)

    def load_for_map(self, game_map, map_key, game):
        self.clear()
        if game_map is None:
            return
        self._game_map = game_map
        is_main = "main_world" in str(map_key).lower()

        # 1. Treasure Chests
        for cdata in getattr(game_map, "chests_data", []):
            cid = str(cdata["chest_id"])
            self.chests.append(WorldChest(cdata, opened=(cid in game.opened_chests)))

        # 2. Curated Option C1 Zones (strictly skipping conflicting zones/IDs)
        for idx, zdata in enumerate(getattr(game_map, "zones_data", [])):
            zkind = zdata["zone"]
            zid = zdata.get("id")
            if zkind in EXCLUDED_ZONE_KINDS:
                continue
            if is_main and zid in EXCLUDED_MAIN_WORLD_ZONE_IDS:
                continue
            zkey = f"{map_key}:{zkind}:{zid if zid is not None else idx}"

            if zkind == "crystal":
                self.crystals.append(CrystalOre(zdata, zkey, broken=(zkey in game.broken_zones)))
            elif zkind == "breakable":
                bw = BreakableWall(zdata, zkey, broken=(zkey in game.broken_zones))
                self.breakables.append(bw)
                if not bw.broken:
                    self._add_collision(bw.rect)
            elif zkind == "spike":
                self.spikes.append(FloorSpike(zdata))
            elif zkind == "crumble":
                cp = CrumblePlatform(zdata)
                self.crumbles.append(cp)
                self._add_platform(cp.rect)
            elif zkind == "pendulum":
                self.pendulums.append(PendulumBlade(zdata))
            elif zkind == "rockfall":
                self.rockfalls.append(RockfallTrap(zdata))
            elif zkind == "pogo_orb":
                self.pogo_orbs.append(WorldPogoOrb(zdata))
            elif zkind == "torch":
                self.torches.append(WallTorch(zdata, zkey, lit=(zkey in game.lit_torches)))
            elif zkind == "bounce":
                bm = BounceMushroom(zdata)
                self.bounces.append(bm)
                self._add_platform(bm.rect)
            elif zkind == "light_bridge":
                self.light_bridges.append(LightBridge(zdata))
            elif zkind == "ambush":
                self.ambushes.append(AmbushRoom(zdata, zkey, cleared=(zkey in game.cleared_ambushes)))
            elif zkind == "switch":
                self.switches.append(ShortcutSwitch(zdata))
            elif zkind == "elevator":
                self.elevators.append(ShortcutElevator(zdata))
            elif zkind == "sign":
                self.signs.append(WorldSign(zdata))

    def _apply_hazard_damage(self, game, base_dmg, source_x=None):
        player = game.player
        if player is None or not player.alive() or player.is_flying or player.is_teleporting:
            return
        if self._hazard_cooldown > 0.0 or player.invincible_timer > 0.0 or player.dash_iframe_timer > 0.0:
            return
        dmg = scale_damage(base_dmg, game.difficulty)
        self._hazard_cooldown = 0.65
        player.invincible_timer = max(player.invincible_timer, 0.55)
        player.cancel_bow_draw()
        if player.is_drinking:
            player.is_drinking = False
            player.drink_timer = 0.0
        if not player.god_mode:
            player.player_hp = max(0, player.player_hp - dmg)
            get_audio().play_sfx("player_death" if player.player_hp <= 0 else "player_hurt")
        else:
            get_audio().play_sfx("block")
        if source_x is not None:
            push = -1.0 if float(source_x) >= player.pos_x else 1.0
            player.knockback_vel_x = push * 220.0
        player.velocity_y = min(player.velocity_y, -260.0)
        game.screen_shake_timer = max(game.screen_shake_timer, 0.14)

    def check_arrow_hit(self, arrow, game):
        """Allow player arrows to hit Crystals and Breakable Walls cleanly via swept segment."""
        p0 = (arrow.prev_x, arrow.prev_y)
        p1 = (arrow.pos_x, arrow.pos_y)
        for cr in self.crystals:
            if not cr.broken and cr.rect.inflate(6, 6).clipline(p0, p1):
                hit_ok, shattered = cr.hit()
                if hit_ok:
                    if shattered:
                        game.broken_zones.add(cr.zone_key)
                        spawn_coin_burst(
                            cr.rect.centerx, cr.rect.bottom - 6, game.game_map, game.coins_group,
                            count=cr.coins,
                        )
                    return True, (cr.rect.centerx, cr.rect.centery)
        for bw in self.breakables:
            if not bw.broken and bw.rect.inflate(4, 4).clipline(p0, p1):
                hit_ok, shattered = bw.hit()
                if hit_ok:
                    if shattered:
                        game.broken_zones.add(bw.zone_key)
                        self._remove_collision(bw.rect)
                    return True, (bw.rect.centerx, bw.rect.centery)
        return False, None

    def update(self, dt, raw_dt, game):
        if self._hazard_cooldown > 0.0:
            self._hazard_cooldown = max(0.0, self._hazard_cooldown - raw_dt)
        player = game.player
        if player is None or not player.alive():
            return
        prect = getattr(player, "collision_rect", player.rect)
        phurt = getattr(player, "hurtbox", prect)

        for ch in self.chests:
            ch.update(raw_dt, prect)
        for cr in self.crystals:
            cr.update(dt)
        for bw in self.breakables:
            bw.update(dt)
        for t in self.torches:
            t.update(raw_dt, prect)
        for sw in self.switches:
            sw.update(prect, game.world_flags)
        for el in self.elevators:
            el.update(prect, game.world_flags)
        for sg in self.signs:
            sg.update(prect)

        # Crumble platforms
        for cp in self.crumbles:
            ev = cp.update(dt, prect, player.on_ground and not player.is_flying)
            if ev == "broke":
                self._remove_platform(cp.rect)
                get_audio().play_sfx("block")
            elif ev == "back":
                self._add_platform(cp.rect)

        # Bounce Mushrooms
        for bm in self.bounces:
            bm.update(raw_dt, prect, player.on_ground)
            if (
                not player.is_flying
                and player.velocity_y >= 0.0
                and player.drop_through_timer <= 0.0
                and abs(prect.bottom - bm.rect.top) <= 6
                and prect.right > bm.rect.left + 2
                and prect.left < bm.rect.right - 2
            ):
                player.velocity_y = -bm.power
                player.on_ground = False
                player.on_one_way_platform = False
                player.is_jumping = True
                player.air_dash_available = True
                player.pogo_bounce_count = 0
                bm.squash = 0.25
                get_audio().play_sfx("pogo_bounce")

        # Light Bridges: lit by equipped TORCH charm nearby, lit wall torches, or DEBUG_MODE
        has_torch_charm = player.has_charm("torch")
        for lb in self.light_bridges:
            lit = bool(game.debug_mode)
            if not lit and has_torch_charm:
                if math.hypot(player.pos_x - lb.rect.centerx, (player.pos_y - 26) - lb.rect.centery) <= 300.0:
                    lit = True
            if not lit:
                for wt in self.torches:
                    if wt.lit and math.hypot(wt.rect.centerx - lb.rect.centerx, wt.rect.centery - lb.rect.centery) <= 380.0:
                        lit = True
                        break
            ev = lb.update(dt, lit)
            if ev == "on":
                self._add_platform(lb.rect)
            elif ev == "off":
                self._remove_platform(lb.rect)

        # Pogo Orbs (4F spike crossings)
        for orb in self.pogo_orbs:
            orb.update(dt)

        # Melee Hitbox interactions with Crystals, Breakable Walls & 4F Pogo Orbs
        for hb in game.get_all_active_hitboxes():
            if not hb.active or hb.owner != "player":
                continue
            for cr in self.crystals:
                if not cr.broken and hb.can_hit(cr) and hb.rect.colliderect(cr.rect):
                    hb.register_hit(cr)
                    hit_ok, shattered = cr.hit()
                    if hit_ok and shattered:
                        game.broken_zones.add(cr.zone_key)
                        spawn_coin_burst(
                            cr.rect.centerx, cr.rect.bottom - 6, game.game_map, game.coins_group,
                            count=cr.coins,
                        )
            for bw in self.breakables:
                if not bw.broken and hb.can_hit(bw) and hb.rect.colliderect(bw.rect):
                    hb.register_hit(bw)
                    hit_ok, shattered = bw.hit()
                    if hit_ok and shattered:
                        game.broken_zones.add(bw.zone_key)
                        self._remove_collision(bw.rect)
            if hb.tag == "player_down_slash":
                for orb in self.pogo_orbs:
                    if orb.hit_cooldown <= 0.0 and hb.can_hit(orb) and hb.rect.colliderect(orb.rect):
                        hb.register_hit(orb)
                        orb.on_pogo_hit()
                        player.on_pogo_hit(vfx_group=game.vfx_group)

        # Hazard Traps (all ignored while DEBUG [G] Fly is active!)
        for sp in self.spikes:
            if not player.is_flying and phurt.colliderect(sp.rect):
                self._apply_hazard_damage(game, sp.damage, source_x=sp.rect.centerx)

        for pend in self.pendulums:
            pend.update(dt)
            if not player.is_flying and phurt.colliderect(pend.hit_rect):
                self._apply_hazard_damage(game, pend.damage, source_x=pend.blade[0] - pend.swing_dir * 20)

        for rf in self.rockfalls:
            ev = rf.update(dt)
            if ev == "crash":
                if abs(rf.rect.centerx - player.pos_x) <= 640 and abs(rf.rect.bottom - player.pos_y) <= 420:
                    get_audio().play_sfx("block")
            if rf.dangerous and not player.is_flying and phurt.colliderect(rf.rock):
                self._apply_hazard_damage(game, rf.damage, source_x=rf.rock.centerx)

        # Ambush Rooms (1F East & 4F)
        for amb in self.ambushes:
            amb.update(dt)
            if amb.state == "idle" and not player.is_flying and amb.should_trigger(prect):
                amb.state = "active"
                for g in amb.gates:
                    self._add_collision(g)
                amb.mobs = game._spawn_ambush_mobs_in_rect(amb.rect)
                get_audio().play_sfx("encounter")
            elif amb.state == "active":
                alive_mobs = [m for m in amb.mobs if m.alive() and getattr(m, "hp", 1.0) > 0.0]
                if not alive_mobs:
                    amb.state = "cleared"
                    for g in amb.gates:
                        self._remove_collision(g)
                    game.cleared_ambushes.add(amb.zone_key)
                    get_audio().play_sfx("level_clear")

    def handle_interact(self, game):
        """Process [E] interaction for chests, wall torches, shortcut switch & shortcut elevator."""
        # 1. Chests
        for ch in self.chests:
            if ch.can_interact:
                coins = ch.open()
                if coins > 0:
                    game.opened_chests.add(ch.chest_id)
                    game.player.coins += coins
                    get_audio().play_sfx("checkpoint_heal")
                    game.vfx_group.add(HealVFX(ch.rect.centerx, ch.rect.bottom, duration=0.65))
                return True

        # 2. Wall Torches
        for wt in self.torches:
            if wt.can_interact and wt.light():
                game.lit_torches.add(wt.zone_key)
                return True

        # 3. 2F Shortcut Switch
        for sw in self.switches:
            if sw.can_interact:
                game.world_flags[sw.flag] = True
                sw.is_on = True
                sw.can_interact = False
                get_audio().play_sfx("level_clear")
                game.timed_banners.push(
                    "SHORTCUT ELEVATOR ACTIVATED",
                    style="charm",
                    duration=3.2,
                    accent_color=(90, 255, 160),
                )
                return True

        # 4. 2F Shortcut Elevator -> 1F (4180, 2704)
        for el in self.elevators:
            if el.can_interact:
                if el.is_on:
                    sx, sy = el.spawn
                    floor_y = float(game.get_floor_y_at(sx, default=int(sy), ref_y=sy))
                    game.player.cancel_bow_draw()
                    game.vfx_group.add(PortalTeleportVFX(game.player.pos_x, game.player.pos_y, duration=0.45, mode="depart"))
                    game.player.teleport(sx, floor_y)
                    game.vfx_group.add(PortalTeleportVFX(sx, floor_y, duration=0.55, mode="arrive"))
                    get_audio().play_sfx("portal_warp")
                    game.update_camera()
                else:
                    get_audio().play_sfx("block")
                    game.timed_banners.push(
                        el.locked_text.upper() or "ELEVATOR IS OFF",
                        style="charm",
                        duration=2.8,
                        accent_color=(220, 95, 110),
                    )
                return True

        return False

    def register_lights(self, flashlight, camera_x, camera_y):
        """Register crystal glow, lit wall torches, and bounce mushrooms into the sewer darkness mask."""
        for wt in self.torches:
            if wt.lit:
                flashlight.add_light(wt.rect.centerx - camera_x, wt.rect.centery - camera_y)
        for cr in self.crystals:
            if not cr.broken:
                flashlight.add_light(cr.rect.centerx - camera_x, cr.rect.centery - camera_y)
        for bm in self.bounces:
            flashlight.add_light(bm.rect.centerx - camera_x, bm.rect.centery - camera_y)

    def draw_world(self, surface, camera_x, camera_y, font):
        for lb in self.light_bridges:
            lb.draw(surface, camera_x, camera_y)
        for cp in self.crumbles:
            cp.draw(surface, camera_x, camera_y)
        for bm in self.bounces:
            bm.draw(surface, camera_x, camera_y)
        for sp in self.spikes:
            sp.draw(surface, camera_x, camera_y)
        for bw in self.breakables:
            bw.draw(surface, camera_x, camera_y)
        for cr in self.crystals:
            cr.draw(surface, camera_x, camera_y)
        for wt in self.torches:
            wt.draw(surface, camera_x, camera_y, font)
        for ch in self.chests:
            ch.draw(surface, camera_x, camera_y, font)
        for sw in self.switches:
            sw.draw(surface, camera_x, camera_y, font)
        for el in self.elevators:
            el.draw(surface, camera_x, camera_y, font)
        for sg in self.signs:
            sg.draw(surface, camera_x, camera_y)
        for orb in self.pogo_orbs:
            orb.draw(surface, camera_x, camera_y)
        for pend in self.pendulums:
            pend.draw(surface, camera_x, camera_y)
        for rf in self.rockfalls:
            rf.draw(surface, camera_x, camera_y)
        for amb in self.ambushes:
            amb.draw(surface, camera_x, camera_y)

    def draw_above_darkness(self, surface, camera_x, camera_y, font):
        """Render glowing crystals, bounce mushroom hints, torch prompts & signs cleanly over sewer darkness."""
        for cr in self.crystals:
            cr.draw_glow(surface, camera_x, camera_y)
        for lb in self.light_bridges:
            if lb.alpha > 0.15:
                lb.draw(surface, camera_x, camera_y)
        for bm in self.bounces:
            bm.draw_above_darkness(surface, camera_x, camera_y, font)
        for wt in self.torches:
            wt.draw_prompt_and_glow(surface, camera_x, camera_y, font)
        for sg in self.signs:
            sg.draw_prompt(surface, camera_x, camera_y, font)
