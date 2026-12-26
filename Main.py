import ctypes
import math
import os
import random
import sys
import pygame
from Settings import (
    WIDTH,
    HEIGHT,
    FPS,
    GROUND_Y,
    HITSTOP_DURATION,
    BULLET_TIME_SCALE,
    BULLET_TIME_DURATION,
    BULLET_TIME_RECOVERY_SPEED,
    PARRY_ZOOM_SCALE,
    PARRY_ZOOM_RECOVERY_SPEED,
    PLAYER_IFRAME_DURATION,
    PLAYER_SPEED,
    get_pixel_font,
)
from Game_state import State
from Map import GameMap, map_warn, DARK_AREA_DEFAULT_DARKNESS
from hud import HUD
from transition_system import (
    MapTrigger,
    find_interactable_portal,
    find_collision_portal,
    find_hole_jump_trigger,
    TransitionManager,
    change_map,
)
from checkpoint import load_checkpoints, Checkpoint
from menu import Menu, MainMenu
from tutorial_system import GuidedTutorialManager, PogoTargetOrb
from dialogue_system import DialogueBox
from npc import NPC, NPC_DIALOGUE
from shop import Shop, apply_saved_upgrades
from pickups import spawn_coin_burst, update_coins
from world_objects import (
    Chest, Zone, Lift, CrumblePlatform, Pendulum, Rockfall, AmbushRoom,
    Torch, BouncePad, Liquid, LightBridge, Sign,
)
from ambient import CaveAmbience
from ruins import RuinsAmbience
from throne import ThroneAmbience
from throne_room import ThroneRoom
from chapel import ChapelAmbience
import Player
from lighting import FlashlightOverlay, DarkAreaOverlay
from minimap import Minimap
from screen_fx import ScreenFX, SHAKE_DEFAULT_INTENSITY

# Basement intro: player spawns this many px above the floor and drops in
BASEMENT_DROP_HEIGHT = 160.0
BASEMENT_LIGHT_OPEN_TIME = 0.8
BASEMENT_INTRO_FAILSAFE = 3.0

# Main world spawn: Tiled object layer 'start'; without it, x below on the ground
MAIN_WORLD_FALLBACK_X = 100.0
RIFT_ARRIVAL_DROP = 48.0   # 教學關過場進主世界：從 start 上方這麼高落下
from bosses import Sans, Vergil
from enemies import Slimer, ENEMY_CLASSES
from audio_manager import get_audio
from VFX import (
    draw_debug_boxes,
    HealVFX,
    PortalTeleportVFX,
    draw_floating_prompt_box,
    DimensionalRiftVFX,
    FloatingTextVFX,
)


MAIN_WORLD_PATH = "map/main_world.tmx"
TUTORIAL_PATH = "map/tutorial.tmx"
# After the Judgement Hall talk, the Sans fight takes place in this dedicated arena map
SANS_ARENA_PATH = "map/sans_arena.tmx"
SANS_ARENA_SPAWN_X = 280.0

# Map filenames containing these keywords are treated as Boss Arenas (fixed camera, Boss fight)
BOSS_ARENA_KEYWORDS = ("boss1arena", "boss1_arena", "boss1", "bass1", "boss2_arena")
# 史萊姆 Boss 場：地圖檔名 -> Boss 代號（enemies 圖層的史萊姆全死就算打倒）
SLIME_BOSS_ARENAS = {"boss3_arena": "boss3", "boss4_arena": "boss4", "boss5_arena": "boss5"}
FINAL_BOSS_ID = "boss5"   # 打倒這隻就進結局
ENDING_DELAY = 2.0        # 打倒最終 Boss 後幾秒進 THE END

# Delay (in seconds) after defeating the final Boss (Vergil) before showing THE END screen
VICTORY_RETURN_DELAY = 3.0
GAME_END_DELAY = 2.0

# Optional custom triggers per map
MAP_TRIGGERS = {}


# 鏡頭平滑跟隨的速度：越大追得越快（每秒縮短距離的比例，約 1/速度 秒追上大半）
CAMERA_FOLLOW_X = 10.0
CAMERA_FOLLOW_Y = 6.0

SPIKE_BOUNCE = 480.0      # 踩到尖刺往上彈的速度 (px/s)
PENDULUM_KNOCKBACK = 420.0   # 被擺錘打到往旁邊飛的速度 (px/s)
PENDULUM_BOUNCE = 300.0      # 被擺錘打到往上彈的速度 (px/s)
ROCK_KNOCKBACK = 260.0       # 被落石砸到往旁邊飛的速度 (px/s)
ROCK_BOUNCE = 220.0          # 被落石砸到往上彈的速度 (px/s)
FALL_DAMAGE_HEIGHT = 600.0   # 落差超過這個高度 (px) 落地就扣血（約一層樓）
FALL_DAMAGE_PER_STEP = 10    # 每 FALL_DAMAGE_HEIGHT 扣幾滴血
FALL_TELEPORT_JUMP = 200.0   # 一幀位置跳超過這麼多 = 傳送 / 換圖 / 重生，不算墜落
LIQUID_SLOW = 0.5            # 泡在水 / 毒沼裡的移動速度倍率
LIQUID_MAX_FALL = 220.0      # 泡在水裡最快往下沉的速度 (px/s)
POISON_TICK = 0.8            # 毒沼每隔幾秒扣一次血
LIGHT_REVEAL_RADIUS = 120.0  # 玩家身邊多遠內的光之橋會被照出來 (px)
TORCH_GLOW = (90, 45, 10)    # 火把光暈顏色
CRYSTAL_GLOW = (20, 70, 90)  # 水晶礦光暈顏色
MUSHROOM_GLOW = (15, 60, 55) # 發光蘑菇光暈顏色
POISON_GLOW = (25, 55, 10)   # 毒沼光暈顏色
BRIDGE_GLOW = (30, 50, 70)   # 光之橋光暈顏色
SIGN_GLOW = (60, 40, 15)     # 告示牌光暈顏色
# main_world 二樓：地圖沒畫 zones 的 zone=dark 時用這個範圍（2F 天花板 y=1456 到 2F 地板底 y=2144）
MAIN_WORLD_2F_DARK_Y = (1456, 2144)
MAIN_WORLD_3F_COLD_Y = (784, 1312)   # 三樓：天花板（4F 地板底下）到地板
MAIN_WORLD_4F_CORRUPT_Y = (0, 624)   # 四樓：地圖最上面到 4F 地板
# boss2_arena 沒畫 zones 的 zone=light_shaft 時，照背景圖三扇窗的位置用這三道光（矩形左上＝窗戶）
BOSS2_DEFAULT_SHAFTS = ((371, 300, 180, 372), (631, 300, 220, 372), (936, 300, 180, 372))
ZONE_MSG_TIME = 2.0   # 門、開關的提示文字顯示幾秒


class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode(
            (WIDTH, HEIGHT), pygame.RESIZABLE | pygame.SCALED
        )
        pygame.display.set_caption("INDIE CROSS")
        self._disable_windows_ime()
        self.clock = pygame.time.Clock()
        self.running = True
        self.audio = get_audio()

        # Global pixel fonts (rendered with antialias=False)
        self.font_big = get_pixel_font(55)
        self.font_small = get_pixel_font(22)
        self.font_hud = get_pixel_font(16)
        self.font_prompt = get_pixel_font(16)
        # Crisp pixel fonts (antialias=False) for programmatic Boss Title Card ('The weakest ?' / 'Sans')
        self.font_title_sub = get_pixel_font(40)
        self.font_title_main = get_pixel_font(96)
        self.title_card_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

        # Load default & dedicated Sans Judgement Hall background images
        try:
            if os.path.exists("Background/cloud_back .jpg"):
                bg_img = pygame.image.load("Background/cloud_back .jpg").convert()
            else:
                bg_img = pygame.image.load(
                    "asset/Legacy-Fantasy - High Forest 2.3/Background/Background.png"
                ).convert()
            self.background = pygame.transform.scale(bg_img, (WIDTH, HEIGHT))
        except Exception:
            self.background = pygame.Surface((WIDTH, HEIGHT))
            self.background.fill((20, 20, 35))

        try:
            if os.path.exists("assets/backgrounds/sans_bg.png"):
                sans_raw = pygame.image.load("assets/backgrounds/sans_bg.png").convert()
                self.sans_background = pygame.transform.scale(sans_raw, (WIDTH, HEIGHT))
            else:
                self.sans_background = self.background
        except Exception:
            self.sans_background = self.background

        try:
            if os.path.exists("assets/backgrounds/outpost_bg.png"):
                outpost_raw = pygame.image.load("assets/backgrounds/outpost_bg.png").convert()
                self.outpost_background = pygame.transform.scale(outpost_raw, (WIDTH, HEIGHT))
            else:
                self.outpost_background = self.sans_background
        except Exception:
            self.outpost_background = self.sans_background

        # Dedicated World Surface for 1.15x Camera Zoom-in (decoupled from top-layer HUD)
        self.world_surface = pygame.Surface((WIDTH, HEIGHT))

        self.pause_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.pause_overlay.fill((0, 0, 0, 150))

        # Perfect Parry background dimming layer & pre-allocated speed line surface
        self.parry_dim_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.speed_line_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

        # Pre-computed radial speed lines for Perfect Parry
        self.speed_line_specs = []
        num_lines = 76
        for i in range(num_lines):
            ang = (i / num_lines) * math.tau + random.uniform(-0.018, 0.018)
            inner_ratio = random.uniform(0.36, 0.54)
            thickness = random.choice([2, 2, 3, 4])
            self.speed_line_specs.append((ang, inner_ratio, thickness))

        # INDIE CROSS Dimensional Rift Main Menu, Shared Settings Panel & Pause Menu
        self.main_menu = MainMenu()
        self.settings_menu = Menu(
            "SETTINGS",
            ["BACK"],
            fill_background=False,
            sliders=[
                {"key": "master", "label": "MASTER VOLUME"},
                {"key": "bgm", "label": "BGM / MUSIC"},
                {"key": "sfx", "label": "SFX / COMBAT"},
            ],
        )
        self.in_menu_settings = False
        self.menu_fade_active = False
        self.menu_fade_alpha = 0.0
        self.menu_fade_action = None
        self.pause_menu = Menu(
            "PAUSED",
            ["BACK TO GAME", "RESTART", "MAIN MENU", "QUIT"],
            fill_background=False,
            sliders=[
                {"key": "master", "label": "MASTER VOLUME"},
                {"key": "bgm", "label": "BGM / MUSIC"},
                {"key": "sfx", "label": "SFX / COMBAT"},
            ],
        )

        # Camera offset & zoom state
        self.camera_x = 0
        self.camera_y = 0
        self.zoom_scale = 1.0
        self.zoom_focus_world = [WIDTH / 2.0, HEIGHT / 2.0]

        self.state = State.MENU
        self.debug_mode = False  # Press F1 or TAB to toggle Debug Wireframes & God Mode

        # Tutorial prompt dialog state
        self.prompt_selection = 0  # 0: YES, 1: NO
        self.prompt_buttons = {}
        self.is_tutorial = False
        self.tutorial_manager = None

        # Transition Manager & Portal Triggers
        self.transition = TransitionManager(fade_speed=460.0)
        self.is_transitioning = False
        self.triggers = []
        self.transition_cooldown = 0.0

        # Checkpoints & Soul-like Respawn tracking
        self.checkpoints = []
        self.active_checkpoint = None
        self.respawn_map_path = MAIN_WORLD_PATH
        self.respawn_position = (140.0, 640.0)
        self.checkpoint_msg_timer = 0.0

        # Boss arena victory timer, ending timer & main world Boss defeat flag
        self.victory_timer = 0.0
        self.ending_timer = 0.0
        self.main_boss_defeated = False

        # Bullet Time, Hitstop, Screen Dimming, Screen Shake & Stage Clear timers
        self.time_scale = 1.0
        self.bullet_time_timer = 0.0
        self.screen_dim_timer = 0.0
        # 震動 / 閃光 / 壓暗 / 頓幀（screen_fx.py）
        self.fx = ScreenFX()
        self.intro_letterbox_ratio = 0.0
        self.rift_cutscene_active = False
        self.rift_cutscene_timer = 0.0
        self.rift_cutscene_stage = 0
        self.rift_pos = [0.0, 0.0]
        self.flashlight = FlashlightOverlay()
        self.dark_overlay = DarkAreaOverlay()   # zones 的 zone=dark（main_world 二樓）
        self._reset_basement_intro()
        self.rift_blackout_alpha = 0
        self.dialogue_box = DialogueBox()
        self.npcs = []
        self.chests = []
        self.opened_chests = set()   # 開過的 chest_id，死亡重生不清除，開新遊戲才清除
        self._chest_owner = {}       # chest_id -> 地圖檔名，用來檢查重複
        self.zones = []
        self.lifts = []
        self.crumbles = []
        self.pendulums = []
        self.rockfalls = []
        self.pogo_orbs = []
        self.ambushes = []
        self.torches = []
        self.dark_areas = []         # [(Rect, darkness)]，_load_dark_areas 填
        self.signs = []
        self.bounce_pads = []
        self.liquids = []
        self.light_bridges = []
        self.ambience = CaveAmbience()
        self.ruins = RuinsAmbience()  # 三樓破舊大殿：冷色調、灰塵、碎屑、冷霧、漏水（_load_ruins 填）
        self.throne = ThroneAmbience()  # 四樓王座廳：越走越紅、火星、國王光、王座牆心跳（_load_throne 填）
        self.chapel = ChapelAmbience()  # boss2_arena 教堂：窗光、灰塵、跟著 Vergil 階段變化（_load_chapel 填）
        self._poison_timer = 0.0
        self._fall_peak_y = None      # 這次在空中的最高點（y 越小越高）
        self._fall_last_y = None
        self.throne_room = ThroneRoom()  # 四樓王座房間：開門前看不到、開門演出（_load_throne_room 填）
        self.opened_doors = set()    # 打開過的門，死亡重生不清除，開新遊戲才清除
        self.zone_msg = ""           # 畫面上方的提示文字（門鎖住、開關啟動）
        self.zone_msg_timer = 0.0
        # Shop purchase counts per item id (kept across death respawns, cleared on new game)
        self.shop_purchases = {}
        self.shop = Shop()
        # spawn_ids of regular enemies that already dropped coins (each drops once per game)
        self.coin_looted_ids = set()
        self.coins_group = pygame.sprite.Group()
        self._tracked_mobs = []
        self.outpost_cleared = False
        self.outpost_barrier_rect = None
        self.judgement_hall_lock_rect = None
        self.sans_encounter_started = False
        self.saved_cleared_enemies = {}
        self.boss_defeated = {"sans": False, "vergil": False, "boss3": False, "boss4": False, "boss5": False}
        self.flags = self._default_flags()
        self.talked = {}   # 跟哪些 NPC 說過話
        self.cleared_stages = {}
        self.level_cleared = False
        self.stage_cleared = False
        self.portal_unlock_banner_timer = 0.0

        self.current_map_path = MAIN_WORLD_PATH
        self.game_map = None
        self.boss = None
        self.hud = None
        self.minimap = Minimap()
        self.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)

    def _disable_windows_ime(self):
        """
        Disable Pygame text input & detach Windows IME from the game HWND so pressing
        Shift never triggers Chinese/English IME popups or eats gameplay key events!
        """
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass
        if sys.platform == "win32":
            try:
                hwnd = pygame.display.get_wm_info().get("window")
                if hwnd:
                    ctypes.windll.imm32.ImmAssociateContext(hwnd, 0)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Map, Floor Height Lookup, Checkpoints, Portals & Enemy Reset
    # ------------------------------------------------------------------
    def resolve_map_path(self, map_filename: str) -> str:
        """Resolve map path across root and map/ folder (supports boss1/bass1 naming)"""
        candidates = [
            map_filename,
            os.path.join("map", map_filename),
            os.path.join("map", os.path.basename(map_filename)),
            map_filename.replace("boss1", "bass1"),
            os.path.join("map", map_filename.replace("boss1", "bass1")),
            os.path.join(
                "map", os.path.basename(map_filename).replace("boss1", "bass1")
            ),
        ]
        for p in candidates:
            if os.path.exists(p):
                return p
        return map_filename

    def load_map(self, map_path: str, allow_placeholder=False) -> GameMap:
        resolved = self.resolve_map_path(map_path)
        print(f"[Map System] Loading map: {resolved}")
        return GameMap(resolved, allow_placeholder=allow_placeholder)

    def map_name(self):
        return os.path.basename(self.current_map_path).lower()

    def is_basement(self):
        return "basement" in self.map_name()

    def _reset_basement_intro(self):
        """Clear basement drop-in intro state; flashlight fully open."""
        self.basement_intro_active = False
        self.basement_intro_stage = ""  # "falling" -> "opening"
        self.basement_intro_timer = 0.0
        self.basement_intro_x = 0.0
        if hasattr(self, "flashlight"):
            self.flashlight.set_open_progress(1.0)

    def _start_basement_intro(self):
        self.basement_intro_active = True
        self.basement_intro_stage = "falling"
        self.basement_intro_timer = 0.0
        self.basement_intro_x = self.player.pos_x
        self.flashlight.set_open_progress(0.0)

    def _update_basement_intro(self, raw_dt):
        """Locked drop -> land (sfx + shake) -> flashlight flickers on -> unlock."""
        self.basement_intro_timer += raw_dt
        if self.basement_intro_stage == "falling":
            self.player.velocity_x = 0.0
            self.player.holding_move_key = False
            self.player.update(
                dt=raw_dt,
                raw_dt=raw_dt,
                active_hitboxes=self.active_hitboxes,
                vfx_group=self.vfx_group,
                map_width=self.game_map.width,
            )
            # Lock horizontal drift from held keys
            self.player.pos_x = self.basement_intro_x
            self.player.sync_boxes()
            landed = self.player.on_ground
            if landed or self.basement_intro_timer >= BASEMENT_INTRO_FAILSAFE:
                if landed:
                    self.audio.play_sfx("land")
                    self.fx.shake(4.0, 0.25)
                self.basement_intro_stage = "opening"
                self.basement_intro_timer = 0.0
        elif self.basement_intro_stage == "opening":
            t = self.basement_intro_timer
            if t < 0.05:
                p = 0.3          # 接觸不良：先閃一下
            elif t < 0.10:
                p = 0.1
            else:
                k = min(1.0, (t - 0.10) / (BASEMENT_LIGHT_OPEN_TIME - 0.10))
                p = 0.1 + 0.9 * (1.0 - (1.0 - k) ** 3)
            self.flashlight.set_open_progress(p)
            if t >= BASEMENT_LIGHT_OPEN_TIME:
                self._reset_basement_intro()
        else:
            self._reset_basement_intro()

        self.fx.update(raw_dt)
        for vfx in list(self.vfx_group):
            vfx.update(raw_dt)
        self.update_camera(raw_dt)
        self.hud.update(raw_dt)

    def is_sans_arena(self):
        return "sans_arena" in self.map_name()

    def is_vergil_arena(self):
        name = self.map_name()
        return any(k in name for k in BOSS_ARENA_KEYWORDS)

    def is_boss_arena(self):
        return self.is_sans_arena() or self.is_vergil_arena()

    def slime_arena_boss_id(self):
        """史萊姆 Boss 場回傳 Boss 代號（boss3 / boss4 / boss5），其他地圖回傳 None。"""
        name = os.path.splitext(self.map_name())[0]
        return SLIME_BOSS_ARENAS.get(name)

    def is_boss_intro_active(self):
        """True while the current Boss is playing its opening INTRO cutscene."""
        return bool(
            self.boss is not None
            and self.boss.alive()
            and getattr(self.boss, "state", "") == "INTRO"
        )

    def is_main_world(self):
        return "main_world" in self.map_name()

    def check_stage_clear_condition(self):
        """
        Evaluate the current stage's Exit Portal unlock condition:
        - Tutorial: Gate 2 open (Parry Turret shattered & all tutorial zones cleared)
        - Main World (Seamless Slime Outpost -> Judgement Hall): Sans defeated!
        - Boss Arenas (Sans / Vergil): Boss defeated (is_dead == True)
        """
        if self.is_tutorial:
            return bool(
                self.tutorial_manager is not None
                and getattr(self.tutorial_manager, "gate5_open", False)
            )
        if self.is_main_world():
            return self.boss_defeated.get("sans", False) or (
                self.sans_encounter_started
                and self.boss is not None
                and (getattr(self.boss, "is_dead", False) or not self.boss.alive())
            )
        if self.is_boss_arena():
            return self.boss is not None and (
                getattr(self.boss, "is_dead", False) or not self.boss.alive()
            )
        if self.slime_arena_boss_id():
            # 史萊姆 Boss 場：沒有活著的史萊姆就算過關（沒放史萊姆時直接過關，不會卡住）
            return not any(getattr(m, "hp", 0) > 0 for m in self.regular_enemies)
        return True

    def get_floor_y_at(self, x: float, default=640) -> int:
        """
        Find the true ground surface Y coordinate directly beneath horizontal coordinate x.
        Prevents spawning entities on high floating platforms when a ground floor exists below.
        """
        if not self.game_map or not getattr(self.game_map, "collisions", None):
            return default

        matching_tops = []
        for rect in self.game_map.collisions:
            # Ignore vertical boundary walls (very tall & narrow)
            if rect.height > 300 and rect.width < 120:
                continue
            if rect.left <= x <= rect.right:
                matching_tops.append(rect.top)

        if matching_tops:
            # Choose the lowest ground floor at this X (so entities don't get stuck on high roofs)
            return max(matching_tops)

        # Fallback: find the widest ground collision box in the map
        floor_candidates = [
            r.top
            for r in self.game_map.collisions
            if r.width >= 200 and r.top >= 450
        ]
        if floor_candidates:
            return max(floor_candidates)
        return default

    def get_floor_y(self, default=640):
        return self.get_floor_y_at(240.0, default=default)

    def _floor_below(self, x, y):
        """x 位置、y 以下（含 y）最近的地面頂端；找不到就用最低的地面。"""
        tops = [
            r.top
            for r in self.game_map.collisions
            if r.left <= x <= r.right
            and r.top >= y - 1
            and not (r.height > 300 and r.width < 120)   # 跟 get_floor_y_at 一樣略過高瘦的牆
        ]
        if tops:
            return min(tops)
        return self.get_floor_y_at(x, default=int(y))

    def _convert_tiled_portals_to_triggers(self):
        """
        Convert Tiled portals into MapTrigger objects:
        - 'hole' in main_world.tmx: hidden jump-triggered warp to basement.tmx (always open, no image)
        - All other portals: interactive '[E] Enter Portal' triggers locked until stage enemies/boss are cleared
        - Portals with require_boss (sans / vergil): locked until that boss is defeated
        """
        triggers = list(MAP_TRIGGERS.get(self.map_name(), []))
        if not self.game_map or not getattr(self.game_map, "portals", None):
            return triggers

        has_enemies = bool(
            self.is_tutorial
            or self.is_main_world()
            or self.is_boss_arena()
            or self.slime_arena_boss_id()
        )

        for portal in self.game_map.portals:
            p_rect = portal["rect"]
            target_map = self.resolve_map_path(portal["target_map"])
            raw_sx = portal.get("spawn_x")
            raw_sy = portal.get("spawn_y")
            sx = 140.0 if raw_sx is None else float(raw_sx)
            # None = 未在 Tiled 設定，切換地圖後用 get_floor_y_at(sx) 取得地面高度
            sy = None if raw_sy is None else float(raw_sy)
            portal_name = (portal.get("name") or "").strip().lower()

            if portal_name == "hole":
                trigger_mode = "hole_jump"
                unlocked = True
                hidden = True
                display_name = "hole"
            else:
                trigger_mode = "interact"
                unlocked = bool(self.level_cleared) or (not has_enemies)
                hidden = False
                display_name = portal.get("name") or "Portal"

            require_boss = portal.get("require_boss") or ""
            if require_boss:
                unlocked = bool(self.boss_defeated.get(require_boss, False))

            triggers.append(
                MapTrigger(
                    rect=p_rect,
                    target_map=target_map,
                    spawn_pos=(sx, sy),
                    require_boss_dead=False,
                    name=display_name,
                    unlocked=unlocked,
                    trigger_mode=trigger_mode,
                    hidden=hidden,
                    require_boss=require_boss,
                )
            )
            # 地洞 requires=has_flashlight：旗標 True 才打得開（_sync_hole_locks 每幀更新）
            triggers[-1].requires_flag = portal.get("requires", "") if trigger_mode == "hole_jump" else ""
        return triggers

    def _sync_hole_locks(self):
        """有 requires 的地洞：旗標是 True 才打開。"""
        flags = self.get_story_flags()
        for trigger in self.triggers:
            need = getattr(trigger, "requires_flag", "")
            if need:
                trigger.unlocked = bool(flags.get(need, False))

    def _hole_under_player(self):
        """玩家站在哪個地洞上（不管有沒有解鎖）。"""
        pr = self.player.collision_rect
        for t in self.triggers:
            if t.trigger_mode == "hole_jump" and t.rect.colliderect(pr):
                return t
        return None

    def _locked_hole_under_player(self):
        """玩家站在一個還沒打開（缺旗標）的地洞上時回傳它。"""
        player_rect = self.player.collision_rect
        for trigger in self.triggers:
            if (
                getattr(trigger, "requires_flag", "")
                and not trigger.is_open()
                and trigger.rect.colliderect(player_rect)
            ):
                return trigger
        return None

    def _portal_boss_pending(self, trigger):
        """True when this portal needs a boss (require_boss) that is not defeated yet."""
        return bool(trigger.require_boss) and not self.boss_defeated.get(
            trigger.require_boss, False
        )

    def _rebuild_sprite_groups(self):
        """
        Keep self.enemies and self.all_sprites cleanly synced across Player, Boss, and Slimers.
        NOTE: Check HP (> 0) rather than pygame.sprite.Sprite.alive(), because a newly
        instantiated Sprite has alive() == False until it is added to a Sprite Group!
        """
        self.enemies = pygame.sprite.Group()
        self.all_sprites = pygame.sprite.Group(self.player)
        if self.boss is not None and getattr(self.boss, "boss_health", 0) > 0:
            self.enemies.add(self.boss)
            self.all_sprites.add(self.boss)
        for mob in self.regular_enemies:
            if getattr(mob, "hp", 0) > 0:
                self.enemies.add(mob)
                self.all_sprites.add(mob)
        for orb in getattr(self, "pogo_orbs", []):    # 地圖上的下劈水晶球（zones 的 pogo_orb）
            self.enemies.add(orb)
            self.all_sprites.add(orb)

    def spawn_boss(self, boss_cls=Sans, floor_y=None, start_x=1520):
        """Spawn the specified Boss class (Sans for Level 1, Vergil for Level 2) with map collision binding."""
        if floor_y is None:
            floor_y = self.get_floor_y_at(start_x, default=640)
        self.boss = boss_cls(
            self.player,
            start_x=start_x,
            ground_y=floor_y,
            game_map=self.game_map,
        )
        self._rebuild_sprite_groups()
        if self.hud is not None:
            self.hud.boss = self.boss
            self.hud.boss_display_hp = float(self.boss.boss_health)

    def _get_regular_enemy_spawn_specs(self):
        """
        Return regular enemy spawn specs (list of dicts) for the current map.
        Maps with a Tiled 'enemies' layer use it; otherwise the hard-coded main_world spawns:
        - Main World Practice Zone 1 (before Checkpoint 1 & Sans): 2 Slimers spaced 170px apart
          below the y=560 / y=496 one-way platforms for 2x Pogo bounce practice.
        - Main World Practice Zone 2 (between Checkpoint 2 & Level 2 Vergil Portal): 2 Slimers
          spaced 155px apart below the y=584 / y=488 one-way shortcut platforms.
        """
        map_key = self.map_name()
        slime_boss = self.slime_arena_boss_id()
        if slime_boss and self.boss_defeated.get(slime_boss, False):
            return []   # 這個史萊姆 Boss 已經打倒，不再生出來
        enemies_data = getattr(self.game_map, "enemies_data", None)
        if enemies_data:
            specs = []
            for data in enemies_data:
                if data.get("ambush"):        # 伏擊房觸發時才生（_start_ambush）
                    continue
                specs.append(
                    {
                        "spawn_id": f"{map_key}:enemy_{data['id']}",
                        "cls": self._enemy_class(data),
                        "x": data["x"],
                        "y": data["y"],
                        "patrol_range": data["patrol_range"],
                        "is_outpost": data["is_outpost"],
                        "snap_to_floor": False,  # Tiled 的點就是腳底，可以放在平台或樓上
                    }
                )
            return specs

        return []

    def _enemy_class(self, data):
        """enemies 圖層的 enemy 屬性 -> 小怪類別；不認得的用 Slimer。"""
        cls = ENEMY_CLASSES.get(data["enemy"])
        if cls is None:
            map_warn(
                self.current_map_path,
                f"圖層 enemies 的小怪（物件 id={data['id']}）的 enemy='{data['enemy']}' 不認得。"
                f"請改成 enemy={' 或 enemy='.join(ENEMY_CLASSES)}（string）。目前用 slimer。",
            )
            cls = Slimer
        return cls

    def _outpost_spawn_count(self):
        """Number of regular enemy spawns marked is_outpost."""
        return sum(1 for spec in self._get_regular_enemy_spawn_specs() if spec["is_outpost"])

    def _outpost_alive_count(self):
        """Regular enemies still alive that belong to the Slime Outpost."""
        return sum(
            1
            for m in self.regular_enemies
            if m.alive() and getattr(m, "is_outpost", False)
        )

    def _drop_coins_from_dead_mobs(self):
        """
        Compare last frame's regular enemies with now: any whose hp <= 0 drops 3-6 coins
        at its corpse, once (mob.coins_dropped) and once per spawn_id per game
        (self.coin_looted_ids), so respawned-but-unsaved enemies cannot be farmed.
        Removal from the group alone (map switch / respawn) never counts as a death.
        """
        for mob in self._tracked_mobs:
            if getattr(mob, "hp", 1) > 0 or getattr(mob, "coins_dropped", False):
                continue
            mob.coins_dropped = True
            spawn_id = getattr(mob, "spawn_id", None)
            if spawn_id is not None and spawn_id in self.coin_looted_ids:
                continue
            if spawn_id is not None:
                self.coin_looted_ids.add(spawn_id)
            n = spawn_coin_burst(
                mob.pos_x, mob.pos_y - 4, self.game_map, self.coins_group
            )
            print(f"[Coins] {spawn_id} dropped {n} coins at ({int(mob.pos_x)}, {int(mob.pos_y)})")
        self._tracked_mobs = list(self.regular_enemies)

    def _reset_coin_tracking(self):
        """Clear coins on the ground and the death-tracking list (map switch / respawn)."""
        self.coins_group.empty()
        self._tracked_mobs = []

    def respawn_regular_enemies(self):
        """
        Respawn regular enemies (Slimers) at their initial spawn_pos, SKIPPING any
        enemies already persisted as defeated in self.saved_cleared_enemies at a Checkpoint!
        NEVER resets or alters the current Boss (Sans / Vergil).
        """
        self._reset_coin_tracking()
        for mob in list(self.regular_enemies):
            if hasattr(mob, "_clear_contact_hitbox"):
                mob._clear_contact_hitbox()
            mob.kill()
        self.regular_enemies.empty()
        # 伏擊中死掉 / 重生：柵欄打開、回到還沒觸發（打完的不會再來）
        for a in self.ambushes:
            if a.state == "active":
                a.state = "idle"
                a.mobs = []
                self._set_ambush_gates(a, False)

        cleared_ids = self.saved_cleared_enemies.get(self.map_name(), set())
        self.regular_enemy_spawns = self._get_regular_enemy_spawn_specs()
        for spec in self.regular_enemy_spawns:
            if spec["spawn_id"] in cleared_ids:
                continue
            feet_y = spec["y"]
            if spec["snap_to_floor"]:
                feet_y = self.get_floor_y_at(spec["x"], default=int(feet_y))
            mob = spec["cls"](
                self.player,
                start_x=spec["x"],
                ground_y=feet_y,
                game_map=self.game_map,
                patrol_range=spec["patrol_range"],
            )
            mob.spawn_id = spec["spawn_id"]
            mob.is_outpost = spec["is_outpost"]
            self.regular_enemies.add(mob)

        self._rebuild_sprite_groups()

    def reset_level_enemies(self, include_boss=True):
        """
        Enemy & Boss State Reset:
        - Always respawns regular enemies (Slimers) at their spawn_pos.
        - Only resets Boss when include_boss=True (used on Player Death Respawn).
        """
        self._reset_coin_tracking()
        if not include_boss:
            self.respawn_regular_enemies()
            return

        self.active_hitboxes.clear()
        for vfx in list(self.vfx_group):
            if not isinstance(vfx, (HealVFX, PortalTeleportVFX)):
                vfx.destroy()

        if self.is_tutorial:
            return

        self.respawn_regular_enemies()

        if self.is_sans_arena():
            if self.boss_defeated.get("sans", False):
                # Sans is already defeated — NEVER resurrect him on Checkpoint respawn!
                self.boss = None
                self.spawn_boss_victory_checkpoint()
                self.audio.stop_bgm(fadeout_ms=400)
            else:
                boss_x = 1180.0
                floor_y = self.get_floor_y_at(boss_x, default=784)
                if (
                    self.boss is not None
                    and isinstance(self.boss, Sans)
                    and self.boss.alive()
                ):
                    self.boss.game_map = self.game_map
                    self.boss.spawn_x = float(boss_x)
                    self.boss.spawn_y = float(floor_y)
                    self.boss.reset()
                else:
                    self.spawn_boss(boss_cls=Sans, floor_y=floor_y, start_x=boss_x)
        elif self.is_vergil_arena():
            if self.boss_defeated.get("vergil", False):
                # Vergil is already defeated — NEVER resurrect him on Checkpoint respawn!
                self.boss = None
                self.spawn_boss_victory_checkpoint()
                self.audio.stop_bgm(fadeout_ms=400)
            else:
                px = getattr(self.player, "pos_x", 280.0)
                boss_x = min(float(self.game_map.width - 260), max(860.0, px + 420.0))
                floor_y = self.get_floor_y_at(boss_x, default=656)
                if (
                    self.boss is not None
                    and isinstance(self.boss, Vergil)
                    and self.boss.alive()
                ):
                    self.boss.game_map = self.game_map
                    self.boss.spawn_x = float(boss_x)
                    self.boss.spawn_y = float(floor_y)
                    self.boss.reset()
                else:
                    self.spawn_boss(boss_cls=Vergil, floor_y=floor_y, start_x=boss_x)
        elif self.is_main_world():
            # Reset Judgement Hall encounter cleanly if player died before defeating Sans
            if not self.boss_defeated.get("sans", False):
                self.sans_encounter_started = False
                self.dialogue_box.active = False
                if (
                    self.judgement_hall_lock_rect is not None
                    and self.judgement_hall_lock_rect in self.game_map.collisions
                ):
                    self.game_map.collisions.remove(self.judgement_hall_lock_rect)
                self.judgement_hall_lock_rect = None
                self.audio.stop_bgm(fadeout_ms=600)
                self._spawn_peaceful_judgement_sans()
            else:
                self.boss = None

        self._rebuild_sprite_groups()

        if self.hud is not None:
            self.hud.boss = self.boss
            self.hud.boss_display_hp = (
                float(self.boss.boss_health) if self.boss is not None else 0.0
            )

    def _spawn_peaceful_judgement_sans(self):
        """Spawn Sans peacefully waiting inside Judgement Hall (x=3080) for [E] Talk interaction."""
        boss_x = 3080.0
        floor_y = self.get_floor_y_at(boss_x, default=656)
        self.spawn_boss(boss_cls=Sans, floor_y=floor_y, start_x=boss_x)
        self.boss.arena_left_x = 2160.0
        self.boss.arena_right_x = 3580.0
        self.boss.start_pre_battle_wait()

    def update_camera(self, raw_dt=None):
        """raw_dt=None：直接對準（開新遊戲、換地圖、重生）；有 raw_dt：平滑跟隨。"""
        # Stage 3 (Vergil 1376x768) uses fixed centered camera;
        # During Boss INTRO cutscene, smoothly pan & lock camera dead-center onto the Boss!
        # Otherwise smoothly follow player within map (or Judgement Hall) bounds.
        if self.is_vergil_arena():
            self.camera_x = (self.game_map.width - WIDTH) // 2
            self.camera_y = (self.game_map.height - HEIGHT) // 2
            self._cam_fx, self._cam_fy = float(self.camera_x), float(self.camera_y)
            return

        max_cam_x = max(0, self.game_map.width - WIDTH)
        max_cam_y = max(0, self.game_map.height - HEIGHT)

        if self.is_boss_intro_active() and self.boss is not None:
            boss_rect = getattr(self.boss, "hurtbox", self.boss.rect)
            target_x = max(0.0, min(float(max_cam_x), float(boss_rect.centerx - WIDTH // 2)))
            target_y = max(0.0, min(float(max_cam_y), float(boss_rect.centery - HEIGHT // 2)))
            lerp_k = 1.0 if raw_dt is None else min(1.0, raw_dt * 8.0)
            self.camera_x = int(round(self.camera_x + (target_x - self.camera_x) * lerp_k))
            self.camera_y = int(round(self.camera_y + (target_y - self.camera_y) * lerp_k))
            self._cam_fx, self._cam_fy = float(self.camera_x), float(self.camera_y)
            return

        player_rect = getattr(self.player, "collision_rect", self.player.rect)
        cam_x, cam_y = self.game_map.get_camera_offset(player_rect, WIDTH, HEIGHT)
        if (
            self.is_main_world()
            and self.sans_encounter_started
            and not self.boss_defeated.get("sans", False)
        ):
            cam_x = max(2110, cam_x)
        if raw_dt is None and not self.throne_room.cutscene:
            self.throne_room.inside = None       # 瞬間移動：明暗直接切換，不淡入淡出
        cam_x = self.throne_room.clamp_camera(cam_x, self.player, max_cam_x)   # 王座房間裡外分開

        if raw_dt is None or not hasattr(self, "_cam_fx"):
            self._cam_fx, self._cam_fy = float(cam_x), float(cam_y)
        else:
            # 指數平滑：跟幀率無關，離越遠移越快
            self._cam_fx += (cam_x - self._cam_fx) * (1.0 - math.exp(-CAMERA_FOLLOW_X * raw_dt))
            self._cam_fy += (cam_y - self._cam_fy) * (1.0 - math.exp(-CAMERA_FOLLOW_Y * raw_dt))
        self.camera_x = int(round(self._cam_fx))
        self.camera_y = int(round(self._cam_fy))

    def spawn_boss_victory_checkpoint(self, play_vfx=True):
        """
        Reveal this map's victory Checkpoint after defeating a Boss (Sans / Vergil).
        Victory checkpoints are drawn in Tiled (checkpoints layer, bool property
        `victory`) and stay hidden until now. Fallback: if the map has none, spawn
        one dynamically beside the Arena Exit Portal and warn in the console.
        """
        victory_cps = [cp for cp in self.checkpoints if cp.is_boss_victory_cp]
        if victory_cps:
            for cp in victory_cps:
                if cp.hidden:
                    cp.hidden = False
                    if play_vfx and self.vfx_group is not None:
                        self.vfx_group.add(
                            HealVFX(cp.spawn_pos[0], cp.spawn_pos[1], duration=0.95)
                        )
                    print(f"[Boss Victory] Revealed Tiled checkpoint {cp.name} at {cp.spawn_pos}")
            return

        print(
            f"[Boss Victory] WARNING: {self.map_name()} has no Tiled checkpoint with "
            f"'victory' = true; spawning a fallback one. Please draw it in Tiled."
        )

        # Anchor beside the first visible [E] portal (never a hidden 'hole_jump' warp)
        anchor = next(
            (
                t
                for t in self.triggers
                if t.trigger_mode == "interact" and not t.hidden
            ),
            None,
        )
        if anchor is not None:
            portal_cx = anchor.rect.centerx
            cp_x = max(160.0, float(portal_cx - 150))
        else:
            cp_x = float(self.game_map.width * 0.5)

        default_y = 784 if self.is_sans_arena() else 656
        floor_y = self.get_floor_y_at(cp_x, default=default_y)
        cp_rect = pygame.Rect(0, 0, 56, 96)
        cp_rect.midbottom = (int(round(cp_x)), int(floor_y))

        cp = Checkpoint(order=100, rect=cp_rect, name="Victory Checkpoint", is_victory=True)
        cp.hidden = False
        self.checkpoints.append(cp)

        if play_vfx and self.vfx_group is not None:
            self.vfx_group.add(HealVFX(cp.spawn_pos[0], cp.spawn_pos[1], duration=0.95))
        print(f"[Boss Victory] Dynamic Checkpoint spawned at {cp.spawn_pos}")

    def setup_map_state(self):
        """Configure Stage (Tutorial / Stage 1 Slime / Stage 2 Sans / Stage 3 Vergil), Checkpoints, Portals & HUD"""
        map_key = self.map_name()
        self.is_tutorial = "tutorial" in map_key
        self.victory_timer = 0.0
        self._reset_coin_tracking()
        # Persist per-stage level_cleared flag across Checkpoint refreshes & death respawns!
        self.level_cleared = bool(self.cleared_stages.get(map_key, False))
        self.stage_cleared = self.level_cleared
        self.portal_unlock_banner_timer = 0.0
        self.tutorial_manager = None

        # Load checkpoints from the current .tmx map
        self.checkpoints = load_checkpoints(
            self.resolve_map_path(self.current_map_path)
        )
        # Main world: keep the victory checkpoint visible after reloads once Sans is beaten
        # (Tiled ones only: self.triggers still belongs to the previous map here)
        if self.is_main_world() and getattr(self, "boss_defeated", {}).get("sans", False):
            for cp in self.checkpoints:
                if cp.is_boss_victory_cp:
                    cp.hidden = False

        if self.is_tutorial:
            self.boss = None
            self.regular_enemies.empty()
            self.enemies = pygame.sprite.Group()
            self.all_sprites = pygame.sprite.Group(self.player)
            self.tutorial_manager = GuidedTutorialManager(self)
        elif self.is_sans_arena():
            # Stage 2 Dedicated 1.2x Sans Boss Arena: Spawn SANS only if not yet defeated
            self.regular_enemies.empty()
            if not self.boss_defeated.get("sans", False) and not self.level_cleared:
                boss_x = 1180.0
                floor_y = self.get_floor_y_at(boss_x, default=784)
                self.spawn_boss(boss_cls=Sans, floor_y=floor_y, start_x=boss_x)
            else:
                self.boss = None
                self.level_cleared = True
                self.stage_cleared = True
                self._rebuild_sprite_groups()
        elif self.is_vergil_arena():
            # Stage 3 Final Boss Arena: Spawn VERGIL only if not yet defeated
            self.regular_enemies.empty()
            if not self.boss_defeated.get("vergil", False) and not self.level_cleared:
                px = getattr(self.player, "pos_x", 280.0)
                boss_x = min(float(self.game_map.width - 260), max(860.0, px + 420.0))
                floor_y = self.get_floor_y_at(boss_x, default=656)
                self.spawn_boss(boss_cls=Vergil, floor_y=floor_y, start_x=boss_x)
            else:
                self.boss = None
                self.level_cleared = True
                self.stage_cleared = True
                self._rebuild_sprite_groups()
        elif self.is_main_world():
            # Seamless Stage 1: Golden Antechamber / Slime Outpost -> Judgement Hall / Sans (x=2120..3680)
            self.boss = None
            self.sans_encounter_started = False
            self.dialogue_box.active = False
            self.outpost_barrier_rect = None
            self.judgement_hall_lock_rect = None
            self.respawn_regular_enemies()
            if self._outpost_alive_count() == 0:
                self.outpost_cleared = True
            if self.boss_defeated.get("sans", False):
                self.level_cleared = True
                self.stage_cleared = True
            else:
                # Spawn Sans peacefully waiting inside Judgement Hall for [E] Talk interaction!
                self._spawn_peaceful_judgement_sans()
        else:
            # basement 等其他地圖：沒有 enemies 圖層時不會生出任何怪
            self.boss = None
            self.respawn_regular_enemies()

        self.triggers = self._convert_tiled_portals_to_triggers()

        # If this stage was already cleared earlier, keep all Portals permanently unlocked
        # (except require_boss portals whose boss is still alive)
        if self.level_cleared:
            for trigger in self.triggers:
                if self._portal_boss_pending(trigger):
                    continue
                trigger.unlocked = True
                trigger.unlock_anim_timer = 0.65
            if self.is_boss_arena() or self.slime_arena_boss_id():
                self.spawn_boss_victory_checkpoint()
                self.audio.stop_bgm(fadeout_ms=1100)
        self._sync_hole_locks()

        # Manage Boss Arena BGM (Sans Megalovania at 20% lower base vol 0.32 / Vergil Theme 0.40)
        if self.is_sans_arena() and not self.boss_defeated.get("sans", False) and not self.level_cleared:
            self.audio.play_bgm("sans_theme", volume=0.32)
        elif self.is_vergil_arena() and not self.boss_defeated.get("vergil", False) and not self.level_cleared:
            self.audio.play_bgm("vergil_theme", volume=0.40)
        else:
            self.audio.stop_bgm(fadeout_ms=900)

        if self.hud is not None:
            self.hud.reset(self.player, self.boss, is_tutorial=self.is_tutorial)

        self.npcs = self._build_npcs()
        self.chests = self._build_chests()
        self.zones = self._build_zones()
        self.lifts = [
            Lift(d["rect"], d["stops"], d["speed"], d["wait"])
            for d in getattr(self.game_map, "lifts_data", [])
        ]
        # 崩塌平台：先拿掉上一輪放進去的，再全部重建（重生、換圖都會復原）
        for c in self.crumbles:
            self._set_platform(c.rect, False)
        self.crumbles = [
            CrumblePlatform(d) for d in self.game_map.zones_data if d["zone"] == "crumble"
        ]
        for c in self.crumbles:
            self._set_platform(c.rect, True)
        self.pendulums = [
            Pendulum(d) for d in self.game_map.zones_data if d["zone"] == "pendulum"
        ]
        self.rockfalls = [
            Rockfall(d) for d in self.game_map.zones_data if d["zone"] == "rockfall"
        ]
        # 下劈水晶球：放進 enemies 才打得到、彈得起來（教學關不用，它有自己的）
        old_orbs = self.pogo_orbs
        self.pogo_orbs = [
            PogoTargetOrb(d["rect"].centerx, d["rect"].centery)
            for d in self.game_map.zones_data if d["zone"] == "pogo_orb"
        ]
        if (self.pogo_orbs or old_orbs) and not self.is_tutorial:
            for orb in old_orbs:
                orb.kill()
            self._rebuild_sprite_groups()
        # 伏擊房
        for a in self.ambushes:
            self._set_ambush_gates(a, False)
        self.ambushes = []
        ambush_enemies = [e for e in getattr(self.game_map, "enemies_data", []) if e.get("ambush")]
        for d in self.game_map.zones_data:
            if d["zone"] != "ambush":
                continue
            key = f"{self.map_name()}:{d['id']}"
            room = AmbushRoom(d, key, cleared=key in self.opened_doors)
            if not any(room.rect.collidepoint(e["x"], e["y"] - 1) for e in ambush_enemies):
                map_warn(
                    self.current_map_path,
                    f"伏擊房（zones 物件 id={d['id']}）裡面沒有伏擊小怪。請在圖層 enemies 的這個矩形裡"
                    f"放史萊姆，加屬性 ambush=true（bool）。目前這間伏擊房不會觸發。",
                )
                room.state = "cleared"
            self.ambushes.append(room)
        for e in ambush_enemies:
            if not any(a.rect.collidepoint(e["x"], e["y"] - 1) for a in self.ambushes):
                map_warn(
                    self.current_map_path,
                    f"圖層 enemies 的小怪（物件 id={e['id']}）有 ambush=true，但不在任何伏擊房裡。"
                    f"請把它移進 zones 的 zone=ambush 矩形，或改成 ambush=false。目前它不會出現。",
                )
        # 地下室的東西：火把（點過的記在 opened_doors）、發光蘑菇、水 / 毒沼、光之橋
        zd = self.game_map.zones_data
        self.signs = [Sign(d) for d in zd if d["zone"] == "sign"]
        self.torches = []
        for d in zd:
            if d["zone"] == "torch":
                key = f"{self.map_name()}:{d['id']}"
                self.torches.append(Torch(d, key, lit=d.get("lit") or key in self.opened_doors))
        self.dark_areas = self._load_dark_areas(zd)
        self._load_ruins(zd)
        self._load_throne(zd)
        self._load_throne_room(zd)
        self._load_chapel(zd)
        for pad in self.bounce_pads:
            self._set_platform(pad.rect, False)
        self.bounce_pads = [BouncePad(d) for d in zd if d["zone"] == "bounce"]
        for pad in self.bounce_pads:
            self._set_platform(pad.rect, True)
        self.liquids = [Liquid(d) for d in zd if d["zone"] in ("water", "poison")]
        for lb in self.light_bridges:
            self._set_platform(lb.rect, False)
        self.light_bridges = [LightBridge(d) for d in zd if d["zone"] == "light_bridge"]
        self.ambience.reset()
        self._poison_timer = 0.0
        self.player.player_speed = PLAYER_SPEED
        self.zone_msg_timer = 0.0
        self._update_zone_walls()
        self._fall_peak_y = None
        self._fall_last_y = None

    def _update_lifts(self, dt):
        """移動升降平台；站在上面的玩家跟著一起移動。"""
        player = self.player
        pr = player.collision_rect
        for lift in self.lifts:
            riding = (
                player.on_ground
                and abs(pr.bottom - lift.rect.top) <= 2
                and pr.right > lift.rect.left + 2
                and pr.left < lift.rect.right - 2
            )
            dy = lift.update(dt)
            if riding:
                player.pos_y += dy
                if lift.moving:
                    # 移動中不讓玩家伸出平台，免得卡進旁邊樓層的地板
                    half = pr.width / 2
                    player.pos_x = max(lift.rect.left + half, min(lift.rect.right - half, player.pos_x))
                player.sync_boxes()

    def _set_ambush_gates(self, room, on):
        """伏擊房兩邊的柵欄放進 / 拿出 collisions（用 is 比對）。"""
        walls = self.game_map.collisions
        for gate in room.gates:
            idx = next((i for i, w in enumerate(walls) if w is gate), None)
            if on and idx is None:
                walls.append(gate)
            elif not on and idx is not None:
                del walls[idx]

    def _start_ambush(self, room):
        """柵欄關上，房間裡 ambush=true 的史萊姆出現。"""
        room.state = "active"
        room.mobs = []
        self._set_ambush_gates(room, True)
        for data in getattr(self.game_map, "enemies_data", []):
            if not data.get("ambush") or not room.rect.collidepoint(data["x"], data["y"] - 1):
                continue
            mob = self._enemy_class(data)(
                self.player,
                start_x=data["x"],
                ground_y=data["y"],
                game_map=self.game_map,
                patrol_range=data["patrol_range"],
            )
            mob.spawn_id = f"{self.map_name()}:enemy_{data['id']}"
            mob.is_outpost = False
            self.regular_enemies.add(mob)
            room.mobs.append(mob)
            if self.vfx_group is not None:
                self.vfx_group.add(PortalTeleportVFX(data["x"], data["y"]))
        self._rebuild_sprite_groups()
        self._show_zone_message("AMBUSH!")
        self.audio.play_sfx("encounter")
        self.fx.shake(5.0, 0.3)
        print(f"[Ambush] Started {room.zone_key}: {len(room.mobs)} slimes")

    def _update_ambushes(self, dt):
        for room in self.ambushes:
            room.update(dt)
            if room.should_trigger(self.player.collision_rect):
                self._start_ambush(room)
            elif room.state == "active" and all(getattr(m, "hp", 0) <= 0 for m in room.mobs):
                room.state = "cleared"
                self._set_ambush_gates(room, False)
                self.opened_doors.add(room.zone_key)     # 打完就記住，重生也不再觸發
                self._show_zone_message("The gates open.")
                self.audio.play_sfx("level_clear")
                print(f"[Ambush] Cleared {room.zone_key}")

    def _set_platform(self, rect, on):
        """把 rect 放進 / 拿出 game_map.platforms（用 is 比對，不會刪到一樣大小的別的平台）。"""
        plats = self.game_map.platforms
        idx = next((i for i, p in enumerate(plats) if p is rect), None)
        if on and idx is None:
            plats.append(rect)
        elif not on and idx is not None:
            del plats[idx]

    def _update_crumbles(self, dt):
        """崩塌平台：站上去會搖、碎掉；時間到長回來。"""
        pr = self.player.collision_rect
        for c in self.crumbles:
            event = c.update(dt, pr, self.player.on_ground)
            if event == "shake":
                self.audio.play_sfx("land")
            elif event == "broke":
                self._set_platform(c.rect, False)
                self.audio.play_sfx("jce_shatter")
            elif event == "back":
                self._set_platform(c.rect, True)

    def _build_zones(self):
        """Create Zone objects from the current map's Tiled 'zones' object layer."""
        zones = []
        for data in self.game_map.zones_data:
            if data["zone"] in ("crumble", "pendulum", "rockfall", "pogo_orb", "ambush",
                                "torch", "bounce", "water", "poison", "light_bridge", "sign", "dark",
                                "cold", "leak", "corrupt", "storm", "light_shaft", "hidden_room"):   # 另外處理（self.crumbles、self.ruins、self.throne 等）
                continue
            zone_key = f"{self.map_name()}:{data['id']}"
            zones.append(Zone(data, zone_key, opened=zone_key in self.opened_doors))
        if self.tutorial_manager is not None:      # 教學關最後的可破壞牆（位置跟 Gate 5 一樣）
            zones.append(self.tutorial_manager.break_wall)
        return zones

    def _update_zone_walls(self):
        """隱形牆、關著的門：要擋路就把牆放進 collisions，不用擋了就拿掉。"""
        flags = self.get_story_flags()
        walls = self.game_map.collisions
        for zone in self.zones:
            blocked = zone.blocks(flags)
            if blocked and zone.wall_rect is None:
                zone.wall_rect = pygame.Rect(zone.rect)
                walls.append(zone.wall_rect)
            elif not blocked and zone.wall_rect is not None:
                # 用 is 比對，才不會誤刪大小位置剛好一樣的普通牆
                for i, rect in enumerate(walls):
                    if rect is zone.wall_rect:
                        del walls[i]
                        break
                zone.wall_rect = None

    def _update_zones(self, raw_dt):
        self.zone_msg_timer = max(0.0, self.zone_msg_timer - raw_dt)
        player_rect = self.player.collision_rect
        for zone in self.zones:
            if (
                zone.kind == "flag"
                and not self.flags.get(zone.flag, False)
                and zone.rect.colliderect(player_rect)
            ):
                self.flags[zone.flag] = True
                print(f"[Zone] Flag '{zone.flag}' = True")
        for zone in self.zones:
            if zone.kind == "spike" and zone.rect.colliderect(self.player.hurtbox):
                self._hurt_by_spike(zone)
        flags = self.get_story_flags()
        for zone in self.zones:
            was_in = zone.can_interact
            zone.update(player_rect, flags, raw_dt)
            if not was_in and zone.can_interact:
                self.audio.play_sfx("prompt_pop")
        self._update_zone_walls()

    def _hit_breakable_walls(self):
        """玩家的攻擊判定框打到可破壞牆：扣一下，打碎就打開路。"""
        walls = [z for z in self.zones if z.kind in ("breakable", "crystal") and not z.opened and not z.locked]
        if not walls:
            return
        for hb in self.active_hitboxes:
            if not hb.active or hb.owner != "player":
                continue
            for wall in walls:
                if wall.opened or not hb.can_hit(wall) or not hb.rect.colliderect(wall.rect):
                    continue
                hb.register_hit(wall)                # 同一刀只算一下
                if wall.hit():
                    self.opened_doors.add(wall.zone_key)
                    self._update_zone_walls()
                    self.audio.play_sfx("jce_shatter")
                    if wall.kind == "crystal" and wall.coins > 0:    # 水晶礦：掉金幣
                        spawn_coin_burst(wall.rect.centerx, wall.rect.top, self.game_map,
                                         self.coins_group, count=wall.coins)
                    self.fx.shake(4.0, 0.25)
                    print(f"[Zone] Breakable wall broken: {wall.zone_key}")
                else:
                    self.audio.play_sfx("hit")

    def _load_dark_areas(self, zones_data):
        """zones 的 zone=dark：變暗的區域 [(rect, darkness)]，點亮的火把會照開。
        main_world 沒畫的話，用預設的二樓範圍。"""
        areas = [(pygame.Rect(d["rect"]), d["darkness"]) for d in zones_data if d["zone"] == "dark"]
        if not areas and self.is_main_world():
            top, bottom = MAIN_WORLD_2F_DARK_Y
            areas = [(pygame.Rect(0, top, self.game_map.width, bottom - top), DARK_AREA_DEFAULT_DARKNESS)]
            map_warn(
                self.current_map_path,
                f"二樓沒有變暗的範圍。請在圖層 zones 新增矩形蓋住整個二樓（x=0 y={top} "
                f"w={self.game_map.width} h={bottom - top}），屬性 zone=dark、"
                f"darkness={DARK_AREA_DEFAULT_DARKNESS}（int，選填，0～255）。"
                f"目前用程式預設範圍 y={top}～{bottom}、darkness={DARK_AREA_DEFAULT_DARKNESS}。",
            )
            if not any(areas[0][0].colliderect(t.rect) for t in self.torches):
                map_warn(
                    self.current_map_path,
                    f"二樓沒有火把。請在圖層 zones 新增點（掛在牆上、離地約 40，例如 x=1500 y=1960），"
                    f"屬性 zone=torch、flag=f2_torches（string，選填）、radius=160（float，選填）。"
                    f"目前二樓只有玩家身邊的光。",
                )
        return areas

    def _load_ruins(self, zones_data):
        """zones 的 zone=cold（冷色區）和 zone=leak（漏水點）。main_world 沒畫冷色區的話，用預設的三樓範圍。"""
        cold = [pygame.Rect(d["rect"]) for d in zones_data if d["zone"] == "cold"]
        leaks = [d for d in zones_data if d["zone"] == "leak"]
        if not cold and self.is_main_world():
            top, bottom = MAIN_WORLD_3F_COLD_Y
            cold = [pygame.Rect(0, top, self.game_map.width, bottom - top)]
            map_warn(
                self.current_map_path,
                f"三樓沒有冷色區。請在圖層 zones 新增矩形蓋住整個三樓（x=0 y={top} "
                f"w={self.game_map.width} h={bottom - top}，下緣貼地板），屬性 zone=cold。"
                f"目前用程式預設範圍 y={top}～{bottom}。",
            )
        if not leaks and self.is_main_world():
            map_warn(
                self.current_map_path,
                f"三樓沒有漏水點。請在圖層 zones 新增直的矩形（寬 16，上緣＝天花板 y={MAIN_WORLD_3F_COLD_Y[0]}、"
                f"下緣＝地板），屬性 zone=leak、interval=1.5（float，選填）、offset=0（float，選填）。"
                f"目前三樓不會滴水。",
            )
        self.ruins.load(cold, leaks, self.game_map)

    def _load_throne(self, zones_data):
        """zones 的 zone=corrupt（四樓王座廳色調）。越靠近通往 boss5_arena 的傳送門越紅。"""
        areas = [pygame.Rect(d["rect"]) for d in zones_data if d["zone"] == "corrupt"]
        if not areas and self.is_main_world():
            top, bottom = MAIN_WORLD_4F_CORRUPT_Y
            areas = [pygame.Rect(0, top, self.game_map.width, bottom - top)]
            map_warn(
                self.current_map_path,
                f"四樓沒有王座廳色調範圍。請在圖層 zones 新增矩形蓋住整個四樓（x=0 y={top} "
                f"w={self.game_map.width} h={bottom - top}），屬性 zone=corrupt。"
                f"目前用程式預設範圍 y={top}～{bottom}。",
            )
        focus = None
        if areas:
            for p in getattr(self.game_map, "portals", []) or []:
                r = pygame.Rect(p["rect"])
                if "boss5" in str(p.get("target_map", "")) and any(a.colliderect(r) for a in areas):
                    focus = r.center
                    break
            if focus is None:
                map_warn(
                    self.current_map_path,
                    "zone=corrupt 範圍裡沒有通往 boss5_arena.tmx 的傳送門。請在圖層 portals 放傳送門"
                    "（target=boss5_arena.tmx）。目前整區色調一樣深，也沒有王座牆心跳和傳送門氣場。",
                )
        storms = [pygame.Rect(d["rect"]) for d in zones_data if d["zone"] == "storm"]   # 選用，沒放就不下雨
        self.throne.load(areas, focus, storms)

    def _load_throne_room(self, zones_data):
        """zones 的 zone=hidden_room（王座門左邊的房間）。沒畫就用門的左邊到地圖左邊界。"""
        if self.throne_room.header is not None:      # 重生會再跑一次，先拿掉上一輪的石牆
            old = self.throne_room.header
            walls = self.game_map.collisions
            walls[:] = [w for w in walls if w is not old]
        door = next((z for z in self.zones if z.kind == "door" and z.requires == "has_throne_key"), None)
        if door is None or not self.is_main_world():
            self.throne_room.load(None, None)
            return
        d = door.rect
        rect = pygame.Rect(0, 0, d.left, d.bottom)
        drawn = next((pygame.Rect(z["rect"]) for z in zones_data if z["zone"] == "hidden_room"), None)
        if drawn is not None:
            if drawn.left < d.left and abs(drawn.right - d.left) <= 64 and drawn.top < d.bottom <= drawn.bottom + 64:
                rect = pygame.Rect(drawn.left, drawn.top, d.left - drawn.left, d.bottom - drawn.top)
            else:
                map_warn(
                    self.current_map_path,
                    f"圖層 zones 的 hidden_room 沒有貼著王座門的左邊。請把矩形右邊對齊門的左邊"
                    f"（x={d.left}）、下緣對齊門的底邊（y={d.bottom}），屬性 zone=hidden_room。"
                    f"目前用程式預設範圍 x=0 y=0 w={d.left} h={d.bottom}。",
                )
        self.throne_room.load(rect, door)
        if self.throne_room.header is not None:
            self.game_map.collisions.append(self.throne_room.header)

    def _start_throne_door_cutscene(self):
        """王座門打開：鎖住操作，播開門演出。"""
        p = self.player
        p.stop_block()
        p.velocity_x = 0.0
        p.knockback_vel_x = 0.0
        p.holding_move_key = False
        p.is_dashing = False
        p.dash_timer = 0.0
        p.is_attacking = False
        p.is_down_slashing = False
        p.is_drinking = False
        p._clear_attack_hitbox()
        self.bullet_time_timer = 0.0
        self.time_scale = 1.0
        self.zoom_scale = 1.0
        self.zone_msg_timer = 0.0                # 收掉「需要鑰匙」的提示
        self._throne_door_x = p.pos_x
        self.throne_room.start_cutscene(self.camera_x, self.camera_y)

    def _update_throne_door_cutscene(self, raw_dt):
        """演出中：世界暫停，只有玩家落地、特效、王座廳氣氛和鏡頭繼續動。"""
        p = self.player
        room = self.throne_room
        if not p.on_ground:
            p.update(dt=raw_dt, raw_dt=raw_dt, active_hitboxes=self.active_hitboxes,
                     vfx_group=self.vfx_group, map_width=self.game_map.width)
            p.pos_x = self._throne_door_x        # 按著方向鍵也不會飄走
            p.velocity_x = 0.0
        else:
            p.flip = room.door.rect.centerx < p.pos_x      # 面向門
            p.facing_right = not p.flip
            p.animator.play("idle")
            p._prev_anim_state = "idle"
            image = p.animator.update_get_image(p.animation_speed["idle"], dt_scale=raw_dt * 60.0)
            p.image = pygame.transform.flip(image, True, False) if p.flip else image
        p.sync_boxes()

        self.update_camera()                     # 先算出演出結束後鏡頭該在哪裡
        done = room.update_cutscene(raw_dt, self.fx, self.audio)
        self.intro_letterbox_ratio = room.letterbox()
        self.fx.update(raw_dt)
        for vfx in list(self.vfx_group):
            vfx.update(raw_dt)
        for hb in list(self.active_hitboxes):
            hb.update(raw_dt)
        if not done:
            cx, cy = room.cutscene_camera(self.camera_x, self.camera_y)
            self._cam_fx, self._cam_fy = cx, cy
            self.camera_x, self.camera_y = int(round(cx)), int(round(cy))
        w, h = self.world_surface.get_size()
        self.throne.update(raw_dt, self.camera_x, self.camera_y, w, h, p,
                           self.zones, self.triggers, fx=self.fx)
        self.hud.update(raw_dt)

    def _load_chapel(self, zones_data):
        """zones 的 zone=light_shaft（教堂窗光）。boss2_arena 沒畫的話，用背景三扇窗的預設位置。"""
        shafts = [pygame.Rect(d["rect"]) for d in zones_data if d["zone"] == "light_shaft"]
        if not shafts and self.map_name() == "boss2_arena.tmx":
            shafts = [pygame.Rect(r) for r in BOSS2_DEFAULT_SHAFTS]
            x, y, w, h = BOSS2_DEFAULT_SHAFTS[1]
            map_warn(
                self.current_map_path,
                f"沒有窗光。請在圖層 zones 新增矩形（左上＝窗戶、右下＝地板上的光斑，例如 x={x} y={y} "
                f"w={w} h={h}），屬性 zone=light_shaft。目前用程式預設的三道光。",
            )
        self.chapel.load(shafts, self.game_map)

    def _draw_dark_areas(self):
        """二樓這類局部變暗區：光源只有暗區裡點亮的火把（拿到手電筒後再加上手電筒）。"""
        cam_x, cam_y = self.camera_x, self.camera_y
        rects = [r for r, _ in self.dark_areas]
        ov = self.dark_overlay
        for torch in self.torches:
            if torch.lit and any(torch.rect.colliderect(r) for r in rects):
                ov.add_glow(torch.rect.centerx - cam_x, torch.rect.centery - cam_y, torch.radius, TORCH_GLOW)
        ov.draw(
            self.world_surface, self.dark_areas, self.player, cam_x, cam_y,
            has_flashlight=bool(self.flags.get("has_flashlight", False)),
            dt=getattr(self, "_last_dt", 1 / 60),
        )

    def _light_torch(self, torch):
        """點亮火把；同一組（同 flag）全部亮了就設旗標。"""
        torch.lit = True
        torch.can_interact = False
        self.opened_doors.add(torch.zone_key)
        self.audio.play_sfx("checkpoint_heal")
        print(f"[Torch] Lit {torch.zone_key}")
        if torch.flag and all(t.lit for t in self.torches if t.flag == torch.flag):
            if not self.flags.get(torch.flag, False):
                self.flags[torch.flag] = True
                self._show_zone_message("All the torches are lit.")
                self.audio.play_sfx("level_clear")
                print(f"[Torch] Group done: '{torch.flag}' = True")

    def _is_lit(self, rect):
        """rect 有沒有被光照到：玩家身邊、手電筒光束、點亮的火把。不是地下室就一律算亮。"""
        if not self.is_basement():
            return True
        p = self.player
        cx, cy = p.hurtbox.center
        nx = max(rect.left, min(cx, rect.right))
        ny = max(rect.top, min(cy, rect.bottom))
        if math.hypot(nx - cx, ny - cy) <= LIGHT_REVEAL_RADIUS:
            return True
        facing = -1 if getattr(p, "flip", False) else 1
        for px in (rect.left, rect.centerx, rect.right):          # 手電筒光束（扇形）
            dx = (px - cx) * facing
            dy = rect.centery - cy
            if 8 <= dx <= 360 and abs(dy) <= 14 + 96 * dx / 360:
                return True
        for t in self.torches:
            if t.lit:
                tx, ty = t.rect.center
                nx = max(rect.left, min(tx, rect.right))
                ny = max(rect.top, min(ty, rect.bottom))
                if math.hypot(nx - tx, ny - ty) <= t.radius:
                    return True
        return False

    def _update_cave_objects(self, dt, raw_dt):
        """玩家更新之前：火把、蘑菇、水、光之橋、氣氛粒子。"""
        pr = self.player.collision_rect
        for sign in self.signs:
            sign.update(pr)
        for torch in self.torches:
            was_in = torch.can_interact
            torch.update(dt, pr)
            if not was_in and torch.can_interact:
                self.audio.play_sfx("prompt_pop")
        for pad in self.bounce_pads:
            pad.update(dt, pr, self.player.on_ground)
        for liquid in self.liquids:
            liquid.update(dt)
        for lb in self.light_bridges:
            event = lb.update(dt, self._is_lit(lb.rect))
            if event == "on":
                self._set_platform(lb.rect, True)
            elif event == "off":
                self._set_platform(lb.rect, False)
        hb = self.player.hurtbox
        in_liquid = any(l.rect.colliderect(hb) for l in self.liquids)
        self.player.player_speed = PLAYER_SPEED * (LIQUID_SLOW if in_liquid else 1.0)
        if self.is_basement():
            w, h = self.world_surface.get_size()
            self.ambience.update(raw_dt, self.camera_x, self.camera_y, w, h)
        if self.ruins.active:
            w, h = self.world_surface.get_size()
            self.ruins.update(dt, self.camera_x, self.camera_y, w, h,
                              self.player.pos_y, shake=self.fx.shake_magnitude())
        if self.chapel.active:
            self.chapel.update(dt, self.boss, self.chests, fx=self.fx, player=self.player)
        if self.throne.active:
            w, h = self.world_surface.get_size()
            self.throne.update(dt, self.camera_x, self.camera_y, w, h, self.player,
                               self.zones, self.triggers, fx=self.fx)
        self.throne_room.update(raw_dt)
        # 三樓積水（zone=leak 下緣）：站在上面就濕滑
        p = self.player
        p.slippery = bool(p.on_ground and self.ruins.puddle_at(p.pos_x, p.pos_y))

    def _after_player_cave(self, dt):
        """玩家更新之後：踩到蘑菇就彈起來；泡在水裡下沉變慢；毒沼持續扣血；積水上跑會濺水。"""
        p = self.player
        pr = p.collision_rect
        puddle = self.ruins.puddle_at(p.pos_x, p.pos_y) if p.on_ground else None
        if puddle is not None:
            puddle.stir(p.pos_x, p.velocity_x, p.skidding, dt)
        for pad in self.bounce_pads:
            if (
                p.on_ground
                and abs(pr.bottom - pad.rect.top) <= 2
                and pr.right > pad.rect.left
                and pr.left < pad.rect.right
            ):
                p.velocity_y = -pad.power
                p.on_ground = False
                p.on_one_way_platform = False
                p.is_jumping = True
                p.pogo_bounce_count = 0
                p.air_dash_available = True
                pad.squash = 0.25
                self.audio.play_sfx("slime_hop")
        hb = p.hurtbox
        if any(l.rect.colliderect(hb) for l in self.liquids) and p.velocity_y > LIQUID_MAX_FALL:
            p.velocity_y = LIQUID_MAX_FALL
        poison = [l for l in self.liquids if l.kind == "poison" and l.rect.colliderect(hb)]
        if poison and p.player_hp > 0 and not p.is_teleporting:
            self._poison_timer -= dt
            if self._poison_timer <= 0.0:
                self._poison_timer = POISON_TICK
                dmg = max(l.damage for l in poison)
                if not p.god_mode:
                    p.player_hp = max(0, p.player_hp - dmg)
                    p.status_text = f"-{dmg} HP"
                    p.status_timer = 0.6
                    self.audio.play_sfx("player_death" if p.player_hp <= 0 else "player_hurt")
        else:
            self._poison_timer = 0.0      # 一踏進去就馬上扣第一下

    def _check_fall_damage(self):
        """從一層樓以上（FALL_DAMAGE_HEIGHT）掉下來落地就扣血；傳送、換圖、重生不算。"""
        p = self.player
        y = p.pos_y
        last = self._fall_last_y
        self._fall_last_y = y
        if last is None or abs(y - last) > FALL_TELEPORT_JUMP or p.is_teleporting or p.player_hp <= 0:
            self._fall_peak_y = None if p.on_ground else y
            return
        if not p.on_ground:
            self._fall_peak_y = y if self._fall_peak_y is None else min(self._fall_peak_y, y)
            return
        if self._fall_peak_y is None:
            return
        drop = y - self._fall_peak_y
        self._fall_peak_y = None
        if drop < FALL_DAMAGE_HEIGHT:
            return
        damage = FALL_DAMAGE_PER_STEP * int(drop // FALL_DAMAGE_HEIGHT)
        if not p.god_mode:
            p.player_hp = max(0, p.player_hp - damage)
            p.status_text = f"-{damage} HP"
            self.audio.play_sfx("player_death" if p.player_hp <= 0 else "player_hurt")
        p.status_timer = 0.6
        p.invincible_timer = max(p.invincible_timer, PLAYER_IFRAME_DURATION)
        self.fx.shake(5.0, 0.2)
        print(f"[Fall] dropped {drop:.0f}px -> -{damage} HP")

    def _hurt_by_spike(self, zone):
        """碰到尖刺：扣血、往上彈。"""
        self._hurt_by_trap(zone.damage)

    def _hurt_by_trap(self, damage, push_x=0.0, bounce=SPIKE_BOUNCE):
        """尖刺、擺錘、落石：扣血、彈開、無敵 0.6 秒；格擋擋不住。"""
        p = self.player
        if p.invincible_timer > 0.0 or p.is_teleporting or p.player_hp <= 0:
            return
        if not p.god_mode:
            p.player_hp = max(0, p.player_hp - damage)
            p.status_text = f"-{damage} HP"
            self.audio.play_sfx("player_death" if p.player_hp <= 0 else "player_hurt")
        p.status_timer = 0.6
        p.invincible_timer = PLAYER_IFRAME_DURATION
        p.velocity_y = -bounce
        if push_x:
            p.knockback_vel_x = push_x
        p.on_ground = False
        p.is_jumping = True

    def _show_zone_message(self, text):
        self.zone_msg = text
        self.zone_msg_timer = ZONE_MSG_TIME

    def _interact_zone(self, zone):
        """[E] on a door, a switch or an elevator."""
        if zone.kind == "elevator":
            if not self.get_story_flags().get(zone.requires, False):
                self._show_zone_message(zone.locked_text)
                self.audio.play_sfx("prompt_pop")
            else:
                x, y = zone.spawn
                if self.vfx_group is not None:
                    self.vfx_group.add(PortalTeleportVFX(self.player.pos_x, self.player.pos_y))
                self.player.teleport(x, y)
                self.update_camera()     # 直接對準，不要從舊樓層滑過去
                if self.vfx_group is not None:
                    self.vfx_group.add(PortalTeleportVFX(x, y))
                self.audio.play_sfx("portal_warp")
                print(f"[Zone] Elevator -> ({x:.0f}, {y:.0f})")
        elif zone.kind == "switch":
            self.flags[zone.flag] = True
            self._show_zone_message(zone.text)
            self.audio.play_sfx("checkpoint_heal")
            print(f"[Zone] Switch on: '{zone.flag}' = True")
        elif self.get_story_flags().get(zone.requires, False):
            zone.opened = True
            self.opened_doors.add(zone.zone_key)
            self._update_zone_walls()
            if zone is self.throne_room.door:
                self._start_throne_door_cutscene()
            else:
                self.audio.play_sfx("checkpoint_heal")
            print(f"[Zone] Door opened: {zone.zone_key}")
        else:
            self._show_zone_message(zone.locked_text)
            zone.shake_timer = 0.25          # 門晃一下
            self.audio.play_sfx("block")
        zone.can_interact = False        # 下一幀 update 會重新計算

    def _build_chests(self):
        """Create Chest objects from the current map's Tiled 'chests' object layer."""
        chests = []
        map_key = self.map_name()
        ids_here = set()
        for data in self.game_map.chests_data:
            chest_id = data["chest_id"]
            owner = self._chest_owner.setdefault(chest_id, map_key)
            if chest_id in ids_here or owner != map_key:
                map_warn(
                    self.current_map_path,
                    f"chest_id '{chest_id}' 重複了（另一個在 {owner}）。"
                    f"請在物件圖層 chests 改成全遊戲唯一的名字，例如 chest_id=f3_clock_room。"
                    f"目前同一個 chest_id 只能領一次金幣。",
                )
            ids_here.add(chest_id)
            chests.append(
                Chest(
                    chest_id,
                    data["coins"],
                    data["rect"],
                    opened=chest_id in self.opened_chests,
                    item=data.get("item", ""),
                    victory=data.get("victory", False),
                    # victory=true 的寶箱：這張圖的 Boss 打倒前不出現
                    hidden=bool(data.get("victory", False)) and not self.level_cleared,
                )
            )
        return chests

    def _build_npcs(self):
        """Create NPC objects from the current map's Tiled 'npcs' object layer."""
        npcs = []
        for data in self.game_map.npcs_data:      # NPC 只從 Tiled 的 npcs 圖層來
            rect = pygame.Rect(data["rect"])
            # Snap feet onto the ground if the Tiled object is placed slightly off
            floor_y = self.get_floor_y_at(rect.centerx, default=rect.bottom)
            if abs(rect.bottom - floor_y) <= 48:
                rect.bottom = int(floor_y)
            npcs.append(
                NPC(
                    name=data["name"],
                    rect=rect,
                    lines=data["lines"],
                    sprite_path=data.get("sprite"),
                    portrait_path=data.get("portrait"),
                    npc_type=data.get("type", "talk"),
                    npc_id=data.get("npc_id", ""),
                    **data.get("anim", {}),
                )
            )
        for n in npcs:
            if n.npc_id not in NPC_DIALOGUE and n.lines == ["..."]:
                map_warn(
                    self.current_map_path,
                    f"NPC '{n.name}' 沒有 dialogue 也沒有已知的 npc_id。"
                    f"請在物件圖層 npcs 的這個物件補上 npc_id（例如 butler）或 dialogue=台詞1|台詞2。"
                    f"目前台詞顯示 \"...\"。",
                )
        if npcs:
            print(
                "[NPC] Spawned: "
                + ", ".join(f"{n.name}({n.npc_type}) @ {n.rect.midbottom}" for n in npcs)
            )
        return npcs

    def _update_miner_visibility(self):
        """兩個礦工（B1、B3）一次只顯示一個。"""
        miners = sorted(
            (n for n in self.npcs if n.npc_id == "miner"), key=lambda n: n.rect.y
        )
        if len(miners) < 2:
            return                      # 只有一個（或沒有）：永遠顯示
        at_b3 = self.flags["reached_b3"]
        miners[0].visible = not at_b3   # y 最小 = 位置最高 = B1
        for n in miners[1:]:
            n.visible = at_b3           # 比較下面的 = B3

    def _can_talk_to_npcs(self):
        """No NPC conversations mid-air or during an active Boss fight."""
        if not self.player.on_ground:
            return False
        if (
            self.is_main_world()
            and self.sans_encounter_started
            and not self.boss_defeated.get("sans", False)
        ):
            return False
        if self.boss is not None and self.boss.alive() and not getattr(
            self.boss, "waiting_for_dialogue", False
        ) and self.is_boss_arena():
            return False
        return True

    def _start_npc_dialogue(self, npc):
        self.player.velocity_x = 0.0
        self.player.stop_block()
        self.dialogue_box.start(
            npc.get_lines(self.get_story_flags()),
            on_complete=lambda n=npc: self._on_npc_dialogue_finished(n),
            speaker=npc.name,
            portrait=npc.portrait,
            voice="sans_blip",
            highlight_last=False,
        )

    def _on_npc_dialogue_finished(self, npc):
        self.talked[npc.npc_id or npc.name] = True
        if npc.on_finish is not None:
            npc.on_finish()
        if npc.npc_type == "shop":
            self.open_shop(npc)

    def open_shop(self, npc=None):
        """Open the merchant shop overlay (pauses the game world while active)."""
        self.player.velocity_x = 0.0
        self.player.holding_move_key = False
        self.shop.open(self.player, self.shop_purchases)
        print(f"[Shop] Opened by '{getattr(npc, 'name', '?')}'")

    @staticmethod
    def _default_flags():
        return {
            "visited_f4": False,
            "elevator_on": False,
            "has_flashlight": False,
            "has_throne_key": False,
            "throne_boss_defeated": False,
            "reached_b3": False,
        }

    def get_story_flags(self):
        """給 NPC 台詞用的劇情進度。"""
        vergil = bool(self.boss_defeated.get("vergil", False))
        flags = dict(self.flags)
        flags["vergil_defeated"] = vergil
        flags["sans_defeated"] = bool(self.boss_defeated.get("sans", False))
        flags["boss3_defeated"] = bool(self.boss_defeated.get("boss3", False))
        flags["boss4_defeated"] = bool(self.boss_defeated.get("boss4", False))
        flags["throne_boss_defeated"] = bool(self.boss_defeated.get(FINAL_BOSS_ID, False))
        flags["opened_f2_chest"] = False      # 小任務 17 完成後再接上寶箱
        flags["talked"] = dict(self.talked)
        return flags

    def new_game(
        self,
        map_path=MAIN_WORLD_PATH,
        is_tutorial=False,
        spawn_pos=None,
        keep_progress=False,
    ):
        """Initialize a new game session"""
        self.is_tutorial = is_tutorial
        self.current_map_path = map_path
        self.game_map = self.load_map(map_path, allow_placeholder=True)

        if self.game_map.is_placeholder:
            # 暫代地圖跟原本的座標對不上，一律站在左邊的地板上
            spawn_x = 140.0
            spawn_y = float(self.get_floor_y_at(spawn_x, default=640))
        elif spawn_pos is not None:
            spawn_x, spawn_y = float(spawn_pos[0]), float(spawn_pos[1])
        elif is_tutorial:
            spawn_x = 96.0
            spawn_y = float(self.get_floor_y_at(spawn_x, default=640))
        elif self.map_name() == os.path.basename(MAIN_WORLD_PATH).lower():
            spawn_x, spawn_y = self._main_world_spawn()
        else:
            spawn_x = 140.0
            spawn_y = float(self.get_floor_y_at(spawn_x, default=640))

        if not keep_progress:
            self.checkpoints = []
            self.active_checkpoint = None
            self.main_boss_defeated = False
            self.outpost_cleared = False
            self.sans_encounter_started = False
            self.saved_cleared_enemies = {}
            self.boss_defeated = {"sans": False, "vergil": False, "boss3": False, "boss4": False, "boss5": False}
            self.flags = self._default_flags()
            self.talked = {}
            self.cleared_stages = {}
            self.level_cleared = False
            self.respawn_map_path = map_path
            self.respawn_position = (spawn_x, spawn_y)
            self.shop_purchases = {}
            self.coin_looted_ids = set()
            self.opened_chests = set()
            self.opened_doors = set()
        self.checkpoint_msg_timer = 0.0

        # CONTINUE (keep_progress) builds a fresh Player: carry the coins over
        old_player = getattr(self, "player", None)
        carried_coins = getattr(old_player, "coins", 0) if keep_progress else 0

        self.player = Player.Player(start_x=spawn_x, ground_y=spawn_y)
        self.player.coins = int(carried_coins)
        if keep_progress:
            # Re-apply permanent shop upgrades (flask capacity / max HP) to the new Player
            apply_saved_upgrades(self.player, self.shop_purchases)
        self.shop.close()
        self.player.god_mode = self.debug_mode
        self.player.game_map = self.game_map
        self.player.pos_y = float(spawn_y)
        self.player.sync_boxes()

        self.boss = None
        self.regular_enemies = pygame.sprite.Group()
        self.regular_enemy_spawns = []
        self.enemies = pygame.sprite.Group()
        self.all_sprites = pygame.sprite.Group(self.player)
        self.vfx_group = pygame.sprite.Group()
        self.coins_group = pygame.sprite.Group()
        self._tracked_mobs = []
        self.active_hitboxes = []

        self.time_scale = 1.0
        self.bullet_time_timer = 0.0
        self.fx.reset()
        self.screen_dim_timer = 0.0
        self.zoom_scale = 1.0
        self.is_transitioning = False
        self.transition_cooldown = 0.0
        self.ending_timer = 0.0
        self.rift_cutscene_active = False
        self.rift_cutscene_timer = 0.0
        self.rift_cutscene_stage = 0
        self.rift_blackout_alpha = 0
        self._reset_basement_intro()

        if self.hud is None:
            self.hud = HUD(self.player, self.boss, is_tutorial=self.is_tutorial)

        self.setup_map_state()
        self.update_camera()

    def _main_world_spawn(self):
        """主世界出生點：物件圖層 start 的位置（腳底）；沒有就用預設 x 的地面。"""
        if self.game_map.start_pos is not None:
            return self.game_map.start_pos
        x = MAIN_WORLD_FALLBACK_X
        return x, float(self.get_floor_y_at(x, default=640))

    def handle_map_switch(self, trigger):
        """
        Executed at the peak of a transition (full black screen or closed Iris Wipe):
        - If is_death_respawn: teleport player to last saved Checkpoint, restore full HP, and reset Boss/enemies
        - Otherwise: switch to target map, position player, and play arrival particle VFX
        """
        if getattr(trigger, "is_death_respawn", False):
            sx, sy = trigger.spawn_pos
            target_resolved = self.resolve_map_path(trigger.target_map)
            if target_resolved != self.resolve_map_path(self.current_map_path):
                try:
                    new_map = self.load_map(target_resolved)
                except Exception as exc:
                    # Keep the current map; respawn at a safe spot on it instead
                    print(f"[Map System] Failed to load {target_resolved}: {exc}")
                    first_cp = self._first_visible_checkpoint()
                    if first_cp is not None:
                        sx, sy = first_cp.respawn_pos
                    else:
                        sx = 140.0
                        sy = float(self.get_floor_y_at(sx, default=640))
                else:
                    self.current_map_path = target_resolved
                    self.game_map = new_map
                    self.player.game_map = self.game_map
                    self.setup_map_state()

            if sy is None:
                sy = float(self.get_floor_y_at(sx, default=640))
            self.player.ground_y = float(self.get_floor_y_at(sx, default=int(sy)))
            self.player.reset_state_on_respawn(sx, sy)
            self._reset_basement_intro()  # no drop-in on respawn; flashlight fully open
            self.reset_level_enemies()
            if self.hud is not None:
                self.hud.reset(
                    self.player, self.boss, is_tutorial=self.is_tutorial
                )
            self.vfx_group.add(
                HealVFX(self.player.pos_x, self.player.pos_y, duration=0.95)
            )
            self.update_camera()
        else:
            try:
                # change_map builds the new GameMap first and only mutates state on success
                change_map(self, trigger, GameMap)
            except Exception as exc:
                # Keep game_map / current_map_path / vfx_group / triggers; player stays put
                print(
                    f"[Map System] Failed to load {self.resolve_map_path(trigger.target_map)}: {exc}"
                )
                self.transition_cooldown = 0.85
                return
            sx, sy = trigger.spawn_pos
            if sy is None:
                sy = float(self.get_floor_y_at(sx, default=640))
            floor_y = self._floor_below(sx, sy)
            self.player.ground_y = float(floor_y)
            self.player.teleport(sx, min(float(sy), float(floor_y)))
            self.setup_map_state()
            self._reset_basement_intro()

            if self.is_basement():
                # Fell through the hole: drop in from mid-air, flashlight opens on landing
                self.player.pos_y = float(floor_y) - BASEMENT_DROP_HEIGHT
                self.player.velocity_x = 0.0
                self.player.velocity_y = 55.0
                self.player.on_ground = False
                self.player.sync_boxes()
                self._start_basement_intro()
                self.update_camera()
            else:
                self.update_camera()
                self.vfx_group.add(
                    PortalTeleportVFX(
                        self.player.pos_x,
                        self.player.pos_y,
                        duration=0.55,
                        mode="arrive",
                    )
                )
            self.transition.focus_screen_pos = (
                int(self.player.pos_x - self.camera_x),
                int(self.player.hurtbox.centery - self.camera_y),
            )

        self.transition_cooldown = 0.85

    @property
    def isTransitioning(self):
        return bool(self.is_transitioning or self.transition.is_transitioning)

    def begin_map_transition(self, trigger, mode="PORTAL", play_sfx=True):
        """Start a map transition with an atomic lock to prevent duplicate same-frame triggers."""
        if trigger is None:
            return False
        if (
            self.is_transitioning
            or self.transition.is_transitioning
            or self.player.is_teleporting
        ):
            return False

        self.is_transitioning = True
        self.player.is_teleporting = True
        into_basement = "basement" in os.path.basename(str(trigger.target_map)).lower()
        if into_basement:
            mode = "FALL"
            if play_sfx:
                self.audio.play_sfx("jump")
        else:
            if play_sfx:
                self.audio.play_sfx("portal_warp")
            self.vfx_group.add(
                PortalTeleportVFX(
                    self.player.pos_x,
                    self.player.pos_y,
                    duration=0.55,
                    mode="depart",
                )
            )
        focus_screen = (
            int(self.player.pos_x - self.camera_x),
            int(self.player.hurtbox.centery - self.camera_y),
        )
        self.transition.start(
            trigger,
            mode=mode,
            focus_screen_pos=focus_screen,
        )
        print(
            f"[Portal] Entering {trigger.name} -> {trigger.target_map} at {trigger.spawn_pos}"
        )
        return True

    # ------------------------------------------------------------------
    # [E] Key Interaction: Checkpoint Save/Heal & Portal Teleportation
    # ------------------------------------------------------------------
    def handle_interact_key(self):
        if self.isTransitioning or self.player.is_teleporting:
            return

        # 0. Active [E] Talk Interaction with Peaceful Sans in Judgement Hall
        if (
            self.is_main_world()
            and not self.sans_encounter_started
            and not self.boss_defeated.get("sans", False)
            and self.boss is not None
            and isinstance(self.boss, Sans)
            and self.boss.can_talk(self.player)
        ):
            self._trigger_seamless_sans_encounter()
            return

        # 0b. [E] Talk to a nearby NPC (shop NPCs open the shop when the talk ends)
        if self._can_talk_to_npcs():
            for npc in self.npcs:
                if npc.can_interact:
                    self._start_npc_dialogue(npc)
                    return

        # 1. Checkpoint Interaction ([E] Save & Heal)
        for cp in self.checkpoints:
            if cp.can_interact:
                self.active_checkpoint = cp
                self.respawn_map_path = self.current_map_path
                self.respawn_position = cp.respawn_pos
                cp.trigger_save()

                self.player.full_heal()
                self.player.parry_cooldown = 0.0
                self.player.pogo_bounce_count = 0
                self.audio.play_sfx("checkpoint_heal")

                self.vfx_group.add(
                    HealVFX(self.player.pos_x, self.player.pos_y, duration=0.90)
                )
                self.vfx_group.add(
                    HealVFX(cp.spawn_pos[0], cp.spawn_pos[1], duration=0.90)
                )

                # Persist all currently defeated regular enemies in Save State so they NEVER
                # resurrect on Checkpoint heal or subsequent death respawns!
                map_key = self.map_name()
                all_ids = {
                    spec["spawn_id"] for spec in self._get_regular_enemy_spawn_specs()
                }
                alive_ids = {
                    getattr(m, "spawn_id", None)
                    for m in self.regular_enemies
                    if m.alive()
                }
                cleared_now = all_ids - alive_ids
                if cleared_now:
                    self.saved_cleared_enemies.setdefault(map_key, set()).update(cleared_now)
                if self.is_main_world() and self._outpost_alive_count() == 0:
                    self.outpost_cleared = True

                print(
                    f"[Checkpoint] Saved & Healed at {cp.name} {cp.spawn_pos}; persisted {len(self.saved_cleared_enemies.get(map_key, ()))} cleared enemies."
                )
                return

        # 1b. Chest Interaction ([E] Open)
        for chest in self.chests:
            if chest.can_interact:
                coins = chest.open()
                self.player.coins += coins
                self.opened_chests.add(chest.chest_id)
                if chest.item:
                    self.flags[f"has_{chest.item}"] = True   # has_flashlight / has_throne_key
                    print(f"[Chest] Got item '{chest.item}'")
                for other in self.chests:   # 同一張圖有重複 chest_id 時一起打開
                    if other.chest_id == chest.chest_id:
                        other.opened = True
                        other.can_interact = False
                self.audio.play_sfx("checkpoint_heal")
                print(f"[Chest] Opened '{chest.chest_id}': +{coins} coins")
                return

        # 1b2. 火把（[E] 點亮）
        for torch in self.torches:
            if torch.can_interact:
                self._light_torch(torch)
                return

        # 1c. Door / Switch Interaction
        for zone in self.zones:
            if zone.can_interact:
                self._interact_zone(zone)
                return

        # 1d. 地洞：站在上面按 [E] 下去
        hole = self._hole_under_player()
        if hole is not None and self.transition_cooldown <= 0.0:
            if hole.is_open():
                self.begin_map_transition(hole)
            else:
                self._show_zone_message("It's too dark to go down.")
            return

        # 2. Portal Interaction ([E] Enter Portal)
        if self.transition_cooldown <= 0.0:
            portal_trigger = find_interactable_portal(
                self.player, self.triggers, self.boss
            )
            if portal_trigger is not None:
                if self.is_tutorial:
                    self.start_tutorial_rift_cutscene()
                    return
                self.begin_map_transition(portal_trigger)

    def update_checkpoints_and_portals(self, raw_dt):
        if self.checkpoint_msg_timer > 0.0:
            self.checkpoint_msg_timer = max(0.0, self.checkpoint_msg_timer - raw_dt)

        player_rect = self.player.collision_rect
        for cp in self.checkpoints:
            was_in = cp.can_interact
            cp.update(raw_dt, player_rect)
            if not was_in and cp.can_interact:
                self.audio.play_sfx("prompt_pop")

        for chest in self.chests:
            was_in = chest.can_interact
            chest.update(raw_dt, player_rect)
            if not was_in and chest.can_interact:
                self.audio.play_sfx("prompt_pop")

        self._update_zones(raw_dt)

        self._update_miner_visibility()
        for npc in self.npcs:
            was_in = npc.can_interact
            npc.update(raw_dt, player_rect)
            if not was_in and npc.can_interact:
                self.audio.play_sfx("prompt_pop")

        for trigger in self.triggers:
            was_in = trigger.can_interact
            trigger.update(raw_dt, player_rect)
            if not was_in and trigger.can_interact and trigger.is_open():
                self.audio.play_sfx("prompt_pop")

    def _first_visible_checkpoint(self):
        """Lowest-order checkpoint that is not a still-hidden victory checkpoint."""
        return next((cp for cp in self.checkpoints if not cp.hidden), None)

    def get_respawn_target(self):
        if self.active_checkpoint is not None:
            return self.respawn_map_path, self.active_checkpoint.respawn_pos
        first_cp = self._first_visible_checkpoint()
        if first_cp is not None:
            # checkpoints belong to the CURRENT map, so respawn on the current map
            return self.current_map_path, first_cp.respawn_pos
        return self.respawn_map_path, self.respawn_position

    def get_next_checkpoint(self):
        current = self.active_checkpoint.order if self.active_checkpoint else -(10**9)
        for cp in self.checkpoints:
            if cp.order > current and not cp.hidden:
                return cp
        return self.active_checkpoint

    def start_death_respawn(self):
        """Trigger Soul-like death respawn transition to last saved Checkpoint"""
        if self.isTransitioning:
            return

        target_map, spawn_pos = self.get_respawn_target()
        respawn_trigger = MapTrigger(
            rect=(0, 0, 0, 0),
            target_map=target_map,
            spawn_pos=spawn_pos,
        )
        respawn_trigger.is_death_respawn = True
        self.is_transitioning = True
        self.player.is_teleporting = True
        self.transition.start(
            respawn_trigger,
            mode="RESPAWN",
            banner_text="YOU DIED — Respawning at Checkpoint...",
        )
        print(f"[Soul-like Respawn] Respawning at {target_map} {spawn_pos}")

    def handle_boss_arena_outcome(self, raw_dt):
        """
        In Boss Arenas (Stage 2 Sans / Stage 3 Vergil):
        - Player death triggers Soul-like respawn at last Checkpoint.
        - Boss defeat unlocks the Arena Exit Portal (no abrupt auto-teleport).
        """
        if self.player.player_hp <= 0 and not self.debug_mode:
            self.start_death_respawn()
            return True
        return False

    def restart_game(self):
        if self.is_tutorial:
            self.new_game(map_path=TUTORIAL_PATH, is_tutorial=True)
        else:
            self.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)
        self.state = State.PLAYING

    # ------------------------------------------------------------------
    # Perfect Parry: Bullet Time, 1.15x Camera Zoom & Speed Lines
    # ------------------------------------------------------------------
    def trigger_bullet_time(self, focus_x=None, focus_y=None):
        self.fx.hitstop_timer = HITSTOP_DURATION
        self.screen_dim_timer = BULLET_TIME_DURATION + 0.15
        self.time_scale = BULLET_TIME_SCALE
        self.bullet_time_timer = BULLET_TIME_DURATION
        self.zoom_scale = PARRY_ZOOM_SCALE

        if focus_x is not None and focus_y is not None:
            self.zoom_focus_world = [float(focus_x), float(focus_y)]
        elif self.boss is not None and self.boss.alive():
            self.zoom_focus_world = [
                (self.player.pos_x + self.boss.pos_x) * 0.5,
                float(self.player.hurtbox.centery),
            ]
        else:
            self.zoom_focus_world = [
                float(self.player.pos_x),
                float(self.player.hurtbox.centery),
            ]

    def draw_text(self, text, font, color, center, surface=None):
        """Render crisp pixel text with antialias=False"""
        target = self.screen if surface is None else surface
        img = font.render(text, False, color)
        target.blit(img, img.get_rect(center=center))

    def draw_parry_speed_lines(self, target_surface):
        if self.time_scale >= 0.95 and self.fx.hitstop_timer <= 0.0:
            return

        fx = self.zoom_focus_world[0] - self.camera_x
        fy = self.zoom_focus_world[1] - self.camera_y
        fx = max(WIDTH * 0.25, min(WIDTH * 0.75, fx))
        fy = max(HEIGHT * 0.25, min(HEIGHT * 0.75, fy))

        intensity = min(1.0, (1.0 - self.time_scale) / (1.0 - BULLET_TIME_SCALE))
        alpha = int(215 * intensity)
        if alpha <= 10:
            return

        line_surf = self.speed_line_surface
        line_surf.fill((0, 0, 0, 0))
        outer_r = math.hypot(WIDTH, HEIGHT) * 0.75
        clear_rx = WIDTH * 0.52
        clear_ry = HEIGHT * 0.50

        for ang, inner_ratio, thick in self.speed_line_specs:
            cos_a = math.cos(ang)
            sin_a = math.sin(ang)
            r_in = inner_ratio * min(clear_rx, clear_ry) * (1.12 - 0.12 * intensity)
            x1 = fx + cos_a * r_in
            y1 = fy + sin_a * (r_in * 0.78)
            x2 = fx + cos_a * outer_r
            y2 = fy + sin_a * outer_r

            pygame.draw.line(
                line_surf,
                (6, 10, 22, alpha),
                (int(x1), int(y1)),
                (int(x2), int(y2)),
                thick,
            )

        target_surface.blit(line_surf, (0, 0))

    def _blit_world_with_zoom(self):
        if self.zoom_scale <= 1.001:
            self.screen.blit(self.world_surface, (0, 0))
            return

        crop_w = int(round(WIDTH / self.zoom_scale))
        crop_h = int(round(HEIGHT / self.zoom_scale))

        fx = self.zoom_focus_world[0] - self.camera_x
        fy = self.zoom_focus_world[1] - self.camera_y

        crop_x = max(0, min(WIDTH - crop_w, int(round(fx - crop_w * 0.5))))
        crop_y = max(0, min(HEIGHT - crop_h, int(round(fy - crop_h * 0.5))))

        sub_view = self.world_surface.subsurface((crop_x, crop_y, crop_w, crop_h))
        pygame.transform.scale(sub_view, (WIDTH, HEIGHT), self.screen)

    # ------------------------------------------------------------------
    # Main Loop: Events, Combat Collisions, Update, Draw
    # ------------------------------------------------------------------
    def has_saved_checkpoint(self):
        """True when the player has an active Checkpoint save available for CONTINUE."""
        return self.active_checkpoint is not None

    def _start_menu_fade(self, action):
        """Begin smooth 0.42s fade-to-black from Main Menu / Tutorial Prompt into gameplay."""
        if self.menu_fade_active:
            return
        self.menu_fade_active = True
        self.menu_fade_alpha = 0.0
        self.menu_fade_action = action

    def _execute_menu_fade_action(self):
        action = self.menu_fade_action
        self.menu_fade_active = False
        self.menu_fade_alpha = 0.0
        self.menu_fade_action = None
        self.in_menu_settings = False
        if action == "NEW_TUTORIAL":
            self.new_game(map_path=TUTORIAL_PATH, is_tutorial=True)
            self.state = State.PLAYING
        elif action == "NEW_WORLD":
            self.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)
            self.state = State.PLAYING
        elif action == "CONTINUE":
            target_map, spawn_pos = self.get_respawn_target()
            self.new_game(
                map_path=target_map,
                is_tutorial=("tutorial" in os.path.basename(target_map).lower()),
                spawn_pos=spawn_pos,
                keep_progress=True,
            )
            self.state = State.PLAYING

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == getattr(pygame, "WINDOWFOCUSGAINED", -1):
                self._disable_windows_ime()

            if self.menu_fade_active:
                continue

            # ---------- 1. INDIE CROSS Main Menu ----------
            if self.state == State.MENU:
                if self.in_menu_settings:
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                        self.in_menu_settings = False
                    else:
                        s_choice = self.settings_menu.handle_event(event)
                        if s_choice == "BACK":
                            self.in_menu_settings = False
                else:
                    choice = self.main_menu.handle_event(
                        event, has_save=self.has_saved_checkpoint()
                    )
                    if choice == "START GAME":
                        self._start_menu_fade("NEW_TUTORIAL")
                    elif choice == "CONTINUE" and self.has_saved_checkpoint():
                        self._start_menu_fade("CONTINUE")
                    elif choice == "SETTINGS":
                        self.in_menu_settings = True
                        self.settings_menu.selected = 0
                    elif choice == "QUIT":
                        self.running = False

            # ---------- 2. Guided Tutorial Prompt ----------
            elif self.state == State.TUTORIAL_PROMPT:
                if event.type == pygame.KEYDOWN:
                    if event.key in (
                        pygame.K_LEFT,
                        pygame.K_a,
                        pygame.K_UP,
                        pygame.K_w,
                    ):
                        self.prompt_selection = 0
                    elif event.key in (
                        pygame.K_RIGHT,
                        pygame.K_d,
                        pygame.K_DOWN,
                        pygame.K_s,
                    ):
                        self.prompt_selection = 1
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        self._start_menu_fade(
                            "NEW_TUTORIAL" if self.prompt_selection == 0 else "NEW_WORLD"
                        )
                    elif event.key == pygame.K_ESCAPE:
                        self.state = State.MENU

                elif event.type == pygame.MOUSEMOTION:
                    pos = event.pos
                    if self.prompt_buttons.get("YES") and self.prompt_buttons[
                        "YES"
                    ].collidepoint(pos):
                        self.prompt_selection = 0
                    elif self.prompt_buttons.get("NO") and self.prompt_buttons[
                        "NO"
                    ].collidepoint(pos):
                        self.prompt_selection = 1

                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    pos = event.pos
                    if self.prompt_buttons.get("YES") and self.prompt_buttons[
                        "YES"
                    ].collidepoint(pos):
                        self._start_menu_fade("NEW_TUTORIAL")
                    elif self.prompt_buttons.get("NO") and self.prompt_buttons[
                        "NO"
                    ].collidepoint(pos):
                        self._start_menu_fade("NEW_WORLD")

            # ---------- 3. Pause Menu ----------
            elif self.state == State.PAUSED:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.state = State.PLAYING
                else:
                    choice = self.pause_menu.handle_event(event)
                    if choice == "BACK TO GAME":
                        self.state = State.PLAYING
                    elif choice == "RESTART":
                        self.restart_game()
                    elif choice == "MAIN MENU":
                        self.audio.stop_bgm(fadeout_ms=600)
                        self.state = State.MENU
                    elif choice == "QUIT":
                        self.running = False

            # ---------- 4. Gameplay ----------
            elif self.state == State.PLAYING:
                # Shop overlay gets every event first (Esc closes the shop, not the pause menu)
                if self.shop.active:
                    self.shop.handle_event(event)
                    continue

                if self.dialogue_box.active:
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                        self.pause_menu.selected = 0
                        self.state = State.PAUSED
                    else:
                        self.dialogue_box.handle_event(event)
                    continue

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_m:
                        self.minimap.toggle()
                    if event.key in (pygame.K_F1, pygame.K_TAB):
                        self.debug_mode = not self.debug_mode
                        self.player.god_mode = self.debug_mode
                        MapTrigger.debug_open = self.debug_mode
                        state_str = (
                            "ON (God Mode Enabled)" if self.debug_mode else "OFF"
                        )
                        print(f"[DEBUG] Debug Mode: {state_str}")

                    # Debug shortcut: press K to defeat active Boss/enemies
                    if self.debug_mode and event.key == pygame.K_k:
                        for enemy in list(self.enemies):
                            if hasattr(enemy, "boss_health"):
                                enemy.boss_health = 0
                            if hasattr(enemy, "is_dead"):
                                enemy.is_dead = True
                            if hasattr(enemy, "clear_owned_attacks"):
                                enemy.clear_owned_attacks()
                            if hasattr(enemy, "_clear_contact_hitbox"):
                                enemy._clear_contact_hitbox()
                            enemy.kill()
                        print("[Debug] All enemies defeated")

                    if event.key == pygame.K_ESCAPE:
                        if not self.isTransitioning:
                            self.player.stop_block()
                            self.pause_menu.selected = 0
                            self.state = State.PAUSED

                    elif (
                        not self.player.is_teleporting
                        and not self.isTransitioning
                        and not self.is_boss_intro_active()
                        and not self.rift_cutscene_active
                        and not self.basement_intro_active
                        and not self.throne_room.cutscene
                    ):
                        if event.key == pygame.K_e:
                            self.handle_interact_key()
                        elif event.key == pygame.K_q:
                            self.player.start_dash()
                        elif event.key == pygame.K_r:
                            self.player.start_drink_flask()
                        elif event.key == pygame.K_SPACE:
                            keys = pygame.key.get_pressed()
                            down_held = bool(keys[pygame.K_s] or keys[pygame.K_DOWN])
                            self.player.jump(down_pressed=down_held)
                            if self.transition_cooldown <= 0.0:
                                hole_trigger = find_hole_jump_trigger(
                                    self.player,
                                    self.triggers,
                                    self.boss,
                                    jump_pressed=True,
                                )
                                if hole_trigger is not None:
                                    self.begin_map_transition(hole_trigger)
                                elif self._locked_hole_under_player() is not None:
                                    self._show_zone_message("It's too dark to go down.")

                elif (
                    event.type == pygame.MOUSEBUTTONDOWN
                    and not self.player.is_teleporting
                    and not self.isTransitioning
                    and not self.is_boss_intro_active()
                    and not self.rift_cutscene_active
                    and not self.basement_intro_active
                    and not self.throne_room.cutscene
                ):
                    if event.button == 1:
                        keys = pygame.key.get_pressed()
                        down_held = bool(keys[pygame.K_s] or keys[pygame.K_DOWN])
                        self.player.attack(down_pressed=down_held)
                    elif event.button == 3:
                        self.player.start_block()

                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button == 3:
                        self.player.stop_block()

            # ---------- 5. Game Over ----------
            elif self.state == State.GAME_OVER:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
                    self.state = State.MENU

            # ---------- 6. Ending Screen (THE END) ----------
            elif self.state == State.ENDING:
                if (
                    event.type == pygame.KEYDOWN
                    and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE)
                ) or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
                    self.audio.play_sfx("sheathe")
                    self.state = State.MENU

    def get_all_active_hitboxes(self):
        """
        Collect all active hitboxes from the shared list, the current Boss,
        AND all regular enemies (Slimers) via their unified `get_active_hitboxes()` interface.
        """
        combined = []
        seen = set()
        for hb in self.active_hitboxes:
            if hb.active and id(hb) not in seen:
                seen.add(id(hb))
                combined.append(hb)
        if self.boss is not None and hasattr(self.boss, "get_active_hitboxes"):
            for hb in self.boss.get_active_hitboxes():
                if hb.active and id(hb) not in seen:
                    seen.add(id(hb))
                    combined.append(hb)
        for mob in self.regular_enemies:
            if mob.alive() and hasattr(mob, "get_active_hitboxes"):
                for hb in mob.get_active_hitboxes():
                    if hb.active and id(hb) not in seen:
                        seen.add(id(hb))
                        combined.append(hb)
        return combined

    def resolve_combat_collisions(self):
        """Resolve active Hitbox collisions against Hurtboxes and ParryBoxes"""
        # Filter in-place so delayed projectile VFX holding a reference to
        # `self.active_hitboxes` never append to an orphaned list!
        self.active_hitboxes[:] = [hb for hb in self.active_hitboxes if hb.active]

        for hb in self.get_all_active_hitboxes():
            if not hb.active:
                continue

            if hb.owner == "player":
                for enemy in list(self.enemies):
                    if getattr(enemy, "waiting_for_dialogue", False) or getattr(enemy, "state", "") == "DYING":
                        continue
                    if (
                        enemy.alive()
                        and hb.can_hit(enemy)
                        and hb.rect.colliderect(enemy.hurtbox)
                    ):
                        hb.register_hit(enemy)
                        prev_stamina = getattr(enemy, "stamina", 0)
                        enemy.be_attacked(hb.damage)
                        dodged = (
                            prev_stamina > 0
                            and getattr(enemy, "stamina", 0) < prev_stamina
                        )
                        if not dodged:
                            self.audio.play_sfx("hit")
                        if hb.tag == "player_down_slash" and not dodged:
                            self.player.on_pogo_hit(vfx_group=self.vfx_group)

            elif hb.owner in ("boss", "enemy") and self.player.alive():
                attacker = getattr(hb, "source_entity", None)
                if attacker is None and hb.owner == "boss":
                    attacker = self.boss

                if (
                    attacker is None
                    or not attacker.alive()
                    or self.player.is_teleporting
                ):
                    continue

                is_sans_attack = getattr(hb, "tag", "").startswith("sans_")
                if not hb.can_hit(self.player):
                    continue

                hit_parry_box = (
                    self.player.is_blocking
                    and hb.rect.colliderect(self.player.parry_box)
                )
                hit_hurtbox = hb.rect.colliderect(self.player.hurtbox)

                if hit_parry_box or hit_hurtbox:
                    # Undertale Blue Attack rule: if NOT blocking and completely still on ground,
                    # Sky-Blue attacks pass harmlessly through the player!
                    if (
                        getattr(hb, "attack_type", "white") == "blue"
                        and not self.player.is_blocking
                        and self.player.is_completely_still()
                    ):
                        continue

                    outcome = self.player.take_hit(
                        hb, attacker=attacker, vfx_group=self.vfx_group
                    )
                    # For Sans attacks: unblocked hits ("kr_hit") do NOT add player to hit_targets
                    # so overlapping bones / Gaster Blaster beams keep draining 1 HP continuously!
                    if not is_sans_attack or outcome in ("parry", "block"):
                        hb.register_hit(self.player)

                    # Tutorial Parry Turret bolts cleanly destroy on hit, block, or perfect parry!
                    if (
                        getattr(hb, "tag", "") == "tutorial_bolt"
                        and outcome in ("hit", "block", "parry")
                    ):
                        vfx_owner = getattr(hb, "vfx_owner", None)
                        if vfx_owner is not None:
                            vfx_owner.destroy()

                    if outcome == "parry":
                        focus_x = (
                            self.player.parry_box.centerx * 0.65
                            + attacker.hurtbox.centerx * 0.35
                        )
                        focus_y = self.player.hurtbox.centery
                        self.trigger_bullet_time(focus_x=focus_x, focus_y=focus_y)
                        if attacker.alive() and hasattr(attacker, "on_parried"):
                            attacker.on_parried()

    def start_tutorial_rift_cutscene(self):
        """
        Launch Indie Cross Episode 1–inspired Dimensional Cross-Star Rift Swallow Cutscene
        at the end of the Tutorial Level (4-beat pacing, total duration 5.20s).
        """
        if self.rift_cutscene_active:
            return
        self.rift_cutscene_active = True
        self.rift_cutscene_timer = 0.0
        self.rift_cutscene_stage = 1
        self.rift_blackout_alpha = 0

        # Stop player & turn around in alert facing the tearing rift behind them
        self.player.velocity_x = 0.0
        self.player.velocity_y = 0.0
        self.player.holding_move_key = False
        self.player.is_attacking = False
        self.player.is_blocking = False
        self.player.facing_right = False
        self.player.flip = True
        self.player.sync_boxes()

        rx = self.player.pos_x - 105.0
        ry = self.player.pos_y - 112.0
        self.rift_pos = [rx, ry]
        self.vfx_group.add(DimensionalRiftVFX(rx, ry, duration=4.32, mode="swallow"))
        self.vfx_group.add(
            FloatingTextVFX(
                self.player.pos_x,
                self.player.hurtbox.top - 18,
                text="!?",
                color=(255, 85, 105),
                outline_color=(10, 8, 16),
                font_size=26,
                duration=1.35,
                rise_speed=22.0,
            )
        )
        # 過場期間震動不會倒數（和原本一樣），所以用 set_shake 精確重現原本的強度變化
        self.fx.set_shake(2.5, 1.60)
        self.audio.play_sfx("blaster_charge")
        self.audio.play_sfx("encounter")

    def _update_tutorial_rift_cutscene(self, raw_dt):
        """
        Drive the 4-beat Indie Cross Dimensional Rift Cutscene (total 5.20s):
        - Stage 1 (0.00s .. 1.60s): Spatial anomaly & slow cross-star tear behind alert player
        - Stage 2 (1.60s .. 3.40s): Cross-star expansion, gravity rings & player lifted/pulled in
        - Stage 3 (3.40s .. 4.30s): Swallow climax, Red/Black/White Impact Frames & Screen Shatter
        - Stage 4 (4.30s .. 5.20s): Blackout shrinking center star -> fade into main_world.tmx mid-air drop!
        """
        self.rift_cutscene_timer += raw_dt
        t = self.rift_cutscene_timer

        for vfx in list(self.vfx_group):
            vfx.update(raw_dt)

        if self.rift_cutscene_stage == 1:
            # 0.00s .. 1.60s: Rift slowly tears open & hums behind alert player
            if t >= 1.60:
                self.rift_cutscene_stage = 2
                self.audio.play_sfx("blaster_charge")
                self.audio.play_sfx("portal_warp")
                self.fx.set_shake(5.5, max(self.fx.shake_remaining(), 1.80))

        elif self.rift_cutscene_stage == 2:
            # 1.60s .. 3.40s: Strong gravity suction lifts & pulls struggling player toward rift core
            p = min(1.0, (t - 1.60) / 1.80)
            pull_k = min(1.0, raw_dt * (1.2 + 4.8 * p * p))
            struggle_x = math.sin(t * 28.0) * 3.5 * (1.0 - p * 0.6)
            struggle_y = math.cos(t * 24.0) * 3.0 * (1.0 - p * 0.6)
            self.player.pos_x += (self.rift_pos[0] - self.player.pos_x) * pull_k + struggle_x * raw_dt * 12.0
            self.player.pos_y += (self.rift_pos[1] + 24.0 - self.player.pos_y) * pull_k + struggle_y * raw_dt * 12.0
            self.player.on_ground = False
            self.player.sync_boxes()

            if t >= 3.40:
                self.rift_cutscene_stage = 3
                self.audio.play_sfx("jce_shatter")
                self.fx.set_shake(11.5, max(self.fx.shake_remaining(), 0.95))

        elif self.rift_cutscene_stage == 3:
            # 3.40s .. 4.30s: Swallowed into core + Red/Black/White Impact Frames & Screen Shatter
            self.player.pos_x = self.rift_pos[0]
            self.player.pos_y = self.rift_pos[1] + 24.0
            self.player.sync_boxes()

            if t >= 4.30:
                # Stage 4: Pitch-black cut with shrinking center cross-star & map switch to main_world.tmx!
                self.rift_cutscene_stage = 4
                self.rift_blackout_alpha = 255
                self.fx.set_shake(7.0, self.fx.shake_remaining())
                self.audio.play_sfx("portal_warp")

                target_trigger = MapTrigger(
                    rect=(0, 0, 0, 0),
                    target_map=MAIN_WORLD_PATH,
                    spawn_pos=(MAIN_WORLD_FALLBACK_X, None),  # 下面會改成 start 的位置
                )
                change_map(
                    self,
                    target_trigger,
                    lambda path: GameMap(path, allow_placeholder=True),
                )
                spawn_x, spawn_y = self._main_world_spawn()
                spawn_y -= RIFT_ARRIVAL_DROP
                self.setup_map_state()
                # Position player in mid-air inside the lingering arrival rift to drop onto the floor!
                self.player.ground_y = float(self.get_floor_y_at(spawn_x, default=640))
                self.player.pos_x = spawn_x
                self.player.pos_y = spawn_y
                self.player.velocity_x = 0.0
                self.player.velocity_y = 55.0
                self.player.on_ground = False
                self.player.facing_right = True
                self.player.flip = False
                self.player.sync_boxes()
                self.vfx_group.add(
                    DimensionalRiftVFX(spawn_x, spawn_y - 10.0, duration=1.15, mode="arrival")
                )
                self.update_camera()   # 換地圖：直接對準，不從教學關滑過來

        elif self.rift_cutscene_stage == 4:
            # 4.30s .. 4.65s hold black with shrinking center star -> 4.65s .. 5.20s fade in & safe drop!
            if t < 4.65:
                self.rift_blackout_alpha = 255
            else:
                fade_p = min(1.0, (t - 4.65) / 0.55)
                self.rift_blackout_alpha = int(255 * (1.0 - fade_p))
                self.player.update(
                    dt=raw_dt,
                    raw_dt=raw_dt,
                    active_hitboxes=self.active_hitboxes,
                    vfx_group=self.vfx_group,
                    map_width=self.game_map.width,
                )
                self.update_camera(raw_dt)
            if t >= 5.20:
                self.rift_cutscene_active = False
                self.rift_blackout_alpha = 0
                self.rift_cutscene_stage = 0

        self.hud.update(raw_dt)

    def _on_sans_dialogue_finished(self):
        """
        Called the instant the final Pre-Boss Dialogue line closes:
        warp the player into the dedicated Sans arena (sans_arena.tmx), where
        setup_map_state() spawns Sans (INTRO) and starts Megalovania.
        Fallback (arena map missing): fight in the Judgement Hall as before.
        """
        arena_path = self.resolve_map_path(SANS_ARENA_PATH)
        if os.path.exists(arena_path):
            arena_trigger = MapTrigger(
                rect=(0, 0, 0, 0),
                target_map=arena_path,
                spawn_pos=(SANS_ARENA_SPAWN_X, None),  # None -> stand on the arena floor
                name="Judgement Arena",
            )
            if self.begin_map_transition(arena_trigger):
                return
        print(f"[Sans] {SANS_ARENA_PATH} unavailable; fighting in the Judgement Hall instead.")

        if self.judgement_hall_lock_rect is None:
            self.judgement_hall_lock_rect = pygame.Rect(2100, 320, 28, 336)
            self.game_map.collisions.append(self.judgement_hall_lock_rect)
        if self.boss is not None and isinstance(self.boss, Sans):
            self.boss.begin_intro_cutscene()
            self.audio.play_bgm("sans_theme", volume=0.32)

    def _trigger_seamless_sans_encounter(self):
        """Triggered by pressing [E] Talk near peaceful Sans: opens Undertale Pre-Boss Dialogue."""
        self.sans_encounter_started = True
        if self.boss is None or not isinstance(self.boss, Sans) or not self.boss.alive():
            self._spawn_peaceful_judgement_sans()
        self.boss.start_pre_battle_wait()

        self.dialogue_box.start(
            [
                "* it's a beautiful day outside.",
                "* birds are singing, flowers are blooming...",
                "* on days like these, kids like you...",
                "* Should be burning in hell.",
            ],
            on_complete=self._on_sans_dialogue_finished,
        )

    def update(self, raw_dt):
        self._last_dt = raw_dt  # used by draw() (flashlight flicker timing)
        # 1. Update transition animation (Iris Wipe / Respawn Fade)
        was_transitioning = self.transition.is_transitioning
        self.transition.update(raw_dt, on_map_switch=self.handle_map_switch)

        if was_transitioning and not self.transition.is_transitioning:
            self.player.is_teleporting = False
            self.is_transitioning = False

        if self.state in (State.MENU, State.TUTORIAL_PROMPT, State.ENDING):
            self.main_menu.update(raw_dt)
            if self.menu_fade_active:
                self.menu_fade_alpha = min(255.0, self.menu_fade_alpha + (255.0 / 0.42) * raw_dt)
                if self.menu_fade_alpha >= 255.0:
                    self._execute_menu_fade_action()
            return

        if self.state != State.PLAYING:
            return

        if self.isTransitioning:
            for vfx in list(self.vfx_group):
                vfx.update(raw_dt)
            self.hud.update(raw_dt)
            return

        if self.rift_cutscene_active:
            self._update_tutorial_rift_cutscene(raw_dt)
            return

        if self.basement_intro_active:
            self._update_basement_intro(raw_dt)
            return

        if self.throne_room.cutscene:
            self._update_throne_door_cutscene(raw_dt)
            return

        # Shop open: freeze the whole game world, only the shop & HUD keep updating
        if self.shop.active:
            self.shop.update(raw_dt)
            self.hud.update(raw_dt)
            return

        self.player.god_mode = self.debug_mode

        if self.transition_cooldown > 0.0:
            self.transition_cooldown = max(0.0, self.transition_cooldown - raw_dt)

        # 2. Update screen dimming, screen shake & portal unlock banner timers
        if self.screen_dim_timer > 0.0:
            self.screen_dim_timer = max(0.0, self.screen_dim_timer - raw_dt)
        self.fx.update(raw_dt)
        if self.portal_unlock_banner_timer > 0.0:
            self.portal_unlock_banner_timer = max(
                0.0, self.portal_unlock_banner_timer - raw_dt
            )

        # 3. Hitstop freeze frame (Perfect Parry, Boss death, ...)
        if self.fx.consume_hitstop(raw_dt):
            for vfx in list(self.vfx_group):
                vfx.update(raw_dt * 0.12)
            return

        # 4. Update Bullet Time, Boss Intro 1.40x Camera Pan/Zoom & Recovery
        if self.is_boss_intro_active():
            intro_p = getattr(self.boss, "intro_progress", 0.0)
            boss_rect = getattr(self.boss, "hurtbox", self.boss.rect)
            target_fx = float(boss_rect.centerx)
            target_fy = float(boss_rect.centery)
            lerp_k = min(1.0, raw_dt * 10.0)
            self.zoom_focus_world[0] += (target_fx - self.zoom_focus_world[0]) * lerp_k
            self.zoom_focus_world[1] += (target_fy - self.zoom_focus_world[1]) * lerp_k

            # Smoothly zoom in to 1.40x during intro, then ease back to 1.0x as battle starts
            if intro_p < 0.22:
                z_t = intro_p / 0.22
                self.zoom_scale = 1.0 + 0.40 * (1.0 - (1.0 - z_t) ** 3)
                self.intro_letterbox_ratio = z_t
            elif intro_p < 0.80:
                self.zoom_scale = 1.40
                self.intro_letterbox_ratio = 1.0
            else:
                z_t = (intro_p - 0.80) / 0.20
                self.zoom_scale = 1.40 - 0.40 * (z_t * z_t)
                self.intro_letterbox_ratio = max(0.0, 1.0 - z_t)
        elif self.bullet_time_timer > 0.0:
            self.intro_letterbox_ratio = max(0.0, self.intro_letterbox_ratio - raw_dt * 4.0)
            self.bullet_time_timer = max(0.0, self.bullet_time_timer - raw_dt)
            self.zoom_scale = PARRY_ZOOM_SCALE
            if self.bullet_time_timer <= 0.0:
                self.time_scale = min(
                    1.0,
                    self.time_scale + BULLET_TIME_RECOVERY_SPEED * raw_dt,
                )
        else:
            if self.intro_letterbox_ratio > 0.0:
                self.intro_letterbox_ratio = max(
                    0.0, self.intro_letterbox_ratio - raw_dt * 4.5
                )
            if self.time_scale < 1.0:
                self.time_scale = min(
                    1.0, self.time_scale + BULLET_TIME_RECOVERY_SPEED * raw_dt
                )
            if self.zoom_scale > 1.0:
                self.zoom_scale = max(
                    1.0, self.zoom_scale - PARRY_ZOOM_RECOVERY_SPEED * raw_dt
                )

        scaled_dt = raw_dt * self.time_scale

        # 4b. 升降平台（先動平台，玩家再照常落地在平台上）
        self._update_lifts(scaled_dt)
        # 4c. 崩塌平台
        self._update_crumbles(scaled_dt)
        # 4d. 擺錘
        for pend in self.pendulums:
            pend.update(scaled_dt)
            if pend.hit_rect.colliderect(self.player.hurtbox):
                self._hurt_by_trap(pend.damage, pend.swing_dir * PENDULUM_KNOCKBACK, PENDULUM_BOUNCE)
        # 4e. 落石
        hurt = self.player.hurtbox
        for rf in self.rockfalls:
            if rf.update(scaled_dt) == "crash":
                if abs(rf.rect.centerx - self.player.pos_x) < 700 and abs(rf.rect.bottom - self.player.pos_y) < 400:
                    self.audio.play_sfx("land")
            elif rf.dangerous and rf.rock.colliderect(hurt):
                push = 1 if self.player.pos_x >= rf.rock.centerx else -1
                self._hurt_by_trap(rf.damage, push * ROCK_KNOCKBACK, ROCK_BOUNCE)
        # 4f. 下劈水晶球（上下浮動）
        for orb in self.pogo_orbs:
            orb.update(scaled_dt)
        # 4g. 伏擊房
        self._update_ambushes(scaled_dt)
        # 4h. 地下室：火把、蘑菇、水、光之橋、氣氛粒子
        self._update_cave_objects(scaled_dt, raw_dt)

        # 5. Update Player (lock player controls during Boss INTRO cutscene or Pre-Boss Dialogue)
        if self.dialogue_box.active:
            self.dialogue_box.update(raw_dt)
            self.player.velocity_x = 0.0
            self.player.holding_move_key = False
            self.player.is_attacking = False
            self.player.is_blocking = False
            self.player.sync_boxes()
        elif self.is_boss_intro_active():
            self.player.velocity_x = 0.0
            self.player.holding_move_key = False
            self.player.is_attacking = False
            self.player.is_blocking = False
            self.player.sync_boxes()
        else:
            self.player.update(
                dt=scaled_dt,
                raw_dt=raw_dt,
                active_hitboxes=self.active_hitboxes,
                vfx_group=self.vfx_group,
                map_width=self.game_map.width,
            )

        # 5b. 蘑菇彈跳、水 / 毒沼；墜落傷害
        self._after_player_cave(scaled_dt)
        self._check_fall_damage()

        # 6. Update Checkpoints & Portals interaction zones
        self.update_checkpoints_and_portals(raw_dt)

        # 6b. Automatic Jump-Hole & Collision Portal triggers (locked by isTransitioning)
        if (
            not self.isTransitioning
            and self.transition_cooldown <= 0.0
            and not self.dialogue_box.active
            and not self.is_boss_intro_active()
            and not self.rift_cutscene_active
        ):
            hole_trigger = find_hole_jump_trigger(
                self.player, self.triggers, self.boss
            )
            if hole_trigger is not None and self.begin_map_transition(hole_trigger):
                return
            col_portal = find_collision_portal(
                self.player, self.triggers, self.boss
            )
            if col_portal is not None and self.begin_map_transition(col_portal):
                return

        # 7. Update Boss, Regular Enemies (Slimers) & Guided Tutorial entities
        if self.boss is not None and self.boss.alive():
            self.boss.update(
                dt=scaled_dt,
                active_hitboxes=self.active_hitboxes,
                vfx_group=self.vfx_group,
                map_width=self.game_map.width,
            )
            shake_req = getattr(self.boss, "pending_screen_shake", 0.0)
            if shake_req > 0.0:
                shake_px = getattr(self.boss, "pending_shake_intensity", 0.0) or SHAKE_DEFAULT_INTENSITY
                self.fx.shake(shake_px, shake_req)
                self.boss.pending_screen_shake = 0.0
                self.boss.pending_shake_intensity = 0.0
            death_hs = getattr(self.boss, "pending_death_hitstop", 0.0)
            if death_hs > 0.0:
                self.fx.hitstop(death_hs)
                self.boss.pending_death_hitstop = 0.0

        for mob in list(self.regular_enemies):
            if mob.alive():
                mob.update(
                    dt=scaled_dt,
                    vfx_group=self.vfx_group,
                    map_width=self.game_map.width,
                )

        # Coin drops: regular enemies alive last frame whose hp has now hit 0
        self._drop_coins_from_dead_mobs()

        if self.tutorial_manager is not None:
            self.tutorial_manager.update(scaled_dt)
            if (
                getattr(self.tutorial_manager, "gate5_open", False)
                and not self.rift_cutscene_active
                and self.player.pos_x >= 4620.0
            ):
                self.start_tutorial_rift_cutscene()
                return

        # Seamless Main World Progression: Outpost Cleared flag
        if self.is_main_world():
            if not self.outpost_cleared and self._outpost_alive_count() == 0:
                self.outpost_cleared = True
                self.audio.play_sfx("level_clear")

        # Check Stage Clear Condition -> Persist boss_defeated & level_cleared, Unlock Portals & Spawn Victory Checkpoint!
        if not self.stage_cleared and self.check_stage_clear_condition():
            self.stage_cleared = True
            self.level_cleared = True
            self.cleared_stages[self.map_name()] = True
            if self.is_sans_arena() or (self.is_main_world() and self.sans_encounter_started):
                self.boss_defeated["sans"] = True
                if (
                    self.judgement_hall_lock_rect is not None
                    and self.judgement_hall_lock_rect in self.game_map.collisions
                ):
                    self.game_map.collisions.remove(self.judgement_hall_lock_rect)
                self.judgement_hall_lock_rect = None
            elif self.is_vergil_arena():
                self.boss_defeated["vergil"] = True
            elif self.slime_arena_boss_id():
                self.boss_defeated[self.slime_arena_boss_id()] = True
                if self.slime_arena_boss_id() == FINAL_BOSS_ID:
                    self.victory_timer = ENDING_DELAY
            unlocked_any = False
            for trigger in self.triggers:
                if self._portal_boss_pending(trigger):
                    continue
                if trigger.unlock(vfx_group=self.vfx_group):
                    unlocked_any = True
            # victory=true 的寶箱在 Boss 倒下後出現
            for chest in self.chests:
                if chest.hidden:
                    chest.hidden = False
                    if self.vfx_group is not None:
                        self.vfx_group.add(
                            HealVFX(chest.rect.centerx, chest.rect.bottom, duration=0.95)
                        )
            if (
                self.is_boss_arena()
                or self.slime_arena_boss_id()
                or (self.is_main_world() and self.boss_defeated.get("sans", False))
            ):
                self.spawn_boss_victory_checkpoint()
                self.audio.stop_bgm(fadeout_ms=1100)
            # 有還沒打開的獎勵寶箱時不自動送回主世界，讓玩家先拿獎勵再走出口
            reward_waiting = any(c.victory and not c.opened for c in self.chests)
            if self.is_vergil_arena() and not reward_waiting:
                return_trigger = next(
                    (
                        t
                        for t in self.triggers
                        if "main_world" in os.path.basename(t.target_map).lower()
                    ),
                    None,
                )
                if return_trigger is not None:
                    self.begin_map_transition(return_trigger)
            if unlocked_any:
                self.portal_unlock_banner_timer = 3.4
                self.audio.play_sfx("level_clear")
                print(f"[Stage Clear] '{self.map_name()}' Cleared! Portal Unlocked.")

        # 7a. 最終 Boss 倒下後倒數，時間到進 THE END
        if self.victory_timer > 0.0:
            self.victory_timer -= raw_dt
            if self.victory_timer <= 0.0:
                self.victory_timer = 0.0
                self.audio.stop_bgm(fadeout_ms=1100)
                self.state = State.ENDING
                print("[Ending] Final boss defeated -> THE END")
                return

        for trigger in self.triggers:
            if trigger.require_boss and not self._portal_boss_pending(trigger):
                trigger.unlock(self.vfx_group)
        self._sync_hole_locks()
        MapTrigger.debug_open = self.debug_mode      # DEBUG 模式：傳送門、地洞全開

        # 8. Update VFX & Hitboxes
        for vfx in list(self.vfx_group):
            vfx.update(scaled_dt)
        for hb in list(self.active_hitboxes):
            hb.update(scaled_dt)
        update_coins(self.coins_group, scaled_dt, self.player, self.vfx_group)

        # 9. Resolve combat collisions
        self.resolve_combat_collisions()
        self._hit_breakable_walls()

        # 10. Update HUD & Camera
        self.hud.update(raw_dt)
        self.update_camera(raw_dt)

        # 11. Handle Boss Arena outcome or Soul-like Death Respawn
        if self.is_boss_arena():
            self.handle_boss_arena_outcome(raw_dt)
        elif self.player.player_hp <= 0 and not self.debug_mode:
            self.start_death_respawn()

    def draw(self):
        if self.state == State.MENU:
            if self.in_menu_settings:
                self.main_menu.draw_void_background(self.screen)
                self.settings_menu.draw(self.screen)
            else:
                self.main_menu.draw(
                    self.screen, has_save=self.has_saved_checkpoint()
                )

        elif self.state == State.TUTORIAL_PROMPT:
            self.main_menu.draw_void_background(self.screen)
            self.hud.draw_text(
                self.screen,
                "INDIE CROSS",
                self.hud.font_big,
                (140, 175, 220),
                (WIDTH // 2, 132),
            )
            self.prompt_buttons = self.hud.draw_tutorial_prompt(
                self.screen, self.prompt_selection
            )

        elif self.state in (State.PLAYING, State.PAUSED):
            # ==================== Pass 1: Render Game World onto self.world_surface ====================
            # 震動不在這裡套用：整個世界畫完後，在 _blit_world_with_zoom 一起平移（角色和地板同步晃動）
            if self.is_sans_arena():
                self.world_surface.blit(self.sans_background, (0, 0))
            elif self.is_main_world():
                # Smooth golden-amber background cross-fade: Antechamber Outpost -> Bright Judgement Hall!
                self.world_surface.blit(self.outpost_background, (0, 0))
                blend = max(0.0, min(1.0, (self.camera_x - 1600.0) / 520.0))
                if blend > 0.02:
                    if blend >= 0.99:
                        self.world_surface.blit(self.sans_background, (0, 0))
                    else:
                        fg_bg = self.sans_background.copy()
                        fg_bg.set_alpha(int(255 * blend))
                        self.world_surface.blit(fg_bg, (0, 0))
            else:
                self.world_surface.blit(self.background, (0, 0))
            self.game_map.draw(self.world_surface, self.camera_x, self.camera_y)

            # 1. Draw Guided Tutorial world elements (gates, spikes, signposts, dummy/guardian UI)
            if self.tutorial_manager is not None:
                self.tutorial_manager.draw_world_elements(
                    self.world_surface, self.camera_x, self.camera_y
                )

            # 2. Draw Checkpoints & Portals (with floating '[E] Save & Heal' / '[E] Enter Portal' prompts)
            for cp in self.checkpoints:
                cp.draw(
                    self.world_surface,
                    self.camera_x,
                    self.camera_y,
                    self.font_prompt,
                    is_active=(cp is self.active_checkpoint),
                )
            for chest in self.chests:
                chest.draw(
                    self.world_surface, self.camera_x, self.camera_y, self.font_prompt
                )
            self.throne_room.draw_wall(self.world_surface, self.camera_x, self.camera_y)
            for zone in self.zones:
                zone.draw(
                    self.world_surface, self.camera_x, self.camera_y, self.font_prompt
                )
            for c in self.crumbles:
                c.draw(self.world_surface, self.camera_x, self.camera_y)
            for pend in self.pendulums:
                pend.draw(self.world_surface, self.camera_x, self.camera_y)
            for rf in self.rockfalls:
                rf.draw(self.world_surface, self.camera_x, self.camera_y)
            for room in self.ambushes:
                room.draw(self.world_surface, self.camera_x, self.camera_y)
            for lb in self.light_bridges:
                lb.draw(self.world_surface, self.camera_x, self.camera_y)
            for pad in self.bounce_pads:
                pad.draw(self.world_surface, self.camera_x, self.camera_y)
            for torch in self.torches:
                torch.draw(self.world_surface, self.camera_x, self.camera_y, self.font_prompt)
            for sign in self.signs:
                sign.draw(self.world_surface, self.camera_x, self.camera_y, self.font_prompt)
            show_npc_prompt = not self.dialogue_box.active and self._can_talk_to_npcs()
            for npc in self.npcs:
                npc.draw(
                    self.world_surface,
                    self.camera_x,
                    self.camera_y,
                    self.font_prompt,
                    show_prompt=show_npc_prompt,
                )
            if not self.is_tutorial:
                for trigger in self.triggers:
                    trigger.draw(
                        self.world_surface,
                        self.camera_x,
                        self.camera_y,
                        self.font_prompt,
                        boss=self.boss,
                    )
                # 地洞：上方浮動的向下箭頭（青＝可以下去、暗紅＝還不行），站上去顯示 [E] Go down
                for t in self.triggers:
                    if t.trigger_mode != "hole_jump":
                        continue
                    bob = int(math.sin(pygame.time.get_ticks() / 250) * 4)
                    cx = t.rect.centerx - self.camera_x
                    top = t.rect.top - 40 + bob - self.camera_y
                    color = (90, 230, 255) if t.is_open() else (150, 60, 60)
                    pygame.draw.polygon(self.world_surface, color,
                                        [(cx - 10, top), (cx + 10, top), (cx, top + 12)])
                    if t.rect.colliderect(self.player.collision_rect):
                        draw_floating_prompt_box(self.world_surface, t.rect.centerx, t.rect.top - 52,
                                                 self.camera_x, self.camera_y, "[E] Go down", self.font_prompt)

            # 3. Perfect Parry background dimming layer
            if self.screen_dim_timer > 0.0 or self.time_scale < 0.95:
                dim_ratio = min(1.0, self.screen_dim_timer / 0.35)
                dim_alpha = (
                    int(130 * dim_ratio)
                    if self.fx.hitstop_timer > 0.0
                    else int(95 * dim_ratio)
                )
                self.parry_dim_overlay.fill((10, 16, 36, max(25, dim_alpha)))
                self.world_surface.blit(self.parry_dim_overlay, (0, 0))
            # 3a. 通用壓暗（Boss 大招蓄力等，self.fx.dim(...)）：一樣蓋在背景之上、角色之下
            self.fx.draw_dim(self.world_surface)

            # 3b. Layer 1 Background Distortion VFX (behind characters, e.g. Vergil Judgement Cut End)
            for vfx in self.vfx_group:
                if hasattr(vfx, "draw_background_layer"):
                    vfx.draw_background_layer(
                        self.world_surface, self.camera_x, self.camera_y
                    )

            # 4. Draw Player & Boss extras (flame aura, afterimages, Sans dodge afterimages)
            if self.player.alive():
                self.player.draw_extras(
                    self.world_surface, self.camera_x, self.camera_y
                )
            if self.boss is not None and self.boss.alive() and hasattr(self.boss, "draw_extras"):
                self.boss.draw_extras(
                    self.world_surface, self.camera_x, self.camera_y
                )

            # 5. Draw all active sprites (Player, Boss, Slimers, Tutorial Targets)
            for sprite in self.all_sprites:
                if sprite.alive():
                    self.world_surface.blit(
                        sprite.image,
                        sprite.rect.move(-self.camera_x, -self.camera_y),
                    )
            for mob in self.regular_enemies:
                if mob.alive() and hasattr(mob, "draw_hp_bar"):
                    mob.draw_hp_bar(self.world_surface, self.camera_x, self.camera_y)
            for coin in self.coins_group:
                coin.draw(self.world_surface, self.camera_x, self.camera_y)
            for liquid in self.liquids:          # 水面蓋在角色腳上
                liquid.draw(self.world_surface, self.camera_x, self.camera_y)

            # 5b. Floating '[E] Talk' prompt above peaceful Sans before battle starts
            if (
                self.is_main_world()
                and not self.sans_encounter_started
                and not self.dialogue_box.active
                and self.boss is not None
                and isinstance(self.boss, Sans)
                and self.boss.can_talk(self.player)
            ):
                draw_floating_prompt_box(
                    self.world_surface,
                    self.boss.pos_x,
                    self.boss.hurtbox.top - 22,
                    self.camera_x,
                    self.camera_y,
                    "[E]",
                    self.font_prompt,
                )

            # 6. Draw all VFX (Midground Slashes, Heal particles, Portal particles, Pixel Ink-Splash Parry)
            for vfx in self.vfx_group:
                vfx.draw(self.world_surface, self.camera_x, self.camera_y)

            # 7. Draw black radial manga speed lines during Perfect Parry
            self.draw_parry_speed_lines(self.world_surface)

            # 7a. 三樓破舊大殿：漏水、碎屑、灰塵、冷霧，最後整區蓋冷色（角色也一起變冷）
            self.ruins.draw(self.world_surface, self.camera_x, self.camera_y)
            # 7a-2. 四樓王座廳：越走越紅、傳送門氣場、王座牆心跳、國王光、火星、暗角
            self.throne.draw(self.world_surface, self.camera_x, self.camera_y,
                             self.player, self.zones, self.triggers, self.npcs, self.rockfalls)
            # 7a-3. boss2_arena 教堂：窗光、灰塵、Vergil 階段變化、碎玻璃、勝利金光
            self.chapel.draw(self.world_surface, self.camera_x, self.camera_y)

            # 7b. Basement flashlight darkness (world_surface only -> zoom applies; HUD stays bright)
            if self.is_basement() and not self.debug_mode:
                self.ambience.draw_dust(self.world_surface, self.camera_x, self.camera_y)
                cam = (self.camera_x, self.camera_y)
                for sign in self.signs:
                    self.flashlight.add_glow(sign.rect.centerx - cam[0], sign.rect.centery - cam[1], 50, SIGN_GLOW)
                for torch in self.torches:
                    if torch.lit:
                        self.flashlight.add_glow(torch.rect.centerx - cam[0], torch.rect.centery - cam[1],
                                                 torch.radius, TORCH_GLOW)
                for z in self.zones:
                    if z.kind == "crystal" and not z.opened:
                        self.flashlight.add_glow(z.rect.centerx - cam[0], z.rect.centery - cam[1], 70, CRYSTAL_GLOW)
                for pad in self.bounce_pads:
                    self.flashlight.add_glow(pad.rect.centerx - cam[0], pad.rect.centery - cam[1], 60, MUSHROOM_GLOW)
                for liquid in self.liquids:
                    if liquid.kind == "poison":
                        self.flashlight.add_glow(liquid.rect.centerx - cam[0], liquid.rect.centery - cam[1],
                                                 max(60, liquid.rect.width // 2), POISON_GLOW, cut=False)
                for lb in self.light_bridges:
                    if lb.solid:
                        self.flashlight.add_glow(lb.rect.centerx - cam[0], lb.rect.centery - cam[1], 60,
                                                 BRIDGE_GLOW, cut=False)
                for cp in self.checkpoints:
                    if cp.hidden:
                        continue
                    self.flashlight.add_light(
                        cp.rect.centerx - self.camera_x, cp.rect.centery - self.camera_y
                    )
                for trigger in self.triggers:
                    if trigger.unlocked and not trigger.hidden:
                        self.flashlight.add_light(
                            trigger.rect.centerx - self.camera_x,
                            trigger.rect.centery - self.camera_y,
                        )
                for npc in self.npcs:
                    if not npc.visible:
                        continue
                    npc_rect = getattr(npc, "rect", None)
                    if npc_rect is not None:
                        self.flashlight.add_light(
                            npc_rect.centerx - self.camera_x, npc_rect.centery - self.camera_y
                        )
                self.flashlight.draw(
                    self.world_surface,
                    self.player,
                    self.camera_x,
                    self.camera_y,
                    0,
                    0,
                    getattr(self, "_last_dt", 1 / 60),
                )
                self.ambience.draw_fireflies(self.world_surface, self.camera_x, self.camera_y)
            # 7c. 局部變暗（main_world 二樓）：點亮的火把照開黑暗、疊暖色光暈
            elif self.dark_areas and not self.debug_mode:
                self._draw_dark_areas()
            # 7d. 會發光的部分（蝙蝠眼睛）畫在黑暗之上，暗處也看得到
            for mob in self.regular_enemies:
                if mob.alive() and hasattr(mob, "draw_glow"):
                    mob.draw_glow(self.world_surface, self.camera_x, self.camera_y)
            # 7e. 彈跳蘑菇的提示框（zones 的 zone=bounce 有填 text 的才有）
            for pad in self.bounce_pads:
                pad.draw_hint(self.world_surface, self.camera_x, self.camera_y, self.font_prompt)
            # 7f. 王座房間：看不到的那一邊蓋黑、開門演出的光和灰塵
            self.throne_room.draw_shadow(self.world_surface, self.camera_x, self.camera_y)
            if self.throne_room.sealed:          # 提示框比門寬，重畫一次才不會被黑影切掉
                self.throne_room.door.draw_prompt(
                    self.world_surface, self.camera_x, self.camera_y, self.font_prompt
                )

            # 8. Floating combat feedback text above Player (Tutorial only to keep Boss combat clean!)
            if self.is_tutorial and self.player.status_timer > 0.0 and self.player.status_text:
                sx = int(self.player.pos_x - self.camera_x)
                sy = int(self.player.hurtbox.top - 18 - self.camera_y)
                if "KR" in self.player.status_text:
                    color = (225, 95, 255)
                elif (
                    "PERFECT" in self.player.status_text
                    or "POGO" in self.player.status_text
                    or "SHATTERED" in self.player.status_text
                ):
                    color = (90, 250, 255)
                else:
                    color = (255, 230, 120)
                self.draw_text(
                    self.player.status_text,
                    self.font_hud,
                    color,
                    (sx, sy),
                    surface=self.world_surface,
                )

            # 9. Debug wireframes on world_surface
            if self.debug_mode:
                if hasattr(self.game_map, "draw_collision_debug"):
                    self.game_map.draw_collision_debug(
                        self.world_surface, self.camera_x, self.camera_y
                    )
                draw_debug_boxes(
                    self.world_surface,
                    self.camera_x,
                    self.camera_y,
                    self.player,
                    self.boss,
                    self.get_all_active_hitboxes(),
                    self.vfx_group,
                    regular_enemies=self.regular_enemies,
                )
                for trigger in self.triggers:
                    trigger.draw_debug(
                        self.world_surface, self.camera_x, self.camera_y, self.boss
                    )
                for cp in self.checkpoints:
                    cp.draw_debug(
                        self.world_surface,
                        self.camera_x,
                        self.camera_y,
                        self.hud.font_hud,
                        cp is self.active_checkpoint,
                    )
                for npc in self.npcs:
                    npc.draw_debug(self.world_surface, self.camera_x, self.camera_y)
                for zone in self.zones:
                    zone.draw_debug(self.world_surface, self.camera_x, self.camera_y)

            # ==================== Pass 2: Apply Dynamic Camera Zoom (1.40x Boss Intro / 1.15x Parry) onto self.screen ====================
            self._blit_world_with_zoom()
            # 整個世界一起震動（暫停畫面不震）；之後才畫黑邊、HUD，所以它們不會跟著晃
            self.fx.apply_shake(self.screen, enabled=(self.state == State.PLAYING))
            # 命中閃光（self.fx.flash(...)）：蓋在世界上、HUD 之下
            self.fx.draw_flash(self.screen)

            # Cinema Letterbox black bars during Boss Intro Cutscene
            if self.intro_letterbox_ratio > 0.01:
                bar_h = int(round(56 * self.intro_letterbox_ratio))
                if bar_h > 0:
                    pygame.draw.rect(self.screen, (0, 0, 0), (0, 0, WIDTH, bar_h))
                    pygame.draw.rect(
                        self.screen, (0, 0, 0), (0, HEIGHT - bar_h, WIDTH, bar_h)
                    )

            # ==================== Pass 3: Render Fixed Top-Layer HUD & UI onto self.screen ====================
            self.hud.draw_gameplay_hud(self.screen)

            # Top-right minimap (HUD layer: not zoomed, not darkened); hidden in boss arenas & boss intro
            if not self.is_boss_arena() and not self.is_boss_intro_active():
                self.minimap.draw(
                    self.screen, self.game_map, self.player, self.camera_x, self.camera_y,
                    lifts=self.lifts, crumbles=self.crumbles + self.light_bridges,
                    torches=self.torches, hidden=self.throne_room.hidden_rects(),
                )
            self.throne_room.draw_title(self.screen, self.hud.font_big)

            if self.tutorial_manager is not None:
                self.tutorial_manager.draw_hud_banner(self.screen, self.hud)

            if self.debug_mode:
                fps_surf = self.hud.font_hud.render(
                    f"FPS {self.clock.get_fps():.0f}", False, (120, 255, 140)
                )
                # Below the minimap (16 + 150 frame + map name label)
                self.screen.blit(fps_surf, (WIDTH - fps_surf.get_width() - 16, 192))
                # Top-left Boss Debug Status Panel (below Player HP & God Mode badge)
                if self.boss is not None:
                    b_cls = self.boss.__class__.__name__
                    b_pos = f"({int(self.boss.pos_x)}, {int(self.boss.pos_y)})"
                    b_alive = self.boss.alive()
                    b_hp = f"{int(round(self.boss.boss_health))}/{int(self.boss.max_health)}"
                    b_state = getattr(self.boss, "state", "-")
                    b_ground = getattr(self.boss, "on_ground", False)
                    debug_lines = [
                        f"BOSS: {b_cls} | Alive={b_alive} | HP={b_hp} | State={b_state}",
                        f"BOSS POS: {b_pos} | Grounded={b_ground} | Slimers={len(self.regular_enemies)}",
                    ]
                else:
                    debug_lines = [
                        f"BOSS: None | Slimers={len(self.regular_enemies)}",
                    ]

                on_flags = [k for k, v in self.get_story_flags().items() if v is True]
                debug_lines.append("FLAGS: " + (", ".join(on_flags) or "-"))

                panel_x, panel_y = 24, 114
                line_surfs = [
                    self.hud.font_hud.render(line, False, (120, 255, 220))
                    for line in debug_lines
                ]
                panel_w = max(s.get_width() for s in line_surfs) + 16
                panel_h = sum(s.get_height() + 4 for s in line_surfs) + 10
                panel_bg = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
                panel_bg.fill((12, 18, 28, 200))
                self.screen.blit(panel_bg, (panel_x, panel_y))
                pygame.draw.rect(
                    self.screen,
                    (80, 220, 200),
                    (panel_x, panel_y, panel_w, panel_h),
                    1,
                    border_radius=3,
                )
                cur_y = panel_y + 6
                for s in line_surfs:
                    self.screen.blit(s, (panel_x + 8, cur_y))
                    cur_y += s.get_height() + 4

                map_name = os.path.basename(self.current_map_path)
                mode_str = (
                    "TUTORIAL"
                    if self.is_tutorial
                    else ("BOSS ARENA" if self.is_boss_arena() else "WORLD")
                )
                cp_str = (
                    self.active_checkpoint.order if self.active_checkpoint else "-"
                )
                boss_ground = (
                    getattr(self.boss, "on_ground", "-") if self.boss else "-"
                )
                pos_info = (
                    f"[{mode_str}] Map: {map_name} | "
                    f"Player: ({int(self.player.pos_x)}, {int(self.player.pos_y)}) Grounded={self.player.on_ground} | "
                    f"Boss Grounded={boss_ground} | CP: {cp_str} | K: Kill Boss"
                )
                info_surf = self.hud.font_hud.render(
                    pos_info, False, (0, 255, 120)
                )
                self.screen.blit(info_surf, (24, HEIGHT - 36))

            if self.is_main_world() and not (
                self.boss is not None and self.boss.alive()
            ):
                total_slimes = max(1, self._outpost_spawn_count())
                rem_slimes = self._outpost_alive_count()
                if not self.outpost_cleared and rem_slimes > 0:
                    obj_text = f"SLIME OUTPOST: DEFEAT ALL SLIMERS ({total_slimes - rem_slimes} / {total_slimes})"
                    obj_col = (195, 245, 210)
                    border_col = (90, 210, 125)
                elif not self.boss_defeated.get("sans", False):
                    obj_text = "BARRIER OPEN! ADVANCE RIGHT TO JUDGEMENT HALL >>"
                    obj_col = (255, 230, 115)
                    border_col = (255, 200, 65)
                else:
                    obj_text = "SANS DEFEATED! ENTER PORTAL TO FACE VERGIL"
                    obj_col = (120, 245, 255)
                    border_col = (90, 225, 255)
                obj_surf = self.hud.font_hud.render(obj_text, False, obj_col)
                ow = obj_surf.get_width() + 24
                oh = obj_surf.get_height() + 12
                ox = (WIDTH - ow) // 2
                oy = 22
                pill = pygame.Surface((ow, oh), pygame.SRCALPHA)
                pill.fill((14, 18, 30, 195))
                self.screen.blit(pill, (ox, oy))
                pygame.draw.rect(
                    self.screen, border_col, (ox, oy, ow, oh), 2, border_radius=4
                )
                self.screen.blit(obj_surf, (ox + 12, oy + 6))

            if self.portal_unlock_banner_timer > 0.0 and not self.is_tutorial:
                self.hud.draw_text(
                    self.screen,
                    "PORTAL UNLOCKED!",
                    self.hud.font_small,
                    (110, 245, 255),
                    (WIDTH // 2, 86),
                )

            if self.zone_msg_timer > 0.0:
                msg_surf = self.font_small.render(self.zone_msg, False, (255, 232, 150))
                box = msg_surf.get_rect(center=(WIDTH // 2, 130)).inflate(28, 16)
                pygame.draw.rect(self.screen, (14, 18, 30), box, border_radius=4)
                pygame.draw.rect(self.screen, (236, 186, 60), box, 2, border_radius=4)
                self.screen.blit(msg_surf, msg_surf.get_rect(center=box.center))

            if (
                not self.is_tutorial
                and self.boss is not None
                and not self.boss.alive()
            ):
                boss_label = getattr(self.boss, "boss_name", "BOSS")
                if self.is_sans_arena():
                    self.hud.draw_text(
                        self.screen,
                        f"STAGE 2 CLEAR! {boss_label} DEFEATED",
                        self.hud.font_big,
                        (255, 215, 80),
                        (WIDTH // 2, HEIGHT // 2 - 48),
                    )
                    self.hud.draw_text(
                        self.screen,
                        "Enter the Portal to challenge VERGIL in Stage 3",
                        self.hud.font_small,
                        (180, 235, 255),
                        (WIDTH // 2, HEIGHT // 2 + 12),
                    )
                else:
                    self.hud.draw_text(
                        self.screen,
                        f"VICTORY! {boss_label} DEFEATED",
                        self.hud.font_big,
                        (255, 215, 80),
                        (WIDTH // 2, HEIGHT // 2 - 48),
                    )
                    self.hud.draw_text(
                        self.screen,
                        "Enter the Portal to return to Stage 1",
                        self.hud.font_small,
                        (180, 235, 255),
                        (WIDTH // 2, HEIGHT // 2 + 12),
                    )

            if self.state == State.PAUSED:
                self.screen.blit(self.pause_overlay, (0, 0))
                self.pause_menu.draw(self.screen)

        elif self.state == State.GAME_OVER:
            self.screen.fill((80, 20, 20))
            self.hud.draw_text(
                self.screen,
                "GAME OVER",
                self.hud.font_big,
                (255, 255, 255),
                (WIDTH // 2, 280),
            )
            self.hud.draw_text(
                self.screen,
                "Press ENTER to return to menu",
                self.hud.font_small,
                (220, 220, 220),
                (WIDTH // 2, 420),
            )

        elif self.state == State.ENDING:
            # INDIE CROSS Dimensional Rift Ending Screen (adopted & styled from origin/fish)
            self.main_menu.draw_void_background(self.screen)
            cx, cy = WIDTH // 2, HEIGHT // 2 - 48
            self.hud.draw_text(
                self.screen, "THE END", self.font_title_main, (230, 46, 77), (cx - 5, cy + 3)
            )
            self.hud.draw_text(
                self.screen, "THE END", self.font_title_main, (0, 216, 255), (cx + 5, cy + 3)
            )
            self.hud.draw_text(
                self.screen, "THE END", self.font_title_main, (255, 255, 255), (cx, cy)
            )
            self.hud.draw_text(
                self.screen,
                "THANKS FOR PLAYING INDIE CROSS",
                self.hud.font_small,
                (170, 215, 255),
                (WIDTH // 2, HEIGHT // 2 + 44),
            )
            self.hud.draw_text(
                self.screen,
                "Press ENTER or SPACE to Return to Menu",
                self.hud.font_hud,
                (180, 190, 215),
                (WIDTH // 2, HEIGHT // 2 + 106),
            )

        # Layer 3 Foreground Screen-Breaking VFX Overlay (above ALL entities, camera zoom, and HUD!)
        if self.state in (State.PLAYING, State.PAUSED):
            # Undertale Sans Rapid-Teleportation brief 0.07s blackout cut frame
            if self.boss is not None and getattr(self.boss, "screen_blackout_timer", 0.0) > 0.0:
                self.screen.fill((0, 0, 0))

            for vfx in self.vfx_group:
                if hasattr(vfx, "draw_screen_overlay"):
                    vfx.draw_screen_overlay(self.screen)

            # Indie Cross Tutorial Rift Cutscene blackout / shrinking center cross-star / fade-in overlay
            if self.rift_blackout_alpha > 0:
                bo = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
                bo.fill((0, 0, 0, max(0, min(255, self.rift_blackout_alpha))))
                self.screen.blit(bo, (0, 0))
                if self.rift_cutscene_active and self.rift_cutscene_stage == 4 and self.rift_cutscene_timer < 4.65:
                    # Shrinking glowing 4-point cross-star point at screen center during blackout hold
                    sp = max(0.0, 1.0 - (self.rift_cutscene_timer - 4.30) / 0.35)
                    outer_r = max(3.0, 72.0 * (sp * sp))
                    inner_r = max(1.0, 12.0 * (sp * sp))
                    cx, cy = WIDTH // 2, HEIGHT // 2
                    pts = []
                    for i in range(8):
                        ang = i * (math.pi * 0.25)
                        r = outer_r if i % 2 == 0 else inner_r
                        pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
                    pygame.draw.polygon(self.screen, (255, 50, 80), pts)
                    pygame.draw.circle(self.screen, (255, 255, 255), (cx, cy), max(2, int(6 * sp)))

            # Undertale Pre-Boss Dialogue Box (bottom-center black box / white pixel border)
            if self.dialogue_box.active:
                self.dialogue_box.draw(self.screen)
            elif self.boss is not None and getattr(self.boss, "dying_dialogue_text", ""):
                # Non-blocking pixel dying line box (e.g. Sans: "...well, i'm going to grillby's...")
                box_w, box_h = 740, 118
                bx = (WIDTH - box_w) // 2
                by = HEIGHT - box_h - 32
                pygame.draw.rect(self.screen, (6, 6, 10), (bx, by, box_w, box_h))
                pygame.draw.rect(self.screen, (255, 255, 255), (bx, by, box_w, box_h), 4)
                d_surf = self.font_small.render(
                    self.boss.dying_dialogue_text, False, (255, 255, 255)
                )
                self.screen.blit(d_surf, d_surf.get_rect(midleft=(bx + 36, by + box_h // 2)))

            # Merchant shop overlay (above world & HUD)
            if self.shop.active:
                self.shop.draw(self.screen)

            # Programmatic Pixel-Font Boss Title Cards (Sans White Minimalist vs. Vergil Abyssal Dimension Slash)
            if self.boss is not None and getattr(self.boss, "title_card_active", False):
                tc_t = getattr(self.boss, "title_card_timer", 0.0)
                tc_style = getattr(self.boss, "title_card_style", "sans")

                if tc_style == "vergil":
                    # Vergil Dimension-Slash Title Card (total 2.10s: 0.0..0.35s slash-open -> 0.35..1.75s titles -> 1.75..2.10s close)
                    if tc_t < 0.35:
                        bg_alpha = int(255 * min(1.0, tc_t / 0.28))
                    elif tc_t > 1.75:
                        bg_alpha = int(255 * max(0.0, 1.0 - (tc_t - 1.75) / 0.35))
                    else:
                        bg_alpha = 255

                    self.title_card_surf.fill((8, 10, 18, max(0, min(255, bg_alpha))))

                    # Diagonal Dimension Slash Fissure Line (#00D8FF cyan + #6A0DAD deep purple)
                    slash_p = min(1.0, tc_t / 0.25)
                    close_p = max(0.0, min(1.0, (tc_t - 1.75) / 0.35))
                    line_alpha = int(bg_alpha * (1.0 - close_p * 0.85))
                    x_start = int(WIDTH * (0.04 + 0.44 * close_p))
                    x_end = int(WIDTH * (0.04 + 0.92 * slash_p - 0.44 * close_p))
                    y_start = int(HEIGHT * 0.54 + 42)
                    y_end = int(HEIGHT * 0.46 - 42)
                    if x_end > x_start and line_alpha > 8:
                        # Deep purple outer energy glow
                        pygame.draw.line(
                            self.title_card_surf,
                            (106, 13, 173, min(255, line_alpha)),
                            (x_start, y_start),
                            (x_end, y_end),
                            9 if tc_t < 0.35 else 5,
                        )
                        # Electric cyan middle line
                        pygame.draw.line(
                            self.title_card_surf,
                            (0, 216, 255, min(255, line_alpha)),
                            (x_start, y_start),
                            (x_end, y_end),
                            5 if tc_t < 0.35 else 2,
                        )
                        # Razor-sharp cyan-white core during initial slash flash
                        if tc_t < 0.38:
                            pygame.draw.line(
                                self.title_card_surf,
                                (235, 252, 255, min(255, line_alpha)),
                                (x_start, y_start),
                                (x_end, y_end),
                                2,
                            )

                    # Top Subtitle: 'The Alpha and the Omega' (#A0C8FF)
                    if tc_t >= 0.35:
                        sub_a = min(bg_alpha, int(255 * min(1.0, (tc_t - 0.35) / 0.22)))
                        sub_surf = self.font_title_sub.render(
                            "The Alpha and the Omega", False, (160, 200, 255)
                        )
                        sub_surf.set_alpha(sub_a)
                        self.title_card_surf.blit(
                            sub_surf, sub_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 70))
                        )

                    # Bottom Main Title: 'VERGIL' (#FFFFFF with #00D8FF pixel shadow offset)
                    if tc_t >= 0.72:
                        main_a = min(bg_alpha, int(255 * min(1.0, (tc_t - 0.72) / 0.12)))
                        shadow_surf = self.font_title_main.render("VERGIL", False, (0, 216, 255))
                        shadow_surf.set_alpha(int(main_a * 0.85))
                        main_surf = self.font_title_main.render("VERGIL", False, (255, 255, 255))
                        main_surf.set_alpha(main_a)
                        self.title_card_surf.blit(
                            shadow_surf, shadow_surf.get_rect(center=(WIDTH // 2 + 4, HEIGHT // 2 + 39))
                        )
                        self.title_card_surf.blit(
                            main_surf, main_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 35))
                        )

                    self.screen.blit(self.title_card_surf, (0, 0))
                else:
                    # Sans Pure-White Minimalist Title Card ('The weakest ?' / 'Sans')
                    if tc_t < 0.25:
                        bg_alpha = int(255 * (tc_t / 0.25))
                    elif tc_t > 1.70:
                        bg_alpha = int(255 * max(0.0, 1.0 - (tc_t - 1.70) / 0.30))
                    else:
                        bg_alpha = 255

                    self.title_card_surf.fill((255, 255, 255, max(0, min(255, bg_alpha))))
                    if tc_t >= 0.25:
                        sub_a = min(255, int(255 * min(1.0, (tc_t - 0.25) / 0.15)))
                        sub_a = min(sub_a, bg_alpha)
                        sub_surf = self.font_title_sub.render("The weakest ?", False, (0, 0, 0))
                        sub_surf.set_alpha(sub_a)
                        self.title_card_surf.blit(
                            sub_surf, sub_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 65))
                        )
                    if tc_t >= 0.60:
                        main_a = min(255, int(255 * min(1.0, (tc_t - 0.60) / 0.10)))
                        main_a = min(main_a, bg_alpha)
                        main_surf = self.font_title_main.render("Sans", False, (0, 0, 0))
                        main_surf.set_alpha(main_a)
                        self.title_card_surf.blit(
                            main_surf, main_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 30))
                        )
                    self.screen.blit(self.title_card_surf, (0, 0))

        # Smooth fade-out overlay when launching game from INDIE CROSS Main Menu
        if self.menu_fade_alpha > 1.0:
            mf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            mf.fill((0, 0, 0, max(0, min(255, int(self.menu_fade_alpha)))))
            self.screen.blit(mf, (0, 0))

        # Topmost transition overlay (Pixelated Iris Wipe or Respawn Fade)
        self.transition.draw(self.screen)

        pygame.display.flip()

    def run(self):
        while self.running:
            raw_dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            self.handle_events()
            self.update(raw_dt)
            self.draw()
        pygame.quit()


if __name__ == "__main__":
    Game().run()
