import math
import os
import pygame
from Settings import WIDTH, get_pixel_font

# ---- 可調參數 ----
MINIMAP_W, MINIMAP_H = 220, 150      # 小地圖框大小 (px)
MINIMAP_MARGIN = 16                  # 距離畫面右上角的邊距
MINIMAP_MAX_FIT_SCALE = 0.15         # 整張放得下時最多放大到這個比例
MINIMAP_SCROLL_SCALE = 0.02          # 放不下時固定比例，以玩家為中心捲動
MINIMAP_FOG_REVEAL_RADIUS = 260      # 地下室迷霧：玩家周圍揭開的半徑 (世界 px)
MINIMAP_LABEL_FONT_SIZE = 12

COLOR_BG = (10, 12, 22, 170)
COLOR_BORDER = (150, 160, 190)
COLOR_SOLID = (88, 104, 140)
COLOR_PLATFORM = (80, 220, 235)
COLOR_LIFT = (255, 170, 60)          # 升降平台（每幀照目前位置畫）
COLOR_TORCH = (255, 160, 60)
COLOR_TORCH_OFF = (110, 80, 60)
COLOR_SLOPE = (88, 104, 140)
COLOR_PORTAL = (235, 70, 220)
COLOR_VIEW = (215, 220, 235)
COLOR_PLAYER = (255, 225, 60)
COLOR_PLAYER_RING = (255, 255, 255)
COLOR_LABEL = (205, 210, 225)


class Minimap:
    """右上角小地圖：碰撞資料畫成地形，玩家黃點、鏡頭範圍框，地下室有戰爭迷霧。"""

    def __init__(self):
        self.visible = True
        self._map_ref = None
        self._terrain = None
        self._scale = 1.0
        self._fog = None
        self._fogs = {}  # map_path -> fog surface (survives reloads of the same map)
        self._name_surf = None
        self._font = get_pixel_font(MINIMAP_LABEL_FONT_SIZE)
        self._bg = pygame.Surface((MINIMAP_W, MINIMAP_H), pygame.SRCALPHA)
        self._bg.fill(COLOR_BG)

    def toggle(self):
        self.visible = not self.visible

    # ------------------------------------------------------------------
    def _rebuild(self, game_map, lifts=(), crumbles=()):
        """換地圖時才執行：預先畫好整張地形圖並快取。"""
        self._map_ref = game_map
        mw = max(1, int(getattr(game_map, "width", 1)))
        mh = max(1, int(getattr(game_map, "height", 1)))

        fit = min(MINIMAP_W / mw, MINIMAP_H / mh)
        self._scale = min(fit, MINIMAP_MAX_FIT_SCALE) if fit >= MINIMAP_SCROLL_SCALE else MINIMAP_SCROLL_SCALE
        s = self._scale

        tw, th = max(1, math.ceil(mw * s)), max(1, math.ceil(mh * s))
        terrain = pygame.Surface((tw, th), pygame.SRCALPHA)

        def scaled(r):
            return pygame.Rect(
                int(r.x * s), int(r.y * s), max(1, round(r.w * s)), max(1, round(r.h * s))
            )

        for r in getattr(game_map, "collisions", []):
            terrain.fill(COLOR_SOLID, scaled(r))
        for poly in getattr(game_map, "polygons", []):
            pts = [(int(x * s), int(y * s)) for x, y in poly]
            if len(pts) >= 3:
                pygame.draw.polygon(terrain, COLOR_SLOPE, pts)
        # 升降平台會動、崩塌平台會消失：都不畫進快取，draw 時另外畫
        moving = {id(o.rect) for o in list(lifts) + list(crumbles)}
        for r in getattr(game_map, "platforms", []):
            if id(r) in moving:
                continue
            sr = scaled(r)
            pygame.draw.line(terrain, COLOR_PLATFORM, sr.topleft, (sr.right - 1, sr.top), 1)
        for portal in getattr(game_map, "portals", []):
            pr = portal.get("rect") if isinstance(portal, dict) else None
            if pr is not None:
                sr = scaled(pygame.Rect(pr))
                sr.w, sr.h = max(3, sr.w), max(3, sr.h)
                terrain.fill(COLOR_PORTAL, sr)
        self._terrain = terrain

        path = str(getattr(game_map, "map_path", "") or "")
        base = os.path.splitext(os.path.basename(path))[0]
        self._name_surf = self._font.render(base.upper(), False, COLOR_LABEL)

        # Fog of war only in the basement
        self._fog = None
        if "basement" in base.lower():
            key = os.path.normcase(os.path.abspath(path))
            fog = self._fogs.get(key)
            if fog is None or fog.get_size() != (tw, th):
                fog = pygame.Surface((tw, th), pygame.SRCALPHA)
                fog.fill((0, 0, 0, 255))
                self._fogs[key] = fog
            self._fog = fog

    # ------------------------------------------------------------------
    def draw(self, screen, game_map, player, camera_x, camera_y, lifts=(), crumbles=(), torches=(), hidden=()):
        if not self.visible or game_map is None:
            return
        if game_map is not self._map_ref:
            self._rebuild(game_map, lifts, crumbles)

        s = self._scale
        prect = getattr(player, "collision_rect", None) or player.rect
        px, py = prect.centerx * s, prect.centery * s

        # Reveal fog around the player (draw writes alpha 0 directly)
        if self._fog is not None:
            pygame.draw.circle(
                self._fog, (0, 0, 0, 0), (int(px), int(py)),
                max(2, int(MINIMAP_FOG_REVEAL_RADIUS * s)),
            )

        frame = pygame.Rect(WIDTH - MINIMAP_MARGIN - MINIMAP_W, MINIMAP_MARGIN, MINIMAP_W, MINIMAP_H)
        tw, th = self._terrain.get_size()

        def offset(size, frame_size, p):
            if size <= frame_size:
                return (frame_size - size) // 2
            return int(max(frame_size - size, min(0, frame_size / 2 - p)))

        ox = frame.x + offset(tw, MINIMAP_W, px)
        oy = frame.y + offset(th, MINIMAP_H, py)

        screen.blit(self._bg, frame.topleft)
        old_clip = screen.get_clip()
        screen.set_clip(frame)
        screen.blit(self._terrain, (ox, oy))
        for lift in lifts:                   # 升降平台：照現在的位置畫，會跟著上下移動
            r = lift.rect
            x, y = ox + int(r.x * s), oy + int(r.y * s)
            pygame.draw.line(screen, COLOR_LIFT, (x, y), (x + max(2, round(r.w * s)) - 1, y), 2)
        for c in crumbles:                   # 崩塌平台：碎掉時不畫，長回來再出現
            if c.state == "broken":
                continue
            r = c.rect
            x, y = ox + int(r.x * s), oy + int(r.y * s)
            pygame.draw.line(screen, COLOR_PLATFORM, (x, y), (x + max(1, round(r.w * s)) - 1, y), 1)
        for t in torches:                       # 火把：點亮的是橘點，沒點的是暗點
            c = COLOR_TORCH if t.lit else COLOR_TORCH_OFF
            x, y = ox + int(t.rect.centerx * s), oy + int(t.rect.centery * s)
            pygame.draw.rect(screen, c, (x - 1, y - 1, 3, 3))
        for h in hidden:                        # 還沒發現的房間（四樓王座房間）：整塊蓋掉
            screen.fill(COLOR_BG[:3], (ox + int(h.x * s), oy + int(h.y * s),
                                       math.ceil(h.w * s), int(h.h * s)))
        if self._fog is not None:
            screen.blit(self._fog, (ox, oy))

        # Current camera view
        view = pygame.Rect(
            ox + int(camera_x * s), oy + int(camera_y * s),
            max(2, int(WIDTH * s)), max(2, int(screen.get_height() * s)),
        )
        pygame.draw.rect(screen, COLOR_VIEW, view, 1)

        # Player dot + blinking ring
        dot = (int(ox + px), int(oy + py))
        if (pygame.time.get_ticks() // 350) % 2 == 0:
            pygame.draw.circle(screen, COLOR_PLAYER_RING, dot, 5, 1)
        pygame.draw.circle(screen, COLOR_PLAYER, dot, 3)
        screen.set_clip(old_clip)

        pygame.draw.rect(screen, COLOR_BORDER, frame, 1)
        if self._name_surf is not None:
            screen.blit(
                self._name_surf,
                (frame.right - self._name_surf.get_width(), frame.bottom + 4),
            )
