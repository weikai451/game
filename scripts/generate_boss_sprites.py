"""
Procedural 1x-Native -> 3x-NEAREST Pixel Art Sprite Sheet Generator
for INDIE CROSS:
  1. Mohg, Lord of Blood (assets/sprites/mohg/) — 88x72 native -> 264x216 (3x NEAREST)
     11 animation states x Phase 1 & Phase 2 (winged + flaming trident) + 6-frame Bloodflame Pool
  2. Rift Enforcer (assets/sprites/rift_enforcer/) — 44x38 native -> 132x114 (3x NEAREST)
     9 animation states x Cyan Normal & Crimson <=50% Overdrive + 4-frame Spinning Rift Blade
  3. Blood Waygate (assets/sprites/sewer/waygate_sheet.png) — 36x48 native -> 108x144 (3x NEAREST)
     6-frame active swirling Sending Gate + 2-frame dormant ember state

All sprites strictly use:
  - True 1x native pixel drawing + automatic 1px crisp dark outline pass
  - 3-to-4 tone shading (deep shadow / base / midtone / specular highlight)
  - Integer 3x NEAREST upscaling (zero blur / zero anti-aliasing)
  - Feet/hem anchored at exact bottom row y = H - 1 (0px floating or sinking on midbottom!)
"""

import math
import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

SCALE = 3


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def px(surf, x, y, col):
    w, h = surf.get_size()
    ix, iy = int(round(x)), int(round(y))
    if 0 <= ix < w and 0 <= iy < h:
        surf.set_at((ix, iy), col)


def hline(surf, x0, x1, y, col):
    if x0 > x1:
        x0, x1 = x1, x0
    for x in range(int(round(x0)), int(round(x1)) + 1):
        px(surf, x, y, col)


def vline(surf, x, y0, y1, col):
    if y0 > y1:
        y0, y1 = y1, y0
    for y in range(int(round(y0)), int(round(y1)) + 1):
        px(surf, x, y, col)


def rect_fill(surf, x, y, w, h, col):
    for yy in range(int(round(y)), int(round(y + h))):
        for xx in range(int(round(x)), int(round(x + w))):
            px(surf, xx, yy, col)


def line_1x(surf, x0, y0, x1, y1, col, thick=1):
    """Crisp Bresenham 1x pixel line with optional thickness."""
    x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        px(surf, x0, y0, col)
        if thick >= 2:
            px(surf, x0 + 1, y0, col)
            px(surf, x0, y0 + 1, col)
        if thick >= 3:
            px(surf, x0 - 1, y0, col)
            px(surf, x0, y0 - 1, col)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def add_outline(surf, outline_col=(12, 6, 14, 255)):
    """Add crisp 1px dark silhouette outline around all opaque pixels (4-neighborhood)."""
    w, h = surf.get_size()
    out = surf.copy()
    for y in range(h):
        for x in range(w):
            if surf.get_at((x, y)).a > 20:
                continue
            has_nbr = False
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < w and 0 <= ny < h and surf.get_at((nx, ny)).a > 120:
                    has_nbr = True
                    break
            if has_nbr:
                out.set_at((x, y), outline_col)
    return out


def save_sheet(frames_1x, path, scale=SCALE):
    """Pack 1x frames horizontally, upscale integer NEAREST, and save transparent PNG."""
    fw, fh = frames_1x[0].get_size()
    sheet_1x = pygame.Surface((fw * len(frames_1x), fh), pygame.SRCALPHA)
    for i, fr in enumerate(frames_1x):
        sheet_1x.blit(fr, (i * fw, 0))
    scaled = pygame.transform.scale(sheet_1x, (fw * len(frames_1x) * scale, fh * scale))
    ensure_dir(os.path.dirname(path))
    pygame.image.save(scaled, path)
    return scaled.get_size()


# ======================================================================
# 1. MOHG, LORD OF BLOOD (Native 88 x 72 -> 3x = 264 x 216, facing RIGHT)
# ======================================================================
MOHG_W, MOHG_H = 88, 72

# 4-tone Royal Blood & Obsidian Palette
M_OUT = (12, 6, 14, 255)
M_ROBE_SH = (18, 8, 18, 255)
M_ROBE_BASE = (34, 14, 26, 255)
M_ROBE_MID = (56, 20, 34, 255)
M_ROBE_HI = (82, 28, 44, 255)

M_CRIM_SH = (76, 10, 22, 255)
M_CRIM_BASE = (128, 18, 34, 255)
M_CRIM_MID = (186, 26, 48, 255)
M_CRIM_HI = (238, 66, 86, 255)

M_GOLD_SH = (118, 82, 36, 255)
M_GOLD_BASE = (176, 134, 66, 255)
M_GOLD_MID = (218, 178, 98, 255)
M_GOLD_HI = (252, 232, 168, 255)

M_HORN_SH = (98, 80, 64, 255)
M_HORN_BASE = (154, 134, 108, 255)
M_HORN_HI = (212, 196, 166, 255)

M_SKIN_SH = (38, 28, 36, 255)
M_SKIN_BASE = (58, 44, 52, 255)
M_SKIN_HI = (82, 66, 74, 255)

M_WING_SH = (16, 10, 20, 255)
M_WING_BASE = (32, 16, 28, 255)
M_WING_FEATH = (54, 20, 34, 255)
M_WING_EDGE = (128, 22, 40, 255)

M_FLAME_OUT = (196, 22, 46, 255)
M_FLAME_MID = (248, 92, 68, 255)
M_FLAME_CORE = (255, 224, 152, 255)


def _draw_mohg_wings(s, cx, shoulder_y, flap=0.0, tucked=False):
    """Draw multi-jointed dark-crimson feathered Omen wings with delayed primary tips."""
    for side in (-1, 1):
        span = 20 if tucked else 34
        lift = int(round(-4 + flap * 10)) if not tucked else -7
        tip_lag = int(round(-flap * 4)) if not tucked else 2
        # Shoulder joint -> elbow joint -> wrist -> wingtip -> scalloped feather fingers
        x0, y0 = cx + side * 4, shoulder_y + 2
        x1, y1 = cx + side * (span // 2), shoulder_y - 11 - lift
        x2, y2 = cx + side * span, shoulder_y - 5 - lift + tip_lag
        x3, y3 = cx + side * (span - 3), shoulder_y + 9 - lift // 2 + tip_lag
        x4, y4 = cx + side * (span // 2 - 2), shoulder_y + 13
        pts = [(x0, y0), (x1, y1), (x2, y2), (x3, y3), (x4, y4), (x0, y0 + 9)]
        pygame.draw.polygon(s, M_WING_BASE, pts)
        # Upper bone ridge shading (3 tones)
        line_1x(s, x0, y0, x1, y1, M_WING_EDGE, 2)
        line_1x(s, x1, y1, x2, y2, M_WING_EDGE, 1)
        line_1x(s, x0, y0 + 2, x1, y1 + 2, M_WING_SH, 1)
        # Individual layered primary feather ribs & notched tips
        for k in range(6):
            t = 0.22 + k * 0.15
            fx_top = int(x0 + (x2 - x0) * t)
            fy_top = int(y0 + (y1 - y0) * min(1.0, t * 1.35))
            fx_bot = int(x4 + (x3 - x4) * t) + side * (k % 2)
            fy_bot = int(y4 + (y3 - y4) * t) + (3 if k % 2 == 0 else 1)
            line_1x(s, fx_top, fy_top + 2, fx_bot, fy_bot, M_WING_FEATH, 1)
            px(s, fx_bot, fy_bot + 1, M_WING_EDGE)
            px(s, fx_bot - side, fy_bot, M_WING_SH)


def _draw_mohg_trident(s, x0, y0, x1, y1, flaming=False, glint=False, frame_i=0):
    """Draw ornate Mohgwyn's Sacred Spear (dark-gold shaft + carved 3-prong trident + flame)."""
    # Shaft with 2-tone gold highlight
    line_1x(s, x0, y0, x1, y1, M_GOLD_SH, 2)
    line_1x(s, x0, y0, x1, y1, M_GOLD_MID, 1)
    # Pommel cap at base
    rect_fill(s, x0 - 1, y0 - 1, 3, 3, M_GOLD_BASE)
    px(s, x0, y0, M_GOLD_HI)

    ang = math.atan2(y1 - y0, x1 - x0)
    ux, uy = math.cos(ang), math.sin(ang)
    px_u, py_u = -uy, ux

    # Ornate crossguard ring + blood ruby collar
    collar_x, collar_y = x1 - ux * 7, y1 - uy * 7
    c_l = (collar_x + px_u * 4.5, collar_y + py_u * 4.5)
    c_r = (collar_x - px_u * 4.5, collar_y - py_u * 4.5)
    line_1x(s, c_l[0], c_l[1], c_r[0], c_r[1], M_GOLD_BASE, 2)
    px(s, collar_x, collar_y, M_CRIM_HI)

    # 3 sculpted trident prongs (center spear longest + curved twin outer blades)
    p_l_tip = (c_l[0] + ux * 9.5 + px_u * 0.8, c_l[1] + uy * 9.5 + py_u * 0.8)
    p_r_tip = (c_r[0] + ux * 9.5 - px_u * 0.8, c_r[1] + uy * 9.5 - py_u * 0.8)
    p_c_tip = (x1 + ux * 6.5, y1 + uy * 6.5)

    p_col = M_CRIM_HI if flaming else M_GOLD_MID
    line_1x(s, c_l[0], c_l[1], p_l_tip[0], p_l_tip[1], M_GOLD_SH, 2)
    line_1x(s, c_l[0], c_l[1], p_l_tip[0], p_l_tip[1], p_col, 1)
    line_1x(s, c_r[0], c_r[1], p_r_tip[0], p_r_tip[1], M_GOLD_SH, 2)
    line_1x(s, c_r[0], c_r[1], p_r_tip[0], p_r_tip[1], p_col, 1)
    line_1x(s, collar_x, collar_y, p_c_tip[0], p_c_tip[1], M_GOLD_BASE, 2)
    line_1x(s, collar_x, collar_y, p_c_tip[0], p_c_tip[1], M_GOLD_HI, 1)

    if flaming:
        # Swirling pixel bloodflame tongues + rising embers licking off all 3 prongs
        for k, pt in enumerate((p_l_tip, p_c_tip, p_r_tip)):
            fx, fy = int(round(pt[0])), int(round(pt[1]))
            sway = ((frame_i + k) % 3) - 1
            rise = (frame_i + k) % 2
            px(s, fx + sway, fy - 2 - rise, M_FLAME_OUT)
            px(s, fx, fy - 1, M_FLAME_MID)
            px(s, fx - sway, fy - 4 - rise, M_FLAME_OUT)
            px(s, fx + (1 if k == 1 else 0), fy - 2, M_FLAME_MID)
            px(s, fx, fy, M_FLAME_CORE)

    if glint:
        # Razor-sharp golden-white 4-point parry telegraph star at trident tip
        gx, gy = int(round(p_c_tip[0])), int(round(p_c_tip[1]))
        hline(s, gx - 5, gx + 5, gy, M_GOLD_HI)
        vline(s, gx, gy - 5, gy + 5, M_GOLD_HI)
        px(s, gx - 1, gy - 1, M_CRIM_HI)
        px(s, gx + 1, gy + 1, M_CRIM_HI)
        px(s, gx, gy, (255, 255, 255, 255))


def _draw_mohg_frame(
    pose="idle",
    frame_i=0,
    phase2=False,
):
    """Paint one 88x72 native 1x Mohg sprite frame (facing RIGHT, bottom grounded at y=70)."""
    s = pygame.Surface((MOHG_W, MOHG_H), pygame.SRCALPHA)
    cx = 44
    by = 70  # +1px outline reaches y=71 (exact canvas bottom!)

    # Pose kinematics with rich anticipation -> active smear -> follow-through & secondary hem sway
    bob = 0
    lean_x = 0
    crouch = 0
    hem_sway = 0
    wing_flap = math.sin(frame_i * 1.047)
    tucked = False
    dissolve = 0.0
    emerge_mask = 1.0  # 1.0 = fully visible; <1.0 = rising out of crimson blood mist
    glint = False
    flaming_trident = phase2

    if pose == "intro_emerge":
        # 6-frame dramatic blood-mist emergence -> robe unfurl -> trident ignition
        if frame_i == 0:
            emerge_mask, crouch, hem_sway = 0.25, 4, -2
        elif frame_i == 1:
            emerge_mask, crouch, hem_sway = 0.55, 2, 2
        elif frame_i == 2:
            emerge_mask, crouch, hem_sway = 0.85, 1, -1
        elif frame_i == 3:
            emerge_mask, bob, hem_sway = 1.0, 0, 1
        elif frame_i == 4:
            emerge_mask, bob, glint, flaming_trident = 1.0, -1, True, True
        else:
            emerge_mask, bob, flaming_trident, hem_sway = 1.0, 0, True, 0
    elif pose == "idle":
        # 6-frame regal breathing + subtle robe hem wave + wing float
        bob = (0, 0, 1, 1, 1, 0)[frame_i % 6]
        hem_sway = (0, 1, 2, 1, 0, -1)[frame_i % 6]
        wing_flap = math.sin((frame_i / 6.0) * math.tau) * 0.75
    elif pose == "walk":
        # 6-frame weighty imperial march (2-beat stride dip + trailing cloak wave)
        bob = (0, 1, 2, 0, 1, 2)[frame_i % 6]
        lean_x = (1, 2, 2, 1, 2, 1)[frame_i % 6]
        hem_sway = (-2, -3, -2, -1, -3, -2)[frame_i % 6]
        wing_flap = math.sin((frame_i / 6.0) * math.tau) * 0.55
    elif pose == "swing":
        # 6-frame heavy sweep: early windup -> deep crouched anticipation -> smear -> full extension -> follow-through -> settle
        if frame_i == 0:
            lean_x, crouch, hem_sway = -2, 1, 1
        elif frame_i == 1:
            lean_x, crouch, hem_sway, glint = -4, 2, 2, True
        elif frame_i == 2:
            lean_x, crouch, hem_sway = 4, 2, -3
        elif frame_i == 3:
            lean_x, crouch, hem_sway = 6, 1, -4
        elif frame_i == 4:
            lean_x, crouch, hem_sway = 3, 1, -2
        else:
            lean_x, crouch, hem_sway = 1, 0, 0
    elif pose == "thrust_tug":
        # 6-frame thrust & delayed violent tug: coil -> stab -> tension glint -> wrench burst -> high recoil -> settle
        if frame_i == 0:
            lean_x, crouch, hem_sway = -3, 2, 2
        elif frame_i == 1:
            lean_x, crouch, hem_sway = 6, 4, -3
        elif frame_i == 2:
            lean_x, crouch, hem_sway, glint = 5, 4, -2, True
        elif frame_i == 3:
            lean_x, crouch, hem_sway = -3, -1, 3
        elif frame_i == 4:
            lean_x, crouch, hem_sway = -1, 0, 1
        else:
            lean_x, crouch, hem_sway = 0, 1, 0
    elif pose == "bloodflame_talons":
        # 5-frame claw charge -> radiant apex -> forward slash rip -> bloodflame scatter -> recover
        if frame_i == 0:
            lean_x, crouch, hem_sway = -2, 1, 1
        elif frame_i == 1:
            lean_x, crouch, hem_sway, glint = -3, 1, 2, True
        elif frame_i == 2:
            lean_x, crouch, hem_sway = 5, 2, -3
        elif frame_i == 3:
            lean_x, crouch, hem_sway = 3, 1, -2
        else:
            lean_x, crouch, hem_sway = 1, 0, 0
    elif pose == "bloodboon_cast":
        # 5-frame reach into rift -> scoop bloodflame -> wide arc fling -> follow-through -> recover
        if frame_i == 0:
            lean_x, hem_sway = -2, 1
        elif frame_i == 1:
            lean_x, crouch, hem_sway = -3, 1, 2
        elif frame_i == 2:
            lean_x, hem_sway = 5, -3
        elif frame_i == 3:
            lean_x, hem_sway = 3, -1
        else:
            lean_x, hem_sway = 1, 0
    elif pose == "countdown_raise":
        # 5-frame ceremonial trident hoist + crimson halo pulse
        bob = (0, -1, -2, -1, 0)[frame_i % 5]
        hem_sway = (0, 1, -1, 1, 0)[frame_i % 5]
        glint = frame_i in (2, 3)
    elif pose == "nihil_ritual":
        # 6-frame NIHIL! gather -> skyward thrust -> crimson apex -> pulse -> re-gather -> solemn hold
        bob = (1, -1, -2, -1, 0, 0)[frame_i % 6]
        hem_sway = (0, -2, 2, -1, 1, 0)[frame_i % 6]
        wing_flap = (-0.5, 0.85, 1.0, 0.45, -0.35, 0.1)[frame_i % 6]
        glint = frame_i in (1, 2)
        flaming_trident = phase2 or frame_i >= 2
    elif pose == "phase2_hover_dive":
        # 6-frame 2-joint wing downbeat -> apex hover -> aim glint -> dive smear -> slam crouch -> rise
        if frame_i == 0:
            bob, wing_flap, hem_sway = -2, 1.0, -1
        elif frame_i == 1:
            bob, wing_flap, hem_sway = -3, -0.65, 1
        elif frame_i == 2:
            lean_x, tucked, glint, hem_sway = -2, True, True, 2
        elif frame_i == 3:
            lean_x, crouch, tucked, hem_sway = 6, 3, True, -4
        elif frame_i == 4:
            lean_x, crouch, hem_sway = 4, 4, -2
        else:
            lean_x, crouch, hem_sway = 2, 1, 0
    elif pose == "hurt":
        # 3-frame stagger recoil
        lean_x = (-5, -3, -1)[frame_i % 3]
        crouch = (3, 2, 1)[frame_i % 3]
        hem_sway = (3, 2, 0)[frame_i % 3]
    elif pose == "death":
        # 6-frame dramatic stagger -> kneel -> crimson ash dissolution
        crouch = min(18, 2 + frame_i * 3)
        lean_x = -min(5, frame_i)
        hem_sway = frame_i % 2
        dissolve = max(0.0, (frame_i - 1) / 4.5)

    tx = cx + lean_x
    ty = by + bob + crouch
    shoulder_y = ty - 34

    # 1. Phase 2 Multi-Jointed Black-Red Wings (behind robe)
    if phase2 and dissolve < 0.85 and emerge_mask >= 0.7:
        _draw_mohg_wings(s, tx, shoulder_y, flap=wing_flap, tucked=tucked)

    # 2. Towering Layered Black-Crimson Royal Robe (4-tone folds + tattered hem + gold filigree)
    hem_y = min(70, ty)
    robe_top = shoulder_y

    # Outer dark mantle silhouette
    for yy in range(robe_top, hem_y + 1):
        t = (yy - robe_top) / max(1, (hem_y - robe_top))
        half_w = int(round(9 + 5 * t))
        wave_off = int(round(hem_sway * (t ** 1.3)))
        left_x = tx - half_w + wave_off
        right_x = tx + half_w + wave_off
        for xx in range(left_x, right_x + 1):
            if yy >= hem_y - 1 and ((xx - tx + frame_i) % 5 == 0):
                continue
            rel = xx - tx - wave_off
            if abs(rel) <= int(3 + 2 * t):
                if rel == 0 or (abs(rel) == 2 and (yy % 3 == 0)):
                    col = M_CRIM_HI if (yy % 4 == 0 and abs(rel) <= 1) else M_CRIM_MID
                elif rel < 0:
                    col = M_CRIM_SH
                else:
                    col = M_CRIM_BASE
            elif rel < -int(5 + 2 * t):
                col = M_ROBE_SH
            elif rel > int(5 + 2 * t):
                col = M_ROBE_HI if (yy % 3 != 0) else M_ROBE_MID
            else:
                col = M_ROBE_BASE if ((rel + yy // 5) % 2 == 0) else M_ROBE_MID
            px(s, xx, yy, col)

        px(s, left_x, yy, M_GOLD_SH if yy % 2 == 0 else M_GOLD_BASE)
        px(s, right_x, yy, M_GOLD_BASE if yy % 2 == 0 else M_GOLD_MID)
        if yy in (robe_top + 6, robe_top + 14, robe_top + 22, hem_y - 3):
            hline(s, tx - 3 + wave_off // 2, tx + 3 + wave_off // 2, yy, M_GOLD_BASE)
            px(s, tx + wave_off // 2, yy, M_GOLD_HI)

    # Ornate Royal Gold Shoulder Pauldrons & High Collar Mantle
    rect_fill(s, tx - 11, shoulder_y - 1, 22, 4, M_GOLD_SH)
    rect_fill(s, tx - 10, shoulder_y - 1, 20, 2, M_GOLD_BASE)
    hline(s, tx - 8, tx + 8, shoulder_y - 1, M_GOLD_HI)
    rect_fill(s, tx - 9, shoulder_y + 2, 18, 3, M_CRIM_SH)
    hline(s, tx - 8, tx + 8, shoulder_y + 3, M_CRIM_BASE)
    for sx_off in (-9, -5, 5, 9):
        px(s, tx + sx_off, shoulder_y + 1, M_GOLD_HI)

    # 3. Horned Omen Head, Hooded Shadow & Iconic Asymmetric Curved Omen Horns
    hx = tx + 1
    hy = shoulder_y - 7
    rect_fill(s, hx - 5, hy - 4, 10, 9, M_ROBE_SH)
    rect_fill(s, hx - 4, hy - 3, 8, 7, M_SKIN_SH)
    rect_fill(s, hx - 3, hy - 2, 6, 5, M_SKIN_BASE)
    px(s, hx + 1, hy - 2, M_SKIN_HI)
    # Glowing ominous golden-crimson eye slit
    px(s, hx + 2, hy - 1, M_GOLD_HI)
    px(s, hx + 3, hy - 1, M_CRIM_HI)
    px(s, hx - 1, hy - 1, M_CRIM_MID)
    # Massive asymmetric curving Omen horns
    line_1x(s, hx - 4, hy - 2, hx - 9, hy - 7, M_HORN_SH, 2)
    line_1x(s, hx - 9, hy - 7, hx - 6, hy - 13, M_HORN_BASE, 2)
    line_1x(s, hx - 6, hy - 13, hx - 2, hy - 15, M_HORN_HI, 1)
    line_1x(s, hx + 3, hy - 3, hx + 9, hy - 8, M_HORN_SH, 2)
    line_1x(s, hx + 9, hy - 8, hx + 6, hy - 14, M_HORN_BASE, 2)
    line_1x(s, hx + 6, hy - 14, hx + 4, hy - 15, M_HORN_HI, 1)
    # Iconic curling cheek horn sweeping across face
    line_1x(s, hx - 2, hy - 4, hx + 4, hy - 5, M_HORN_BASE, 1)
    line_1x(s, hx + 4, hy - 5, hx + 5, hy - 1, M_HORN_HI, 1)
    px(s, hx + 4, hy + 1, M_HORN_SH)

    # 4. Clawed Left Hand (Bloodflame casting glow & slash smear during talons / bloodboon!)
    if pose == "bloodflame_talons" and frame_i in (0, 1, 2, 3):
        lx = tx + (8 if frame_i <= 1 else (15 if frame_i == 2 else 12))
        ly = shoulder_y + (5 if frame_i <= 1 else 8)
        line_1x(s, tx + 6, shoulder_y + 4, lx, ly, M_ROBE_MID, 2)
        for dy_c in (-3, 0, 3):
            px(s, lx + 2, ly + dy_c, M_CRIM_HI)
            px(s, lx + 3, ly + dy_c, M_FLAME_CORE)
            if frame_i == 2:
                line_1x(s, lx + 3, ly + dy_c - 3, lx + 12, ly + dy_c + 4, M_CRIM_HI, 1)
                px(s, lx + 11, ly + dy_c + 3, M_FLAME_CORE)
    elif pose == "bloodboon_cast" and frame_i in (0, 1, 2):
        lx = tx + (7 if frame_i == 0 else (10 if frame_i == 1 else 16))
        ly = shoulder_y + (7 if frame_i == 1 else 4)
        line_1x(s, tx + 6, shoulder_y + 4, lx, ly, M_ROBE_MID, 2)
        px(s, lx + 2, ly, M_CRIM_HI)
        px(s, lx + 3, ly - 1, M_FLAME_CORE)
        if frame_i == 2:
            for k in range(4):
                px(s, lx + 5 + k * 3, ly - 4 + k * 2, M_CRIM_HI if k % 2 == 0 else M_FLAME_CORE)

    # 5. Ornate Mohgwyn's Sacred Spear (posed smoothly across all frames)
    draw_spear = (pose != "death" or frame_i <= 1) and (pose != "intro_emerge" or frame_i >= 3)
    if draw_spear:
        if pose == "intro_emerge":
            if frame_i == 3:
                bx0, by0 = tx + 6, hem_y - 2
                bx1, by1 = tx + 11, shoulder_y - 12
            elif frame_i == 4:
                bx0, by0 = tx + 7, hem_y - 8
                bx1, by1 = tx + 8, max(4, shoulder_y - 24)
            else:
                bx0, by0 = tx + 5, hem_y - 1
                bx1, by1 = tx + 13, shoulder_y - 18
        elif pose in ("countdown_raise", "nihil_ritual"):
            lift_s = 0 if frame_i == 0 else (6 if frame_i in (1, 2) else 3)
            bx0, by0 = tx + 7, hem_y - 4 - lift_s
            bx1, by1 = tx + 7, max(4, shoulder_y - 20 - lift_s)
        elif pose == "swing":
            if frame_i == 0:
                bx0, by0 = tx - 10, shoulder_y + 10
                bx1, by1 = tx - 22, shoulder_y - 14
            elif frame_i == 1:
                bx0, by0 = tx - 15, shoulder_y + 13
                bx1, by1 = tx - 30, shoulder_y - 18
            elif frame_i == 2:
                bx0, by0 = tx - 10, shoulder_y + 8
                bx1, by1 = tx + 32, shoulder_y - 2
                # Wide pixel bloodflame smear arc
                for k in range(13):
                    a = -1.05 + k * 0.17
                    ax = tx + int(math.cos(a) * 33)
                    ay = shoulder_y + 6 + int(math.sin(a) * 18)
                    px(s, ax, ay, M_CRIM_HI)
                    px(s, ax - 1, ay, M_FLAME_CORE)
                    px(s, ax - 2, ay + 1, M_CRIM_MID)
            elif frame_i == 3:
                bx0, by0 = tx - 6, shoulder_y + 11
                bx1, by1 = tx + 35, shoulder_y + 10
                for k in range(8):
                    a = -0.35 + k * 0.16
                    ax = tx + int(math.cos(a) * 34)
                    ay = shoulder_y + 10 + int(math.sin(a) * 14)
                    px(s, ax, ay, M_CRIM_MID)
                    px(s, ax - 1, ay, M_FLAME_MID)
            elif frame_i == 4:
                bx0, by0 = tx - 3, shoulder_y + 13
                bx1, by1 = tx + 24, shoulder_y + 18
            else:
                bx0, by0 = tx + 2, hem_y - 2
                bx1, by1 = tx + 16, shoulder_y - 10
        elif pose == "thrust_tug":
            if frame_i == 0:
                bx0, by0 = tx - 14, shoulder_y + 8
                bx1, by1 = tx + 12, shoulder_y + 4
            elif frame_i == 1:
                bx0, by0 = tx - 9, shoulder_y + 2
                bx1, by1 = tx + 34, hem_y - 2
            elif frame_i == 2:
                bx0, by0 = tx - 7, shoulder_y + 3
                bx1, by1 = tx + 32, hem_y - 2
            elif frame_i == 3:
                bx0, by0 = tx - 5, shoulder_y + 17
                bx1, by1 = tx + 25, shoulder_y - 20
                for sp_i in range(6):
                    px(s, tx + 20 + (sp_i % 3) * 3, shoulder_y - 4 - sp_i * 3, M_FLAME_CORE if sp_i % 2 == 0 else M_CRIM_HI)
            elif frame_i == 4:
                bx0, by0 = tx, shoulder_y + 18
                bx1, by1 = tx + 20, shoulder_y - 15
            else:
                bx0, by0 = tx + 4, hem_y - 2
                bx1, by1 = tx + 15, shoulder_y - 14
        elif pose == "phase2_hover_dive":
            if frame_i == 0:
                bx0, by0 = tx + 6, shoulder_y + 18
                bx1, by1 = tx + 14, shoulder_y - 18
            elif frame_i == 1:
                bx0, by0 = tx + 4, shoulder_y + 14
                bx1, by1 = tx + 18, shoulder_y - 16
            elif frame_i == 2:
                bx0, by0 = tx - 14, shoulder_y - 11
                bx1, by1 = tx + 26, shoulder_y + 16
            elif frame_i == 3:
                bx0, by0 = tx - 14, shoulder_y - 8
                bx1, by1 = tx + 34, hem_y - 3
                for k in range(6):
                    px(s, tx + 12 + k * 3, shoulder_y + 6 + k * 3, M_FLAME_CORE if k % 2 == 0 else M_CRIM_HI)
            elif frame_i == 4:
                bx0, by0 = tx - 8, shoulder_y + 2
                bx1, by1 = tx + 28, hem_y - 1
            else:
                bx0, by0 = tx + 2, hem_y - 2
                bx1, by1 = tx + 16, shoulder_y - 12
        elif pose == "hurt":
            bx0, by0 = tx - 10 + frame_i * 2, hem_y - 4
            bx1, by1 = tx + 16, shoulder_y - 6
        elif pose == "death":
            bx0, by0 = tx - 16, hem_y - 2
            bx1, by1 = tx + 20, hem_y - 4
        else:
            sway_s = (0, 1, 2, 1, 0, -1)[frame_i % 6] if pose == "walk" else (0, 0, 1, 1, 0, 0)[frame_i % 6]
            bx0, by0 = tx + 5, hem_y - 1
            bx1, by1 = tx + 13 + sway_s, shoulder_y - 18

        _draw_mohg_trident(s, bx0, by0, bx1, by1, flaming=flaming_trident, glint=glint, frame_i=frame_i)

    # 6. Apply crisp 1px dark silhouette outline
    out = add_outline(s, M_OUT)

    # 6b. Blood-mist emergence dissolution on intro_emerge frames 0..2
    if pose == "intro_emerge" and emerge_mask < 0.99:
        rng = random.Random(707 + frame_i * 31)
        w, h = out.get_size()
        cutoff_y = int(round(hem_y - (hem_y - 10) * emerge_mask))
        for y in range(h):
            for x in range(w):
                if out.get_at((x, y)).a > 0:
                    if y < cutoff_y or rng.random() > emerge_mask + 0.12:
                        out.set_at((x, y), (0, 0, 0, 0))
        # Swirling crimson mist tendrils coalescing around the base
        for k in range(18):
            mx = tx + rng.randint(-16, 16)
            my = rng.randint(max(12, cutoff_y - 4), hem_y)
            col = M_CRIM_HI if k % 3 == 0 else (M_CRIM_BASE if k % 2 == 0 else M_ROBE_SH)
            px(out, mx, my, col)
            px(out, mx + 1, my, col)

    # 7. Death ash/blood pixel dissolution on frames 2..5
    if pose == "death" and dissolve > 0.01:
        rng = random.Random(404 + frame_i * 19)
        w, h = out.get_size()
        for y in range(h):
            for x in range(w):
                if out.get_at((x, y)).a > 0:
                    if rng.random() < dissolve * 0.78:
                        out.set_at((x, y), (0, 0, 0, 0))
                        if rng.random() < 0.25 and y - 3 >= 0:
                            out.set_at((x, y - 3), M_CRIM_HI if rng.random() < 0.6 else M_GOLD_MID)
    return out


def generate_mohg_assets():
    out_dir = os.path.join("assets", "sprites", "mohg")
    ensure_dir(out_dir)

    states = [
        ("intro_emerge", 6),
        ("idle", 6),
        ("walk", 6),
        ("swing", 6),
        ("thrust_tug", 6),
        ("bloodflame_talons", 5),
        ("bloodboon_cast", 5),
        ("countdown_raise", 5),
        ("nihil_ritual", 6),
        ("phase2_hover_dive", 6),
        ("hurt", 3),
        ("death", 6),
    ]

    for phase2 in (False, True):
        tag = "p2" if phase2 else "p1"
        for st_name, n_frames in states:
            frames = [_draw_mohg_frame(st_name, i, phase2=phase2) for i in range(n_frames)]
            save_sheet(frames, os.path.join(out_dir, f"mohg_{tag}_{st_name}.png"), scale=SCALE)

    # 6-frame high-detail pixel Bloodflame Pool (native 36x14 -> 3x = 108x42)
    pool_frames = []
    for fi in range(6):
        pf = pygame.Surface((36, 14), pygame.SRCALPHA)
        # Deep bubbling crimson-black pool base
        rect_fill(pf, 2, 10, 32, 4, M_CRIM_SH)
        rect_fill(pf, 4, 9, 28, 3, M_CRIM_BASE)
        hline(pf, 5, 30, 9, M_CRIM_MID)
        # Layered flickering pixel flame tongues (dark crimson -> bright orange -> gold tips)
        for lx in range(3, 33, 3):
            wave = 0.5 + 0.5 * math.sin(fi * (math.tau / 6.0) + lx * 0.55)
            fh = int(round(2 + wave * 6))
            vline(pf, lx, 9 - fh, 9, M_FLAME_OUT)
            vline(pf, lx + 1, 9 - max(1, fh - 1), 9, M_FLAME_MID)
            if fh >= 5:
                px(pf, lx, 9 - fh + 1, M_FLAME_CORE)
            if wave > 0.78:
                px(pf, lx + 1, max(0, 8 - fh - 1), M_FLAME_CORE)
        # Bubbling pixel blister on surface
        bx = 6 + ((fi * 5) % 24)
        px(pf, bx, 10, M_FLAME_MID)
        px(pf, bx + 1, 10, M_FLAME_CORE)
        pool_frames.append(add_outline(pf, (26, 4, 10, 220)))
    save_sheet(pool_frames, os.path.join(out_dir, "bloodflame_pool.png"), scale=SCALE)
    print(f"[SpriteGen] Generated Mohg P1+P2 (11 states x2) + Bloodflame Pool -> {out_dir}")


# ======================================================================
# 2. RIFT ENFORCER (Native 44 x 38 -> 3x = 132 x 114, facing RIGHT)
# ======================================================================
ENF_W, ENF_H = 44, 38

E_OUT = (8, 10, 20, 255)
E_ARM_SH = (18, 22, 36, 255)
E_ARM_BASE = (34, 40, 62, 255)
E_ARM_MID = (58, 68, 96, 255)
E_ARM_HI = (102, 118, 154, 255)

E_SCF_SH = (118, 18, 36, 255)
E_SCF_BASE = (186, 30, 56, 255)
E_SCF_HI = (242, 74, 98, 255)

E_CY_SH = (0, 128, 185, 255)
E_CY_BASE = (0, 216, 255, 255)
E_CY_HI = (205, 250, 255, 255)

E_CR_SH = (145, 18, 40, 255)
E_CR_BASE = (230, 46, 77, 255)
E_CR_HI = (255, 188, 198, 255)


def _draw_enforcer_frame(pose="idle", frame_i=0, overdrive=False):
    """Paint one 44x38 native 1x Rift Enforcer armored sentinel frame (grounded at y=36)."""
    s = pygame.Surface((ENF_W, ENF_H), pygame.SRCALPHA)
    cx = 22
    by = 36  # +1px outline hits y=37 (exact bottom!)

    # Accent palette switches Cyan (#00D8FF) -> Crimson (#E62E4D) at <=50% HP!
    ac_sh = E_CR_SH if overdrive else E_CY_SH
    ac_base = E_CR_BASE if overdrive else E_CY_BASE
    ac_hi = E_CR_HI if overdrive else E_CY_HI

    bob = 0
    lean_x = 0
    crouch = 0
    glint = False
    scarf_lift = int(math.sin(frame_i * 1.57) * 2)

    if pose == "idle":
        bob = 1 if frame_i in (1, 2) else 0
    elif pose == "dash_telegraph":
        lean_x = -2 - frame_i
        crouch = 3 + (1 if frame_i >= 1 else 0)
        glint = frame_i == 2
        scarf_lift = 3
    elif pose == "dash_thrust":
        lean_x = 4 + (frame_i % 2)
        crouch = 3
        scarf_lift = 4
    elif pose == "blade_throw":
        lean_x = -2 if frame_i == 0 else (4 if frame_i == 1 else 1)
        crouch = 1
    elif pose == "half_hp_enrage":
        crouch = 2 if frame_i == 0 else -1
        glint = frame_i >= 1
    elif pose == "delayed_afterimage_slash":
        lean_x = 3 if frame_i >= 1 else -1
        crouch = 2
    elif pose == "stagger":
        lean_x = -3
        crouch = 5 + (frame_i % 2)
    elif pose == "hurt":
        lean_x = -4 if frame_i == 0 else -2
        crouch = 2
    elif pose == "death":
        crouch = 2 + frame_i * 2
        lean_x = -frame_i

    tx = cx + lean_x
    ty = by + bob + crouch

    # 1. Floating Pixel Rift Shards orbiting behind back
    if pose != "death" or frame_i == 0:
        for si in range(2):
            ang = frame_i * 1.55 + si * math.pi
            sx_sh = tx - 11 + int(math.cos(ang) * 3)
            sy_sh = ty - 22 + si * 7 + int(math.sin(ang) * 2)
            px(s, sx_sh, sy_sh - 1, ac_hi)
            px(s, sx_sh - 1, sy_sh, ac_base)
            px(s, sx_sh + 1, sy_sh, ac_base)
            px(s, sx_sh, sy_sh + 1, ac_sh)

    # 2. Billowing Tattered Crimson Scarf / Cloak Streamer trailing behind
    sc_x0, sc_y0 = tx - 3, ty - 22
    sc_x1, sc_y1 = tx - 12, ty - 21 - scarf_lift // 2
    sc_x2, sc_y2 = tx - 17, ty - 16 - scarf_lift
    line_1x(s, sc_x0, sc_y0, sc_x1, sc_y1, E_SCF_BASE, 3)
    line_1x(s, sc_x1, sc_y1, sc_x2, sc_y2, E_SCF_SH, 2)
    line_1x(s, sc_x0, sc_y0 - 1, sc_x1, sc_y1 - 1, E_SCF_HI, 1)
    # Tattered split tip
    px(s, sc_x2 - 1, sc_y2 + 1, E_SCF_BASE)
    px(s, sc_x2 - 2, sc_y2 - 1, E_SCF_SH)

    # 3. Armored Greaves & Stance Legs (strictly touching y = by)
    stride = 3 if pose in ("dash_thrust", "dash_telegraph", "blade_throw") else 1
    # Back leg
    line_1x(s, tx - 3, ty - 11, tx - 4 - stride, by, E_ARM_SH, 2)
    px(s, tx - 4 - stride, by - 4, E_ARM_MID)
    # Front leg
    line_1x(s, tx + 2, ty - 11, tx + 4 + stride, by, E_ARM_BASE, 2)
    line_1x(s, tx + 3, ty - 10, tx + 4 + stride, by - 2, E_ARM_MID, 1)
    px(s, tx + 4 + stride, by - 5, E_ARM_HI)

    # 4. Faceted Obsidian-Steel Torso Armor, Waist Tassets & Glowing Core Rift Seam
    rect_fill(s, tx - 5, ty - 22, 10, 12, E_ARM_SH)
    rect_fill(s, tx - 4, ty - 21, 8, 10, E_ARM_BASE)
    vline(s, tx + 2, ty - 20, ty - 12, E_ARM_MID)
    px(s, tx + 3, ty - 19, E_ARM_HI)
    # Layered waist belt & angular hip plates
    hline(s, tx - 5, tx + 5, ty - 12, E_ARM_MID)
    px(s, tx, ty - 12, ac_base)
    rect_fill(s, tx - 6, ty - 11, 3, 4, E_ARM_BASE)
    rect_fill(s, tx + 3, ty - 11, 3, 4, E_ARM_MID)
    # Glowing vertical chest rift core (cracks outward during overdrive!)
    vline(s, tx, ty - 20, ty - 14, ac_base)
    px(s, tx, ty - 18, ac_hi)
    if overdrive:
        px(s, tx - 2, ty - 17, ac_base)
        px(s, tx + 2, ty - 16, ac_hi)
        px(s, tx - 3, ty - 14, ac_sh)

    # Layered Angular Shoulder Pauldrons
    rect_fill(s, tx - 7, ty - 23, 5, 4, E_ARM_BASE)
    hline(s, tx - 7, tx - 3, ty - 23, E_ARM_HI)
    px(s, tx - 7, ty - 22, ac_base)
    rect_fill(s, tx + 2, ty - 23, 5, 4, E_ARM_MID)
    hline(s, tx + 2, tx + 6, ty - 23, E_ARM_HI)
    px(s, tx + 6, ty - 22, ac_base)

    # 5. Sharp Visored Sentinel Helmet & Glowing Narrow Eye Slit
    hx, hy = tx + 1, ty - 27
    rect_fill(s, hx - 4, hy - 4, 8, 7, E_ARM_SH)
    rect_fill(s, hx - 3, hy - 3, 6, 5, E_ARM_BASE)
    hline(s, hx - 2, hx + 2, hy - 3, E_ARM_MID)
    # Pointed helmet crest fin
    line_1x(s, hx - 2, hy - 4, hx - 5, hy - 6, E_ARM_MID, 1)
    px(s, hx - 1, hy - 5, E_ARM_HI)
    # Glowing narrow visor eye slit
    hline(s, hx, hx + 3, hy - 1, ac_base)
    px(s, hx + 2, hy - 1, ac_hi)

    # 6. Twin Rift Energy Blades (posed cleanly per state)
    if pose == "dash_telegraph":
        # Crouched backhand draw ready to blink-thrust!
        line_1x(s, tx - 2, ty - 16, tx - 14, ty - 14, ac_sh, 2)
        line_1x(s, tx - 2, ty - 16, tx - 14, ty - 14, ac_hi, 1)
        line_1x(s, tx + 3, ty - 15, tx + 12, ty - 18, ac_base, 2)
        line_1x(s, tx + 3, ty - 15, tx + 12, ty - 18, ac_hi, 1)
    elif pose == "dash_thrust":
        # Extended horizontal energy lance thrust + streak lines!
        line_1x(s, tx + 2, ty - 17, tx + 19, ty - 17, ac_base, 3)
        hline(s, tx + 3, tx + 20, ty - 17, ac_hi)
        hline(s, tx - 16, tx - 4, ty - 19, ac_base)
        hline(s, tx - 14, tx - 2, ty - 14, ac_sh)
    elif pose == "blade_throw":
        if frame_i == 0:
            line_1x(s, tx - 3, ty - 19, tx - 13, ty - 26, ac_base, 2)
            line_1x(s, tx - 3, ty - 19, tx - 13, ty - 26, ac_hi, 1)
        else:
            line_1x(s, tx + 3, ty - 18, tx + 16, ty - 16, ac_base, 2)
            line_1x(s, tx + 3, ty - 18, tx + 16, ty - 16, ac_hi, 1)
    elif pose == "stagger":
        # Blade dropped low while kneeling guard-broken
        line_1x(s, tx + 3, ty - 13, tx + 11, by - 1, ac_sh, 2)
        line_1x(s, tx + 3, ty - 13, tx + 11, by - 1, ac_base, 1)
    elif pose != "death" or frame_i == 0:
        # Agile dual-blade ready stance (front forward blade + offhand reverse blade)
        line_1x(s, tx + 4, ty - 16, tx + 15, ty - 19, ac_base, 2)
        line_1x(s, tx + 4, ty - 16, tx + 15, ty - 19, ac_hi, 1)
        line_1x(s, tx - 3, ty - 15, tx - 11, ty - 12, ac_sh, 2)
        line_1x(s, tx - 3, ty - 15, tx - 11, ty - 12, ac_base, 1)

    # Parry timing glint star on telegraph/enrage
    if glint:
        gx, gy = tx + 11, ty - 18
        hline(s, gx - 4, gx + 4, gy, (255, 255, 255, 255))
        vline(s, gx, gy - 4, gy + 4, ac_hi)

    out = add_outline(s, E_OUT)

    # Death fragmentation into cyan + crimson pixel shards
    if pose == "death" and frame_i > 0:
        rng = random.Random(909 + frame_i * 23)
        frac = frame_i / 3.0
        w, h = out.get_size()
        for y in range(h):
            for x in range(w):
                if out.get_at((x, y)).a > 0 and rng.random() < frac * 0.78:
                    out.set_at((x, y), (0, 0, 0, 0))
                    nx = max(0, min(w - 1, x + rng.randint(-3, 3)))
                    ny = max(0, min(h - 1, y - rng.randint(1, 4)))
                    if rng.random() < 0.35:
                        out.set_at((nx, ny), E_CY_BASE if rng.random() < 0.5 else E_CR_BASE)
    return out


def generate_enforcer_assets():
    out_dir = os.path.join("assets", "sprites", "rift_enforcer")
    ensure_dir(out_dir)

    states = [
        ("idle", 4),
        ("dash_telegraph", 3),
        ("dash_thrust", 3),
        ("blade_throw", 3),
        ("half_hp_enrage", 3),
        ("delayed_afterimage_slash", 3),
        ("stagger", 2),
        ("hurt", 2),
        ("death", 4),
    ]

    for ov in (False, True):
        tag = "crimson" if ov else "cyan"
        for st_name, n_frames in states:
            frames = [_draw_enforcer_frame(st_name, i, overdrive=ov) for i in range(n_frames)]
            save_sheet(frames, os.path.join(out_dir, f"enforcer_{tag}_{st_name}.png"), scale=SCALE)

    # 4-frame spinning Boomerang Rift Blade (native 20x20 -> 3x = 60x60) in Cyan & Crimson
    for ov in (False, True):
        tag = "crimson" if ov else "cyan"
        ac_sh = E_CR_SH if ov else E_CY_SH
        ac_base = E_CR_BASE if ov else E_CY_BASE
        ac_hi = E_CR_HI if ov else E_CY_HI
        b_frames = []
        for fi in range(4):
            bf = pygame.Surface((20, 20), pygame.SRCALPHA)
            cx, cy = 10, 10
            ang0 = fi * (math.pi * 0.25)
            for k in range(4):
                ang = ang0 + k * (math.pi * 0.5)
                x1 = cx + math.cos(ang) * 8.0
                y1 = cy + math.sin(ang) * 6.5
                x2 = cx + math.cos(ang + 0.55) * 6.5
                y2 = cy + math.sin(ang + 0.55) * 5.0
                col = ac_base if k % 2 == 0 else (E_CR_HI if ov else E_CR_BASE)
                line_1x(bf, cx, cy, x1, y1, ac_sh, 2)
                line_1x(bf, cx, cy, x1, y1, col, 1)
                line_1x(bf, x1, y1, x2, y2, ac_hi, 1)
            rect_fill(bf, cx - 1, cy - 1, 3, 3, ac_hi)
            px(bf, cx, cy, (255, 255, 255, 255))
            b_frames.append(add_outline(bf, E_OUT))
        save_sheet(b_frames, os.path.join(out_dir, f"rift_blade_{tag}.png"), scale=SCALE)

    print(f"[SpriteGen] Generated Rift Enforcer Cyan+Crimson (9 states x2) + Rift Blades -> {out_dir}")


# ======================================================================
# 3. ELDEN RING BLOOD WAYGATE (Native 36 x 48 -> 3x = 108 x 144)
# ======================================================================
def generate_waygate_assets():
    out_dir = os.path.join("assets", "sprites", "sewer")
    ensure_dir(out_dir)

    W_W, W_H = 36, 48
    ST_SH = (30, 26, 36, 255)
    ST_BASE = (54, 48, 60, 255)
    ST_MID = (82, 74, 88, 255)
    ST_HI = (114, 104, 118, 255)
    MOSS = (42, 68, 44, 255)
    BLOOD_D = (90, 10, 20, 255)
    BLOOD_M = (168, 22, 40, 255)
    BLOOD_B = (242, 68, 88, 255)
    GOLD_R = (200, 168, 107, 255)

    def build_frame(fi, dormant=False):
        s = pygame.Surface((W_W, W_H), pygame.SRCALPHA)
        cx = W_W // 2
        by = W_H - 2  # +1px outline hits y=47 (exact bottom!)

        # 1. Stepped circular runic stone pedestal + crimson bloodstains
        rect_fill(s, 3, by - 4, 30, 4, ST_SH)
        rect_fill(s, 4, by - 4, 28, 2, ST_BASE)
        hline(s, 5, 30, by - 4, ST_MID)
        rect_fill(s, 6, by - 6, 24, 2, ST_BASE)
        hline(s, 7, 28, by - 6, ST_HI)
        # Bloodstains pooling across the base stones
        hline(s, 6, 14, by - 2, BLOOD_D)
        hline(s, 8, 12, by - 3, BLOOD_M)
        hline(s, 20, 29, by - 1, BLOOD_D)
        hline(s, 22, 27, by - 2, BLOOD_M)
        px(s, 17, by - 5, BLOOD_M)

        # 2. Inner Crimson Vortex Swirl (behind carved stone frame)
        v_rect = pygame.Rect(10, 10, 16, 31)
        for y in range(v_rect.top, v_rect.bottom):
            for x in range(v_rect.left, v_rect.right):
                nx = (x - cx) / 8.0
                ny = (y - 25.0) / 15.5
                d = math.hypot(nx, ny)
                if d <= 1.0:
                    if dormant:
                        col = BLOOD_D if d > 0.45 else (118, 18, 32, 220)
                    else:
                        ang = math.atan2(ny, nx)
                        swirl = math.sin(ang * 3.0 - d * 7.0 + fi * (math.tau / 6.0))
                        if d < 0.34:
                            col = (255, 165, 172, 245) if swirl > 0.0 else BLOOD_B
                        elif d < 0.68:
                            col = BLOOD_B if swirl > 0.15 else BLOOD_M
                        else:
                            col = BLOOD_M if swirl > 0.30 else BLOOD_D
                    px(s, x, y, col)

        # 3. Carved Weathered Stone Pillars & Gothic Arch Crown
        for side in (-1, 1):
            px0 = 5 if side < 0 else 26
            rect_fill(s, px0, 14, 5, 28, ST_BASE)
            vline(s, px0 + (0 if side < 0 else 4), 14, 41, ST_SH)
            vline(s, px0 + (1 if side < 0 else 3), 15, 40, ST_MID)
            # Stone block seams & carved glowing runes
            for sy in (20, 27, 34):
                hline(s, px0, px0 + 4, sy, ST_SH)
                px(s, px0 + 2, sy - 3, GOLD_R if not dormant else ST_HI)
            # Moss weathering patches
            px(s, px0 + 1, 18, MOSS)
            px(s, px0 + 3, 31, MOSS)

        # Curved stone arch crown & keystone crest
        for deg in range(0, 181, 4):
            rad = math.radians(deg)
            for rr in range(8, 13):
                ax = int(round(cx + math.cos(rad) * rr))
                ay = int(round(15 - math.sin(rad) * rr))
                col = ST_HI if rr == 12 else (ST_MID if rr == 11 else (ST_BASE if rr == 10 else ST_SH))
                px(s, ax, ay, col)
        # Keystone rune medallion at apex
        rect_fill(s, cx - 2, 1, 5, 5, ST_BASE)
        rect_fill(s, cx - 1, 2, 3, 3, GOLD_R)
        px(s, cx, 3, BLOOD_B if not dormant else BLOOD_D)

        return add_outline(s, M_OUT)

    active_frames = [build_frame(i, dormant=False) for i in range(6)]
    dormant_frames = [build_frame(i, dormant=True) for i in range(2)]
    save_sheet(active_frames, os.path.join(out_dir, "waygate_active.png"), scale=SCALE)
    save_sheet(dormant_frames, os.path.join(out_dir, "waygate_dormant.png"), scale=SCALE)
    print(f"[SpriteGen] Generated Blood Waygate active(6f) & dormant(2f) -> {out_dir}")


if __name__ == "__main__":
    pygame.init()
    generate_mohg_assets()
    generate_enforcer_assets()
    generate_waygate_assets()
    pygame.quit()
    print("[SpriteGen] ALL BOSS & WAYGATE PIXEL SPRITE SHEETS GENERATED SUCCESSFULLY.")
