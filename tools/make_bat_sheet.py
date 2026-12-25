"""
把 assets/sprites/bat/ 裡的原始蝙蝠圖整理成遊戲直接用的橫條圖：

1. 飛行圖（2 行 x 6 格、每格有半透明灰色背景）-> bat_frames.png
   - 只留不透明的像素（alpha >= ALPHA_CUT），半透明背景去掉
   - 自動找出每一格的範圍，裁掉多餘空白
   - 12 格排成一排，每格同樣大小、置中對齊
2. 死亡圖 bat_die.png（1 行 6 格、背景透明）-> bat_die_frames.png
   - 逐欄找出每一格，煙霧的半透明像素保留
   - 每格同樣大小、底邊對齊（落地後在地板上播）

用法（在專案根目錄）：
    python tools/make_bat_sheet.py [飛行原始圖路徑]
沒給路徑時，用資料夾裡除了產生出來的圖和 bat_die.png 以外的第一張 png。
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

BAT_DIR = os.path.join("assets", "sprites", "bat")
OUT_PATH = os.path.join(BAT_DIR, "bat_frames.png")
DIE_SRC_PATH = os.path.join(BAT_DIR, "bat_die.png")
DIE_OUT_PATH = os.path.join(BAT_DIR, "bat_die_frames.png")
DIE_ALPHA_MIN = 10    # 死亡圖：這個 alpha 以上算有東西（煙霧比較淡）
_GENERATED = {os.path.basename(p) for p in (OUT_PATH, DIE_SRC_PATH, DIE_OUT_PATH)}
ALPHA_CUT = 200       # 這個 alpha 以上算蝙蝠本體；以下是背景
MIN_RUN = 8           # 比這窄的不透明區段當成雜點
BG_COLOR = (138, 124, 105)   # 原圖背景的灰棕色；有些格子的背景是不透明的
BG_DIST = 45                 # 跟背景色差距小於這個就當背景（蝙蝠的棕色差距約 80 以上）


def _runs(flags):
    out, start = [], None
    for i, v in enumerate(flags):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(flags) - 1))
    return out


def _is_bg(c):
    return ((c.r - BG_COLOR[0]) ** 2 + (c.g - BG_COLOR[1]) ** 2 + (c.b - BG_COLOR[2]) ** 2) < BG_DIST ** 2


def _opaque(img, x, y):
    c = img.get_at((x, y))
    return c.a >= ALPHA_CUT and not _is_bg(c)


def find_frames(img):
    """回傳每一格的 Rect（由上到下、由左到右）。"""
    w, h = img.get_size()
    row_runs = [r for r in _runs([any(_opaque(img, x, y) for x in range(0, w, 2)) for y in range(h)])
                if r[1] - r[0] > MIN_RUN]
    frames = []
    for y0, y1 in row_runs:
        col_flags = [any(_opaque(img, x, y) for y in range(y0, y1 + 1, 2)) for x in range(w)]
        for x0, x1 in _runs(col_flags):
            if x1 - x0 > MIN_RUN:
                frames.append(pygame.Rect(x0, y0, x1 - x0 + 1, y1 - y0 + 1))
    return frames


def clean_frame(img, rect):
    """裁出一格，只留不透明像素，再裁掉空白。"""
    src = img.subsurface(rect).copy()
    out = pygame.Surface(src.get_size(), pygame.SRCALPHA)
    out.fill((0, 0, 0, 0))
    for y in range(src.get_height()):
        for x in range(src.get_width()):
            c = src.get_at((x, y))
            if c.a >= ALPHA_CUT and not _is_bg(c):
                out.set_at((x, y), (c.r, c.g, c.b, 255))
    bbox = out.get_bounding_rect(min_alpha=1)
    return out.subsurface(bbox).copy() if bbox.width and bbox.height else out


def main():
    if len(sys.argv) > 1:
        src_path = sys.argv[1]
    else:
        names = sorted(n for n in os.listdir(BAT_DIR)
                       if n.lower().endswith(".png") and n not in _GENERATED)
        if not names:
            print(f"在 {BAT_DIR} 找不到原始圖")
            return 1
        src_path = os.path.join(BAT_DIR, names[0])

    pygame.init()
    pygame.display.set_mode((1, 1))
    img = pygame.image.load(src_path).convert_alpha()
    rects = find_frames(img)
    frames = [clean_frame(img, r) for r in rects]
    cell_w = max(f.get_width() for f in frames)
    cell_h = max(f.get_height() for f in frames)
    sheet = pygame.Surface((cell_w * len(frames), cell_h), pygame.SRCALPHA)
    sheet.fill((0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.blit(f, (i * cell_w + (cell_w - f.get_width()) // 2, (cell_h - f.get_height()) // 2))
    pygame.image.save(sheet, OUT_PATH)
    print(f"{src_path} -> {OUT_PATH}: {len(frames)} 格，每格 {cell_w}x{cell_h}")
    make_die_sheet()
    return 0


def make_die_sheet():
    """bat_die.png（背景透明）-> bat_die_frames.png，每格底邊對齊。"""
    if not os.path.exists(DIE_SRC_PATH):
        print(f"沒有 {DIE_SRC_PATH}，略過死亡動畫")
        return
    img = pygame.image.load(DIE_SRC_PATH).convert_alpha()
    mask = pygame.mask.from_surface(img, DIE_ALPHA_MIN)
    w, h = img.get_size()
    cols = [any(mask.get_at((x, y)) for y in range(h)) for x in range(w)]
    frames = []
    for x0, x1 in _runs(cols):
        if x1 - x0 <= MIN_RUN:
            continue
        part = img.subsurface(pygame.Rect(x0, 0, x1 - x0 + 1, h))
        bbox = part.get_bounding_rect(min_alpha=DIE_ALPHA_MIN)
        frames.append(part.subsurface(bbox).copy())
    if not frames:
        print(f"{DIE_SRC_PATH} 裡找不到任何格子")
        return
    cell_w = max(f.get_width() for f in frames)
    cell_h = max(f.get_height() for f in frames)
    sheet = pygame.Surface((cell_w * len(frames), cell_h), pygame.SRCALPHA)
    sheet.fill((0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.blit(f, (i * cell_w + (cell_w - f.get_width()) // 2, cell_h - f.get_height()))
    pygame.image.save(sheet, DIE_OUT_PATH)
    print(f"{DIE_SRC_PATH} -> {DIE_OUT_PATH}: {len(frames)} 格，每格 {cell_w}x{cell_h}")


if __name__ == "__main__":
    sys.exit(main())
