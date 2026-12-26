"""
Data-Driven Charm Registry, Pixel Icons, World Drops & Special Ability VFX.

Adding a new Boss charm in the future only requires:
  1. Add an entry to CHARM_DEFS (and CHARM_ORDER).
  2. Add the Boss key mapping to BOSS_CHARM_REWARDS.
  3. Call game.spawn_charm_drop(charm_id, (x, y)) when the Boss dies.
"""

import math
import pygame
from VFX import Hitbox

# ----------------------------------------------------------------------
# Charm Registry (Data-Driven)
# ----------------------------------------------------------------------
CHARM_DEFS = {
    "blue_soul": {
        "id": "blue_soul",
        "name": "BLUE SOUL",
        "boss_source": "SANS",
        "effect_desc": "DASH CD -25%  |  IFRAME +0.08S  |  KARMA DOT",
        "accent_color": (0, 216, 255),
        "icon_key": "blue_soul",
        "params": {
            "dash_cooldown_mult": 0.75,
            "dash_iframe_bonus": 0.08,
            "karma_duration": 2.5,
            "karma_tick_interval": 0.5,
            "karma_tick_damage": 2.0,
        },
    },
    "yamato_shard": {
        "id": "yamato_shard",
        "name": "YAMATO SHARD",
        "boss_source": "VERGIL",
        "effect_desc": "SLASH DMG +25%  |  PARRY / 3-HIT SLASH WAVE",
        "accent_color": (160, 115, 255),
        "icon_key": "yamato_shard",
        "params": {
            "damage_mult": 1.25,
            "parry_wave": True,
            "combo_wave_hits": 3,
            "wave_damage_mult": 0.85,
        },
    },
    "torch": {
        "id": "torch",
        "name": "TORCH",
        "boss_source": "SEWER SHOP",
        "unlock_hint": "BUY BEFORE SEWER ENTRANCE",
        "effect_desc": "ILLUMINATES THE DARK SEWER",
        "accent_color": (255, 158, 44),
        "icon_key": "torch",
        "params": {
            "light_radius": 275,
        },
    },
    "lords_exultation": {
        "id": "lords_exultation",
        "name": "LORD'S EXULTATION",
        "boss_source": "MOHG",
        "effect_desc": "ATTACKS INFLICT BLEED & BOOST DMG",
        "accent_color": (230, 46, 77),
        "icon_key": "lords_exultation",
        "params": {
            "bleed_per_hit": 25.0,
            "bleed_threshold": 100.0,
            "bleed_pct_hp": 0.08,
            "bleed_min_damage": 15.0,
            "bleed_max_damage": 35.0,
            "exultation_duration": 4.5,
            "exultation_damage_mult": 1.20,
        },
    },
    "true_soul": {
        "id": "true_soul",
        "name": "TRUE SOUL",
        "boss_source": "SANS (SPARED)",
        "unlock_hint": "SPARE SLIMES & SPEAK TO SANS",
        "effect_desc": "PARRY +0.05S  |  HEAL +10%  |  QUIVER -30%",
        "accent_color": (255, 230, 109),
        "icon_key": "true_soul",
        "params": {
            "parry_window_bonus": 0.05,
            "flask_heal_bonus": 0.10,
            "quiver_regen_mult": 0.70,
        },
    },
}

CHARM_ORDER = ["blue_soul", "true_soul", "yamato_shard", "torch", "lords_exultation"]

BOSS_CHARM_REWARDS = {
    "sans": "blue_soul",
    "vergil": "yamato_shard",
    "mohg": "lords_exultation",
}

# Reserved hook mapping for future Miniboss charm drops (None = coins + heal reward only)
MINIBOSS_CHARM_REWARDS = {}


def on_miniboss_defeated(game, miniboss):
    """
    Expansion hook invoked when the Sanctum Vestibule Miniboss (Rift Enforcer) is defeated.
    Currently serves as a clean drop hook for future Miniboss charms (barrier unlock is
    handled by Main.py; register future charm IDs in MINIBOSS_CHARM_REWARDS).
    """
    if game is None or miniboss is None:
        return False
    charm_id = MINIBOSS_CHARM_REWARDS.get("rift_enforcer")
    if charm_id and charm_id in CHARM_DEFS:
        return game.spawn_charm_drop(charm_id, (miniboss.pos_x, miniboss.pos_y)) is not None
    return False


def get_charm_def(charm_id):
    return CHARM_DEFS.get(str(charm_id))


def has_charm(player, charm_id):
    equipped = getattr(player, "equipped_charms", ())
    return charm_id in equipped


def get_dash_cooldown_mult(player):
    mult = 1.0
    for cid in getattr(player, "equipped_charms", ()):
        cdef = CHARM_DEFS.get(cid)
        if cdef:
            mult *= float(cdef.get("params", {}).get("dash_cooldown_mult", 1.0))
    return max(0.25, mult)


def get_dash_iframe_bonus(player):
    bonus = 0.0
    for cid in getattr(player, "equipped_charms", ()):
        cdef = CHARM_DEFS.get(cid)
        if cdef:
            bonus += float(cdef.get("params", {}).get("dash_iframe_bonus", 0.0))
    return bonus


def get_attack_damage_mult(player):
    mult = 1.0
    for cid in getattr(player, "equipped_charms", ()):
        cdef = CHARM_DEFS.get(cid)
        if cdef:
            mult *= float(cdef.get("params", {}).get("damage_mult", 1.0))
    # Lord's Exultation temporary +20% crimson damage buff after proccing Bleed on an enemy
    if getattr(player, "exultation_timer", 0.0) > 0.0 and has_charm(player, "lords_exultation"):
        e_mult = float(CHARM_DEFS["lords_exultation"]["params"].get("exultation_damage_mult", 1.20))
        mult *= e_mult
    return mult


def get_exultation_params(player):
    if not has_charm(player, "lords_exultation"):
        return None
    return CHARM_DEFS["lords_exultation"]["params"]


def get_karma_params(player):
    if not has_charm(player, "blue_soul"):
        return None
    return CHARM_DEFS["blue_soul"]["params"]


def get_yamato_params(player):
    if not has_charm(player, "yamato_shard"):
        return None
    return CHARM_DEFS["yamato_shard"]["params"]


def get_parry_window_bonus(player):
    bonus = 0.0
    for cid in getattr(player, "equipped_charms", ()):
        cdef = CHARM_DEFS.get(cid)
        if cdef:
            bonus += float(cdef.get("params", {}).get("parry_window_bonus", 0.0))
    return bonus


def get_flask_heal_bonus(player):
    bonus = 0.0
    for cid in getattr(player, "equipped_charms", ()):
        cdef = CHARM_DEFS.get(cid)
        if cdef:
            bonus += float(cdef.get("params", {}).get("flask_heal_bonus", 0.0))
    return bonus


def get_quiver_regen_mult(player):
    mult = 1.0
    for cid in getattr(player, "equipped_charms", ()):
        cdef = CHARM_DEFS.get(cid)
        if cdef:
            mult *= float(cdef.get("params", {}).get("quiver_regen_mult", 1.0))
    return max(0.35, mult)


# ----------------------------------------------------------------------
# Crisp Procedural Pixel Charm Icons (Zero external asset dependency)
# ----------------------------------------------------------------------
def draw_charm_icon(surface, charm_id, rect, locked=False, elapsed=0.0):
    cx, cy = rect.centerx, rect.centery
    size = min(rect.width, rect.height)
    s = max(2, size // 12)  # pixel cell size

    if locked:
        # Dim gray padlock silhouette for undiscovered boss charms
        shackle = pygame.Rect(cx - s * 2, cy - s * 4, s * 4, s * 4)
        pygame.draw.arc(surface, (88, 94, 114), shackle, 0.0, math.pi, max(2, s))
        body = pygame.Rect(cx - s * 3, cy - s * 1, s * 6, s * 5)
        pygame.draw.rect(surface, (52, 56, 72), body, border_radius=2)
        pygame.draw.rect(surface, (92, 98, 120), body, 2, border_radius=2)
        pygame.draw.rect(surface, (28, 30, 42), (cx - s // 2, cy + s, max(2, s), s * 2))
        return

    cdef = CHARM_DEFS.get(charm_id)
    accent = cdef["accent_color"] if cdef else (200, 210, 230)
    pulse = 0.85 + 0.15 * math.sin(elapsed * 4.5)

    if charm_id == "blue_soul":
        # Undertale-inspired pixel cyan soul heart with subtle white rim
        heart_rows = [
            "01100110",
            "11111111",
            "11211111",
            "11111111",
            "01111110",
            "00111100",
            "00011000",
        ]
        ox = cx - (len(heart_rows[0]) * s) // 2
        oy = cy - (len(heart_rows) * s) // 2
        core = (int(20 * pulse), int(216 * pulse), 255)
        for ry, row in enumerate(heart_rows):
            for rx, ch in enumerate(row):
                if ch == "0":
                    continue
                col = (225, 252, 255) if ch == "2" else core
                pygame.draw.rect(surface, col, (ox + rx * s, oy + ry * s, s, s))
        # Dark outline corners
        pygame.draw.circle(surface, (255, 255, 255), (cx - s * 2, cy - s * 2), max(1, s // 2))
        return

    if charm_id == "true_soul":
        # Radiant Gold-White Determination Heart with 4-point prismatic halo sparkles
        heart_rows = [
            "01100110",
            "11211111",
            "12221111",
            "11111111",
            "01111110",
            "00111100",
            "00011000",
        ]
        ox = cx - (len(heart_rows[0]) * s) // 2
        oy = cy - (len(heart_rows) * s) // 2
        gold = (255, int(226 * pulse), int(102 * pulse))
        white = (255, 252, 232)
        for ry, row in enumerate(heart_rows):
            for rx, ch in enumerate(row):
                if ch == "0":
                    continue
                col = white if ch == "2" else gold
                pygame.draw.rect(surface, col, (ox + rx * s, oy + ry * s, s, s))
        # 4 outer cross-star halo pixels echoing INDIE CROSS determination aura
        halo_col = (180, 245, 255) if int(elapsed * 3.0) % 2 == 0 else white
        for dx, dy in ((0, -s * 5), (0, s * 5), (-s * 5, 0), (s * 5, 0)):
            pygame.draw.rect(surface, halo_col, (cx + dx - s // 2, cy + dy - s // 2, max(2, s), max(2, s)))
        return

    if charm_id == "yamato_shard":
        # Sharp angled crystal blade shard (blue-violet core + glowing cyan edge)
        outer_pts = [
            (cx + s * 3, cy - s * 5),
            (cx + s * 4, cy - s * 2),
            (cx - s * 1, cy + s * 4),
            (cx - s * 4, cy + s * 5),
            (cx - s * 3, cy + s * 1),
        ]
        inner_pts = [
            (cx + s * 2, cy - s * 3),
            (cx + s * 2, cy - s * 1),
            (cx - s * 1, cy + s * 3),
            (cx - s * 2, cy + s * 2),
        ]
        glow_col = (int(165 * pulse), int(115 * pulse), 255)
        pygame.draw.polygon(surface, glow_col, outer_pts)
        pygame.draw.polygon(surface, (110, 235, 255), outer_pts, 2)
        pygame.draw.polygon(surface, (235, 248, 255), inner_pts)
        return

    if charm_id == "torch":
        # Crisp pixel Torch icon: wooden handle + dark iron sconce + animated warm orange-gold flame
        flicker = int(round(math.sin(elapsed * 11.0)))
        # Wooden handle
        pygame.draw.rect(surface, (118, 72, 34), (cx - s, cy + s, s * 2, s * 5))
        pygame.draw.rect(surface, (74, 44, 20), (cx - s, cy + s, s * 2, s * 5), 1)
        # Iron cup / sconce
        pygame.draw.rect(surface, (78, 84, 102), (cx - s * 2, cy, s * 4, s * 2))
        pygame.draw.rect(surface, (175, 184, 205), (cx - s * 2, cy, s * 4, max(1, s // 2)))
        # Outer orange flame
        outer_f = [
            (cx, cy - s * 5 + flicker),
            (cx + s * 3, cy - s),
            (cx + s * 2, cy),
            (cx - s * 2, cy),
            (cx - s * 3, cy - s),
        ]
        # Inner bright gold-white core
        inner_f = [
            (cx, cy - s * 3 + flicker),
            (cx + s, cy - s // 2),
            (cx - s, cy - s // 2),
        ]
        pygame.draw.polygon(surface, (255, 128, 32), outer_f)
        pygame.draw.polygon(surface, (255, 214, 78), outer_f, 1)
        pygame.draw.polygon(surface, (255, 248, 200), inner_f)
        return

    if charm_id == "lords_exultation":
        # Crimson Blood Sigil Medallion: dark-gold double-horned crest + glowing ruby blood core
        gold = (204, 166, 98)
        crimson = (int(230 * pulse), int(42 * pulse), int(72 * pulse))
        # Outer dark-gold medallion diamond
        outer = [
            (cx, cy - s * 4),
            (cx + s * 4, cy),
            (cx, cy + s * 5),
            (cx - s * 4, cy),
        ]
        pygame.draw.polygon(surface, (42, 12, 20), outer)
        pygame.draw.polygon(surface, gold, outer, 2)
        # Curved twin omen horn crest atop the medallion
        pygame.draw.lines(
            surface, gold, False,
            [(cx - s * 2, cy - s * 2), (cx - s * 4, cy - s * 5), (cx - s, cy - s * 4)],
            max(2, s // 2),
        )
        pygame.draw.lines(
            surface, gold, False,
            [(cx + s * 2, cy - s * 2), (cx + s * 4, cy - s * 5), (cx + s, cy - s * 4)],
            max(2, s // 2),
        )
        # Inner crimson blood drop gem + bright glint
        drop = [
            (cx, cy - s * 2),
            (cx + s * 2, cy + s),
            (cx, cy + s * 3),
            (cx - s * 2, cy + s),
        ]
        pygame.draw.polygon(surface, crimson, drop)
        pygame.draw.polygon(surface, (255, 130, 145), drop, 1)
        pygame.draw.rect(surface, (255, 235, 235), (cx - s // 2, cy, max(2, s // 2), max(2, s // 2)))
        return

    # Generic fallback diamond icon for future Boss charms
    pts = [(cx, cy - s * 4), (cx + s * 4, cy), (cx, cy + s * 4), (cx - s * 4, cy)]
    pygame.draw.polygon(surface, accent, pts)
    pygame.draw.polygon(surface, (255, 255, 255), pts, 2)


# ----------------------------------------------------------------------
# Independent Key Item Pixel Icons & World Pickup (Does NOT use Charm Slots!)
# ----------------------------------------------------------------------
def draw_key_icon(surface, key_state, rect, elapsed=0.0):
    """
    Draw crisp pixel-art key icon for 'unknown' (??? KEY), 'throne_key' (THRONE KEY),
    or 'flesh_key' (FLESH KEY). Strictly integer pixel rects/polygons with zero anti-aliasing.
    """
    cx, cy = rect.centerx, rect.centery
    size = min(rect.width, rect.height)
    s = max(2, size // 12)
    pulse = 0.84 + 0.16 * math.sin(elapsed * 4.8)

    if key_state == "flesh_key":
        # Pulsing crimson & bone-ivory Flesh Key forged at Mohg's Blood Altar
        crimson = (int(230 * pulse), int(40 * pulse), int(68 * pulse))
        deep = (118, 16, 34)
        bone = (238, 212, 198)
        glow = (255, 132, 148)
        bow = [(cx - s * 5, cy), (cx - s * 3, cy - s * 3), (cx - s, cy), (cx - s * 3, cy + s * 3)]
        pygame.draw.polygon(surface, crimson, bow)
        pygame.draw.polygon(surface, deep, bow, 2)
        # Organic pulsing ruby eye inside bow
        pygame.draw.rect(surface, (42, 6, 14), (cx - s * 4, cy - s, s * 2, s * 2))
        pygame.draw.rect(surface, glow, (cx - s * 3 - s // 2, cy - s // 2, max(2, s), max(2, s)))
        # Bone-ribbed crimson shaft & jagged blood teeth
        pygame.draw.rect(surface, crimson, (cx - s, cy - s // 2, s * 6, max(2, s)))
        pygame.draw.rect(surface, bone, (cx, cy - s // 2, max(2, s), max(1, s // 2)))
        pygame.draw.rect(surface, bone, (cx + s * 2, cy - s // 2, max(2, s), max(1, s // 2)))
        pygame.draw.rect(surface, crimson, (cx + s * 2, cy + s // 2, max(2, s), s * 2))
        pygame.draw.rect(surface, deep, (cx + s * 3, cy + s // 2, max(2, s), s))
        pygame.draw.rect(surface, crimson, (cx + s * 4, cy + s // 2, max(2, s), s * 3))
        pygame.draw.rect(surface, glow, (cx + s * 4, cy + s * 2, max(2, s), max(2, s)))
        return

    if key_state == "throne_key":
        # Radiant antique-gold & electric-cyan royal Throne Key
        gold = (int(228 * pulse), int(188 * pulse), int(102 * pulse))
        hi = (255, 242, 198)
        cyan = (0, int(216 * pulse), 255)
        dark = (58, 40, 18)
        # Ornate diamond bow (left)
        bow = [(cx - s * 5, cy), (cx - s * 3, cy - s * 3), (cx - s, cy), (cx - s * 3, cy + s * 3)]
        pygame.draw.polygon(surface, gold, bow)
        pygame.draw.polygon(surface, dark, bow, 1)
        pygame.draw.rect(surface, cyan, (cx - s * 4, cy - s, s * 2, s * 2))
        pygame.draw.rect(surface, (235, 252, 255), (cx - s * 3 - s // 2, cy - s // 2, max(2, s), max(2, s)))
        # Shaft & twin royal teeth (right)
        pygame.draw.rect(surface, gold, (cx - s, cy - s // 2, s * 6, max(2, s)))
        pygame.draw.rect(surface, hi, (cx - s, cy - s // 2, s * 6, max(1, s // 2)))
        pygame.draw.rect(surface, gold, (cx + s * 2, cy + s // 2, max(2, s), s * 2))
        pygame.draw.rect(surface, gold, (cx + s * 4, cy + s // 2, max(2, s), s * 3))
        pygame.draw.rect(surface, cyan, (cx + s * 4, cy + s * 2, max(2, s), max(2, s)))
        return

    # 'unknown' (??? KEY): weathered dim silver key with crimson fracture
    metal = (146, 152, 170)
    shade = (84, 88, 106)
    crack = (int(230 * pulse), 46, 77)
    bow = [(cx - s * 5, cy), (cx - s * 3, cy - s * 3), (cx - s, cy), (cx - s * 3, cy + s * 3)]
    pygame.draw.polygon(surface, metal, bow)
    pygame.draw.polygon(surface, shade, bow, 2)
    pygame.draw.rect(surface, (28, 22, 34), (cx - s * 4, cy - s, s * 2, s * 2))
    # Shaft & single jagged tooth
    pygame.draw.rect(surface, metal, (cx - s, cy - s // 2, s * 6, max(2, s)))
    pygame.draw.rect(surface, shade, (cx - s, cy, s * 6, max(1, s // 2)))
    pygame.draw.rect(surface, metal, (cx + s * 3, cy + s // 2, max(2, s), s * 2))
    # Glowing crimson rift crack across key bow & shaft
    pygame.draw.line(surface, crack, (cx - s * 4, cy - s * 2), (cx - s * 2, cy + s * 2), max(2, s // 2))
    pygame.draw.rect(surface, crack, (cx + s, cy - s // 2, max(2, s // 2), max(2, s)))


class KeyItemDrop(pygame.sprite.Sprite):
    """Floating glowing world drop for independent key items (e.g. Rift Enforcer -> ??? KEY)."""

    def __init__(self, key_state, pos_x, ground_y):
        super().__init__()
        self.key_state = str(key_state)
        self.base_x = float(pos_x)
        self.base_y = float(ground_y) - 34.0
        self.pos_x = self.base_x
        self.pos_y = self.base_y
        self.elapsed = 0.0
        self.pickup_rect = pygame.Rect(0, 0, 56, 68)
        self.pickup_rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))
        self.collected = False

    def update(self, dt):
        self.elapsed += dt
        self.pos_y = self.base_y + math.sin(self.elapsed * 4.0) * 6.5
        self.pickup_rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))

    def can_pickup(self, player):
        if self.collected or player is None or not player.alive():
            return False
        p_rect = getattr(player, "collision_rect", player.rect)
        return self.pickup_rect.colliderect(p_rect)

    def draw(self, surface, camera_x, camera_y):
        if self.collected:
            return
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        pulse = 0.5 + 0.5 * math.sin(self.elapsed * 5.2)
        accent = (230, 46, 77) if self.key_state == "unknown" else (228, 188, 102)
        glow_r = int(24 + 8 * pulse)
        glow = pygame.Surface((glow_r * 2 + 4, glow_r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*accent, int(62 + 46 * pulse)), (glow_r + 2, glow_r + 2), glow_r)
        pygame.draw.circle(glow, (255, 240, 240, int(68 + 42 * pulse)), (glow_r + 2, glow_r + 2), max(6, glow_r // 2), 2)
        surface.blit(glow, (sx - glow_r - 2, sy - glow_r - 2))

        icon_rect = pygame.Rect(0, 0, 34, 34)
        icon_rect.center = (sx, sy)
        draw_key_icon(surface, self.key_state, icon_rect, elapsed=self.elapsed)


# ----------------------------------------------------------------------
# World Drop Entity (glowing bobbing pixel charm on Boss death spot)
# ----------------------------------------------------------------------
class CharmDrop(pygame.sprite.Sprite):
    def __init__(self, charm_id, pos_x, ground_y):
        super().__init__()
        self.charm_id = str(charm_id)
        self.cdef = CHARM_DEFS.get(self.charm_id, {})
        self.accent_color = self.cdef.get("accent_color", (0, 216, 255))
        self.base_x = float(pos_x)
        self.base_y = float(ground_y) - 34.0
        self.pos_x = self.base_x
        self.pos_y = self.base_y
        self.elapsed = 0.0
        self.pickup_rect = pygame.Rect(0, 0, 56, 68)
        self.pickup_rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))
        self.collected = False

    def update(self, dt):
        self.elapsed += dt
        self.pos_y = self.base_y + math.sin(self.elapsed * 3.8) * 7.0
        self.pickup_rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))

    def can_pickup(self, player):
        if self.collected or player is None or not player.alive():
            return False
        p_rect = getattr(player, "collision_rect", player.rect)
        return self.pickup_rect.colliderect(p_rect)

    def draw(self, surface, camera_x, camera_y):
        if self.collected:
            return
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        pulse = 0.5 + 0.5 * math.sin(self.elapsed * 5.0)
        glow_r = int(24 + 8 * pulse)
        glow = pygame.Surface((glow_r * 2 + 4, glow_r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(
            glow,
            (*self.accent_color, int(58 + 45 * pulse)),
            (glow_r + 2, glow_r + 2),
            glow_r,
        )
        pygame.draw.circle(
            glow,
            (255, 255, 255, int(65 + 45 * pulse)),
            (glow_r + 2, glow_r + 2),
            max(6, glow_r // 2),
            2,
        )
        surface.blit(glow, (sx - glow_r - 2, sy - glow_r - 2))

        icon_rect = pygame.Rect(0, 0, 32, 32)
        icon_rect.center = (sx, sy)
        draw_charm_icon(surface, self.charm_id, icon_rect, locked=False, elapsed=self.elapsed)


# ----------------------------------------------------------------------
# Yamato Shard Special Projectile: Mini Dimension-Slash Wave
# ----------------------------------------------------------------------
class CharmSlashWaveVFX(pygame.sprite.Sprite):
    def __init__(self, x, y, direction, damage, active_hitboxes, speed=760.0, duration=0.85):
        super().__init__()
        self.pos_x = float(x)
        self.pos_y = float(y)
        self.direction = 1 if direction >= 0 else -1
        self.speed = float(speed)
        self.duration = float(duration)
        self.timer = 0.0
        self.alive_flag = True

        self.hitbox = Hitbox(
            owner="player",
            rect=pygame.Rect(0, 0, 42, 62),
            damage=float(damage),
            knockback_x=self.direction * 160.0,
            lifetime=None,
            tag="yamato_charm_wave",
        )
        self.hitbox.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))
        self.hitbox.vfx_owner = self
        active_hitboxes.append(self.hitbox)

    @property
    def anchor_point(self):
        return (int(round(self.pos_x)), int(round(self.pos_y)))

    def destroy(self):
        self.alive_flag = False
        if self.hitbox is not None:
            self.hitbox.destroy()
        self.kill()

    def update(self, dt):
        if not self.alive_flag:
            return
        self.timer += dt
        if self.timer >= self.duration:
            self.destroy()
            return
        self.pos_x += self.direction * self.speed * dt
        self.hitbox.rect.center = (int(round(self.pos_x)), int(round(self.pos_y)))

    def draw(self, surface, camera_x, camera_y):
        if not self.alive_flag:
            return
        sx = int(round(self.pos_x - camera_x))
        sy = int(round(self.pos_y - camera_y))
        fade = max(0.0, 1.0 - max(0.0, (self.timer - self.duration * 0.65) / (self.duration * 0.35)))
        alpha = max(0, min(255, int(255 * fade)))

        surf = pygame.Surface((56, 76), pygame.SRCALPHA)
        # Crescent slash wave (mirrored by facing direction)
        if self.direction > 0:
            arc_pts = [(12, 8), (38, 22), (48, 38), (38, 54), (12, 68), (28, 38)]
            core_pts = [(22, 16), (40, 38), (22, 60), (30, 38)]
        else:
            arc_pts = [(44, 8), (18, 22), (8, 38), (18, 54), (44, 68), (28, 38)]
            core_pts = [(34, 16), (16, 38), (34, 60), (26, 38)]
        pygame.draw.polygon(surf, (130, 80, 255, int(alpha * 0.55)), arc_pts)
        pygame.draw.polygon(surf, (0, 216, 255, alpha), arc_pts, 2)
        pygame.draw.polygon(surf, (235, 252, 255, alpha), core_pts)
        surface.blit(surf, (sx - 28, sy - 38))
