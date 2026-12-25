"""
Direct Pixel-Level Unification of Vergil's Actual PNG Sprite Sheets
===================================================================
Reads the original backups in backups/vergil_sprites_before_unify/ and writes
visually unified, zero-mixel, zero-fringe, 0px-bottom-gap pixel-art sprite
sheets directly to:
  - asset/Vergil/vergil_idle.png     (4 frames, 132x124, 528x124)
  - asset/Vergil/vergil_run.png      (6 frames, 132x124, 792x124)
  - asset/Vergil/vergil_dash.png     (5 frames, 132x124, 660x124)
  - asset/Vergil/vergil_attack1.png  (4 frames, 156x124, 624x124)

Visual Anchor: vergil_idle.png & vergil_attack1.png
  - Preserves the full high-craft DMC5 pixel detail of all 4 animations
  - Remaps vergil_run & vergil_dash pale skin, bright royal-blue coat & bright
    yellow trim directly into vergil_idle's exact warm-tan, dark slate-navy,
    and muted antique-gold palette
  - Removes stray yellow scabbard tassels in vergil_run & detached left-edge
    artifact streaks in vergil_dash
  - Replaces vergil_run's hanging bangs with vergil_idle's swept-back spiky
    silver hair silhouette
  - Snaps all 4 sheets onto one unified 1x -> 2x NEAREST pixel grid with
    binary alpha (0 semi-transparent AA fringe) & exact 0px bottom grounding
"""

import colorsys
import os
from collections import deque

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

BACKUP_DIR = os.path.join("backups", "vergil_sprites_before_unify")
OUT_DIR = os.path.join("asset", "Vergil")

NATIVE_H = 62  # 1x native grid height -> 2x NEAREST = 124px canvas height!
OUT_SCALE = 2
OUTLINE_COL = (15, 19, 28, 255)


def clamp8(v):
    return max(0, min(255, int(round(v))))


def clean_binary_alpha(surf, thresh=135):
    """Eliminate hazy semi-transparent AA fringe (strictly alpha 0 or 255)."""
    w, h = surf.get_size()
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        for x in range(w):
            r, g, b, a = surf.get_at((x, y))
            if a >= thresh:
                out.set_at((x, y), (r, g, b, 255))
    return out


def prune_small_components(surf, min_pixels=8, keep_body_only=False, keep_right_of_cx=False):
    """Remove detached pixel noise/artifact islands via 8-connected BFS."""
    w, h = surf.get_size()
    visited = [[False] * w for _ in range(h)]
    comps = []
    for y in range(h):
        for x in range(w):
            if visited[y][x] or surf.get_at((x, y)).a == 0:
                continue
            q = deque([(x, y)])
            visited[y][x] = True
            pts = []
            while q:
                cx, cy = q.popleft()
                pts.append((cx, cy))
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                            if surf.get_at((nx, ny)).a > 0:
                                visited[ny][nx] = True
                                q.append((nx, ny))
            comps.append(pts)

    if not comps:
        return surf

    comps.sort(key=len, reverse=True)
    main_comp = comps[0]
    main_cx = sum(p[0] for p in main_comp) / len(main_comp)

    out = pygame.Surface((w, h), pygame.SRCALPHA)
    for idx, pts in enumerate(comps):
        if idx == 0:
            keep = True
        elif keep_body_only:
            keep = False
        else:
            if len(pts) < min_pixels:
                keep = False
            elif keep_right_of_cx:
                avg_x = sum(p[0] for p in pts) / len(pts)
                keep = avg_x >= main_cx - 4
            else:
                keep = True
        if keep:
            for px, py in pts:
                out.set_at((px, py), surf.get_at((px, py)))
    return out


def remap_palette_to_idle_anchor(surf, mode="run"):
    """
    Pixel-level HSV/RGB palette transfer matching vergil_idle.png anchor:
      - Coat blues -> dark slate-navy (R~43, G~51, B~68)
      - Bright yellow trim -> muted antique gold (R~163, G~142, B~103)
      - Pale peach skin (on run) -> warm stern tan (R~178, G~126, B~86)
      - Over-saturated teal dash aura -> clean DMC5 ice-blue matching attack1
    """
    w, h = surf.get_size()
    bb = surf.get_bounding_rect(min_alpha=128)
    body_cx = bb.centerx if bb.width > 0 else w // 2
    body_top = bb.top if bb.height > 0 else 0
    body_h = max(1, bb.height)

    out = surf.copy()
    for y in range(h):
        rel_y = (y - body_top) / body_h
        for x in range(w):
            r, g, b, a = surf.get_at((x, y))
            if a == 0:
                continue
            hu, sa, va = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            hdeg = hu * 360.0

            # 1. Remove stray bright-yellow scabbard ribbon tassels behind waist on vergil_run!
            if (
                mode == "run"
                and x < body_cx - 6
                and 0.34 <= rel_y <= 0.66
                and 35.0 <= hdeg <= 68.0
                and sa >= 0.42
                and va >= 0.42
            ):
                out.set_at((x, y), (0, 0, 0, 0))
                continue

            # 2. Bright royal-blue coat -> idle's dark slate-navy (43, 51, 68)
            if 195.0 <= hdeg <= 248.0 and sa > 0.24 and va > 0.12:
                if mode == "run":
                    ns = sa * 0.56
                    nv = va * 0.74
                    nh = 218.0 / 360.0
                elif mode == "dash":
                    ns = sa * 0.48
                    nv = min(0.46, va * 0.90)
                    nh = 218.0 / 360.0
                else:
                    ns, nv, nh = sa * 0.85, va * 0.95, hu
                nr, ng, nb = colorsys.hsv_to_rgb(nh, min(1.0, ns), min(1.0, nv))
                out.set_at((x, y), (clamp8(nr * 255), clamp8(ng * 255), clamp8(nb * 255), 255))
                continue

            # 3. Saturated teal/cyan dash arc -> crisp DMC5 ice-blue matching attack1 sparks
            if mode == "dash" and 165.0 <= hdeg < 195.0 and sa > 0.28 and va > 0.25:
                nh = 200.0 / 360.0
                ns = sa * 0.62
                nv = min(0.92, va * 0.96)
                nr, ng, nb = colorsys.hsv_to_rgb(nh, ns, nv)
                out.set_at((x, y), (clamp8(nr * 255), clamp8(ng * 255), clamp8(nb * 255), 255))
                continue

            # 4. Bright neon-yellow trim -> idle's muted antique olive-gold (163, 142, 103)
            if 38.0 <= hdeg <= 66.0 and sa > 0.34 and va > 0.32:
                nh = 40.0 / 360.0
                ns = sa * 0.52
                nv = va * 0.88
                nr, ng, nb = colorsys.hsv_to_rgb(nh, ns, nv)
                out.set_at((x, y), (clamp8(nr * 255), clamp8(ng * 255), clamp8(nb * 255), 255))
                continue

            # 5. Pale peach skin on run/dash -> idle's stern warm-tan (178, 126, 86)
            if (
                mode in ("run", "dash")
                and rel_y < 0.44
                and 14.0 <= hdeg <= 38.0
                and sa > 0.16
                and va > 0.50
            ):
                nh = 26.0 / 360.0
                ns = min(0.62, sa * 1.12)
                nv = va * (0.85 if mode == "run" else 0.94)
                nr, ng, nb = colorsys.hsv_to_rgb(nh, ns, nv)
                out.set_at((x, y), (clamp8(nr * 255), clamp8(ng * 255), clamp8(nb * 255), 255))
                continue

            # 6. Slightly warm silver hair highlights on run so tone matches idle's neutral silver
            if mode == "run" and rel_y < 0.32 and sa < 0.18 and va > 0.55:
                avg_v = int(round((r + g + b) / 3.0 * 0.94))
                out.set_at((x, y), (clamp8(avg_v), clamp8(avg_v), clamp8(avg_v + 2), 255))

    return out


def extract_idle_head_crown(idle_1x):
    """
    Extract Vergil's iconic DMC5 swept-back spiky silver hair + face block
    from the unified 1x vergil_idle frame 0 to unify vergil_run's bangs cleanly.
    """
    bb = idle_1x.get_bounding_rect(min_alpha=128)
    # Top 30% of Vergil's body is his head & swept-back hair
    h_crop = max(12, int(round(bb.height * 0.28)))
    w_crop = max(14, int(round(bb.width * 0.34)))
    # Find centroid of silver hair pixels in top 22% of body
    hair_xs, hair_ys = [], []
    for y in range(bb.top, min(idle_1x.get_height(), bb.top + int(bb.height * 0.24))):
        for x in range(bb.left, bb.right):
            r, g, b, a = idle_1x.get_at((x, y))
            if a > 0 and max(r, g, b) > 125 and (max(r, g, b) - min(r, g, b)) < 35:
                hair_xs.append(x)
                hair_ys.append(y)
    hx = int(round(sum(hair_xs) / len(hair_xs))) if hair_xs else bb.centerx
    hy = int(round(sum(hair_ys) / len(hair_ys))) if hair_ys else bb.top + 6

    crop_r = pygame.Rect(hx - 9, bb.top, 18, h_crop)
    crop_r.clamp_ip(idle_1x.get_rect())
    head_surf = pygame.Surface(crop_r.size, pygame.SRCALPHA)
    head_surf.blit(idle_1x, (0, 0), crop_r)
    return head_surf, (hx - crop_r.left, hy - crop_r.top)


def transplant_swept_hair(frame_1x, head_surf, head_anchor):
    """
    Replace drooping bangs on vergil_run frames with vergil_idle's swept-back
    spiky silver hair & stern face, anchored precisely to the frame's head centroid.
    """
    bb = frame_1x.get_bounding_rect(min_alpha=128)
    if bb.width == 0 or bb.height == 0:
        return frame_1x

    hair_xs, hair_ys = [], []
    for y in range(bb.top, min(frame_1x.get_height(), bb.top + int(bb.height * 0.26))):
        for x in range(bb.left, bb.right):
            r, g, b, a = frame_1x.get_at((x, y))
            if a > 0 and max(r, g, b) > 120 and (max(r, g, b) - min(r, g, b)) < 38:
                hair_xs.append(x)
                hair_ys.append(y)
    if not hair_xs:
        return frame_1x

    tx = int(round(sum(hair_xs) / len(hair_xs)))
    ty = int(round(sum(hair_ys) / len(hair_ys)))

    out = frame_1x.copy()
    # Cleanly erase the old hanging-bangs hair/head region above the collar (top 25% of body)
    collar_y = bb.top + int(round(bb.height * 0.25))
    for y in range(max(0, bb.top - 2), min(out.get_height(), collar_y)):
        for x in range(max(0, tx - 11), min(out.get_width(), tx + 11)):
            out.set_at((x, y), (0, 0, 0, 0))

    # Stamp Vergil's authentic DMC5 swept-back head cleanly onto the neck/collar
    dx = tx - head_anchor[0]
    dy = max(0, ty - head_anchor[1])
    out.blit(head_surf, (dx, dy))
    return out


def ensure_clean_outline(surf):
    """Add 1px dark outline only on bare non-dark edge pixels (keeps silhouette razor-crisp)."""
    w, h = surf.get_size()
    out = surf.copy()
    for y in range(h):
        for x in range(w):
            if surf.get_at((x, y)).a > 0:
                continue
            has_bright_nbr = False
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < w and 0 <= ny < h:
                    c = surf.get_at((nx, ny))
                    if c.a > 0 and (c.r + c.g + c.b) > 75:
                        has_bright_nbr = True
                        break
            if has_bright_nbr:
                out.set_at((x, y), OUTLINE_COL)
    return out


def extract_and_normalize_frame(sheet, frame_idx, num_frames, target_body_h, canvas_w_1x, canvas_h_1x, mode):
    sw, sh = sheet.get_size()
    fw = sw // num_frames
    raw = sheet.subsurface(pygame.Rect(frame_idx * fw, 0, fw, sh)).copy()

    # Tighten to solid content (eliminates run's 56..101px bottom float!)
    bb = raw.get_bounding_rect(min_alpha=128)
    if bb.width <= 0 or bb.height <= 0:
        return pygame.Surface((canvas_w_1x, canvas_h_1x), pygame.SRCALPHA)

    cropped = raw.subsurface(bb).copy()
    scale_k = float(target_body_h) / float(bb.height)
    new_w = max(8, min(canvas_w_1x - 2, int(round(bb.width * scale_k))))
    new_h = max(8, min(canvas_h_1x - 1, int(round(bb.height * scale_k))))

    # Smooth-average downsample from high-res source to crisp 1x grid, then snap binary alpha
    if bb.height > new_h * 2:
        small = pygame.transform.smoothscale(cropped, (new_w, new_h))
    else:
        small = pygame.transform.scale(cropped, (new_w, new_h))
    small = clean_binary_alpha(small, thresh=132)

    # Palette & artifact cleanup at crisp 1x pixel grid
    if mode in ("run", "dash"):
        small = remap_palette_to_idle_anchor(small, mode=mode)
    if mode == "run":
        small = prune_small_components(small, min_pixels=10, keep_body_only=True)
    elif mode == "dash":
        small = prune_small_components(small, min_pixels=18, keep_body_only=False, keep_right_of_cx=True)
    else:
        small = prune_small_components(small, min_pixels=4, keep_body_only=False)

    # Re-tighten after cleanup so bottom_gap is STRICTLY 0px!
    c_bb = small.get_bounding_rect(min_alpha=128)
    canvas = pygame.Surface((canvas_w_1x, canvas_h_1x), pygame.SRCALPHA)
    if c_bb.width > 0 and c_bb.height > 0:
        tight = small.subsurface(c_bb).copy()
        dest_x = (canvas_w_1x - tight.get_width()) // 2
        dest_y = canvas_h_1x - tight.get_height()
        canvas.blit(tight, (dest_x, dest_y))
    return canvas


def save_sheet_2x(frames_1x, path):
    fw, fh = frames_1x[0].get_size()
    sheet_1x = pygame.Surface((fw * len(frames_1x), fh), pygame.SRCALPHA)
    for i, fr in enumerate(frames_1x):
        sheet_1x.blit(fr, (i * fw, 0))
    scaled = pygame.transform.scale(sheet_1x, (fw * len(frames_1x) * OUT_SCALE, fh * OUT_SCALE))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pygame.image.save(scaled, path)
    return scaled.get_size()


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))

    # 1. Idle (Anchor Style, 4f, 66x62 -> 132x124)
    idle_src = pygame.image.load(os.path.join(BACKUP_DIR, "vergil_idle.png")).convert_alpha()
    idle_frames = [
        extract_and_normalize_frame(idle_src, i, 4, target_body_h=58, canvas_w_1x=66, canvas_h_1x=NATIVE_H, mode="idle")
        for i in range(4)
    ]
    head_surf, head_anchor = extract_idle_head_crown(idle_frames[0])

    # 2. Attack1 (Anchor Style, 4f, 78x62 -> 156x124)
    atk_src = pygame.image.load(os.path.join(BACKUP_DIR, "vergil_attack1.png")).convert_alpha()
    atk_frames = [
        extract_and_normalize_frame(atk_src, i, 4, target_body_h=57, canvas_w_1x=78, canvas_h_1x=NATIVE_H, mode="attack1")
        for i in range(4)
    ]

    # 3. Run (Unified Palette + No Yellow Tassels + Swept-Back Hair + Exact 0px Grounding, 6f, 66x62 -> 132x124)
    run_src = pygame.image.load(os.path.join(BACKUP_DIR, "vergil_run.png")).convert_alpha()
    run_frames = []
    for i in range(6):
        fr = extract_and_normalize_frame(run_src, i, 6, target_body_h=56, canvas_w_1x=66, canvas_h_1x=NATIVE_H, mode="run")
        fr = transplant_swept_hair(fr, head_surf, head_anchor)
        fr = ensure_clean_outline(fr)
        # Re-snap feet to bottom row after outline pass
        bb = fr.get_bounding_rect(min_alpha=128)
        snapped = pygame.Surface((66, NATIVE_H), pygame.SRCALPHA)
        if bb.width > 0 and bb.height > 0:
            sub = fr.subsurface(bb)
            snapped.blit(sub, ((66 - sub.get_width()) // 2, NATIVE_H - sub.get_height()))
        run_frames.append(snapped)

    # 4. Dash (Unified Palette + Pruned Left Artifacts + Crisp 1x Grid + Exact 0px Grounding, 5f, 66x62 -> 132x124)
    dash_src = pygame.image.load(os.path.join(BACKUP_DIR, "vergil_dash.png")).convert_alpha()
    dash_heights = (56, 56, 56, 52, 50)
    dash_frames = []
    for i in range(5):
        fr = extract_and_normalize_frame(dash_src, i, 5, target_body_h=dash_heights[i], canvas_w_1x=66, canvas_h_1x=NATIVE_H, mode="dash")
        fr = ensure_clean_outline(fr)
        bb = fr.get_bounding_rect(min_alpha=128)
        snapped = pygame.Surface((66, NATIVE_H), pygame.SRCALPHA)
        if bb.width > 0 and bb.height > 0:
            sub = fr.subsurface(bb)
            snapped.blit(sub, ((66 - sub.get_width()) // 2, NATIVE_H - sub.get_height()))
        dash_frames.append(snapped)

    for fn, frames in (
        ("vergil_idle.png", idle_frames),
        ("vergil_run.png", run_frames),
        ("vergil_dash.png", dash_frames),
        ("vergil_attack1.png", atk_frames),
    ):
        sz = save_sheet_2x(frames, os.path.join(OUT_DIR, fn))
        print(f"[VergilUnify] Wrote {os.path.join(OUT_DIR, fn)} -> {sz} ({len(frames)}f)")

    pygame.quit()


if __name__ == "__main__":
    main()
