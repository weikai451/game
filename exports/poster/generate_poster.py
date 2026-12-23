"""
INDIE CROSS — Minimalist Expandable A4 Print Poster Generator (300 DPI).

Zero external dependencies beyond pygame + Python stdlib (zlib, struct).
Does NOT modify or delete any game source code or existing assets.

Outputs (written beside this script in exports/poster/):
  - indie_cross_poster_a4_300dpi.png   (2480 x 3508 px, RGB, lossless, 300 DPI pHYs)
  - indie_cross_poster_a4.pdf          (210 x 297 mm / 595.28 x 841.89 pt, FlateDecode)
"""

import math
import os
import random
import struct
import zlib
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

# ----------------------------------------------------------------------
# Print & Safe-Margin Constants (A4 Portrait @ 300 DPI)
# ----------------------------------------------------------------------
W, H = 2480, 3508
MARGIN = 177  # ~15 mm at 300 DPI
DPI = 300
PPM = round(DPI / 0.0254)  # 11811 pixels per meter

# Exact PDF points for ISO A4 (210 x 297 mm)
PDF_W_PT = 210.0 / 25.4 * 72.0   # 595.2756 pt
PDF_H_PT = 297.0 / 25.4 * 72.0   # 841.8898 pt

# Palette matching menu.py (MainMenu)
VOID = (7, 8, 15)           # #07080F
CYAN = (0, 216, 255)        # #00D8FF
CYAN_DEEP = (0, 145, 190)
CRIMSON = (230, 46, 77)     # #E62E4D
CRIMSON_DEEP = (165, 28, 52)
WHITE = (255, 255, 255)     # #FFFFFF
SILVER = (184, 200, 224)    # #B8C8E0

OUT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = OUT_DIR.parent.parent
FONT_PATH = PROJECT_ROOT / "assets" / "fonts" / "Uranus_Pixel_11Px.ttf"
HERO_SHEET_PATH = (
    PROJECT_ROOT
    / "asset"
    / "Legacy-Fantasy - High Forest 2.3"
    / "Character"
    / "Idle"
    / "Idle-Sheet.png"
)

PNG_OUT = OUT_DIR / "indie_cross_poster_a4_300dpi.png"
PDF_OUT = OUT_DIR / "indie_cross_poster_a4.pdf"


def star_points(cx, cy, outer_r, inner_r, rot_rad=0.0):
    pts = []
    for i in range(8):
        ang = rot_rad + i * (math.pi * 0.25)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
    return pts


def render_pixel_text_tracked(font, text, color, tracking_px=0, scale=1):
    """Render strictly crisp (antialias=False) text with optional letter spacing and NEAREST scale."""
    glyphs = [font.render(ch, False, color) for ch in text]
    if not glyphs:
        return pygame.Surface((1, 1), pygame.SRCALPHA)
    total_w = sum(g.get_width() for g in glyphs) + max(0, len(glyphs) - 1) * tracking_px
    max_h = max(g.get_height() for g in glyphs)
    base = pygame.Surface((total_w, max_h), pygame.SRCALPHA)
    cur_x = 0
    for g in glyphs:
        base.blit(g, (cur_x, 0))
        cur_x += g.get_width() + tracking_px
    if scale > 1:
        return pygame.transform.scale(base, (base.get_width() * scale, base.get_height() * scale))
    return base


def draw_gradient_divider(surface, cx, cy, half_w, thickness, left_col, core_col, right_col):
    for step in range(half_w):
        ratio = 1.0 - (step / float(half_w))
        falloff = ratio * ratio
        # Blend outer -> white core near center
        core_mix = min(1.0, max(0.0, (ratio - 0.55) / 0.45))
        lr = int((left_col[0] * (1 - core_mix) + core_col[0] * core_mix) * falloff + VOID[0] * (1 - falloff))
        lg = int((left_col[1] * (1 - core_mix) + core_col[1] * core_mix) * falloff + VOID[1] * (1 - falloff))
        lb = int((left_col[2] * (1 - core_mix) + core_col[2] * core_mix) * falloff + VOID[2] * (1 - falloff))

        rr = int((right_col[0] * (1 - core_mix) + core_col[0] * core_mix) * falloff + VOID[0] * (1 - falloff))
        rg = int((right_col[1] * (1 - core_mix) + core_col[1] * core_mix) * falloff + VOID[1] * (1 - falloff))
        rb = int((right_col[2] * (1 - core_mix) + core_col[2] * core_mix) * falloff + VOID[2] * (1 - falloff))

        pygame.draw.rect(surface, (lr, lg, lb), (cx - step - 1, cy, 1, thickness))
        pygame.draw.rect(surface, (rr, rg, rb), (cx + step, cy, 1, thickness))


def draw_soft_radial_glow(surface, cx, cy, max_r, color, peak_alpha=64, steps=18):
    glow = pygame.Surface((max_r * 2 + 4, max_r * 2 + 4), pygame.SRCALPHA)
    gcx = max_r + 2
    gcy = max_r + 2
    for i in range(steps, 0, -1):
        t = i / float(steps)
        r = int(max_r * t)
        a = int(peak_alpha * ((1.0 - t) ** 2.15) * (1.0 / (steps * 0.22)))
        if a > 0:
            pygame.draw.circle(glow, (color[0], color[1], color[2], min(255, a)), (gcx, gcy), r)
    surface.blit(glow, (cx - gcx, cy - gcy), special_flags=pygame.BLEND_ALPHA_SDL2)


def draw_secondary_rift(surface, cx, cy, w, h, angle_deg, edge_col, alpha=165, style="door"):
    """Draw an unnamed abstract dimensional portal / shard silhouette (no boss cues)."""
    pad = max(w, h) + 40
    layer = pygame.Surface((pad * 2, pad * 2), pygame.SRCALPHA)
    lcx, lcy = pad, pad

    if style == "door":
        # Abstract monolith / portal slit
        outer = [
            (lcx - w * 0.34, lcy - h * 0.50),
            (lcx + w * 0.34, lcy - h * 0.44),
            (lcx + w * 0.50, lcy + h * 0.48),
            (lcx - w * 0.50, lcy + h * 0.50),
        ]
        # Subtle outer halo
        halo = [
            (lcx + (px - lcx) * 1.18, lcy + (py - lcy) * 1.10)
            for (px, py) in outer
        ]
        pygame.draw.polygon(layer, (*edge_col, int(alpha * 0.16)), halo)
        pygame.draw.polygon(layer, (VOID[0], VOID[1], VOID[2], int(alpha * 0.92)), outer)
        pygame.draw.polygon(layer, (*edge_col, alpha), outer, 4)
        # Inner hairline slit
        pygame.draw.line(
            layer,
            (225, 248, 255, int(alpha * 0.65)),
            (int(lcx), int(lcy - h * 0.30)),
            (int(lcx), int(lcy + h * 0.30)),
            2,
        )
    elif style == "diamond":
        outer = [(lcx, lcy - h * 0.5), (lcx + w * 0.5, lcy), (lcx, lcy + h * 0.5), (lcx - w * 0.5, lcy)]
        inner = [(lcx, lcy - h * 0.32), (lcx + w * 0.28, lcy), (lcx, lcy + h * 0.32), (lcx - w * 0.28, lcy)]
        pygame.draw.polygon(layer, (*edge_col, int(alpha * 0.14)), outer)
        pygame.draw.polygon(layer, (VOID[0], VOID[1], VOID[2], int(alpha * 0.9)), inner)
        pygame.draw.polygon(layer, (*edge_col, alpha), outer, 3)
        pygame.draw.polygon(layer, (235, 250, 255, int(alpha * 0.55)), inner, 2)
    else:  # "slit"
        pts = [
            (lcx, lcy - h * 0.5),
            (lcx + w * 0.5, lcy),
            (lcx, lcy + h * 0.5),
            (lcx - w * 0.5, lcy),
        ]
        pygame.draw.polygon(layer, (*edge_col, int(alpha * 0.45)), pts)
        pygame.draw.line(layer, (240, 252, 255, alpha), (lcx, lcy - h * 0.52), (lcx, lcy + h * 0.52), 3)

    rot = pygame.transform.rotate(layer, angle_deg)
    surface.blit(rot, rot.get_rect(center=(int(cx), int(cy))))


def build_backlit_hero_silhouette(sheet_path, scale_factor=11):
    """
    Extract frame 0 (64x80) from the real Idle-Sheet.png, crop tight,
    build a dramatic backlit silhouette with subtle cyan/crimson rim lighting,
    and upscale with STRICT integer NEAREST-neighbor interpolation.
    """
    sheet = pygame.image.load(str(sheet_path)).convert_alpha()
    frame = sheet.subsurface(pygame.Rect(0, 0, 64, 80)).copy()
    bbox = frame.get_bounding_rect()
    tight = frame.subsurface(bbox).copy()
    tw, th = tight.get_size()

    # Silhouette canvas with 1-pixel rim buffer around all edges
    out = pygame.Surface((tw + 2, th + 2), pygame.SRCALPHA)
    opaque = [[False] * tw for _ in range(th)]
    for y in range(th):
        for x in range(tw):
            if tight.get_at((x, y)).a > 30:
                opaque[y][x] = True

    for y in range(th):
        for x in range(tw):
            if not opaque[y][x]:
                continue
            src = tight.get_at((x, y))
            # Check edge exposure for crisp directional rim lighting
            left_empty = (x == 0) or (not opaque[y][x - 1])
            right_empty = (x == tw - 1) or (not opaque[y][x + 1])
            top_empty = (y == 0) or (not opaque[y - 1][x])

            if top_empty:
                # Top crown / blade gleam facing the giant rift above
                col = (225, 248, 255, 255)
            elif left_empty and not right_empty:
                col = (230, 56, 86, 255)  # Crimson left rim
            elif right_empty and not left_empty:
                col = (0, 218, 255, 255)  # Cyan right rim
            else:
                # Deep backlit silhouette preserving just enough real pixel tonal texture
                lum = (src.r * 0.30 + src.g * 0.59 + src.b * 0.11) / 255.0
                col = (
                    int(10 + lum * 22),
                    int(13 + lum * 28),
                    int(25 + lum * 42),
                    255,
                )
            out.set_at((x + 1, y + 1), col)

    # Strict integer NEAREST upscale
    big = pygame.transform.scale(out, (out.get_width() * scale_factor, out.get_height() * scale_factor))
    return big


def inject_png_dpi(png_path: Path, ppm: int):
    """Inject PNG pHYs chunk so print shops & editors recognize exact 300 DPI metadata."""
    raw = png_path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", "Invalid PNG signature"
    # Insert pHYs chunk right after IHDR (byte offset 8 + 4 + 4 + 13 + 4 = 33)
    phys_data = struct.pack(">IIb", ppm, ppm, 1)  # 1 = unit meter
    phys_chunk = (
        struct.pack(">I", len(phys_data))
        + b"pHYs"
        + phys_data
        + struct.pack(">I", zlib.crc32(b"pHYs" + phys_data) & 0xFFFFFFFF)
    )
    # Strip any existing pHYs chunk first to avoid duplicates
    out = bytearray(raw[:8])
    pos = 8
    inserted = False
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        chunk_end = pos + 12 + length
        if ctype != b"pHYs":
            out.extend(raw[pos:chunk_end])
        if ctype == b"IHDR" and not inserted:
            out.extend(phys_chunk)
            inserted = True
        pos = chunk_end
    png_path.write_bytes(bytes(out))


def write_lossless_a4_pdf(surface: pygame.Surface, pdf_path: Path):
    """Write a standards-compliant PDF 1.4 wrapping the exact 2480x3508 RGB surface."""
    rgb_bytes = pygame.image.tobytes(surface, "RGB")
    compressed = zlib.compress(rgb_bytes, level=9)
    iw, ih = surface.get_size()

    buf = bytearray()
    offsets = {}

    def add_obj(obj_num: int, content: bytes):
        offsets[obj_num] = len(buf)
        buf.extend(f"{obj_num} 0 obj\n".encode("ascii"))
        buf.extend(content)
        buf.extend(b"\nendobj\n")

    buf.extend(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    add_obj(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    add_obj(2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    add_obj(
        3,
        (
            f"<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {PDF_W_PT:.2f} {PDF_H_PT:.2f}] "
            f"/Resources << /XObject << /Im0 4 0 R >> >> "
            f"/Contents 5 0 R >>"
        ).encode("ascii"),
    )
    img_header = (
        f"<< /Type /XObject /Subtype /Image /Width {iw} /Height {ih} "
        f"/ColorSpace /DeviceRGB /BitsPerComponent 8 "
        f"/Filter /FlateDecode /Length {len(compressed)} >>\nstream\n"
    ).encode("ascii")
    add_obj(4, img_header + compressed + b"\nendstream")

    stream_content = f"q {PDF_W_PT:.2f} 0 0 {PDF_H_PT:.2f} 0 0 cm /Im0 Do Q\n".encode("ascii")
    c_header = f"<< /Length {len(stream_content)} >>\nstream\n".encode("ascii")
    add_obj(5, c_header + stream_content + b"\nendstream")

    xref_pos = len(buf)
    num_objs = 6
    buf.extend(f"xref\n0 {num_objs}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for n in range(1, num_objs):
        buf.extend(f"{offsets[n]:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        (
            f"trailer\n<< /Size {num_objs} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    pdf_path.write_bytes(bytes(buf))


def build_poster():
    pygame.init()
    # Dummy 1x1 display required on headless Linux/Windows for convert_alpha()
    pygame.display.set_mode((1, 1))
    canvas = pygame.Surface((W, H)).convert()
    canvas.fill(VOID)

    cx = W // 2
    rift_cy = 1660

    # 1. Whisper-subtle ambient cyan/crimson halos behind central rift
    draw_soft_radial_glow(canvas, cx - 120, rift_cy, 760, CRIMSON_DEEP, peak_alpha=42, steps=16)
    draw_soft_radial_glow(canvas, cx + 120, rift_cy, 760, CYAN_DEEP, peak_alpha=46, steps=16)

    # 2. Sparse, grid-snapped pixel stardust particles (low contrast for generous negative space)
    rng = random.Random(20261223)
    for _ in range(120):
        px = rng.randrange(MARGIN, W - MARGIN, 8)
        py = rng.randrange(MARGIN, H - MARGIN, 8)
        # Keep the immediate title band extra clean
        if 300 <= py <= 740 and 300 <= px <= W - 300:
            continue
        sz = rng.choice([4, 4, 4, 6, 8, 10])
        base_col = rng.choice([CYAN, CRIMSON, SILVER, (110, 128, 165)])
        dim = rng.uniform(0.18, 0.55)
        # Slightly brighter near the central rift
        dist = math.hypot(px - cx, py - rift_cy)
        if dist < 680:
            dim = min(0.85, dim + 0.25)
        c = (
            int(VOID[0] + (base_col[0] - VOID[0]) * dim),
            int(VOID[1] + (base_col[1] - VOID[1]) * dim),
            int(VOID[2] + (base_col[2] - VOID[2]) * dim),
        )
        pygame.draw.rect(canvas, c, (px, py, sz, sz))

    # 3. Ultra-minimal pixel corner ticks inside the 15 mm safe margin
    tick_len = 48
    tick_col = (54, 72, 98)
    for x, y, dx, dy in (
        (MARGIN, MARGIN, 1, 1),
        (W - MARGIN, MARGIN, -1, 1),
        (MARGIN, H - MARGIN, 1, -1),
        (W - MARGIN, H - MARGIN, -1, -1),
    ):
        pygame.draw.line(canvas, tick_col, (x, y), (x + dx * tick_len, y), 3)
        pygame.draw.line(canvas, tick_col, (x, y), (x, y + dy * tick_len), 3)

    # 4. Concentric fine abyssal rings framing the central Cross-Star Rift
    pygame.draw.circle(canvas, (18, 52, 74), (cx, rift_cy), 470, 3)
    pygame.draw.circle(canvas, (52, 16, 30), (cx, rift_cy), 610, 2)

    # 5. Seven unnamed abstract secondary rifts / portal shards (symbolizing infinite unknown bosses)
    secondary_rifts = [
        # (cx, cy, w, h, angle_deg, color, alpha, style)
        (540, 1270, 118, 250, -14, CYAN, 155, "door"),
        (1940, 1250, 112, 235, 16, CRIMSON, 150, "door"),
        (430, 1840, 86, 175, -24, CRIMSON, 120, "diamond"),
        (2060, 1830, 92, 188, 22, CYAN, 128, "diamond"),
        (760, 2170, 58, 128, -9, CYAN, 110, "door"),
        (1735, 2150, 62, 134, 11, CRIMSON, 115, "door"),
        (1240, 1020, 42, 148, 0, SILVER, 120, "slit"),
    ]
    for rx, ry, rw, rh, ang, col, al, st in secondary_rifts:
        draw_secondary_rift(canvas, rx, ry, rw, rh, ang, col, alpha=al, style=st)

    # 6. Central Giant 4-Point Cross-Star Rift (signature INDIE CROSS motif)
    # Subtle horizontal & vertical hairline light rays
    draw_gradient_divider(canvas, cx, rift_cy, 880, 3, CRIMSON, WHITE, CYAN)
    ray_v = pygame.Surface((6, 980), pygame.SRCALPHA)
    for step in range(490):
        ratio = 1.0 - (step / 490.0)
        a = int(170 * (ratio ** 2.4))
        pygame.draw.rect(ray_v, (215, 245, 255, a), (2, 490 - step, 2, 1))
        pygame.draw.rect(ray_v, (215, 245, 255, a), (2, 490 + step, 2, 1))
    canvas.blit(ray_v, (cx - 3, rift_cy - 490))

    pts_cyan = star_points(cx, rift_cy, 440, 74, rot_rad=0.0)
    pts_red = star_points(cx, rift_cy, 365, 58, rot_rad=0.06)
    pts_core = star_points(cx, rift_cy, 255, 36, rot_rad=0.0)
    pygame.draw.polygon(canvas, CYAN, pts_cyan)
    pygame.draw.polygon(canvas, CRIMSON, pts_red)
    pygame.draw.polygon(canvas, VOID, pts_core)
    pygame.draw.polygon(canvas, (205, 246, 255), pts_core, 5)
    # Bright center spark
    pygame.draw.polygon(canvas, WHITE, star_points(cx, rift_cy, 36, 8, rot_rad=0.0))

    # Crisp geometric rift fragments hovering outward (pixel diamonds)
    shard_specs = [
        (cx - 335, rift_cy - 220, 20, CYAN),
        (cx + 350, rift_cy - 195, 16, CRIMSON),
        (cx - 295, rift_cy + 255, 14, CRIMSON),
        (cx + 320, rift_cy + 240, 18, CYAN),
    ]
    for sx, sy, sr, scol in shard_specs:
        pygame.draw.polygon(canvas, scol, [(sx, sy - sr), (sx + sr, sy), (sx, sy + sr), (sx - sr, sy)])

    # 7. Foreground Lone Protagonist Silhouette (real Idle-Sheet.png frame 0, 11x NEAREST)
    hero_bottom = 2870
    hero_surf = build_backlit_hero_silhouette(HERO_SHEET_PATH, scale_factor=11)
    hero_rect = hero_surf.get_rect(midbottom=(cx, hero_bottom))

    # Soft dark abyss halo behind ground line for crisp separation
    draw_soft_radial_glow(canvas, cx, hero_bottom - 180, 320, CYAN_DEEP, peak_alpha=24, steps=10)
    # Subtle glowing pixel ground horizon line beneath protagonist
    draw_gradient_divider(canvas, cx, hero_bottom + 2, 620, 5, CRIMSON, (220, 248, 255), CYAN)
    draw_gradient_divider(canvas, cx, hero_bottom + 14, 340, 2, (80, 24, 38), (95, 155, 180), (20, 72, 92))
    canvas.blit(hero_surf, hero_rect)

    # 8. Top Title Block: 'INDIE CROSS' (strict antialias=False, integer NEAREST upscale)
    title_font = pygame.font.Font(str(FONT_PATH), 44)
    title_cy = 485
    title_red = render_pixel_text_tracked(title_font, "INDIE CROSS", CRIMSON, tracking_px=4, scale=5)
    title_cyan = render_pixel_text_tracked(title_font, "INDIE CROSS", CYAN, tracking_px=4, scale=5)
    title_white = render_pixel_text_tracked(title_font, "INDIE CROSS", WHITE, tracking_px=4, scale=5)

    # Keep safely inside 2480 - 2*177 = 2126 px
    if title_white.get_width() > (W - 2 * MARGIN - 80):
        title_red = render_pixel_text_tracked(title_font, "INDIE CROSS", CRIMSON, tracking_px=2, scale=4)
        title_cyan = render_pixel_text_tracked(title_font, "INDIE CROSS", CYAN, tracking_px=2, scale=4)
        title_white = render_pixel_text_tracked(title_font, "INDIE CROSS", WHITE, tracking_px=2, scale=4)

    canvas.blit(title_red, title_red.get_rect(center=(cx - 14, title_cy + 10)))
    canvas.blit(title_cyan, title_cyan.get_rect(center=(cx + 14, title_cy + 10)))
    canvas.blit(title_white, title_white.get_rect(center=(cx, title_cy)))
    draw_gradient_divider(canvas, cx, title_cy + 185, 680, 6, CRIMSON, WHITE, CYAN)

    # 9. Bottom Minimalist Tagline: '2D PIXEL BOSS-RUSH' (wide-tracked, antialias=False)
    sub_font = pygame.font.Font(str(FONT_PATH), 22)
    sub_surf = render_pixel_text_tracked(sub_font, "2D PIXEL BOSS-RUSH", SILVER, tracking_px=12, scale=2)
    canvas.blit(sub_surf, sub_surf.get_rect(center=(cx, 3205)))

    # Export lossless 300 DPI PNG + standards-compliant A4 PDF
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pygame.image.save(canvas, str(PNG_OUT))
    inject_png_dpi(PNG_OUT, PPM)
    write_lossless_a4_pdf(canvas, PDF_OUT)
    pygame.quit()
    print(f"[Poster] Saved PNG: {PNG_OUT} ({PNG_OUT.stat().st_size:,} bytes)")
    print(f"[Poster] Saved PDF: {PDF_OUT} ({PDF_OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_poster()
