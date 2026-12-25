import os
import xml.etree.ElementTree as ET
import pygame
import shafts
import pytmx
import pytmx.util_pygame
from collision import CollisionSystem

_MAP_TILE_CACHE = {}
PORTAL_BOSSES = ("sans", "vergil", "boss3", "boss4", "boss5")
CHEST_ITEMS = ("flashlight", "throne_key")   # 寶箱 item 可以填的值   # 傳送門 require_boss 可以填的值
# 樓層接縫：上一層背景圖的底邊直接接到下一層，用黑色漸層蓋住（地板缺口看起來像暗井）
SEAM_COLOR = (6, 5, 10)
SEAM_FADE_IN = 89                    # 接縫上方幾 px 開始變暗（剛好是地板表面）
SEAM_HOLD = 24                       # 接縫下方維持全黑幾 px
SEAM_FADE_OUT = 130                  # 再往下幾 px 慢慢變亮
CAMERA_PLAYER_LINE = 3 / 4           # 鏡頭跟隨：玩家腳底在畫面高度的幾分之幾
PLACEHOLDER_SIZE = (2560, 1280)      # 暫代地圖的寬、高
PLACEHOLDER_FLOOR_Y = 1152           # 暫代地圖的地板 y
DARK_AREA_DEFAULT_DARKNESS = 80      # zones 的 zone=dark 沒填 darkness 時的暗度（0～255；地下室是 190）
_MAP_WARNED = set()   # 記住印過的 (地圖檔名, 訊息)
MAP_WARNINGS = []     # 照順序存 (地圖檔名, 訊息)，給 tools/check_maps.py 產生清單

# ----------------------------------------------------------------------
# 每張地圖應該有的內容（名字照 plans/Tiled物件命名規則.md）。
# 最外層的 key 是地圖檔名關鍵字；要增減檢查項目改這裡就好。
# ----------------------------------------------------------------------
# 圖層名 -> (要放什麼, 目前狀況)。collisions 每張地圖都要有，另外檢查。
EXPECTED_LAYERS = {
    "main_world": {
        "checkpoints": ("在地板表面放點，屬性 order=1（int）", "這張圖沒有存檔點"),
        "npcs": ("放矩形 40x64（底邊貼地板），屬性 npc_id=butler", "這張圖沒有 NPC"),
        "chests": (
            "放矩形 32x32（底邊貼地板），屬性 chest_id=f2_bookshelf、coins=30",
            "這張圖沒有寶箱",
        ),
        "zones": ("放矩形，屬性 zone=flag、flag=visited_f4", "這張圖沒有觸發區、門和開關"),
        "enemies": (
            "在地板表面放點，屬性 enemy=slimer、patrol_range=90、is_outpost=true",
            "主世界沒有小怪",
        ),
        "start": (
            "在玩家出生的地板表面放一個點（不用填 Name 和屬性）",
            "玩家出生在 x=100 的地面上",
        ),
    },
    "basement": {
        "checkpoints": ("在地板表面放點，屬性 order=1（int）", "這張圖沒有存檔點"),
        "npcs": ("放矩形 40x64（底邊貼地板），屬性 npc_id=miner", "這張圖沒有 NPC"),
        "enemies": (
            "在地板表面放點，屬性 enemy=slimer、patrol_range=90、is_outpost=false",
            "地下室沒有小怪",
        ),
    },
    "boss2_arena": {
        "chests": (
            "放矩形 32x32（底邊貼地板），屬性 chest_id=boss2_flashlight、item=flashlight、victory=true",
            "打倒 Vergil 拿不到手電筒，不能進地下室",
        ),
    },
    "boss3_arena": {
        "enemies": ("在地板表面放點，屬性 enemy=slimer、patrol_range=200、is_outpost=false",
                    "一進來就算過關"),
    },
    "boss4_arena": {
        "enemies": ("在地板表面放點，屬性 enemy=slimer、patrol_range=200、is_outpost=false",
                    "一進來就算過關"),
        "chests": (
            "放矩形 32x32（底邊貼地板），屬性 chest_id=boss4_throne_key、item=throne_key、victory=true",
            "拿不到王座之鑰，打不開 4F 的門",
        ),
    },
    "boss5_arena": {
        "enemies": ("在地板表面放點，屬性 enemy=slimer、patrol_range=200、is_outpost=false",
                    "一進來就算過關，馬上進結局"),
    },
}

# (npc_id, type, 目前狀況)；NPC 只從 Tiled 的 npcs 圖層來，沒放就不會出現
EXPECTED_NPC_IDS = {
    "main_world": (
        ("butler", "talk", "不會出現"),
        ("merchant", "shop", "不會出現"),
        ("librarian", "talk", "不會出現"),
        ("knight", "talk", "不會出現"),
        ("lift_keeper", "talk", "不會出現（1F 右邊升降梯前沒人提醒玩家等升降梯）"),
        ("guard", "talk", "不會出現"),
        ("old_king", "talk", "不會出現"),
    ),
    "basement": (
        ("miner", "talk", "不會出現"),
        ("basement_merchant", "shop", "不會出現"),
    ),
}

# (zone, flag, 說明, 怎麼放, 目前狀況)；flag=None 表示只看 zone
EXPECTED_ZONES = {
    "main_world": (
        (
            "door",
            None,
            "王座門 door",
            "擋住門口的矩形，屬性 zone=door、requires=has_throne_key、"
            "locked_text=You need the Throne Key.",
            "沒有王座門",
        ),
        (
            "hidden_room",
            None,
            "王座房間範圍 hidden_room",
            "矩形蓋住王座門左邊的整個房間（右邊貼齊門的左邊、下緣貼地板，"
            "例如 x=0 y=0 w=1056 h=624），屬性 zone=hidden_room（string）",
            "用程式預設範圍：王座門的左邊到地圖左邊界、天花板 y=0 到門的底邊",
        ),
        (
            "switch",
            "elevator_on",
            "電梯開關 switch（elevator_on）",
            "矩形（例如 32x48，底邊貼地板），屬性 zone=switch、flag=elevator_on、"
            "text=The elevator is on.",
            "電梯無法啟動",
        ),
        (
            "elevator",
            None,
            "電梯 elevator",
            "矩形 64x64（底邊貼地板），屬性 zone=elevator、requires=elevator_on、"
            "spawn_x、spawn_y（float，抵達點腳底）、locked_text=The elevator is off.",
            "開了開關也不能搭電梯",
        ),
    ),
    "basement": (),
}

# target：target 要包含的字；name / require_boss：None 表示不檢查
EXPECTED_PORTALS = {
    "main_world": (
        {
            "target": "basement",
            "name": "hole",
            "require_boss": None,
            "how": "Name=hole、target=basement.tmx、spawn_x、spawn_y（float）、requires=has_flashlight",
            "now": "不能從地洞進地下室",
        },
    ),
    "basement": (
        {
            "target": "boss4_arena",
            "name": None,
            "require_boss": "vergil",
            "how": "target=boss4_arena.tmx、spawn_x、spawn_y（float）、require_boss=vergil",
            "now": "地下室沒有通往 B2 Boss 的門",
        },
    ),
}

def map_warn(map_path, message):
    """同一張圖、同一句話整場遊戲只印一次，並存進 MAP_WARNINGS。"""
    key = (os.path.basename(str(map_path)), message)
    if key in _MAP_WARNED:
        return
    _MAP_WARNED.add(key)
    MAP_WARNINGS.append(key)
    print(f"[地圖待補] {key[0]}: {message}")


def _expected_for(table, map_path, default=()):
    """依地圖檔名關鍵字，從上面的常數表取出這張圖的項目。"""
    name = os.path.basename(str(map_path)).lower()
    for keyword, expected in table.items():
        if keyword in name:
            return expected
    return default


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
    def __init__(self, map_path, allow_placeholder=False):
        """
        allow_placeholder=True：地圖檔不存在或讀取失敗時改用暫代地圖（tmx_data 是 None）；
        False：照常丟出例外，讓傳送門流程把玩家留在原地。
        """
        self.map_path = map_path
        self.is_placeholder = False
        try:
            self.tmx_data = _load_tmx_safe(map_path)
        except Exception as exc:
            if not allow_placeholder:
                raise
            self.tmx_data = None
            self.is_placeholder = True
            self._warn_placeholder(exc)
        lower_path = map_path.lower()
        self.is_golden_hall = ("main_world" in lower_path) or ("sans_arena" in lower_path)
        self.is_tutorial_map = "tutorial" in lower_path
        self.gold_floor_tile = (
            _load_cached_tile(os.path.join("assets", "tiles", "gold_hall_floor.png"))
            if self.is_golden_hall
            else None
        )
        self.gold_platform_tile = (
            _load_cached_tile(os.path.join("assets", "tiles", "gold_hall_platform.png"))
            if self.is_golden_hall
            else None
        )
        self.tutorial_floor_tile = (
            _load_cached_tile(os.path.join("assets", "tiles", "tutorial_floor.png"))
            if self.is_tutorial_map
            else None
        )
        self._bg_dim_surf = None

        # Map dimensions
        if self.is_placeholder:
            self.tile_width = self.tile_height = 16
            self.width, self.height = PLACEHOLDER_SIZE
        else:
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
        self.lifts_data = []        # 升降平台（collisions 裡 lift=true 的矩形）
        self.visible_platforms = []
        self.polygons = []
        self.polygon_bboxes = []
        self.portals = []
        self.npcs_data = []
        self.chests_data = []
        self.zones_data = []
        self._floor_seams = None      # 第一次畫的時候才找
        self._seam_surf = None
        self._shafts = None           # 地板缺口的豎井裝飾（shafts.py）
        self.enemies_data = []
        self.start_pos = None   # 物件圖層 start：(x, 腳底 y)，玩家進主世界的位置

        self.collision_system = CollisionSystem(self)
        self.show_collision_debug = True
        self.object_layer_names = set()

        if self.is_placeholder:
            self._build_placeholder()
            return

        # Find Collisions object group (case-insensitive) and scan object groups for portals
        collision_layer = None
        for layer in self.tmx_data.layers:
            if not isinstance(layer, pytmx.TiledObjectGroup):
                continue
            layer_name = (getattr(layer, "name", "") or "").strip().lower()
            if len(layer) > 0:   # 空的圖層當成還沒畫
                self.object_layer_names.add(layer_name)
            if layer_name == "collisions":
                collision_layer = layer
            elif layer_name == "npcs":
                for obj in layer:
                    npc_data = self._extract_npc_data(obj)
                    if npc_data is not None:
                        self.npcs_data.append(npc_data)
            elif layer_name == "chests":
                for obj in layer:
                    self.chests_data.append(self._extract_chest_data(obj))
            elif layer_name == "zones":
                for obj in layer:
                    zone_data = self._extract_zone_data(obj)
                    if zone_data is not None:
                        self.zones_data.append(zone_data)
            elif layer_name == "enemies":
                for obj in layer:
                    self.enemies_data.append(self._extract_enemy_data(obj))
            elif layer_name == "start":
                self._extract_start(layer)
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
                    is_lift = str(props.get("lift", "")).lower() in ("true", "1", "yes") or bool(
                        props.get("lift", False)
                    )
                    if is_one_way or is_lift:          # 升降平台也是單向平台
                        self.platforms.append(rect)
                        if is_lift:
                            lift = self._extract_lift_data(obj, rect, props)
                            if lift is not None:
                                self.lifts_data.append(lift)
                        invisible_art = str(props.get("invisible_art", "")).lower() in (
                            "true",
                            "1",
                            "yes",
                        ) or bool(props.get("invisible_art", False))
                        if not invisible_art:
                            self.visible_platforms.append(rect)
                    else:
                        self.collisions.append(rect)

        self._report_missing_map_content()

    def _extract_lift_data(self, obj, rect, props):
        """collisions 裡 lift=true 的矩形：讀 lift_stops / lift_speed / lift_wait。"""
        label = f"升降平台（物件 id={getattr(obj, 'id', '?')}）"
        try:
            stops = [float(v) for v in str(props.get("lift_stops") or "").split(",") if v.strip()]
        except ValueError:
            stops = []
        if len(stops) < 2:
            map_warn(
                self.map_path,
                f"{label}的 lift_stops 少於兩站或格式不對。"
                f"請補屬性 lift_stops=2704,2000,1312,624（string，每層地板表面 y，用逗號分開）。"
                f"目前當成不會動的單向平台。",
            )
            return None

        def num(key, default):
            try:
                return float(props.get(key))
            except (TypeError, ValueError):
                return default

        return {
            "rect": rect,
            "stops": stops,
            "speed": num("lift_speed", 200.0),
            "wait": num("lift_wait", 1.5),
        }

    def _extract_npc_anim(self, props, name):
        """npcs 的動畫屬性 frames、rows、row、fps、faces_left；沒填 frames 就是單張圖。"""
        anim = {"frames": 1, "rows": 1, "row": 1, "fps": 6.0}
        for key, kind in (("frames", int), ("rows", int), ("row", int), ("fps", float)):
            if props.get(key) in (None, ""):
                continue
            try:
                value = kind(props[key])
                if not 0 < value <= 60:
                    raise ValueError
                anim[key] = value
            except (TypeError, ValueError, OverflowError):
                map_warn(
                    self.map_path,
                    f"圖層 npcs 的 '{name}' 的 {key}='{props[key]}' 不能用。"
                    f"請改成 1～60 的數字，例如 {key}={6 if key in ('frames', 'fps') else 1}"
                    f"（{kind.__name__}）。目前用 {anim[key]}。",
                )
        if anim["row"] > anim["rows"]:
            map_warn(
                self.map_path,
                f"圖層 npcs 的 '{name}' 的 row={anim['row']} 比 rows={anim['rows']} 大。"
                f"請把 rows 改成圖裡總共有幾列、row 改成 1～rows（int）。目前播第 1 列。",
            )
            anim["row"] = 1
        if anim["frames"] > 1 and not props.get("sprite"):
            map_warn(
                self.map_path,
                f"圖層 npcs 的 '{name}' 有 frames 但沒有 sprite。"
                f"請補屬性 sprite=assets/npcs/圖檔.png（string）。目前畫像素小人。",
            )
        anim["faces_left"] = str(props.get("faces_left", "")).strip().lower() in ("true", "1", "yes")
        return anim

    def _extract_npc_data(self, obj):
        """
        Parse a Tiled object on the 'npcs' layer:
        - name: object name
        - dialogue: lines separated by '|'
        - sprite / portrait: optional image paths
        - frames / rows / row / fps / faces_left: sprite sheet animation (optional)
        - type: 'talk' (default) or 'shop'
        Point objects (no size) become a 40x64 NPC standing on that point.
        """
        props = getattr(obj, "properties", {}) or {}
        name = (getattr(obj, "name", None) or props.get("name") or "NPC").strip()
        raw_dialogue = str(props.get("dialogue", "") or "")
        lines = [ln.strip() for ln in raw_dialogue.split("|") if ln.strip()]
        if not lines:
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
            "npc_id": str(props.get("npc_id") or "").strip().lower(),
            "rect": rect,
            "lines": lines,
            "sprite": props.get("sprite") or None,
            "portrait": props.get("portrait") or None,
            "anim": self._extract_npc_anim(props, name),
            "type": npc_type if npc_type in ("talk", "shop") else "talk",
        }

    def _extract_chest_data(self, obj):
        """
        Parse a Tiled object on the 'chests' layer:
        - chest_id: unique across the whole game (remembers which chests were opened)
        - coins: how many coins the chest gives
        Point objects (no size) become a 32x32 chest standing on that point.
        """
        props = getattr(obj, "properties", {}) or {}
        obj_id = getattr(obj, "id", "?")

        w = round(getattr(obj, "width", 0) or 0)
        h = round(getattr(obj, "height", 0) or 0)
        if w <= 0 or h <= 0:
            rect = pygame.Rect(0, 0, 32, 32)
            rect.midbottom = (round(obj.x), round(obj.y))
        else:
            rect = pygame.Rect(round(obj.x), round(obj.y), w, h)

        chest_id = str(props.get("chest_id") or "").strip()
        if not chest_id:
            map_stem = os.path.splitext(os.path.basename(str(self.map_path)))[0]
            chest_id = f"{map_stem}_chest_{obj_id}"
            map_warn(
                self.map_path,
                f"圖層 chests 的寶箱（物件 id={obj_id}）缺少 chest_id。"
                f"請補屬性 chest_id=f2_bookshelf（string，全遊戲不能重複）。"
                f"目前用 '{chest_id}'。",
            )

        item = str(props.get("item") or "").strip().lower()
        if item and item not in CHEST_ITEMS:
            map_warn(
                self.map_path,
                f"寶箱 '{chest_id}' 的 item='{item}' 不認得。"
                f"請改成 item=flashlight 或 throne_key（string）。目前當成普通金幣寶箱。",
            )
            item = ""
        victory = bool(props.get("victory", False))

        try:
            coins = int(props.get("coins"))
        except (TypeError, ValueError):
            coins = -1
        if coins < 0 and item:
            coins = 0   # 放道具的寶箱可以不給金幣
        elif coins < 0:
            coins = 10
            map_warn(
                self.map_path,
                f"寶箱 '{chest_id}' 缺少 coins 或不是有效數字。"
                f"請補屬性 coins=30（int）。目前用 10。",
            )

        if any(props.get(key) for key in ("target", "target_map", "target map")):
            map_warn(
                self.map_path,
                f"寶箱 '{chest_id}' 有 target 屬性，寶箱不能當傳送門。"
                f"請刪掉 target，或把物件移到圖層 portals。目前忽略 target。",
            )

        return {
            "chest_id": chest_id,
            "coins": coins,
            "rect": rect,
            "item": item,
            "victory": victory,
        }

    def _extract_start(self, layer):
        """物件圖層 start：用第一個物件。點 = 腳底位置；矩形 = 底邊中央。"""
        objs = list(layer)
        if not objs:
            return
        if len(objs) > 1:
            map_warn(
                self.map_path,
                f"物件圖層 start 有 {len(objs)} 個物件。請只留一個（玩家出生點）。"
                f"目前用第一個（物件 id={getattr(objs[0], 'id', '?')}）。",
            )
        obj = objs[0]
        w = getattr(obj, "width", 0) or 0
        h = getattr(obj, "height", 0) or 0
        self.start_pos = (float(obj.x + w / 2), float(obj.y + h))

    def _warn_placeholder(self, exc):
        name = os.path.basename(str(self.map_path))
        if os.path.isfile(self.map_path):
            problem = f"地圖檔讀取失敗（{type(exc).__name__}: {exc}）。請用 Tiled 打開 map/{name} 檢查後重新存檔"
        else:
            problem = f"找不到地圖檔。請用 Tiled 畫好後存成 map/{name}"
        map_warn(
            self.map_path,
            f"{problem}，至少要有物件圖層 collisions（矩形地板）。目前使用程式產生的暫代地圖。",
        )

    def _build_placeholder(self):
        """暫代地圖：一片地板、左右牆、3 個 one_way 平台。"""
        w, h = PLACEHOLDER_SIZE
        floor_y = PLACEHOLDER_FLOOR_Y
        self.collisions.extend(
            (
                pygame.Rect(0, floor_y, w, h - floor_y),
                pygame.Rect(0, 0, 32, h),
                pygame.Rect(w - 32, 0, 32, h),
            )
        )
        for x, y in ((500, 1056), (900, 976), (1300, 1056)):
            plat = pygame.Rect(x, y, 224, 16)
            self.platforms.append(plat)
            self.visible_platforms.append(plat)

    def _report_missing_map_content(self):
        """載入完檢查這張圖缺什麼（對照檔案上方的 EXPECTED_* 表），只印警告、不改地圖。"""
        path = self.map_path

        # 1. 圖層
        if "collisions" not in self.object_layer_names:
            map_warn(
                path,
                "缺少物件圖層 'collisions'（或裡面沒有物件）。請新增物件圖層 collisions，用矩形畫地板和牆，"
                "單向平台加屬性 one_way=true（bool）。目前這張圖沒有地板，角色會掉下去。",
            )
        for layer_name, (how, now) in _expected_for(EXPECTED_LAYERS, path, {}).items():
            if layer_name not in self.object_layer_names:
                map_warn(
                    path,
                    f"缺少物件圖層 '{layer_name}'（或裡面沒有物件）。請新增物件圖層 {layer_name}，{how}。目前{now}。",
                )

        # 2. NPC
        placed_ids = {n["npc_id"] for n in self.npcs_data}
        no_id = "、".join(n["name"] for n in self.npcs_data if not n["npc_id"])
        for npc_id, npc_type, now in _expected_for(EXPECTED_NPC_IDS, path):
            if npc_id in placed_ids:
                continue
            hint = f"（圖上的 {no_id} 還沒填 npc_id，如果就是它，補 npc_id 就好）" if no_id else ""
            map_warn(
                path,
                f"缺少 NPC '{npc_id}'。請在物件圖層 npcs 放矩形 40x64（底邊貼地板），"
                f"屬性 npc_id={npc_id}、type={npc_type}{hint}。目前{now}。",
            )

        # 3. 觸發區、門、開關
        for kind, flag, what, how, now in _expected_for(EXPECTED_ZONES, path):
            if not any(
                z["zone"] == kind and (flag is None or z["flag"] == flag)
                for z in self.zones_data
            ):
                map_warn(path, f"缺少{what}。請在物件圖層 zones 放{how}。目前{now}。")

        # 4. 這張圖一定要有的傳送門
        for want in _expected_for(EXPECTED_PORTALS, path):
            matches = [
                p
                for p in self.portals
                if want["target"] in os.path.basename(p["target_map"]).lower()
            ]
            if not matches:
                map_warn(
                    path,
                    f"缺少通往 {want['target']} 的傳送門。請在物件圖層 portals 放矩形，"
                    f"{want['how']}。目前{want['now']}。",
                )
                continue
            if want["name"] and not any(p["name"].lower() == want["name"] for p in matches):
                map_warn(
                    path,
                    f"通往 {want['target']} 的傳送門（物件 id={matches[0]['id']}）名稱不對。"
                    f"請把物件名稱改成 Name={want['name']}。目前當成一般傳送門。",
                )
            if want["require_boss"]:
                for p in matches:
                    if p["require_boss"] != want["require_boss"]:
                        map_warn(
                            path,
                            f"傳送門 '{p['name'] or p['id']}'（通往 {want['target']}）"
                            f"沒有設定 require_boss={want['require_boss']}。"
                            f"請補屬性 require_boss={want['require_boss']}（string）。"
                            f"目前沒有打倒 {want['require_boss']} 也能用。",
                        )

        # 5. 每個傳送門的目標地圖要存在
        for p in self.portals:
            if not self._target_map_exists(p["target_map"]):
                map_warn(
                    path,
                    f"傳送門 '{p['name'] or p['id']}' 的 target='{p['target_map']}' 在 map/ 找不到。"
                    f"請把地圖存成 map/{os.path.basename(p['target_map'])}，"
                    f"或改成存在的檔名，例如 target=main_world.tmx（string）。目前這個傳送門不能正常使用。",
                )

    def _target_map_exists(self, target_map):
        """跟 Game.resolve_map_path 一樣，boss1 找不到時也接受 bass1。"""
        folder = os.path.dirname(str(self.map_path))
        name = os.path.basename(target_map)
        return any(
            os.path.isfile(os.path.join(folder, n))
            for n in (name, name.replace("boss1", "bass1"))
        )

    def _extract_zone_data(self, obj):
        """
        Parse a Tiled object on the 'zones' layer (zone = flag / dark_wall / door / switch).
        Returns None when the object can not be used.
        """
        props = getattr(obj, "properties", {}) or {}
        obj_id = getattr(obj, "id", "?")

        def text_prop(key):
            return str(props.get(key) or "").strip()

        kind = text_prop("zone").lower()
        if kind not in ("flag", "dark_wall", "door", "switch", "elevator", "spike", "breakable", "crumble", "pendulum", "rockfall", "pogo_orb", "ambush",
                        "torch", "crystal", "bounce", "water", "poison", "light_bridge", "sign", "dark",
                        "cold", "leak", "corrupt", "storm", "light_shaft", "hidden_room"):
            map_warn(
                self.map_path,
                f"圖層 zones 的物件 id={obj_id} 的 zone='{kind}' 不認得。"
                f"請改成 zone=flag、dark_wall、door、switch、elevator、spike、breakable、crumble、pendulum、rockfall、pogo_orb、ambush、torch、crystal、bounce、water、poison、light_bridge、sign、dark、cold、leak、corrupt、storm、light_shaft 或 hidden_room（string）。目前略過這個物件。",
            )
            return None
        label = f"圖層 zones 的 {kind}（物件 id={obj_id}）"

        flag = text_prop("flag")
        if kind in ("flag", "switch") and not flag:
            example = "visited_f4" if kind == "flag" else "elevator_on"
            map_warn(
                self.map_path,
                f"{label}缺少 flag。請補屬性 flag={example}（string）。目前略過這個物件。",
            )
            return None

        requires = text_prop("requires")
        if kind in ("dark_wall", "door", "elevator") and not requires:
            requires = {
                "dark_wall": "has_flashlight",
                "door": "has_throne_key",
                "elevator": "elevator_on",
            }[kind]
            map_warn(
                self.map_path,
                f"{label}缺少 requires。請補屬性 requires={requires}（string）。"
                f"目前用 {requires}。",
            )

        locked_text = text_prop("locked_text")
        if kind == "elevator" and not locked_text:
            locked_text = "The elevator is off."
            map_warn(
                self.map_path,
                f"{label}缺少 locked_text。請補屬性 locked_text={locked_text}（string）。"
                f"目前用這句預設文字。",
            )
        if kind == "door" and not locked_text:
            locked_text = "You need the Throne Key." if requires == "has_throne_key" else "It is locked."
            map_warn(
                self.map_path,
                f"{label}缺少 locked_text。請補屬性 locked_text={locked_text}（string）。"
                f"目前用這句預設文字。",
            )

        text = text_prop("text")
        if kind == "switch" and not text:
            text = "Elevator is on: F1 <-> F3" if flag == "elevator_on" else "Switched on."
            map_warn(
                self.map_path,
                f"{label}缺少 text。請補屬性 text={text}（string）。目前用這句預設文字。",
            )

        if kind == "sign" and not text:
            map_warn(
                self.map_path,
                f"{label}缺少 text。請補屬性 text=Drop down here.（string）。目前略過這個物件。",
            )
            return None

        w = round(getattr(obj, "width", 0) or 0)
        h = round(getattr(obj, "height", 0) or 0)
        if (w <= 0 or h <= 0) and kind == "sign":                 # 告示牌用點就好：點＝底邊中央
            rect = pygame.Rect(0, 0, 32, 40)
            rect.midbottom = (round(obj.x), round(obj.y))
        elif (w <= 0 or h <= 0) and kind in ("pogo_orb", "torch"):   # 水晶球、火把用點就好：點＝中心
            rect = pygame.Rect(0, 0, 48, 48) if kind == "pogo_orb" else pygame.Rect(0, 0, 20, 36)
            rect.center = (round(obj.x), round(obj.y))
        elif w <= 0 or h <= 0:
            rect = pygame.Rect(0, 0, 64, 64)
            rect.midbottom = (round(obj.x), round(obj.y))
            map_warn(
                self.map_path,
                f"{label}是點或沒有寬高。請在 zones 改用矩形。目前展開成 64x64。",
            )
        else:
            rect = pygame.Rect(round(obj.x), round(obj.y), w, h)

        if any(props.get(key) for key in ("target", "target_map", "target map")):
            map_warn(
                self.map_path,
                f"{label}有 target 屬性，zones 不能當傳送門。"
                f"請刪掉 target，或把物件移到圖層 portals。目前忽略 target。",
            )

        # 電梯：抵達點 spawn_x / spawn_y（腳底座標），缺一個就不能用
        spawn = None
        if kind == "elevator":
            try:
                spawn = (float(props.get("spawn_x")), float(props.get("spawn_y")))
            except (TypeError, ValueError):
                map_warn(
                    self.map_path,
                    f"{label}缺少 spawn_x 或 spawn_y。請補屬性 spawn_x=4200、spawn_y=2704"
                    f"（float，抵達點腳底座標）。目前略過這台電梯。",
                )
                return None

        default_damage = 5 if kind == "poison" else 10    # 毒沼每跳扣 5；其他（尖刺等）扣 10
        try:
            damage = int(props.get("damage", default_damage))
        except (TypeError, ValueError):
            damage = default_damage
        try:
            hits = max(1, int(props.get("hits", 3)))   # 可破壞牆要打幾下；沒填用 3
        except (TypeError, ValueError):
            hits = 3

        def seconds(key, default):                  # 崩塌平台的秒數；沒填或填錯用預設
            try:
                return max(0.05, float(props.get(key, default)))
            except (TypeError, ValueError):
                return default

        try:
            offset = float(props.get("offset", 0.0))   # 擺錘 / 落石錯開的秒數
        except (TypeError, ValueError):
            offset = 0.0

        def number(key, default, low):              # 火把半徑、蘑菇力道；沒填或填錯用預設
            try:
                return max(low, float(props.get(key, default)))
            except (TypeError, ValueError):
                return default

        style = text_prop("style").lower()             # 落石外觀：chandelier＝吊燈，沒填＝石頭
        if kind == "rockfall" and style and style != "chandelier":
            map_warn(
                self.map_path,
                f"{label}的 style='{style}' 不認得。請改成 style=chandelier（string）或不填。目前畫成石頭。",
            )
            style = ""

        try:
            coins = max(0, int(props.get("coins", 6)))   # 水晶礦打碎掉幾枚金幣
        except (TypeError, ValueError):
            coins = 6

        return {
            "id": obj_id,
            "zone": kind,
            "rect": rect,
            "spawn": spawn,
            "damage": damage,
            "hits": hits,
            "crumble_time": seconds("crumble_time", 0.5),
            "respawn_time": seconds("respawn_time", 3.0),
            "swing_time": seconds("swing_time", 2.0),
            "interval": seconds("interval", 1.5 if kind == "leak" else 2.0),   # 漏水預設 1.5 秒一滴
            "offset": offset,
            "radius": number("radius", 160.0, 16.0),
            "power": number("power", 950.0, 100.0),
            "darkness": min(255, int(number("darkness", DARK_AREA_DEFAULT_DARKNESS, 0.0))),
            "coins": coins,
            "lit": str(props.get("lit", "")).strip().lower() in ("true", "1", "yes"),
            "flag": flag,
            "requires": requires,
            "locked_text": locked_text,
            "text": text,
            "style": style,
            "name": str(getattr(obj, "name", None) or "").strip(),
        }

    def _extract_enemy_data(self, obj):
        """
        Parse a Tiled object on the 'enemies' layer (x, y = feet position):
        - enemy: enemy kind ('slimer' or 'bat'; bat's point is its hover center, not feet)
        - patrol_range: patrol distance in pixels
        - is_outpost: counts toward outpost_cleared in main_world
        Rectangles use their bottom center as the feet position.
        """
        props = getattr(obj, "properties", {}) or {}
        obj_id = getattr(obj, "id", "?")
        label = f"圖層 enemies 的小怪（物件 id={obj_id}）"

        w = getattr(obj, "width", 0) or 0
        h = getattr(obj, "height", 0) or 0

        enemy = str(props.get("enemy") or "").strip().lower()
        if not enemy:
            enemy = "slimer"
            map_warn(
                self.map_path,
                f"{label}缺少 enemy。請補屬性 enemy=slimer（string）。目前用 slimer。",
            )

        try:
            patrol_range = float(props.get("patrol_range"))
        except (TypeError, ValueError):
            patrol_range = 90.0
            map_warn(
                self.map_path,
                f"{label}缺少 patrol_range 或不是有效數字。"
                f"請補屬性 patrol_range=90（float）。目前用 90。",
            )

        raw_outpost = props.get("is_outpost")
        if raw_outpost is None and "main_world" in os.path.basename(str(self.map_path)).lower():
            map_warn(
                self.map_path,
                f"{label}缺少 is_outpost。前哨站的怪請補屬性 is_outpost=true（bool），"
                f"其他的填 false。目前當成 false，不算進前哨站。",
            )

        if any(props.get(key) for key in ("target", "target_map", "target map")):
            map_warn(
                self.map_path,
                f"{label}有 target 屬性，小怪不能當傳送門。"
                f"請刪掉 target，或把物件移到圖層 portals。目前忽略 target。",
            )

        # 蝙蝠飛在空中：點＝盤旋時的身體中心；矩形取正中央（其他小怪取底邊＝腳底）
        y = float(obj.y + h / 2) if enemy == "bat" else float(obj.y + h)
        return {
            "id": obj_id,
            "enemy": enemy,
            "x": float(obj.x + w / 2),
            "y": y,
            "patrol_range": patrol_range,
            "is_outpost": str(raw_outpost).strip().lower() in ("true", "1", "yes"),
            "ambush": str(props.get("ambush", "")).strip().lower() in ("true", "1", "yes"),
        }

    def _extract_portal_data(self, obj):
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
        for key, raw, example, now in (
            ("spawn_x", raw_sx, "目標地圖的出生 x，例如 140", "用 x=140"),
            ("spawn_y", raw_sy, "目標地圖的地板表面 y，例如 640", "用目標地圖在出生 x 的地面高度"),
        ):
            if raw is None:
                map_warn(
                    self.map_path,
                    f"傳送門 '{obj_name or getattr(obj, 'id', '?')}'（通往 {target_map}）缺少 {key}。"
                    f"請補屬性 {key}（float，{example}）。目前{now}。",
                )
        require_boss = str(props.get("require_boss") or "").strip().lower()
        if require_boss and require_boss not in PORTAL_BOSSES:
            map_warn(
                self.map_path,
                f"傳送門 '{obj_name or getattr(obj, 'id', '?')}' 的 require_boss='{require_boss}' 不認得。"
                f"請改成 require_boss=sans / vergil / boss3 / boss4 / boss5（string）。目前當成沒有設定。",
            )
            require_boss = ""   # 不認得的 Boss 永遠打不倒，留著會讓門永遠不開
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
            "require_boss": require_boss,
            # 例如地洞 requires=has_flashlight：旗標是 True 才打得開；沒填就不限制
            "requires": str(props.get("requires") or "").strip(),
            "properties": props,
        }

    def _find_floor_seams(self):
        """main_world：找出上一層背景圖底邊壓在下一層背景圖上的 y（世界座標）。"""
        if self.tmx_data is None or "main_world" not in os.path.basename(str(self.map_path)).lower():
            return []
        spans = set()
        for layer in self.tmx_data.visible_layers:
            if isinstance(layer, pytmx.TiledImageLayer) and layer.image and layer.image.get_height() >= 400:
                top = int(getattr(layer, "offsety", getattr(layer, "y", 0)) or 0)
                spans.add((top, top + layer.image.get_height()))
        return sorted({b for _t, b in spans if any(t2 <= b < b2 and t2 > _t for t2, b2 in spans)})

    def _shaft_stone(self, seam):
        """豎井石頭的顏色：取接縫上面那張背景圖底部的平均色，再調成固定亮度。"""
        for layer in self.tmx_data.visible_layers:
            if not isinstance(layer, pytmx.TiledImageLayer) or not layer.image:
                continue
            w, h = layer.image.get_size()
            top = int(getattr(layer, "offsety", getattr(layer, "y", 0)) or 0)
            if h >= 400 and top + h == seam:
                c = pygame.transform.average_color(layer.image, pygame.Rect(0, h - SEAM_FADE_IN, w, SEAM_FADE_IN))[:3]
                grey = max(1.0, sum(c) / 3)
                # 混一點灰，顏色才不會太豔
                return tuple(min(255, int((v * 0.65 + grey * 0.35) * shafts.WALL_BRIGHT / grey)) for v in c)
        return (shafts.WALL_BRIGHT,) * 3

    def _draw_floor_seams(self, screen, camera_y):
        if self._floor_seams is None:
            self._floor_seams = self._find_floor_seams()
            self._shafts = shafts.FloorShafts(self._floor_seams, self.collisions, self.width, self._shaft_stone)
        sw, sh = screen.get_size()
        height = SEAM_FADE_IN + SEAM_HOLD + SEAM_FADE_OUT
        for seam in self._floor_seams:
            top = seam - SEAM_FADE_IN - camera_y
            if top >= sh or top + height <= 0:
                continue
            if self._seam_surf is None or self._seam_surf.get_width() != sw:
                self._seam_surf = pygame.Surface((sw, height), pygame.SRCALPHA)
                for y in range(height):
                    if y < SEAM_FADE_IN:
                        k = y / SEAM_FADE_IN
                    else:
                        k = min(1.0, (height - y) / SEAM_FADE_OUT)
                    k = k * k * (3 - 2 * k)
                    self._seam_surf.fill((*SEAM_COLOR, int(255 * k)), (0, y, sw, 1))
            screen.blit(self._seam_surf, (0, top))

    def draw(self, screen, camera_x=0, camera_y=0):
        sw = screen.get_width()
        sh = screen.get_height()

        # 1. Draw Tiled Image Layers & Tile Layers (with viewport culling)
        if self.is_placeholder:
            for rect in self.collisions:
                pygame.draw.rect(screen, (54, 58, 74), rect.move(-camera_x, -camera_y))

        for layer in self.tmx_data.visible_layers if self.tmx_data is not None else ():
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

        # 1a. 樓層接縫變暗（在地板磚之前畫，所以只有缺口看得到）
        self._draw_floor_seams(screen, camera_y)
        self._shafts.draw_back(screen, camera_x, camera_y)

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

        # 1c. 豎井兩側的石框和壁燈（蓋在地板磚的斷面上）
        self._shafts.draw_front(screen, camera_x, camera_y)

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
        # 玩家腳底放在畫面高度的 CAMERA_PLAYER_LINE（3/4 = 由上往下第 3 條等分線）
        camera_y = target_rect.bottom - round(screen_height * CAMERA_PLAYER_LINE)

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
