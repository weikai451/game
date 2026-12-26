import os
import xml.etree.ElementTree as ET
import pygame
import pytmx
import pytmx.util_pygame
from collision import CollisionSystem

_MAP_TILE_CACHE = {}


class Lift:
    """
    Vertical moving one-way platform parsed from Tiled `lift=true` objects
    (e.g. Right Lift x=6200 stops=[2704, 2000, 1312, 624], Left Lift x=24 stops=[2000, 1312]).
    Mutates the shared pygame.Rect in-place so GameMap.platforms & visible_platforms stay synced!
    """

    def __init__(self, rect, stops, speed=200.0, wait=1.5):
        self.rect = rect
        self.stops = [float(s) for s in stops]
        self.speed = max(20.0, float(speed))
        self.wait = max(0.2, float(wait))
        self.y = float(rect.top)
        self.idx = 0
        self.direction = 1
        self.wait_timer = self.wait
        self.moving = False

    def update(self, dt):
        if len(self.stops) < 2:
            self.moving = False
            return 0.0
        old_y = self.y
        if self.wait_timer > 0.0:
            self.wait_timer = max(0.0, self.wait_timer - dt)
            self.moving = False
            return 0.0

        target_idx = self.idx + self.direction
        if target_idx < 0 or target_idx >= len(self.stops):
            self.direction *= -1
            target_idx = self.idx + self.direction

        target_y = self.stops[target_idx]
        diff = target_y - self.y
        step = self.speed * dt
        if abs(diff) <= step:
            self.y = target_y
            self.idx = target_idx
            self.wait_timer = self.wait
            self.moving = False
        else:
            self.y += step if diff > 0 else -step
            self.moving = True

        self.rect.top = int(round(self.y))
        return self.y - old_y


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
        self.is_mohg_arena = "mohg_arena" in lower_path
        self.is_vergil_arena = "vergil_arena" in lower_path
        self._mohg_bg_surf = None
        self._vergil_bg_surf = None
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
        self.enemies_data = []
        self.lifts_data = []
        self.chests_data = []
        self.zones_data = []
        self.start_pos = None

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
            elif layer_name == "start":
                for obj in layer:
                    ox = float(getattr(obj, "x", 0.0)) + float(getattr(obj, "width", 0.0)) * 0.5
                    oy = float(getattr(obj, "y", 0.0)) + float(getattr(obj, "height", 0.0))
                    self.start_pos = (ox, oy)
                    break
            elif layer_name == "npcs":
                for obj in layer:
                    npc_data = self._extract_npc_data(obj)
                    if npc_data is not None:
                        self.npcs_data.append(npc_data)
            elif layer_name == "enemies":
                for obj in layer:
                    enemy_data = self._extract_enemy_data(obj)
                    if enemy_data is not None:
                        self.enemies_data.append(enemy_data)
            elif layer_name == "chests":
                for obj in layer:
                    chest_data = self._extract_chest_data(obj)
                    if chest_data is not None:
                        self.chests_data.append(chest_data)
            elif layer_name == "zones":
                for obj in layer:
                    zone_data = self._extract_zone_data(obj)
                    if zone_data is not None:
                        self.zones_data.append(zone_data)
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
                    is_lift = str(props.get("lift", "")).lower() in (
                        "true",
                        "1",
                        "yes",
                    ) or bool(props.get("lift", False))
                    if is_one_way or is_lift:
                        self.platforms.append(rect)
                        if is_lift:
                            raw_stops = str(props.get("lift_stops", "") or "")
                            try:
                                stops = [float(v) for v in raw_stops.split(",") if v.strip()]
                            except ValueError:
                                stops = []
                            if len(stops) >= 2:
                                try:
                                    spd = float(props.get("lift_speed", 200.0))
                                except (TypeError, ValueError):
                                    spd = 200.0
                                try:
                                    wait_s = float(props.get("lift_wait", 1.5))
                                except (TypeError, ValueError):
                                    wait_s = 1.5
                                self.lifts_data.append(
                                    {"rect": rect, "stops": stops, "speed": spd, "wait": wait_s}
                                )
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
    def _extract_enemy_data(obj):
        """
        Parse a Tiled object on the 'enemies' layer (matching GitHub origin/map format):
        - enemy: 'slimer', 'bat', or 'mushroom' (default 'slimer')
        - bat uses center (x + w/2, y + h/2); ground mobs use feet (x + w/2, y + h)
        - patrol_range, is_outpost, ambush
        """
        props = getattr(obj, "properties", {}) or {}
        enemy = str(props.get("enemy") or "slimer").strip().lower()
        w = float(getattr(obj, "width", 0.0) or 0.0)
        h = float(getattr(obj, "height", 0.0) or 0.0)
        ox = float(getattr(obj, "x", 0.0) or 0.0)
        oy = float(getattr(obj, "y", 0.0) or 0.0)
        try:
            patrol_range = float(props.get("patrol_range", 90.0))
        except (TypeError, ValueError):
            patrol_range = 90.0
        raw_outpost = props.get("is_outpost", False)
        is_outpost = (
            raw_outpost
            if isinstance(raw_outpost, bool)
            else str(raw_outpost).strip().lower() in ("true", "1", "yes")
        )
        raw_ambush = props.get("ambush", False)
        ambush = (
            raw_ambush
            if isinstance(raw_ambush, bool)
            else str(raw_ambush).strip().lower() in ("true", "1", "yes")
        )
        y = (oy + h * 0.5) if enemy == "bat" else (oy + h)
        return {
            "id": getattr(obj, "id", None),
            "enemy": enemy,
            "x": ox + w * 0.5,
            "y": y,
            "patrol_range": patrol_range,
            "is_outpost": is_outpost,
            "ambush": ambush,
        }

    @staticmethod
    def _extract_chest_data(obj):
        props = getattr(obj, "properties", {}) or {}
        w = max(16, round(getattr(obj, "width", 32) or 32))
        h = max(16, round(getattr(obj, "height", 32) or 32))
        rect = pygame.Rect(round(getattr(obj, "x", 0) or 0), round(getattr(obj, "y", 0) or 0), w, h)
        try:
            coins = max(0, int(props.get("coins", 15)))
        except (TypeError, ValueError):
            coins = 15
        oid = getattr(obj, "id", None)
        cid = str(props.get("chest_id") or f"chest_{oid}")
        return {
            "id": oid,
            "chest_id": cid,
            "name": str(getattr(obj, "name", "") or "Chest"),
            "rect": rect,
            "coins": coins,
            "item": str(props.get("item", "") or "").strip().lower(),
        }

    @staticmethod
    def _extract_zone_data(obj):
        props = getattr(obj, "properties", {}) or {}
        zkind = str(props.get("zone", "") or "").strip().lower()
        if not zkind:
            return None
        ox = round(getattr(obj, "x", 0) or 0)
        oy = round(getattr(obj, "y", 0) or 0)
        ow = round(getattr(obj, "width", 0) or 0)
        oh = round(getattr(obj, "height", 0) or 0)
        rect = pygame.Rect(ox, oy, max(0, ow), max(0, oh))

        def _fprop(k, default):
            try:
                return float(props.get(k, default))
            except (TypeError, ValueError):
                return float(default)

        def _iprop(k, default):
            try:
                return int(float(props.get(k, default)))
            except (TypeError, ValueError):
                return int(default)

        spawn = None
        if "spawn_x" in props and "spawn_y" in props:
            spawn = (_fprop("spawn_x", 0.0), _fprop("spawn_y", 0.0))

        return {
            "id": getattr(obj, "id", None),
            "name": str(getattr(obj, "name", "") or ""),
            "zone": zkind,
            "rect": rect,
            "damage": _iprop("damage", 10),
            "hits": _iprop("hits", 3),
            "coins": _iprop("coins", 6),
            "crumble_time": _fprop("crumble_time", 0.5),
            "respawn_time": _fprop("respawn_time", 3.0),
            "swing_time": _fprop("swing_time", 2.2),
            "interval": _fprop("interval", 2.0),
            "offset": _fprop("offset", 0.0),
            "style": str(props.get("style", "") or "").strip().lower(),
            "power": _fprop("power", 950.0),
            "radius": _fprop("radius", 160.0),
            "flag": str(props.get("flag", "") or "").strip(),
            "requires": str(props.get("requires", "") or "").strip(),
            "text": str(props.get("text", "") or "").strip(),
            "locked_text": str(props.get("locked_text", "") or "").strip(),
            "spawn": spawn,
        }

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
        npc_id = str(props.get("npc_id", "") or "").strip().lower() or None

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

        def _int_prop(k, default):
            try:
                return max(1, int(props.get(k, default)))
            except (TypeError, ValueError):
                return default

        def _float_prop(k, default):
            try:
                return max(0.5, float(props.get(k, default)))
            except (TypeError, ValueError):
                return default

        return {
            "name": name,
            "npc_id": npc_id,
            "rect": rect,
            "lines": lines,
            "sprite": props.get("sprite") or None,
            "portrait": props.get("portrait") or None,
            "type": npc_type if npc_type in ("talk", "shop") else "talk",
            "frames": _int_prop("frames", 1),
            "rows": _int_prop("rows", 1),
            "row": _int_prop("row", 1),
            "fps": _float_prop("fps", 6.0),
            "faces_left": str(props.get("faces_left", "")).strip().lower() in ("true", "1", "yes"),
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

        # 1a. Procedural pre-baked Crimson Temple / Cocoon of the Empyrean backdrop for Mohg Arena
        if self.is_mohg_arena:
            if self._mohg_bg_surf is None:
                self._mohg_bg_surf = self._build_mohg_arena_surface()
            screen.blit(self._mohg_bg_surf, (-camera_x, -camera_y))
            return

        # 1b. Procedural pre-baked Dimensional Storm / Yamato Rift backdrop for Vergil Arena
        if self.is_vergil_arena:
            if self._vergil_bg_surf is None:
                self._vergil_bg_surf = self._build_vergil_arena_surface()
            screen.blit(self._vergil_bg_surf, (-camera_x, -camera_y))
            return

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
        # Scheme B: 3/4 vertical framing line (player feet at 3/4 screen height for open overhead sightlines)
        camera_y = target_rect.bottom - round(screen_height * 0.75)

        max_camera_x = max(0, self.width - screen_width)
        max_camera_y = max(0, self.height - screen_height)

        camera_x = max(0, min(camera_x, max_camera_x))
        camera_y = max(0, min(camera_y, max_camera_y))
        return camera_x, camera_y

    def _build_mohg_arena_surface(self):
        """
        Pre-baked Cocoon of the Empyrean–inspired pixel temple arena (1600 x 768):
        - Deep violet-black cavern sky + distant gothic colonnade
        - Giant crimson Empyrean Cocoon silhouette suspended above a stepped blood altar
        - Crisp flat dark-stone brick floor aligned at exact y = 656 (zero darkness veil)
        """
        w, h = self.width, self.height
        surf = pygame.Surface((w, h))

        # 1. Deep purple-black night sky gradient (stepped pixel bands)
        bands = [
            (0, 120, (12, 6, 18)),
            (120, 260, (20, 8, 24)),
            (260, 420, (32, 10, 26)),
            (420, 560, (44, 12, 24)),
            (560, 656, (28, 10, 18)),
        ]
        for y0, y1, col in bands:
            pygame.draw.rect(surf, col, (0, y0, w, y1 - y0))

        # Subtle crimson nebula glow behind the central Cocoon
        cocoon_cx, cocoon_cy = w // 2, 345
        glow = pygame.Surface((680, 460), pygame.SRCALPHA)
        for rr, col in (
            (290, (90, 10, 22, 38)),
            (210, (145, 16, 34, 46)),
            (130, (200, 29, 50, 52)),
        ):
            pygame.draw.ellipse(glow, col, (340 - rr, 230 - int(rr * 0.68), rr * 2, int(rr * 1.36)))
        surf.blit(glow, (cocoon_cx - 340, cocoon_cy - 230))

        # 2. Distant ruined gothic arches & tall fluted stone columns
        for px in range(160, w - 100, 180):
            # Arch span between columns
            pygame.draw.arc(surf, (24, 14, 28), (px + 24, 58, 152, 160), 0.0, 3.14159, 6)
            pygame.draw.rect(surf, (22, 14, 26), (px - 22, 40, 44, 616))
            pygame.draw.rect(surf, (38, 22, 36), (px - 18, 40, 10, 616))
            pygame.draw.rect(surf, (12, 8, 16), (px - 22, 40, 44, 616), 2)
            # Column capital & plinth
            pygame.draw.rect(surf, (46, 26, 40), (px - 30, 52, 60, 14))
            pygame.draw.rect(surf, (46, 26, 40), (px - 30, 634, 60, 22))
            # Faint wall brazier glow beside every second pillar
            if (px // 180) % 2 == 0:
                pygame.draw.rect(surf, (58, 42, 46), (px - 10, 488, 20, 10))
                pygame.draw.polygon(
                    surf, (220, 54, 62), [(px, 464), (px + 8, 488), (px - 8, 488)]
                )
                pygame.draw.polygon(
                    surf, (255, 188, 110), [(px, 472), (px + 4, 488), (px - 4, 488)]
                )

        # 3. Central Monumental Blood Altar & Cocoon of the Empyrean Silhouette
        altar_x = cocoon_cx
        # Stepped obsidian dais in background
        for step_i, (sw_d, sh_d, sy_d) in enumerate(
            ((460, 26, 630), (360, 28, 602), (250, 36, 566))
        ):
            pygame.draw.rect(surf, (28, 14, 24), (altar_x - sw_d // 2, sy_d, sw_d, sh_d))
            pygame.draw.line(
                surf,
                (118, 28, 44),
                (altar_x - sw_d // 2, sy_d),
                (altar_x + sw_d // 2, sy_d),
                2,
            )

        # Pelvis-like stone cradle + huge crimson-veined Cocoon egg
        pygame.draw.polygon(
            surf,
            (46, 26, 36),
            [
                (altar_x - 108, 566),
                (altar_x - 132, 484),
                (altar_x - 74, 496),
                (altar_x + 74, 496),
                (altar_x + 132, 484),
                (altar_x + 108, 566),
            ],
        )
        cocoon_rect = pygame.Rect(altar_x - 78, 212, 156, 292)
        pygame.draw.ellipse(surf, (44, 14, 24), cocoon_rect)
        pygame.draw.ellipse(surf, (96, 20, 34), cocoon_rect.inflate(-14, -18), 3)
        pygame.draw.ellipse(surf, (158, 32, 50), cocoon_rect, 2)
        # Hanging crimson veins / silk threads from ceiling into the cocoon
        for vx in (-44, -18, 10, 38):
            pygame.draw.line(surf, (98, 18, 32), (altar_x + vx, 0), (altar_x + vx // 2, 224), 2)
        # Dried blood rivulets along the cocoon & cradle
        for rx, ry0, ry1 in ((-32, 290, 486), (0, 250, 502), (28, 310, 478)):
            pygame.draw.line(surf, (140, 22, 40), (altar_x + rx, ry0), (altar_x + rx + 4, ry1), 3)

        # 4. Solid Left & Right Temple Boundary Pillars (exact x=0..112 and x=1488..1600)
        for col_rect in self.collisions:
            if col_rect.width <= 128 and col_rect.height >= 400:
                pygame.draw.rect(surf, (24, 14, 24), col_rect)
                pygame.draw.rect(surf, (58, 28, 38), col_rect, 3)
                for by in range(48, 656, 48):
                    pygame.draw.line(
                        surf, (42, 22, 34), (col_rect.left, by), (col_rect.right, by), 2
                    )

        # 5. Continuous Flat Stone Brick Floor (exact top y = 656)
        floor_y = 656
        pygame.draw.rect(surf, (28, 18, 26), (0, floor_y, w, h - floor_y))
        # Crisp dark-gold & crimson trim along the walkable surface line
        pygame.draw.rect(surf, (112, 34, 48), (0, floor_y, w, 4))
        pygame.draw.line(surf, (196, 152, 92), (0, floor_y), (w, floor_y), 2)
        # Stepped temple stone brickwork
        brick_h = 24
        brick_w = 56
        for row_i, by in enumerate(range(floor_y + 4, h, brick_h)):
            offset = (brick_w // 2) if (row_i % 2 == 1) else 0
            pygame.draw.line(surf, (18, 10, 18), (0, by), (w, by), 2)
            for bx in range(-offset, w, brick_w):
                shade = (36, 22, 32) if ((bx // brick_w + row_i) % 3 == 0) else (30, 18, 28)
                pygame.draw.rect(surf, shade, (bx + 2, by + 2, brick_w - 4, brick_h - 4))
                pygame.draw.line(surf, (18, 10, 18), (bx, by), (bx, by + brick_h), 2)

        # Subtle static dark-crimson bloodstains near the center floor
        for stain_x, stain_w in ((640, 96), (780, 140), (930, 82)):
            pygame.draw.rect(surf, (92, 16, 28), (stain_x, floor_y + 2, stain_w, 4))

        return surf

    def _build_vergil_arena_surface(self):
        """
        Pre-baked Dimensional Storm / Yamato Rift pixel arena (1600 x 768):
        - Deep abyssal storm-blue sky bands with glowing cyan/violet spatial fractures
        - Distant shattered gothic monolith arches & diagonal rain streaks
        - Solid boundary pillars (x=0..112, x=1488..1600) & flat stone floor strictly at y=656
        """
        w, h = self.width, self.height
        surf = pygame.Surface((w, h))

        # 1. Stepped abyssal storm sky gradient
        bands = [
            (0, 130, (7, 10, 22)),
            (130, 270, (11, 16, 36)),
            (270, 420, (16, 24, 52)),
            (420, 560, (20, 30, 62)),
            (560, 656, (14, 20, 40)),
        ]
        for y0, y1, col in bands:
            pygame.draw.rect(surf, col, (0, y0, w, y1 - y0))

        # 2. Central luminous storm-moon / dimensional rift halo
        cx, cy = w // 2, 260
        glow = pygame.Surface((760, 420), pygame.SRCALPHA)
        for rr, col in (
            (320, (48, 30, 115, 34)),
            (225, (18, 125, 195, 42)),
            (130, (0, 216, 255, 48)),
        ):
            pygame.draw.ellipse(
                glow, col, (380 - rr, 210 - int(rr * 0.56), rr * 2, int(rr * 1.12))
            )
        surf.blit(glow, (cx - 380, cy - 210))

        # 3. Shattered Dimensional Sky Fissures (Yamato blue-violet cracks)
        fissures = [
            [(cx - 360, 120), (cx - 190, 178), (cx - 60, 152), (cx + 120, 212), (cx + 310, 146)],
            [(cx - 120, 74), (cx - 14, 170), (cx + 46, 290), (cx + 18, 392)],
            [(cx + 210, 54), (cx + 146, 162), (cx + 236, 264)],
        ]
        for pts in fissures:
            pygame.draw.lines(surf, (92, 42, 185), False, pts, 7)
            pygame.draw.lines(surf, (0, 216, 255), False, pts, 3)
            pygame.draw.lines(surf, (230, 250, 255), False, pts, 1)

        # 4. Distant shattered stone colonnade & broken monoliths
        for px in range(170, w - 110, 185):
            col_top = 86 + ((px // 185) % 3) * 44
            pygame.draw.rect(surf, (16, 20, 38), (px - 20, col_top, 40, 656 - col_top))
            pygame.draw.rect(surf, (30, 42, 74), (px - 16, col_top, 8, 656 - col_top))
            pygame.draw.rect(surf, (8, 10, 22), (px - 20, col_top, 40, 656 - col_top), 2)
            # Jagged broken top edge
            pygame.draw.polygon(
                surf,
                (26, 36, 66),
                [(px - 20, col_top), (px - 6, col_top - 16), (px + 8, col_top - 6), (px + 20, col_top)],
            )
            # Glowing cyan rune sigil near base of alternating pillars
            if (px // 185) % 2 == 0:
                pygame.draw.rect(surf, (0, 185, 235), (px - 2, 548, 4, 34))
                pygame.draw.rect(surf, (195, 248, 255), (px - 1, 554, 2, 22))
            # Distant pointed arch span
            if px + 185 < w - 110:
                pygame.draw.arc(surf, (22, 30, 56), (px + 18, 118, 150, 150), 0.0, 3.14159, 5)

        # 5. Subtle static diagonal storm-rain pixel streaks
        rain_surf = pygame.Surface((w, 656), pygame.SRCALPHA)
        for rx in range(40, w, 58):
            ry = (rx * 13) % 520
            pygame.draw.line(rain_surf, (130, 215, 255, 34), (rx, ry), (rx - 14, ry + 54), 1)
            ry2 = (rx * 29 + 190) % 560
            pygame.draw.line(rain_surf, (165, 130, 255, 26), (rx + 22, ry2), (rx + 10, ry2 + 44), 1)
        surf.blit(rain_surf, (0, 0))

        # 6. Solid Left & Right Monolith Boundary Walls (x=0..112, x=1488..1600)
        for col_rect in self.collisions:
            if col_rect.width <= 128 and col_rect.height >= 400:
                pygame.draw.rect(surf, (16, 20, 36), col_rect)
                pygame.draw.rect(surf, (56, 98, 148), col_rect, 3)
                for by in range(48, 656, 48):
                    pygame.draw.line(
                        surf, (28, 40, 68), (col_rect.left, by), (col_rect.right, by), 2
                    )

        # 7. Continuous Flat Slate Stone Brick Floor (strictly aligned at y = 656)
        floor_y = 656
        pygame.draw.rect(surf, (20, 26, 44), (0, floor_y, w, h - floor_y))
        pygame.draw.rect(surf, (44, 78, 118), (0, floor_y, w, 5))
        pygame.draw.line(surf, (125, 232, 255), (0, floor_y), (w, floor_y), 2)
        brick_h = 24
        brick_w = 56
        for row_i, by in enumerate(range(floor_y + 5, h, brick_h)):
            offset = (brick_w // 2) if (row_i % 2 == 1) else 0
            pygame.draw.line(surf, (11, 14, 26), (0, by), (w, by), 2)
            for bx in range(-offset, w, brick_w):
                shade = (28, 36, 58) if ((bx // brick_w + row_i) % 3 == 0) else (22, 28, 48)
                pygame.draw.rect(surf, shade, (bx + 2, by + 2, brick_w - 4, brick_h - 4))
                pygame.draw.line(surf, (11, 14, 26), (bx, by), (bx, by + brick_h), 2)

        # Subtle glowing cyan floor inlay marks near center stage
        for mark_x, mark_w in ((620, 88), (756, 88), (892, 88)):
            pygame.draw.rect(surf, (42, 145, 205), (mark_x, floor_y + 2, mark_w, 3))

        return surf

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
