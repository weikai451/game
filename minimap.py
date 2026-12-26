import math
import os
import pygame
from Settings import WIDTH, HEIGHT, get_pixel_font

# ---- Tunable Constants ----
MINIMAP_W, MINIMAP_H = 220, 150       # Corner minimap frame size (px)
MINIMAP_MARGIN = 16                   # Margin from top-right screen corner
MINIMAP_MAX_FIT_SCALE = 0.15          # Max zoom when entire map fits in corner frame
MINIMAP_SCROLL_SCALE = 0.06           # Scroll zoom for large maps in corner frame
MINIMAP_FOG_REVEAL_RADIUS = 260       # Basement fog reveal radius (world px)
MINIMAP_LABEL_FONT_SIZE = 12

# Enlarged Full Map View layout (centered with generous safe margins)
FULLMAP_MARGIN_X = 90
FULLMAP_MARGIN_Y = 76
FULLMAP_HEADER_H = 44
FULLMAP_FOOTER_H = 34
FULLMAP_PAD = 16
FULLMAP_MAX_SCALE = 0.45

# INDIE CROSS Abyssal Palette (crisp pixel UI)
COLOR_BG = (7, 8, 15, 190)
COLOR_FULL_SHADE = (5, 6, 12, 185)
COLOR_FULL_PANEL = (7, 8, 15, 240)
COLOR_BORDER = (150, 165, 198)
COLOR_CYAN = (0, 216, 255)
COLOR_CRIMSON = (230, 46, 77)
COLOR_SOLID = (84, 100, 138)
COLOR_SOLID_TOP = (122, 144, 190)
COLOR_PLATFORM = (80, 220, 235)
COLOR_LIFT = (255, 174, 66)
COLOR_TORCH = (255, 168, 64)
COLOR_TORCH_OFF = (112, 82, 62)
COLOR_SLOPE = (84, 100, 138)
COLOR_PORTAL = (235, 70, 220)
COLOR_PORTAL_WAYGATE = (235, 52, 78)
COLOR_PORTAL_RETURN = (0, 216, 255)
COLOR_PORTAL_VERGIL = (165, 118, 255)
COLOR_PORTAL_SEWER = (108, 255, 68)
COLOR_CP_ACTIVE = (255, 230, 108)
COLOR_CP_IDLE = (176, 226, 255)
COLOR_VIEW = (215, 225, 240)
COLOR_PLAYER = (255, 225, 60)
COLOR_PLAYER_RING = (255, 255, 255)
COLOR_LABEL = (214, 224, 244)
COLOR_DIM = (138, 150, 176)

# Human-friendly titles for each map / sub-area
MAP_TITLES = {
    "main_world": "INDIE CROSS  -  CASTLE WORLD",
    "basement": "UNDERGROUND SEWER",
    "tutorial": "TUTORIAL GROUNDS",
    "vestibule": "SANCTUM VESTIBULE",
    "mohg_arena": "MOHG, LORD OF BLOOD  -  ARENA",
    "vergil_arena": "VERGIL  -  DIMENSIONAL RIFT",
}

# World-space region tags for main_world.tmx (only drawn on enlarged map)
MAIN_WORLD_LABELS = (
    ("1F OUTPOST", 820, 2420, False),
    ("JUDGEMENT HALL", 2950, 2420, False),
    ("SEWER", 4380, 2460, False),
    ("2F LIBRARY", 2850, 1640, False),
    ("3F RUINS", 2850, 960, False),
    ("4F THRONE HALL", 3350, 230, False),
    ("THRONE ROOM", 528, 230, True),  # hidden when Throne Room is still sealed
)


def _clamp_byte(val):
    return max(0, min(255, int(round(val))))


def _portal_color_from_props(props=None, style=None):
    st = str(style or "").lower()
    if st == "waygate":
        return COLOR_PORTAL_WAYGATE
    if st in ("sewer_return", "vergil_return"):
        return COLOR_PORTAL_RETURN
    if st == "vergil_rift":
        return COLOR_PORTAL_VERGIL
    if st == "hole":
        return COLOR_PORTAL_SEWER
    if isinstance(props, dict):
        if str(props.get("waygate", "")).lower() in ("true", "1", "yes"):
            return COLOR_PORTAL_WAYGATE
        if str(props.get("sewer_return", "")).lower() in ("true", "1", "yes"):
            return COLOR_PORTAL_RETURN
        if str(props.get("vergil_rift", "")).lower() in ("true", "1", "yes"):
            return COLOR_PORTAL_VERGIL
        if str(props.get("vergil_return", "")).lower() in ("true", "1", "yes"):
            return COLOR_PORTAL_RETURN
        if str(props.get("hole", "")).lower() in ("true", "1", "yes"):
            return COLOR_PORTAL_SEWER
    return COLOR_PORTAL


class Minimap:
    """
    INDIE CROSS Minimap & Centered Enlarged Full Map View ([M] toggle):
      - Pre-bakes two cached terrain Surfaces per map switch (zero per-frame TMX loops).
      - Shares a single basement fog-of-war exploration Surface across corner & enlarged views.
      - Drawn in Pass 3 (HUD layer) strictly above sewer darkness.
      - Safely clamps all player/marker/view coordinates inside bounds (including boss arenas).
    """

    def __init__(self):
        self.visible = True
        self.enlarged = False
        self._map_ref = None
        self._map_base = ""
        self._terrain = None
        self._scale = 1.0
        self._full_terrain = None
        self._full_scale = 1.0
        self._full_screen_size = (WIDTH, HEIGHT)
        self._fog = None
        self._fogs = {}  # abs_map_path -> fog surface (survives reloads of the same map)
        self._name_surf = None
        self._title_surf = None
        self._font = get_pixel_font(MINIMAP_LABEL_FONT_SIZE)
        self._title_font = get_pixel_font(22)
        self._tag_font = get_pixel_font(12)
        self._legend_font = get_pixel_font(13)
        self._bg = pygame.Surface((MINIMAP_W, MINIMAP_H), pygame.SRCALPHA)
        self._bg.fill(COLOR_BG)
        self._full_shade = None
        self._full_panel = None
        self._full_panel_size = (0, 0)
        self._elapsed = 0.0

    def toggle(self):
        """Toggle between corner minimap and centered enlarged map view."""
        return self.toggle_enlarged()

    def toggle_enlarged(self):
        self.enlarged = not self.enlarged
        return self.enlarged

    def close_enlarged(self):
        self.enlarged = False

    def reset_fog(self):
        """Clear exploration fog on New Game / Slot Load."""
        self._fogs.clear()
        self._fog = None
        self._map_ref = None

    def update(self, dt):
        self._elapsed += max(0.0, float(dt))

    # ------------------------------------------------------------------
    def _full_viewport_size(self, screen_w, screen_h):
        box_w = max(360, int(screen_w) - FULLMAP_MARGIN_X * 2)
        box_h = max(240, int(screen_h) - FULLMAP_MARGIN_Y * 2)
        view_w = max(200, box_w - FULLMAP_PAD * 2)
        view_h = max(140, box_h - FULLMAP_HEADER_H - FULLMAP_FOOTER_H - FULLMAP_PAD)
        return box_w, box_h, view_w, view_h

    @staticmethod
    def _bake_terrain(game_map, scale, moving_ids, draw_top_highlight=False):
        mw = max(1, int(getattr(game_map, "width", 1)))
        mh = max(1, int(getattr(game_map, "height", 1)))
        tw = max(1, math.ceil(mw * scale))
        th = max(1, math.ceil(mh * scale))
        terrain = pygame.Surface((tw, th), pygame.SRCALPHA)

        def scaled(r):
            rx = max(0, min(tw - 1, int(r.x * scale)))
            ry = max(0, min(th - 1, int(r.y * scale)))
            rw = max(1, min(tw - rx, round(r.w * scale)))
            rh = max(1, min(th - ry, round(r.h * scale)))
            return pygame.Rect(rx, ry, rw, rh)

        for r in getattr(game_map, "collisions", []):
            sr = scaled(r)
            terrain.fill(COLOR_SOLID, sr)
            if draw_top_highlight and sr.height >= 2:
                pygame.draw.line(terrain, COLOR_SOLID_TOP, sr.topleft, (sr.right - 1, sr.top), 1)

        for poly in getattr(game_map, "polygons", []):
            pts = [
                (max(0, min(tw - 1, int(x * scale))), max(0, min(th - 1, int(y * scale))))
                for x, y in poly
            ]
            if len(pts) >= 3:
                pygame.draw.polygon(terrain, COLOR_SLOPE, pts)

        for r in getattr(game_map, "platforms", []):
            if id(r) in moving_ids:
                continue
            sr = scaled(r)
            pygame.draw.line(terrain, COLOR_PLATFORM, sr.topleft, (sr.right - 1, sr.top), 1)

        for portal in getattr(game_map, "portals", []):
            if not isinstance(portal, dict):
                continue
            pr = portal.get("rect")
            if pr is None:
                continue
            sr = scaled(pygame.Rect(pr))
            sr.w = max(3, sr.w)
            sr.h = max(3, sr.h)
            col = _portal_color_from_props(portal.get("properties"))
            terrain.fill(col, sr)

        return terrain

    def _rebuild(self, game_map, lifts=(), crumbles=(), screen_size=(WIDTH, HEIGHT)):
        """Pre-bake both corner and enlarged terrain Surfaces ONLY on map switch."""
        self._map_ref = game_map
        self._full_screen_size = (int(screen_size[0]), int(screen_size[1]))
        mw = max(1, int(getattr(game_map, "width", 1)))
        mh = max(1, int(getattr(game_map, "height", 1)))

        moving = {id(o.rect) for o in list(lifts) + list(crumbles) if hasattr(o, "rect")}

        # 1. Corner minimap pre-bake
        fit = min(MINIMAP_W / mw, MINIMAP_H / mh)
        self._scale = min(fit, MINIMAP_MAX_FIT_SCALE) if fit >= MINIMAP_SCROLL_SCALE else MINIMAP_SCROLL_SCALE
        self._terrain = self._bake_terrain(game_map, self._scale, moving, draw_top_highlight=False)

        # 2. Enlarged centered full map pre-bake
        _, _, view_w, view_h = self._full_viewport_size(*self._full_screen_size)
        self._full_scale = min(view_w / mw, view_h / mh, FULLMAP_MAX_SCALE)
        self._full_terrain = self._bake_terrain(
            game_map, self._full_scale, moving, draw_top_highlight=True
        )

        path = str(getattr(game_map, "map_path", "") or "")
        base = os.path.splitext(os.path.basename(path))[0]
        self._map_base = base.lower()
        self._name_surf = self._font.render(base.upper(), False, COLOR_LABEL)
        title_str = MAP_TITLES.get(self._map_base, base.upper().replace("_", " "))
        self._title_surf = self._title_font.render(title_str, False, (240, 248, 255))

        # Fog of war in underground sewer (basement)
        self._fog = None
        if "basement" in self._map_base:
            key = os.path.normcase(os.path.abspath(path))
            tw, th = self._terrain.get_size()
            fog = self._fogs.get(key)
            if fog is None or fog.get_size() != (tw, th):
                fog = pygame.Surface((tw, th), pygame.SRCALPHA)
                fog.fill((0, 0, 0, 255))
                self._fogs[key] = fog
            self._fog = fog

    def _reveal_fog(self, player):
        if self._fog is None or player is None:
            return
        prect = getattr(player, "collision_rect", None) or player.rect
        s = self._scale
        tw, th = self._fog.get_size()
        px = max(0, min(tw - 1, int(prect.centerx * s)))
        py = max(0, min(th - 1, int(prect.centery * s)))
        pygame.draw.circle(
            self._fog,
            (0, 0, 0, 0),
            (px, py),
            max(2, int(MINIMAP_FOG_REVEAL_RADIUS * s)),
        )

    def _draw_dynamic_markers(
        self,
        screen,
        ox,
        oy,
        tw,
        th,
        s,
        player,
        camera_x,
        camera_y,
        lifts=(),
        crumbles=(),
        torches=(),
        hidden=(),
        checkpoints=(),
        active_checkpoint=None,
        triggers=(),
        enlarged=False,
    ):
        def cx_clamp(wx):
            return ox + max(0, min(tw - 1, int(wx * s)))

        def cy_clamp(wy):
            return oy + max(0, min(th - 1, int(wy * s)))

        # Moving lifts
        for lift in lifts:
            r = lift.rect
            x = cx_clamp(r.x)
            y = cy_clamp(r.y)
            w = max(2, round(r.w * s))
            pygame.draw.line(screen, COLOR_LIFT, (x, y), (min(ox + tw - 1, x + w - 1), y), 2 if enlarged else 2)

        # Crumble platforms & active light bridges
        for c in crumbles:
            if getattr(c, "state", "") == "broken":
                continue
            r = c.rect
            x = cx_clamp(r.x)
            y = cy_clamp(r.y)
            w = max(1, round(r.w * s))
            pygame.draw.line(screen, COLOR_PLATFORM, (x, y), (min(ox + tw - 1, x + w - 1), y), 2 if enlarged else 1)

        # Wall torches
        for t in torches:
            col = COLOR_TORCH if getattr(t, "lit", False) else COLOR_TORCH_OFF
            x = cx_clamp(t.rect.centerx)
            y = cy_clamp(t.rect.centery)
            rad = 2 if enlarged else 1
            pygame.draw.rect(screen, col, (x - rad, y - rad, rad * 2 + 1, rad * 2 + 1))

        # Checkpoints
        if checkpoints:
            cp_rad = 4 if enlarged else 2
            for cp in checkpoints:
                if getattr(cp, "hidden", False):
                    continue
                x = cx_clamp(cp.rect.centerx)
                y = cy_clamp(cp.rect.centery)
                is_act = cp is active_checkpoint
                col = COLOR_CP_ACTIVE if is_act else COLOR_CP_IDLE
                pts = [(x, y - cp_rad), (x + cp_rad, y), (x, y + cp_rad), (x - cp_rad, y)]
                pygame.draw.polygon(screen, col, pts)
                if enlarged:
                    pygame.draw.polygon(screen, (10, 12, 22), pts, 1)

        # Live portals / triggers (highlight Waygate, Return 1F, Vergil Rift, Sewer Hole, Arena exits)
        if triggers:
            for trig in triggers:
                if getattr(trig, "hidden", False):
                    continue
                tr = getattr(trig, "rect", None)
                if tr is None or tr.width <= 0 or tr.height <= 0:
                    continue
                style = getattr(trig, "portal_style", "default")
                if getattr(trig, "is_hole", False):
                    style = "hole"
                col = _portal_color_from_props(style=style)
                x = cx_clamp(tr.x)
                y = cy_clamp(tr.y)
                pw = max(4 if enlarged else 3, round(tr.w * s))
                ph = max(6 if enlarged else 3, round(tr.h * s))
                pr = pygame.Rect(x, y, min(pw, max(1, ox + tw - x)), min(ph, max(1, oy + th - y)))
                pygame.draw.rect(screen, col, pr)
                if enlarged:
                    pygame.draw.rect(screen, (255, 255, 255), pr, 1)

        # Sealed / undiscovered hidden rooms (e.g. locked 4F Throne Room)
        for h in hidden:
            hr = pygame.Rect(
                ox + max(0, int(h.x * s)),
                oy + max(0, int(h.y * s)),
                max(1, math.ceil(h.w * s)),
                max(1, math.ceil(h.h * s)),
            ).clip(pygame.Rect(ox, oy, tw, th))
            if hr.width > 0 and hr.height > 0:
                screen.fill((7, 8, 15), hr)
                if enlarged:
                    pygame.draw.rect(screen, (74, 48, 66), hr, 1)

        # Basement fog-of-war (shared surface, NEAREST scaled for enlarged view)
        if self._fog is not None:
            if enlarged and self._fog.get_size() != (tw, th):
                scaled_fog = pygame.transform.scale(self._fog, (tw, th))
                screen.blit(scaled_fog, (ox, oy))
            else:
                screen.blit(self._fog, (ox, oy))

        # Current camera view rectangle (clamped inside map surface)
        view = pygame.Rect(
            ox + int(camera_x * s),
            oy + int(camera_y * s),
            max(2, int(WIDTH * s)),
            max(2, int(screen.get_height() * s)),
        ).clip(pygame.Rect(ox, oy, tw, th))
        if view.width > 1 and view.height > 1:
            pygame.draw.rect(screen, COLOR_VIEW, view, 1)

        # Player marker (strictly clamped inside map bounds so boss arenas / edges never OOB)
        if player is not None:
            prect = getattr(player, "collision_rect", None) or player.rect
            dot_x = cx_clamp(prect.centerx)
            dot_y = cy_clamp(prect.centery)
            blink = (pygame.time.get_ticks() // 320) % 2 == 0
            if enlarged:
                if blink:
                    pygame.draw.circle(screen, COLOR_PLAYER_RING, (dot_x, dot_y), 8, 1)
                pygame.draw.circle(screen, COLOR_PLAYER, (dot_x, dot_y), 4)
                # Crisp directional arrow showing player facing
                fdir = 1 if getattr(player, "facing_dir", 1) >= 0 else -1
                tip = (max(ox, min(ox + tw - 1, dot_x + fdir * 9)), dot_y)
                a1 = (max(ox, min(ox + tw - 1, dot_x + fdir * 4)), max(oy, min(oy + th - 1, dot_y - 3)))
                a2 = (max(ox, min(ox + tw - 1, dot_x + fdir * 4)), max(oy, min(oy + th - 1, dot_y + 3)))
                pygame.draw.polygon(screen, COLOR_PLAYER_RING, (tip, a1, a2))
            else:
                if blink:
                    pygame.draw.circle(screen, COLOR_PLAYER_RING, (dot_x, dot_y), 5, 1)
                pygame.draw.circle(screen, COLOR_PLAYER, (dot_x, dot_y), 3)

    # ------------------------------------------------------------------
    def draw(
        self,
        screen,
        game_map,
        player,
        camera_x,
        camera_y,
        lifts=(),
        crumbles=(),
        torches=(),
        hidden=(),
        checkpoints=(),
        active_checkpoint=None,
        triggers=(),
    ):
        """Draw the compact top-right corner minimap."""
        if not self.visible or game_map is None:
            return
        scr_size = screen.get_size()
        if game_map is not self._map_ref or scr_size != self._full_screen_size:
            self._rebuild(game_map, lifts, crumbles, screen_size=scr_size)

        self._reveal_fog(player)

        s = self._scale
        prect = getattr(player, "collision_rect", None) or player.rect
        px, py = prect.centerx * s, prect.centery * s

        frame = pygame.Rect(
            scr_size[0] - MINIMAP_MARGIN - MINIMAP_W,
            MINIMAP_MARGIN,
            MINIMAP_W,
            MINIMAP_H,
        )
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
        self._draw_dynamic_markers(
            screen,
            ox,
            oy,
            tw,
            th,
            s,
            player,
            camera_x,
            camera_y,
            lifts=lifts,
            crumbles=crumbles,
            torches=torches,
            hidden=hidden,
            checkpoints=checkpoints,
            active_checkpoint=active_checkpoint,
            triggers=triggers,
            enlarged=False,
        )
        screen.set_clip(old_clip)

        pygame.draw.rect(screen, COLOR_BORDER, frame, 1)
        if self._name_surf is not None:
            screen.blit(
                self._name_surf,
                (frame.right - self._name_surf.get_width(), frame.bottom + 4),
            )

    # ------------------------------------------------------------------
    def draw_enlarged(
        self,
        screen,
        game_map,
        player,
        camera_x,
        camera_y,
        lifts=(),
        crumbles=(),
        torches=(),
        hidden=(),
        checkpoints=(),
        active_checkpoint=None,
        triggers=(),
    ):
        """Draw the centered full-map overlay when toggled with [M]."""
        if not self.enlarged or game_map is None:
            return
        scr_w, scr_h = screen.get_size()
        if game_map is not self._map_ref or (scr_w, scr_h) != self._full_screen_size:
            self._rebuild(game_map, lifts, crumbles, screen_size=(scr_w, scr_h))

        self._reveal_fog(player)

        # Full-screen translucent abyssal backdrop
        if self._full_shade is None or self._full_shade.get_size() != (scr_w, scr_h):
            self._full_shade = pygame.Surface((scr_w, scr_h), pygame.SRCALPHA)
            self._full_shade.fill((
                COLOR_FULL_SHADE[0],
                COLOR_FULL_SHADE[1],
                COLOR_FULL_SHADE[2],
                _clamp_byte(COLOR_FULL_SHADE[3]),
            ))
        screen.blit(self._full_shade, (0, 0))

        box_w, box_h, view_w, view_h = self._full_viewport_size(scr_w, scr_h)
        panel_rect = pygame.Rect((scr_w - box_w) // 2, (scr_h - box_h) // 2, box_w, box_h)

        if self._full_panel is None or self._full_panel_size != (box_w, box_h):
            self._full_panel = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            self._full_panel.fill((
                COLOR_FULL_PANEL[0],
                COLOR_FULL_PANEL[1],
                COLOR_FULL_PANEL[2],
                _clamp_byte(COLOR_FULL_PANEL[3]),
            ))
            self._full_panel_size = (box_w, box_h)
        screen.blit(self._full_panel, panel_rect.topleft)

        # Crisp INDIE CROSS dual-accent frame
        pygame.draw.rect(screen, COLOR_CYAN, panel_rect, 2, border_radius=4)
        pygame.draw.line(
            screen,
            COLOR_CRIMSON,
            (panel_rect.x + 20, panel_rect.y + 6),
            (panel_rect.right - 20, panel_rect.y + 6),
            1,
        )
        pygame.draw.line(
            screen,
            (46, 56, 82),
            (panel_rect.x + 16, panel_rect.y + FULLMAP_HEADER_H),
            (panel_rect.right - 16, panel_rect.y + FULLMAP_HEADER_H),
            1,
        )
        pygame.draw.line(
            screen,
            (46, 56, 82),
            (panel_rect.x + 16, panel_rect.bottom - FULLMAP_FOOTER_H),
            (panel_rect.right - 16, panel_rect.bottom - FULLMAP_FOOTER_H),
            1,
        )

        # Header title
        if self._title_surf is not None:
            screen.blit(
                self._title_surf,
                self._title_surf.get_rect(center=(panel_rect.centerx, panel_rect.y + 25)),
            )

        # Inner map viewport (centered cleanly inside safe region)
        viewport = pygame.Rect(
            panel_rect.x + FULLMAP_PAD,
            panel_rect.y + FULLMAP_HEADER_H + 8,
            view_w,
            view_h,
        )
        pygame.draw.rect(screen, (11, 13, 24), viewport)

        tw, th = self._full_terrain.get_size()
        ox = viewport.x + (viewport.width - tw) // 2
        oy = viewport.y + (viewport.height - th) // 2
        s = self._full_scale

        old_clip = screen.get_clip()
        screen.set_clip(viewport)
        screen.blit(self._full_terrain, (ox, oy))
        self._draw_dynamic_markers(
            screen,
            ox,
            oy,
            tw,
            th,
            s,
            player,
            camera_x,
            camera_y,
            lifts=lifts,
            crumbles=crumbles,
            torches=torches,
            hidden=hidden,
            checkpoints=checkpoints,
            active_checkpoint=active_checkpoint,
            triggers=triggers,
            enlarged=True,
        )

        # Region tags for main_world.tmx (skipped if masked by sealed hidden rect)
        if self._map_base == "main_world":
            has_hidden = bool(hidden)
            for lbl, wx, wy, hide_when_sealed in MAIN_WORLD_LABELS:
                if hide_when_sealed and has_hidden:
                    continue
                lx = ox + int(wx * s)
                ly = oy + int(wy * s)
                surf = self._tag_font.render(lbl, False, (200, 218, 242))
                r = surf.get_rect(center=(lx, ly))
                r.clamp_ip(viewport.inflate(-8, -8))
                pill = r.inflate(8, 4)
                pill_bg = pygame.Surface(pill.size, pygame.SRCALPHA)
                pill_bg.fill((7, 8, 15, 175))
                screen.blit(pill_bg, pill.topleft)
                screen.blit(surf, r.topleft)

        screen.set_clip(old_clip)
        pygame.draw.rect(screen, (64, 78, 108), viewport, 1)

        # Footer legend (left) & close hint (right)
        fy = panel_rect.bottom - FULLMAP_FOOTER_H // 2
        lx = panel_rect.x + 22
        for col, text in (
            (COLOR_PLAYER, "YOU"),
            (COLOR_CP_ACTIVE, "CHECKPOINT"),
            (COLOR_PORTAL_RETURN, "PORTAL"),
            (COLOR_PORTAL_WAYGATE, "WAYGATE"),
            (COLOR_LIFT, "LIFT"),
        ):
            pygame.draw.rect(screen, col, (lx, fy - 4, 8, 8))
            t_s = self._legend_font.render(text, False, COLOR_DIM)
            screen.blit(t_s, (lx + 12, fy - t_s.get_height() // 2))
            lx += 12 + t_s.get_width() + 18

        close_s = self._legend_font.render("[M / ESC] CLOSE", False, COLOR_CYAN)
        screen.blit(
            close_s,
            close_s.get_rect(midright=(panel_rect.right - 22, fy)),
        )
