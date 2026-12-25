import os
import xml.etree.ElementTree as ET
import pygame
import pytmx
import pytmx.util_pygame
from collision import CollisionSystem

_MAP_TILE_CACHE = {}


def _load_tmx_safe(map_path):
    try:
        return pytmx.load_pygame(map_path, allow_duplicate_names=True)
    except AttributeError:
        # Handle TMX files containing an empty <imagelayer> without an <image> child
        root = ET.parse(map_path).getroot()
        for child in list(root):
            if child.tag == "imagelayer" and child.find("image") is None:
                root.remove(child)
        tmx = pytmx.TiledMap(
            image_loader=pytmx.util_pygame.pygame_image_loader,
            allow_duplicate_names=True,
        )
        tmx.filename = map_path
        tmx.parse_xml(root)
        return tmx


def _load_cached_tile(path):
    if path in _MAP_TILE_CACHE:
        return _MAP_TILE_CACHE[path]
    surf = None
    if os.path.exists(path):
        try:
            surf = pygame.image.load(path).convert_alpha()
        except Exception:
            surf = None
    _MAP_TILE_CACHE[path] = surf
    return surf


class GameMap:
    def __init__(self, map_path):
        self.map_path = map_path
        self.tmx_data = _load_tmx_safe(map_path)
        lower_path = map_path.lower()
        self.is_golden_hall = ("main_world" in lower_path) or ("sans_arena" in lower_path)
        self.is_tutorial_map = "tutorial" in lower_path
        self.is_vestibule_map = "vestibule" in lower_path
        self.gold_floor_tile = (
            _load_cached_tile(os.path.join("assets", "tiles", "gold_hall_floor.png"))
            if (self.is_golden_hall or self.is_vestibule_map)
            else None
        )
        self.gold_platform_tile = (
            _load_cached_tile(os.path.join("assets", "tiles", "gold_hall_platform.png"))
            if (self.is_golden_hall or self.is_vestibule_map)
            else None
        )
        self.tutorial_floor_tile = (
            _load_cached_tile(os.path.join("assets", "tiles", "tutorial_floor.png"))
            if (self.is_tutorial_map or self.is_vestibule_map)
            else None
        )
        self._bg_dim_surf = None

        # Map dimensions
        self.tile_width = self.tmx_data.tilewidth
        self.tile_height = self.tmx_data.tileheight
        self.width = self.tmx_data.width * self.tile_width
        self.height = self.tmx_data.height * self.tile_height

        # Separated collision geometry:
        # - self.collisions: Solid walls & floors (block all 4 directions, non-droppable)
        # - self.platforms: One-Way / Drop-Through elevated platforms (pass-through from below/sides, S+Space drop)
        # - self.polygons: SAT slope polygons + precomputed AABB bounding boxes
        self.collisions = []
        self.collision_rects = self.collisions
        self.platforms = []
        self.visible_platforms = []
        self.polygons = []
        self.polygon_bboxes = []
        self.portals = []
        self.npcs_data = []

        self.collision_system = CollisionSystem(self)
        self.show_collision_debug = True

        # Find Collisions object group (case-insensitive) and scan object groups for portals
        collision_layer = None
        for layer in self.tmx_data.layers:
            if not isinstance(layer, pytmx.TiledObjectGroup):
                continue
            layer_name = (getattr(layer, "name", "") or "").strip().lower()
            if layer_name == "collisions":
                collision_layer = layer
            elif layer_name == "npcs":
                for obj in layer:
                    npc_data = self._extract_npc_data(obj)
                    if npc_data is not None:
                        self.npcs_data.append(npc_data)
            elif layer_name != "checkpoints":
                for obj in layer:
                    portal_data = self._extract_portal_data(obj)
                    if portal_data is not None:
                        self.portals.append(portal_data)

        if collision_layer is not None:
            for obj in collision_layer:
                if getattr(obj, "name", "") == "starting point":
                    continue

                portal_data = self._extract_portal_data(obj)
                if portal_data is not None:
                    self.portals.append(portal_data)
                    continue

                props = getattr(obj, "properties", {}) or {}

                points = getattr(obj, "points", None)
                if points:
                    first_pt_x, first_pt_y = points[0]
                    is_absolute = (
                        abs(first_pt_x - obj.x) < 2 and abs(first_pt_y - obj.y) < 2
                    )
                    if is_absolute:
                        polygon = [(round(pt[0]), round(pt[1])) for pt in points]
                    else:
                        polygon = [
                            (round(obj.x + pt[0]), round(obj.y + pt[1]))
                            for pt in points
                        ]
                    if len(polygon) >= 3:
                        self.polygons.append(polygon)
                        xs = [p[0] for p in polygon]
                        ys = [p[1] for p in polygon]
                        min_x, max_x = min(xs), max(xs)
                        min_y, max_y = min(ys), max(ys)
                        self.polygon_bboxes.append(
                            pygame.Rect(
                                min_x,
                                min_y,
                                max(1, max_x - min_x),
                                max(1, max_y - min_y),
                            )
                        )
                else:
                    if getattr(obj, "width", 0) <= 0 or getattr(obj, "height", 0) <= 0:
                        continue
                    rect = pygame.Rect(
                        round(obj.x),
                        round(obj.y),
                        round(obj.width),
                        round(obj.height),
                    )
                    is_one_way = str(props.get("one_way", "")).lower() in (
                        "true",
                        "1",
                        "yes",
                    ) or bool(props.get("one_way", False))
                    if is_one_way:
                        self.platforms.append(rect)
                        invisible_art = str(props.get("invisible_art", "")).lower() in (
                            "true",
                            "1",
                            "yes",
                        ) or bool(props.get("invisible_art", False))
                        if not invisible_art:
                            self.visible_platforms.append(rect)
                    else:
                        self.collisions.append(rect)

    @staticmethod
    def _extract_npc_data(obj):
        """
        Parse a Tiled object on the 'npcs' layer:
        - name: object name
        - dialogue: lines separated by '|'
        - sprite / portrait: optional image paths
        - type: 'talk' (default) or 'shop'
        Point objects (no size) become a 40x64 NPC standing on that point.
        """
        props = getattr(obj, "properties", {}) or {}
        name = (getattr(obj, "name", None) or props.get("name") or "NPC").strip()
        raw_dialogue = str(props.get("dialogue", "") or "")
        lines = [ln.strip() for ln in raw_dialogue.split("|") if ln.strip()]
        if not lines:
            print(f"[Map System] WARNING: NPC '{name}' has no 'dialogue' property.")
            lines = ["..."]

        w = round(getattr(obj, "width", 0) or 0)
        h = round(getattr(obj, "height", 0) or 0)
        if w <= 0 or h <= 0:
            rect = pygame.Rect(0, 0, 40, 64)
            rect.midbottom = (round(obj.x), round(obj.y))
        else:
            rect = pygame.Rect(round(obj.x), round(obj.y), w, h)

        npc_type = str(
            props.get("type") or getattr(obj, "type", None) or "talk"
        ).strip().lower()
        return {
            "name": name,
            "rect": rect,
            "lines": lines,
            "sprite": props.get("sprite") or None,
            "portrait": props.get("portrait") or None,
            "type": npc_type if npc_type in ("talk", "shop") else "talk",
        }

    @staticmethod
    def _extract_portal_data(obj):
        """Parse a Tiled object into portal metadata if it defines a target map."""
        props = getattr(obj, "properties", {}) or {}
        target_map = (
            props.get("target")
            or props.get("target_map")
            or props.get("target map")
        )
        if not target_map:
            return None

        raw_sx = props.get("spawn_x")
        if raw_sx is None:
            raw_sx = props.get("spawn x")
        raw_sy = props.get("spawn_y")
        if raw_sy is None:
            raw_sy = props.get("spawn y")
        obj_name = getattr(obj, "name", None) or props.get("name") or ""
        # 沒設 spawn_x / spawn_y 時：x 用目標地圖預設出生點 140，
        # y 留 None，由 Game.handle_map_switch 以 get_floor_y_at(x) 取地面高度。
        if raw_sx is None or raw_sy is None:
            print(
                f"[Map System] WARNING: portal '{obj_name or getattr(obj, 'id', '?')}' -> "
                f"{target_map} is missing spawn_x/spawn_y; using default "
                f"(x=140, y=floor). Please add these properties in Tiled."
            )
        spawn_x = 140.0 if raw_sx is None else float(raw_sx)
        spawn_y = None if raw_sy is None else float(raw_sy)
        return {
            "id": getattr(obj, "id", None),
            "name": str(obj_name).strip(),
            "rect": pygame.Rect(
                round(obj.x),
                round(obj.y),
                round(obj.width),
                round(obj.height),
            ),
            "target_map": str(target_map),
            "spawn_x": spawn_x,
            "spawn_y": spawn_y,
            "properties": props,
        }

    def draw(self, screen, camera_x=0, camera_y=0):
        sw = screen.get_width()
        sh = screen.get_height()

        # 1. Draw Tiled Image Layers & Tile Layers (with viewport culling)
        for layer in self.tmx_data.visible_layers:
            if isinstance(layer, pytmx.TiledImageLayer):
                if layer.image:
                    img_x = getattr(layer, "offsetx", getattr(layer, "x", 0)) or 0
                    img_y = getattr(layer, "offsety", getattr(layer, "y", 0)) or 0
                    screen_x = img_x - camera_x
                    screen_y = img_y - camera_y
                    if (
                        screen_x + layer.image.get_width() < 0
                        or screen_x > sw
                        or screen_y + layer.image.get_height() < 0
                        or screen_y > sh
                    ):
                        continue
                    screen.blit(layer.image, (screen_x, screen_y))

            elif isinstance(layer, pytmx.TiledTileLayer):
                for x, y, image in layer.tiles():
                    if image is None:
                        continue
                    screen_x = x * self.tile_width - camera_x
                    screen_y = y * self.tile_height - camera_y
                    if (
                        screen_x + self.tile_width < 0
                        or screen_x > sw
                        or screen_y + self.tile_height < 0
                        or screen_y > sh
                    ):
                        continue
                    screen.blit(image, (screen_x, screen_y))

        # 1b. In Golden Hall & Tutorial stages, render solid floor/step slabs directly from
        # self.collisions so visual top edges match physics col_rect.top with exact 0-pixel accuracy!
        if self.is_tutorial_map:
            if self._bg_dim_surf is None or self._bg_dim_surf.get_size() != (sw, sh):
                self._bg_dim_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
                self._bg_dim_surf.fill((12, 16, 28, 72))
            screen.blit(self._bg_dim_surf, (0, 0))

            for col_rect in self.collisions:
                # Render all walkable floor slabs, steps & low tunnel ceilings (skip vertical walls / narrow gates)
                if col_rect.width < 80 or col_rect.top < 360:
                    continue
                sr = col_rect.move(-camera_x, -camera_y)
                if sr.right < 0 or sr.left > sw or sr.bottom < 0 or sr.top > sh:
                    continue
                if self.tutorial_floor_tile is not None:
                    tw = self.tutorial_floor_tile.get_width()
                    th = self.tutorial_floor_tile.get_height()
                    clip_prev = screen.get_clip()
                    screen.set_clip(sr.clip(screen.get_rect()))
                    # World-aligned tile phase so bricks never swim when scrolling camera
                    world_start_x = col_rect.left - (col_rect.left % tw)
                    for ty in range(sr.top, sr.bottom, th):
                        for wx in range(world_start_x, col_rect.right, tw):
                            screen.blit(self.tutorial_floor_tile, (wx - camera_x, ty))
                    screen.set_clip(clip_prev)
                    # Crisp 0-pixel-aligned top surface highlight & dark stone cliff edges
                    pygame.draw.line(screen, (110, 215, 250), (sr.left, sr.top), (sr.right, sr.top), 2)
                    pygame.draw.rect(screen, (20, 22, 34), sr, 2)
                else:
                    pygame.draw.rect(screen, (54, 58, 74), sr)
                    pygame.draw.rect(screen, (100, 200, 240), (sr.x, sr.y, sr.width, 4))

        elif self.is_vestibule_map:
            # Transitional Sanctum Vestibule stone floor: dark crypt slate warming toward muted amber-gold
            for col_rect in self.collisions:
                if col_rect.width < 120 or col_rect.top < 420:
                    continue
                sr = col_rect.move(-camera_x, -camera_y)
                if sr.right < 0 or sr.left > sw or sr.bottom < 0 or sr.top > sh:
                    continue
                tile_surf = self.tutorial_floor_tile or self.gold_floor_tile
                if tile_surf is not None:
                    tw = tile_surf.get_width()
                    th = tile_surf.get_height()
                    clip_prev = screen.get_clip()
                    screen.set_clip(sr.clip(screen.get_rect()))
                    vis_left_world = max(sr.left, 0) + camera_x
                    vis_right_world = min(sr.right, sw) + camera_x
                    start_wx = col_rect.left + ((vis_left_world - col_rect.left) // tw) * tw
                    for ty in range(sr.top, min(sr.bottom, sh), th):
                        for wx in range(start_wx, vis_right_world, tw):
                            screen.blit(tile_surf, (wx - camera_x, ty))
                    # Subtle warm-bronze architectural glaze over dark tutorial stone bricks
                    glaze = pygame.Surface((max(1, sr.width), max(1, sr.height)), pygame.SRCALPHA)
                    glaze.fill((48, 34, 22, 92))
                    screen.blit(glaze, sr.topleft)
                    screen.set_clip(clip_prev)
                    pygame.draw.line(screen, (218, 178, 102), (sr.left, sr.top), (sr.right, sr.top), 2)
                    pygame.draw.line(screen, (30, 22, 18), (sr.left, sr.top + 12), (sr.right, sr.top + 12), 1)
                else:
                    pygame.draw.rect(screen, (52, 46, 56), sr)
                    pygame.draw.rect(screen, (210, 170, 96), (sr.x, sr.y, sr.width, 4))

        elif self.is_golden_hall:
            for col_rect in self.collisions:
                # Render only horizontal floor slabs (skip vertical walls / narrow barrier gates)
                if col_rect.width < 120 or col_rect.top < 420:
                    continue
                sr = col_rect.move(-camera_x, -camera_y)
                if sr.right < 0 or sr.left > sw or sr.bottom < 0 or sr.top > sh:
                    continue
                if self.gold_floor_tile is not None:
                    tw = self.gold_floor_tile.get_width()
                    th = self.gold_floor_tile.get_height()
                    clip_prev = screen.get_clip()
                    screen.set_clip(sr.clip(screen.get_rect()))
                    # 以「世界座標」對齊磚塊，鏡頭移動時花紋會跟著世界捲動；
                    # 並且只畫螢幕看得到的範圍
                    vis_left_world = max(sr.left, 0) + camera_x
                    vis_right_world = min(sr.right, sw) + camera_x
                    start_wx = col_rect.left + ((vis_left_world - col_rect.left) // tw) * tw
                    for ty in range(sr.top, min(sr.bottom, sh), th):
                        for wx in range(start_wx, vis_right_world, tw):
                            screen.blit(self.gold_floor_tile, (wx - camera_x, ty))
                    screen.set_clip(clip_prev)
                    # Crisp warm-gold top trim & subtle pillar-base border
                    pygame.draw.line(screen, (250, 214, 122), (sr.left, sr.top), (sr.right, sr.top), 2)
                    pygame.draw.line(screen, (42, 26, 14), (sr.left, sr.top + 13), (sr.right, sr.top + 13), 1)
                else:
                    pygame.draw.rect(screen, (88, 58, 32), sr)
                    pygame.draw.rect(screen, (230, 185, 95), (sr.x, sr.y, sr.width, 6))

        # 2. Render 3-part pixel-art stone platforms (Golden Marble in main_world / sans_arena, Slate elsewhere)
        
        for plat in self.visible_platforms:
            sr = plat.move(-camera_x, -camera_y)
            if sr.right < 0 or sr.left > sw or sr.bottom < 0 or sr.top > sh:
                continue
            vis_h = 18 if self.is_golden_hall else 16
            body_rect = pygame.Rect(sr.x, sr.y, sr.width, vis_h)
            if self.is_golden_hall and self.gold_platform_tile is not None:
                tw = self.gold_platform_tile.get_width()
                clip_prev = screen.get_clip()
                screen.set_clip(body_rect.clip(screen.get_rect()))
                for tx in range(sr.left, sr.right, tw):
                    screen.blit(self.gold_platform_tile, (tx, sr.top))
                screen.set_clip(clip_prev)
                # Decorative gold end-caps & crisp dark bronze outline
                pygame.draw.rect(screen, (224, 176, 86), (sr.x + 1, sr.y + 1, 8, vis_h - 2))
                pygame.draw.rect(screen, (224, 176, 86), (sr.right - 9, sr.y + 1, 8, vis_h - 2))
                pygame.draw.rect(screen, (38, 24, 14), body_rect, 2)
                continue
            # Base stone body
            pygame.draw.rect(screen, (62, 58, 72), body_rect)
            # Top sandstone/cyan highlight ledge
            pygame.draw.rect(screen, (148, 138, 128), (sr.x + 2, sr.y + 2, sr.width - 4, 4))
            pygame.draw.rect(screen, (95, 190, 235), (sr.x + 2, sr.y, sr.width - 4, 2))
            # Bottom shadow rim
            pygame.draw.rect(screen, (32, 30, 42), (sr.x, sr.y + vis_h - 3, sr.width, 3))
            # Left & Right stone end-caps
            pygame.draw.rect(screen, (84, 78, 94), (sr.x, sr.y + 2, 10, vis_h - 4))
            pygame.draw.rect(
                screen, (84, 78, 94), (sr.right - 10, sr.y + 2, 10, vis_h - 4)
            )
            # Tiled middle brick seams
            for bx in range(sr.x + 16, sr.right - 10, 20):
                pygame.draw.line(
                    screen, (38, 36, 48), (bx, sr.y + 4), (bx, sr.y + vis_h - 3), 2
                )
            # Crisp dark pixel outer border
            pygame.draw.rect(screen, (22, 20, 30), body_rect, 2)

    def move_with_collisions(self, entity_rect, dx, dy, drop_through=False):
        return self.collision_system.move_with_collisions(
            entity_rect, dx, dy, drop_through=drop_through
        )

    @property
    def last_on_one_way(self):
        return self.collision_system.last_on_one_way

    def has_ground_ahead(self, entity_rect, direction, look_ahead=26, drop_depth=56):
        return self.collision_system.has_ground_ahead(
            entity_rect, direction, look_ahead=look_ahead, drop_depth=drop_depth
        )

    def get_camera_offset(self, target_rect, screen_width, screen_height):
        camera_x = target_rect.centerx - screen_width // 2
        camera_y = target_rect.centery - screen_height // 2

        max_camera_x = max(0, self.width - screen_width)
        max_camera_y = max(0, self.height - screen_height)

        camera_x = max(0, min(camera_x, max_camera_x))
        camera_y = max(0, min(camera_y, max_camera_y))
        return camera_x, camera_y

    def draw_collision_debug(self, screen, camera_x=0, camera_y=0):
        if not self.show_collision_debug:
            return

        # Green: Solid Walls & Ground
        for rect in self.collisions:
            screen_rect = rect.move(-camera_x, -camera_y)
            pygame.draw.rect(screen, (0, 255, 0), screen_rect, 1)

        # Cyan-Blue: One-Way / Drop-Through Platforms
        for rect in self.platforms:
            screen_rect = rect.move(-camera_x, -camera_y)
            pygame.draw.rect(screen, (0, 195, 255), screen_rect, 2)

        # Orange: SAT Slope Polygons
        for polygon in self.polygons:
            if len(polygon) < 3:
                continue
            screen_points = [
                (round(x - camera_x), round(y - camera_y)) for x, y in polygon
            ]
            pygame.draw.polygon(screen, (255, 140, 0), screen_points, 2)

        # Magenta: Portals
        for portal in self.portals:
            p_rect = portal["rect"].move(-camera_x, -camera_y)
            pygame.draw.rect(screen, (255, 0, 255), p_rect, 2)

    def check_portal(self, player_rect):
        for portal in self.portals:
            if player_rect.colliderect(portal["rect"]):
                return portal
        return None
