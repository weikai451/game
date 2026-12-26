import ctypes
import datetime
import faulthandler
import math
import os
import random
import sys
import traceback
import pygame

_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
_CRASH_LOG_PATH = os.path.join(_PROJECT_ROOT, "logs", "crash.log")
_FAULTHANDLER_FH = None


def _init_crash_diagnostics():
    """Lock working directory to project root & enable faulthandler into logs/crash.log."""
    global _FAULTHANDLER_FH
    try:
        os.chdir(_PROJECT_ROOT)
    except OSError:
        pass
    try:
        os.makedirs(os.path.dirname(_CRASH_LOG_PATH), exist_ok=True)
        if _FAULTHANDLER_FH is None or _FAULTHANDLER_FH.closed:
            _FAULTHANDLER_FH = open(_CRASH_LOG_PATH, "a", encoding="utf-8")
        faulthandler.enable(file=_FAULTHANDLER_FH, all_threads=True)
    except Exception as exc:
        print(f"[CrashDiag] Warning: could not enable faulthandler ({exc})")


def write_crash_log(exc, game=None):
    """Persist full traceback & live game-state telemetry to logs/crash.log (never silently swallowed)."""
    ts = datetime.datetime.now().astimezone().isoformat()
    ctx_lines = [f"Timestamp : {ts}"]
    if game is not None:
        p = getattr(game, "player", None)
        b = getattr(game, "boss", None)
        ctx_lines.extend(
            [
                f"State     : {getattr(game, 'state', '?')}",
                f"Map       : {getattr(game, 'current_map_path', '?')}",
                f"PlayerPos : ({getattr(p, 'pos_x', '?')}, {getattr(p, 'pos_y', '?')})",
                f"PlayerHP  : {getattr(p, 'player_hp', '?')}/{getattr(p, 'max_hp', '?')}",
                f"Slot/Diff : slot={getattr(game, 'active_slot_id', '?')}, diff={getattr(game, 'difficulty', '?')}",
                f"Debug/Fly : debug={getattr(game, 'debug_mode', '?')}, fly={getattr(p, 'is_flying', '?')}",
                f"Boss      : {b.__class__.__name__ if b is not None else 'None'} "
                f"(phase={getattr(b, 'phase', '-')}, state={getattr(b, 'state', '-')})",
            ]
        )
    tb_str = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    entry = (
        "\n" + "=" * 72 + "\n"
        + "INDIE CROSS UNHANDLED EXCEPTION\n"
        + "\n".join(ctx_lines) + "\n"
        + "-" * 72 + "\n"
        + tb_str
        + "=" * 72 + "\n"
    )
    try:
        os.makedirs(os.path.dirname(_CRASH_LOG_PATH), exist_ok=True)
        with open(_CRASH_LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(entry)
            fh.flush()
    except Exception as log_exc:
        print(f"[CrashDiag] Failed writing crash log: {log_exc}")
    print(entry, file=sys.stderr)
    return _CRASH_LOG_PATH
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
    get_pixel_font,
)
from Game_state import State
from Map import GameMap, Lift
from hud import HUD, TimedBannerManager, draw_boss_title_card
from transition_system import (
    MapTrigger,
    find_interactable_portal,
    find_collision_portal,
    find_hole_interact_trigger,
    TransitionManager,
    change_map,
)
from checkpoint import load_checkpoints, Checkpoint
from menu import Menu, MainMenu, SaveSlotMenu, DifficultyMenu, NameInputMenu
from world_objects import WorldObjectManager
import save_manager
from difficulty import DEFAULT_DIFFICULTY, normalize_difficulty, get_difficulty_config, scale_damage
from sewer_features import (
    AcidPit,
    TorchStand,
    BloodAltar,
    AltarChoiceModal,
    WaygateConfirmModal,
    BASEMENT_ACID_PITS,
    TORCH_STAND_POS,
    TORCH_PRICE,
    MOHG_ALTAR_POS,
)
from tutorial_system import GuidedTutorialManager
from dialogue_system import DialogueBox
from npc import NPC
from shop import Shop, MAX_HP_BONUS, apply_saved_upgrades
from pickups import spawn_coin_burst, update_coins
from charms import (
    CHARM_DEFS,
    BOSS_CHARM_REWARDS,
    CharmDrop,
    KeyItemDrop,
    CharmSlashWaveVFX,
    get_karma_params,
    get_yamato_params,
    get_exultation_params,
    on_miniboss_defeated,
)
from miniboss import RiftEnforcer
from inventory_ui import InventoryUI
from bow_system import (
    MAX_ACTIVE_ARROWS,
    BowParticlePool,
    draw_player_bow_in_world,
    draw_bow_overlay_above_darkness,
)
import Player
from lighting import (
    FlashlightOverlay,
    DarkAreaOverlay,
    DARK_AREA_DEFAULT_DARKNESS,
    DARK_AREA_TORCH_GLOW,
)
from minimap import Minimap
from throne_room import ThroneRoom
from ruins_fx import RuinsAmbience
from throne_fx import ThroneAmbience
from ambient import CaveAmbience
from chapel import ChapelAmbience, ChapelReward
from screen_fx import ScreenFX
from viewport import ViewportScaler, enable_windows_dpi_awareness
from endings import (
    EndingCutsceneController,
    determine_ending_route,
    draw_ending_screen,
    VALID_ENDINGS,
)
from final_battle import (
    FinalArenaMap,
    SansAlly,
    FinalBattleRetryModal,
    spawn_ascended_mohg,
    FINAL_ARENA_LEFT_X,
    FINAL_ARENA_RIGHT_X,
    FINAL_ARENA_CEILING_Y,
    FINAL_ARENA_FLOOR_Y,
)

# Basement intro: player spawns this many px above the floor and drops in
BASEMENT_DROP_HEIGHT = 160.0
BASEMENT_LIGHT_OPEN_TIME = 0.8
BASEMENT_INTRO_FAILSAFE = 3.0

# Main world 1F spawn (x, y): mid-air drop onto the new 4-floor main_world.tmx 1F floor (y=2704)
MAIN_WORLD_SPAWN = (100.0, 2367.0)
from bosses import Sans, Vergil, Mohg
from mohg import MOHG_INTRO_LINES
from enemies import Slimer, Bat, Mushroom, ENEMY_CLASSES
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
VESTIBULE_PATH = "map/vestibule.tmx"
VESTIBULE_SPAWN = (180.0, 440.0)
VESTIBULE_ARENA_LEFT_X = 540.0
VESTIBULE_ARENA_RIGHT_X = 1860.0
VESTIBULE_ARENA_INNER_LEFT = 568.0
VESTIBULE_TRIGGER_X = 720.0
VESTIBULE_CEILING_Y = 64
VESTIBULE_FLOOR_Y = 640
VESTIBULE_BARRIER_W = 28
# After the Judgement Hall talk, the Sans fight takes place in this dedicated arena map
SANS_ARENA_PATH = "map/sans_arena.tmx"
SANS_ARENA_SPAWN_X = 280.0

# Map filenames containing these keywords are treated as Boss Arenas (fixed camera, Boss fight)
BOSS_ARENA_KEYWORDS = ("boss1arena", "boss1_arena", "boss1", "bass1")

# Delay (in seconds) after defeating the final Boss (Vergil) before showing THE END screen
VICTORY_RETURN_DELAY = 3.0
GAME_END_DELAY = 2.0

# Optional custom triggers per map
MAP_TRIGGERS = {}

# Slime Outpost right edge: only regular enemies spawned west of this count toward outpost_cleared
OUTPOST_MAX_X = 1960.0

# Judgement Hall / Sans Boss Arena bounds in new 4-floor map/main_world.tmx (1F floor y=2704, 2F bottom y=2144)
SANS_ARENA_LEFT_X = 2120.0
SANS_ARENA_RIGHT_X = 3580.0
SANS_ARENA_INNER_LEFT = 2148.0
SANS_ARENA_CEILING_Y = 2144
SANS_ARENA_FLOOR_Y = 2704
SANS_ARENA_BARRIER_W = 28

# 4F Throne Room outer locked entrance in map/main_world.tmx (x=0..1056, y=0..624)
THRONE_ROOM_LEFT_X = 16.0
THRONE_ROOM_RIGHT_X = 1056.0
THRONE_ROOM_CEILING_Y = 0
THRONE_ROOM_FLOOR_Y = 624
THRONE_ROOM_BARRIER_W = 28
THRONE_ROOM_DEFAULT_RECT = pygame.Rect(0, 0, 1056, 624)
THRONE_DOOR_DEFAULT_RECT = pygame.Rect(1056, 480, 96, 144)

# Multi-floor lighting & ambience Y bands in map/main_world.tmx (origin/map alignment)
MAIN_WORLD_2F_DARK_Y = (1456, 2144)
MAIN_WORLD_3F_COLD_Y = (784, 1312)
MAIN_WORLD_4F_CORRUPT_Y = (0, 624)

# Standalone Vergil Dimensional Rift Arena (1600 x 768, entered via portal inside 4F Throne Room)
VERGIL_ARENA_PATH = "map/vergil_arena.tmx"
VERGIL_ARENA_LEFT_X = 212.0
VERGIL_ARENA_RIGHT_X = 1488.0
VERGIL_ARENA_CEILING_Y = 0
VERGIL_ARENA_FLOOR_Y = 656
VERGIL_ARENA_TRIGGER_X = 480.0
VERGIL_BARRIER_W = 28
VERGIL_SPAWN_POS = (1180.0, 656.0)
VERGIL_THRONE_SAFE_RETURN = ("map/main_world.tmx", (848.0, 624.0))

# Hidden Sewer Boss Arena: Mohg, Lord of Blood (Cocoon of the Empyrean temple, 1600 x 768)
MOHG_ARENA_PATH = "map/mohg_arena.tmx"
MOHG_ARENA_LEFT_X = 212.0
MOHG_ARENA_RIGHT_X = 1488.0
MOHG_ARENA_CEILING_Y = 0
MOHG_ARENA_FLOOR_Y = 656
MOHG_TRIGGER_X = 460.0
MOHG_BARRIER_W = 28
MOHG_SPAWN_POS = (1160.0, 656.0)
MOHG_WAYGATE_SAFE_RETURN = ("map/basement.tmx", (180.0, 1360.0))

# Scheme B Smooth Camera (dt-independent exponential damping fused with all local arena clamps)
CAMERA_FOLLOW_X = 10.0
CAMERA_FOLLOW_Y = 6.0


class Game:
    def __init__(self):
        enable_windows_dpi_awareness()
        pygame.init()
        self.window_surface = pygame.display.set_mode(
            (WIDTH, HEIGHT), pygame.RESIZABLE
        )
        # Fixed logical 1280x720 virtual canvas: ALL world, lighting, HUD, modals, and endings render here!
        self.screen = pygame.Surface((WIDTH, HEIGHT))
        self.virtual_surface = self.screen
        self.viewport = ViewportScaler(WIDTH, HEIGHT, mode="fit")
        self.viewport.update_window_size(*self.window_surface.get_size())
        self._is_fullscreen = False
        self._windowed_size = (WIDTH, HEIGHT)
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

        self.vestibule_background = self._build_vestibule_background()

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
        self.in_menu_slots = False
        self.in_menu_difficulty = False
        self.in_menu_name = False
        self.pending_new_slot_id = 1
        self.pending_new_difficulty = DEFAULT_DIFFICULTY
        self.player_name = save_manager.DEFAULT_PLAYER_NAME
        self.difficulty = DEFAULT_DIFFICULTY
        self.difficulty_menu = DifficultyMenu()
        self.name_input_menu = NameInputMenu()
        self.save_panel_open = False
        self.pending_save_checkpoint = None
        self.save_slot_menu = SaveSlotMenu()
        self.inventory_ui = InventoryUI()
        self.timed_banners = TimedBannerManager()
        self.charm_drops = pygame.sprite.Group()
        self.key_drops = pygame.sprite.Group()
        self.charm_acquire_text = ""
        self.charm_acquire_timer = 0.0
        self.karma_particles = []
        self.active_slot_id = 1
        self.play_time_seconds = 0.0
        self._slots_cache = []
        self.menu_fade_active = False
        self.menu_fade_alpha = 0.0
        self.menu_fade_action = None
        self._fullscreen_fx_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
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
        self._cam_fx = 0.0
        self._cam_fy = 0.0
        self._transition_dt_guard = False
        self._sans_walkin_target_x = None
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
        self.hitstop_timer = 0.0
        self.screen_dim_timer = 0.0
        self.screen_shake_timer = 0.0
        self.screen_shake_intensity = 7.0
        self.intro_letterbox_ratio = 0.0
        self.rift_cutscene_active = False
        self.rift_cutscene_timer = 0.0
        self.rift_cutscene_stage = 0
        self.rift_pos = [0.0, 0.0]
        self.flashlight = FlashlightOverlay()
        self._reset_basement_intro()
        self.rift_blackout_alpha = 0
        self.dialogue_box = DialogueBox()
        self.npcs = []
        # Shop purchase counts per item id (kept across death respawns, cleared on new game)
        self.shop_purchases = {}
        self.shop = Shop()
        self.waygate_modal = WaygateConfirmModal()
        self.altar_modal = AltarChoiceModal()
        self.altar_choice = "none"       # "none" | "sacrifice" | "polish"
        self.ending_variant = "normal"   # "normal" | "blood_kingdom" | "true"
        self.throne_room_unlocked_by = "none"  # "none" | "throne_key" | "flesh_key"
        self.endings_unlocked = []
        self.last_ending = ""
        self.ending_cutscene = EndingCutsceneController()
        self.final_arena_map = None
        self.final_sans_ally = None
        self.final_mohg_boss = None
        self.final_battle_bgm_started = False
        self.final_battle_victory_triggered = False
        self.final_retry_modal = FinalBattleRetryModal()
        self._pause_return_state = State.PLAYING
        self.mohg_encounter_started = False
        self.mohg_bgm_started = False
        self.mohg_intro_seen = False
        self.mohg_left_lock_rect = None
        self.mohg_return_respawn = None
        self.vergil_left_lock_rect = None
        self.vergil_return_respawn = None
        self._barrier_surf_cache = {}
        self.bleed_particles = []
        self.player_arrows = []
        self.bow_particles = BowParticlePool()
        # spawn_ids of regular enemies that already dropped coins (each drops once per game)
        self.coin_looted_ids = set()
        self.coins_group = pygame.sprite.Group()
        self._tracked_mobs = []
        self.outpost_cleared = False
        self.outpost_barrier_rect = None
        self.judgement_hall_lock_rect = None
        self.judgement_hall_right_lock_rect = None
        self.vestibule_left_lock_rect = None
        self.vestibule_right_lock_rect = None
        self.throne_right_lock_rect = None
        self.throne_door_lock_rect = None
        self.throne_room = ThroneRoom()
        self.dark_overlay = DarkAreaOverlay()
        self.dark_areas = []
        self.ruins_fx = RuinsAmbience()
        self.throne_fx = ThroneAmbience()
        self.cave_fx = CaveAmbience()      # 地下室：灰塵 + 螢火蟲
        self.chapel_fx = ChapelAmbience()  # 教堂地圖（zone=light_shaft）：窗光、灰塵、碎玻璃、勝利金光
        self.chapel_screen_fx = ScreenFX() # 只給 chapel_fx 用的壓暗 / 閃光（震動、頓幀仍用原本的）
        self._throne_door_player_x = 0.0
        self.throne_door_interact_rect = pygame.Rect(
            int(THRONE_DOOR_DEFAULT_RECT.left) - 24,
            int(THRONE_DOOR_DEFAULT_RECT.top) - 16,
            int(THRONE_DOOR_DEFAULT_RECT.width) + 48,
            int(THRONE_DOOR_DEFAULT_RECT.height) + 16,
        )
        self.throne_key_state = "none"
        self.throne_room_unlocked = False
        self.blood_altar = None
        self.miniboss_defeated = False
        self.miniboss_encounter_started = False
        self.sans_encounter_started = False
        self.sans_bgm_pending = False
        self.vergil_encounter_started = False
        self.sans_boss = None
        self.vergil_boss = None
        self.lifts = []
        self.acid_pits = []
        self.torch_stand = None
        self.world_objects = WorldObjectManager()
        self.slimes_killed = 0
        self.sans_spared = False
        self.opened_chests = set()
        self.broken_zones = set()
        self.lit_torches = set()
        self.cleared_ambushes = set()
        self.world_flags = {}
        self.saved_cleared_enemies = {}
        self.boss_defeated = {"sans": False, "vergil": False, "mohg": False}
        self.cleared_stages = {}
        self.tutorial_state = {}
        self.tutorial_completed = False
        self.level_cleared = False
        self.stage_cleared = False
        self.portal_unlock_banner_timer = 0.0

        self.current_map_path = MAIN_WORLD_PATH
        self.game_map = None
        self.boss = None
        self.hud = None
        self.minimap = Minimap()
        self._refresh_slots_cache()
        self.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)

    def _disable_windows_ime(self):
        """
        Disable Pygame text input & detach Windows IME from the game HWND so pressing
        Shift never triggers Chinese/English IME popups or eats gameplay key events!
        """
        try:
            pygame.key.stop_text_input()
        except (pygame.error, AttributeError) as exc:
            print(f"[Main] Warning: stop_text_input unavailable: {exc}")
        if sys.platform == "win32":
            try:
                hwnd = pygame.display.get_wm_info().get("window")
                if hwnd:
                    ctypes.windll.imm32.ImmAssociateContext(hwnd, 0)
            except (OSError, AttributeError, pygame.error) as exc:
                print(f"[Main] Warning: Windows IME detach failed: {exc}")

    # ------------------------------------------------------------------
    # Resizable Window Viewport, F11 Fullscreen & Mouse Coordinate Mapping
    # ------------------------------------------------------------------
    def window_to_virtual(self, pos):
        """Convert OS window `(wx, wy)` -> logical `(vx, vy, inside_viewport)`."""
        return self.viewport.window_to_virtual(pos)

    def get_virtual_mouse_pos(self):
        """Return current mouse position mapped & clamped to the 1280x720 logical canvas."""
        vx, vy, _ = self.viewport.window_to_virtual(pygame.mouse.get_pos())
        return (vx, vy)

    def _remap_mouse_event(self, event):
        """
        Remap OS window mouse events (`MOUSEMOTION`, `MOUSEBUTTONDOWN`, `MOUSEBUTTONUP`)
        into fixed 1280x720 logical coordinates.
        Returns None for `MOUSEBUTTONDOWN` landing inside `#07080F` letterbox bars so
        black-bar clicks never trigger buttons, slashes, or bow draws.
        """
        if not hasattr(event, "pos"):
            return event
        vx, vy, inside = self.viewport.window_to_virtual(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and not inside:
            return None
        data = dict(event.dict)
        data["pos"] = (vx, vy)
        if "rel" in data and data["rel"] is not None:
            rx, ry = data["rel"]
            sx = self.viewport.scale_x if self.viewport.scale_x > 0.0 else 1.0
            sy = self.viewport.scale_y if self.viewport.scale_y > 0.0 else 1.0
            data["rel"] = (int(round(rx / sx)), int(round(ry / sy)))
        return pygame.event.Event(event.type, data)

    def _handle_window_resize(self, win_w, win_h):
        """Synchronize viewport state after OS VIDEORESIZE / WINDOWSIZECHANGED without resetting audio/state."""
        w = int(win_w) if win_w is not None else 0
        h = int(win_h) if win_h is not None else 0
        cur_surf = pygame.display.get_surface()
        if cur_surf is not None:
            self.window_surface = cur_surf
        if w < 10 or h < 10:
            self.viewport.set_minimized(True)
            self._transition_dt_guard = True
            return
        if not self._is_fullscreen:
            self._windowed_size = (w, h)
        self.viewport.update_window_size(w, h)
        self._transition_dt_guard = True

    def resize_window(self, win_w, win_h):
        """Programmatically resize the OS display window (safe for extreme tiny/0x0 sizes)."""
        w = int(win_w) if win_w is not None else 0
        h = int(win_h) if win_h is not None else 0
        if w < 10 or h < 10:
            self.viewport.update_window_size(w, h)
            self._transition_dt_guard = True
            return
        flags = pygame.FULLSCREEN if self._is_fullscreen else pygame.RESIZABLE
        try:
            self.window_surface = pygame.display.set_mode((w, h), flags)
        except pygame.error as exc:
            print(f"[Viewport] Warning: set_mode({w}x{h}) failed: {exc}")
        if not self._is_fullscreen:
            self._windowed_size = (w, h)
        actual_w, actual_h = self.window_surface.get_size() if self.window_surface is not None else (w, h)
        self.viewport.update_window_size(actual_w, actual_h)
        self._transition_dt_guard = True

    def toggle_fullscreen(self):
        """Toggle F11 fullscreen <-> resizable windowed mode while preserving game state & audio."""
        if self.state == State.MENU and self.in_menu_name:
            return
        if not self._is_fullscreen:
            cur_w, cur_h = (
                self.window_surface.get_size()
                if self.window_surface is not None
                else self._windowed_size
            )
            if cur_w >= 320 and cur_h >= 180:
                self._windowed_size = (cur_w, cur_h)
            target_size = (WIDTH, HEIGHT)
            try:
                desktops = pygame.display.get_desktop_sizes()
                if desktops and desktops[0][0] >= 320 and desktops[0][1] >= 180:
                    target_size = (int(desktops[0][0]), int(desktops[0][1]))
            except (pygame.error, AttributeError) as exc:
                print(f"[Viewport] Warning: get_desktop_sizes unavailable: {exc}")
            try:
                self.window_surface = pygame.display.set_mode(target_size, pygame.FULLSCREEN)
                self._is_fullscreen = True
            except pygame.error as exc:
                print(f"[Viewport] Warning: FULLSCREEN failed ({exc}), trying NOFRAME fallback.")
                try:
                    self.window_surface = pygame.display.set_mode(target_size, pygame.NOFRAME)
                    self._is_fullscreen = True
                except pygame.error as exc2:
                    print(f"[Viewport] Warning: NOFRAME fallback failed ({exc2}), staying windowed.")
        else:
            rw, rh = self._windowed_size
            rw = max(320, int(rw))
            rh = max(180, int(rh))
            try:
                self.window_surface = pygame.display.set_mode((rw, rh), pygame.RESIZABLE)
                self._is_fullscreen = False
            except pygame.error as exc:
                print(f"[Viewport] Warning: returning to windowed {rw}x{rh} failed: {exc}")
        if self.window_surface is not None:
            self.viewport.update_window_size(*self.window_surface.get_size())
        self._transition_dt_guard = True
        if not self.in_menu_name:
            self._disable_windows_ime()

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

    def load_map(self, map_path: str) -> GameMap:
        resolved = self.resolve_map_path(map_path)
        print(f"[Map System] Loading map: {resolved}")
        return GameMap(resolved)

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
                    self.screen_shake_timer = 0.25
                    self.screen_shake_intensity = 4.0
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

        if self.screen_shake_timer > 0.0:
            self.screen_shake_timer = max(0.0, self.screen_shake_timer - raw_dt)
        for vfx in list(self.vfx_group):
            vfx.update(raw_dt)
        self.update_camera(raw_dt)
        self.hud.update(raw_dt)

    def is_sans_arena(self):
        return "sans_arena" in self.map_name()

    def is_vergil_arena(self):
        return "vergil_arena" in self.map_name()

    def is_mohg_arena(self):
        return "mohg_arena" in self.map_name()

    def is_boss_arena(self):
        return self.is_sans_arena() or self.is_vergil_arena() or self.is_mohg_arena()

    def is_altar_ritual_active(self):
        return bool(self.blood_altar is not None and self.blood_altar.ritual_active)

    def _clear_active_overlays(self):
        """Safely close all modals, dialogue boxes & overlays (used on Main Menu / New Game)."""
        if hasattr(self, "dialogue_box") and self.dialogue_box is not None:
            self.dialogue_box.reset()
        if hasattr(self, "waygate_modal") and self.waygate_modal is not None:
            self.waygate_modal.close()
        if hasattr(self, "altar_modal") and self.altar_modal is not None:
            self.altar_modal.close()
        if hasattr(self, "shop") and self.shop is not None:
            self.shop.close()
        if hasattr(self, "inventory_ui") and self.inventory_ui is not None:
            self.inventory_ui.open_flag = False
        if hasattr(self, "minimap") and self.minimap is not None:
            self.minimap.close_enlarged()
        if hasattr(self, "final_retry_modal") and self.final_retry_modal is not None:
            self.final_retry_modal.close()
        if hasattr(self, "ending_cutscene") and self.ending_cutscene is not None:
            self.ending_cutscene.active = False
        if getattr(self, "in_menu_name", False):
            self.in_menu_name = False
            try:
                pygame.key.stop_text_input()
            except (pygame.error, AttributeError) as exc:
                print(f"[Main] Warning: stop_text_input failed in overlay cleanup: {exc}")
        self.save_panel_open = False
        self.pending_save_checkpoint = None
        if self.blood_altar is not None:
            self.blood_altar.ritual_active = False
            self.blood_altar._ritual_callback = None
        if hasattr(self, "player") and self.player is not None:
            self.player.cancel_bow_draw()
        if hasattr(self, "player_arrows"):
            self.player_arrows.clear()
        if hasattr(self, "bow_particles"):
            self.bow_particles.clear()

    def is_boss_intro_active(self):
        """True while the current Boss is playing its opening INTRO cutscene."""
        return bool(
            self.boss is not None
            and self.boss.alive()
            and getattr(self.boss, "state", "") == "INTRO"
        )

    def _build_vestibule_background(self):
        """
        Pre-bake a crisp pixel-art transitional background for Sanctum Vestibule:
        dark slate crypt on the left gradually warming toward faint amber-gold gothic arches on the right.
        """
        surf = pygame.Surface((WIDTH, HEIGHT))
        # Horizontal dark-slate -> faint warm-amber stone gradient (coarse pixel bands)
        for bx in range(0, WIDTH, 16):
            t = bx / max(1, WIDTH - 16)
            r = int(16 + 34 * t)
            g = int(18 + 22 * t)
            b = int(28 + 2 * t)
            pygame.draw.rect(surf, (r, g, b), (bx, 0, 16, HEIGHT))

        # Subtle background stone masonry seams
        for y in range(64, HEIGHT, 32):
            pygame.draw.line(surf, (12, 12, 18), (0, y), (WIDTH, y), 1)
            row_off = 24 if (y // 32) % 2 else 0
            for x in range(row_off, WIDTH, 48):
                pygame.draw.line(surf, (12, 12, 18), (x, y), (x, y + 32), 1)

        # Tall recessed gothic arches & pillars warming from left to right
        arch_xs = (140, 420, 700, 980, 1200)
        for i, ax in enumerate(arch_xs):
            warmth = i / max(1, len(arch_xs) - 1)
            win_w, win_h = 112, 340
            win_top = 150
            wx = ax - win_w // 2
            # Recessed gothic window glow
            glow_col = (
                int(32 + 125 * warmth),
                int(36 + 88 * warmth),
                int(56 + 18 * warmth),
            )
            pygame.draw.rect(surf, glow_col, (wx, win_top + 48, win_w, win_h - 48))
            pygame.draw.ellipse(surf, glow_col, (wx, win_top, win_w, 96))
            # Dark stone tracery bars
            pygame.draw.rect(surf, (20, 20, 28), (ax - 3, win_top + 8, 6, win_h - 8))
            for my in (win_top + 96, win_top + 190, win_top + 280):
                pygame.draw.line(surf, (20, 20, 28), (wx, my), (wx + win_w, my), 4)
            # Soft diagonal warm light beam on the eastern arches
            if warmth >= 0.45:
                beam = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
                alpha = int(22 + 30 * warmth)
                pts = [
                    (wx + 8, win_top + 60),
                    (wx + win_w - 8, win_top + 60),
                    (wx + win_w + 90, HEIGHT),
                    (wx - 20, HEIGHT),
                ]
                pygame.draw.polygon(beam, (245, 195, 90, alpha), pts)
                surf.blit(beam, (0, 0))
            # Stone framing columns between arches
            col_x = ax + 115
            pygame.draw.rect(surf, (28, 26, 36), (col_x, 64, 46, HEIGHT - 64))
            pygame.draw.rect(surf, (62, 54, 52), (col_x + 4, 64, 8, HEIGHT - 64))
            pygame.draw.rect(surf, (14, 14, 20), (col_x, 64, 46, HEIGHT - 64), 2)

        return surf

    def is_vestibule(self):
        return "vestibule" in self.map_name()

    def is_main_world(self):
        return "main_world" in self.map_name()

    def is_sans_resolved(self):
        """Single source of truth: True if Sans was either defeated in combat OR spared peacefully."""
        return bool(self.boss_defeated.get("sans", False) or self.sans_spared)

    def check_stage_clear_condition(self):
        """
        Evaluate the current stage's Exit Portal unlock condition:
        - Tutorial: Gate 2 open (Parry Turret shattered & all tutorial zones cleared)
        - Main World (Seamless Slime Outpost -> Judgement Hall): Sans defeated or spared!
        - Boss Arenas (Sans / Vergil): Boss defeated (is_dead == True)
        """
        if self.is_tutorial:
            return bool(
                self.tutorial_manager is not None
                and getattr(self.tutorial_manager, "gate5_open", False)
            )
        if self.is_vestibule():
            return self.miniboss_defeated or (
                self.miniboss_encounter_started
                and self.boss is not None
                and (getattr(self.boss, "is_dead", False) or not self.boss.alive())
            )
        if self.is_main_world():
            return (
                self.is_sans_resolved()
                or (
                    self.sans_encounter_started
                    and self.sans_boss is not None
                    and (getattr(self.sans_boss, "is_dead", False) or not self.sans_boss.alive())
                )
            )
        if self.is_boss_arena():
            return self.boss is not None and (
                getattr(self.boss, "is_dead", False) or not self.boss.alive()
            )
        return True

    def get_floor_y_at(self, x: float, default=640, ref_y=None) -> int:
        """
        Find the ground surface Y coordinate beneath horizontal coordinate x.
        - When ref_y is provided (multi-floor maps like 4-floor main_world.tmx & 2-floor basement.tmx):
          returns the closest walkable surface at or below (ref_y - 32), keeping 2F/3F/4F entities
          & drops cleanly grounded on their actual floor instead of snapping down to 1F!
        - When ref_y is None: returns the lowest ground floor at x (backward compatible).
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
            if ref_y is not None:
                below = [t for t in matching_tops if t >= float(ref_y) - 32.0]
                if below:
                    return min(below)
                return min(matching_tops, key=lambda t: abs(t - float(ref_y)))
            return max(matching_tops)

        floor_candidates = [
            r.top
            for r in self.game_map.collisions
            if r.width >= 200 and r.top >= 450
        ]
        if floor_candidates:
            if ref_y is not None:
                return min(floor_candidates, key=lambda t: abs(t - float(ref_y)))
            return max(floor_candidates)
        return default

    def get_floor_y(self, default=640):
        return self.get_floor_y_at(240.0, default=default)

    def _convert_tiled_portals_to_triggers(self):
        """
        Convert Tiled portals into MapTrigger objects:
        - 'hole' in main_world.tmx: hidden jump-triggered warp to basement.tmx (always open, no image)
        - All other portals: interactive '[E] Enter Portal' triggers locked until stage enemies/boss are cleared
        """
        triggers = list(MAP_TRIGGERS.get(self.map_name(), []))
        if not self.game_map or not getattr(self.game_map, "portals", None):
            return triggers

        has_enemies = bool(
            self.is_tutorial
            or self.is_vestibule()
            or self.is_main_world()
            or self.is_boss_arena()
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

            props = portal.get("properties") or {}
            is_waygate = str(props.get("waygate", "")).lower() in ("true", "1", "yes") or bool(
                props.get("waygate", False)
            )
            is_waygate_return = str(props.get("waygate_return", "")).lower() in ("true", "1", "yes") or bool(
                props.get("waygate_return", False)
            )
            is_return_1f = str(props.get("return_1f", "")).lower() in ("true", "1", "yes") or bool(
                props.get("return_1f", False)
            )
            is_vergil_rift = str(props.get("vergil_rift", "")).lower() in ("true", "1", "yes") or bool(
                props.get("vergil_rift", False)
            )
            is_vergil_return = str(props.get("vergil_return", "")).lower() in ("true", "1", "yes") or bool(
                props.get("vergil_return", False)
            )

            portal_style = "default"
            dormant = False
            if portal_name == "hole":
                trigger_mode = "hole_jump"
                unlocked = (not self.is_main_world()) or self.is_sans_resolved()
                hidden = True
                display_name = "hole"
            elif is_waygate:
                trigger_mode = "interact"
                unlocked = True
                hidden = False
                portal_style = "waygate"
                dormant = bool(self.boss_defeated.get("mohg", False))
                display_name = portal.get("name") or "Blood Waygate"
            elif is_waygate_return:
                trigger_mode = "interact"
                unlocked = True
                hidden = False
                portal_style = "waygate_return"
                display_name = portal.get("name") or "Return Waygate"
            elif is_return_1f:
                trigger_mode = "interact"
                unlocked = True
                hidden = False
                portal_style = "return_1f"
                display_name = portal.get("name") or "Return to 1F"
            elif is_vergil_rift:
                trigger_mode = "interact"
                unlocked = True
                hidden = False
                portal_style = "vergil_rift"
                dormant = bool(self.boss_defeated.get("vergil", False))
                display_name = portal.get("name") or "Vergil Rift"
            elif is_vergil_return:
                trigger_mode = "interact"
                unlocked = True
                hidden = False
                portal_style = "vergil_return"
                display_name = portal.get("name") or "Return Rift"
            else:
                trigger_mode = "interact"
                unlocked = bool(self.level_cleared) or (not has_enemies)
                hidden = False
                display_name = portal.get("name") or "Portal"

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
                    portal_style=portal_style,
                    dormant=dormant,
                )
            )
        return triggers

    def _rebuild_sprite_groups(self):
        """
        Keep self.enemies and self.all_sprites cleanly synced across Player, Bosses (Sans, Vergil, Rift Enforcer),
        and regular enemies (Slimers).
        """
        self.enemies = pygame.sprite.Group()
        self.all_sprites = pygame.sprite.Group(self.player)
        for b in (self.boss, self.sans_boss, self.vergil_boss):
            if b is not None and getattr(b, "boss_health", 0) > 0 and not getattr(b, "is_dead", False):
                self.enemies.add(b)
                self.all_sprites.add(b)
        for mob in self.regular_enemies:
            if getattr(mob, "hp", 0) > 0 and not getattr(mob, "is_dead", False):
                self.enemies.add(mob)
                self.all_sprites.add(mob)

    def spawn_boss(self, boss_cls=Sans, floor_y=None, start_x=1520):
        """Spawn the specified Boss class (Sans for Level 1, Vergil for Level 2) with map collision binding."""
        if floor_y is None:
            floor_y = self.get_floor_y_at(start_x, default=640)
        self.boss = boss_cls(
            self.player,
            start_x=start_x,
            ground_y=floor_y,
            game_map=self.game_map,
            difficulty_id=self.difficulty,
        )
        self._rebuild_sprite_groups()
        if self.hud is not None:
            self.hud.boss = self.boss
            self.hud.boss_display_hp = float(self.boss.boss_health)

    def _get_regular_enemy_spawn_specs(self):
        """
        Return structured regular enemy spawn specs from the current Tiled map's
        'enemies' object layer (matching GitHub origin/map exact coordinates & types:
        Slimer, Bat, Mushroom), with safe fallback if a map has no 'enemies' layer.
        """
        map_key = self.map_name()
        tmx_enemies = getattr(self.game_map, "enemies_data", None)
        if tmx_enemies:
            specs = []
            for idx, data in enumerate(tmx_enemies):
                kind = str(data.get("enemy", "slimer")).strip().lower()
                cls = ENEMY_CLASSES.get(kind, Slimer)
                oid = data.get("id")
                spawn_id = f"{map_key}:obj_{oid}" if oid is not None else f"{map_key}:{kind}_{idx}"
                sx = float(data["x"])
                sy = float(data["y"])
                is_outpost = bool(data.get("is_outpost", False)) or (
                    self.is_main_world() and kind == "slimer" and sx < OUTPOST_MAX_X and sy >= 2400.0
                )
                specs.append(
                    {
                        "cls": cls,
                        "kind": kind,
                        "x": sx,
                        "y": sy,
                        "patrol_range": float(data.get("patrol_range", 90.0)),
                        "spawn_id": spawn_id,
                        "legacy_id": f"{map_key}:slimer_{idx}",
                        "is_outpost": is_outpost,
                        "ambush": bool(data.get("ambush", False)),
                    }
                )
            return specs

        if self.is_main_world():
            fallback = [
                (520.0, 2704.0, 90.0),
                (690.0, 2704.0, 90.0),
                (1420.0, 2704.0, 85.0),
                (1620.0, 2704.0, 85.0),
                (4760.0, 2704.0, 90.0),
                (5312.0, 2704.0, 90.0),
            ]
            return [
                {
                    "cls": Slimer,
                    "kind": "slimer",
                    "x": sx,
                    "y": sy,
                    "patrol_range": pr,
                    "spawn_id": f"{map_key}:slimer_{idx}",
                    "legacy_id": f"{map_key}:slimer_{idx}",
                    "is_outpost": sx < OUTPOST_MAX_X,
                }
                for idx, (sx, sy, pr) in enumerate(fallback)
            ]
        return []

    def _outpost_spawn_count(self):
        """Number of regular enemy spawns belonging to the 1F Slime Outpost."""
        return sum(
            1 for spec in self._get_regular_enemy_spawn_specs() if spec.get("is_outpost", False)
        )

    def _outpost_alive_count(self):
        """Regular enemies still alive that belong to the 1F Slime Outpost."""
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
            if getattr(mob, "hp", 1) > 0:
                continue
            # Option B1: strictly count non-tutorial Slimer deaths (never RiftEnforcer / Bat / Mushroom / Tutorial)
            if (
                not self.is_tutorial
                and isinstance(mob, Slimer)
                and not getattr(mob, "_slime_kill_counted", False)
            ):
                mob._slime_kill_counted = True
                self.slimes_killed += 1
            if getattr(mob, "coins_dropped", False):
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

    def _spawn_ambush_mobs_in_rect(self, room_rect):
        """Spawn ambush=True regular enemies located inside an AmbushRoom rect when triggered."""
        spawned = []
        for spec in self._get_regular_enemy_spawn_specs():
            if not spec.get("ambush", False):
                continue
            sx, sy = float(spec["x"]), float(spec["y"])
            if not room_rect.collidepoint(int(sx), int(sy)):
                continue
            enemy_cls = spec["cls"]
            spawn_y = sy if spec["kind"] == "bat" else float(self.get_floor_y_at(sx, default=int(round(sy)), ref_y=sy))
            mob = enemy_cls(
                self.player,
                start_x=sx,
                ground_y=spawn_y,
                game_map=self.game_map,
                patrol_range=float(spec["patrol_range"]),
                difficulty_id=self.difficulty,
            )
            mob.spawn_id = spec["spawn_id"]
            mob.is_outpost = False
            self.regular_enemies.add(mob)
            spawned.append(mob)
        self._rebuild_sprite_groups()
        return spawned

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

        map_key = self.map_name()
        cleared_ids = self.saved_cleared_enemies.get(map_key, set())
        self.regular_enemy_spawns = self._get_regular_enemy_spawn_specs()
        for spec in self.regular_enemy_spawns:
            if spec.get("ambush", False):
                continue
            spawn_id = spec["spawn_id"]
            legacy_id = spec.get("legacy_id")
            if spawn_id in cleared_ids or (legacy_id and legacy_id in cleared_ids):
                continue
            enemy_cls = spec["cls"]
            sx = float(spec["x"])
            sy = float(spec["y"])
            patrol_range = float(spec["patrol_range"])
            if spec["kind"] == "bat":
                # Aerial Bat uses exact GitHub hover center (x, y) — do NOT snap to floor!
                spawn_y = sy
            else:
                spawn_y = float(self.get_floor_y_at(sx, default=int(round(sy)), ref_y=sy))
            mob = enemy_cls(
                self.player,
                start_x=sx,
                ground_y=spawn_y,
                game_map=self.game_map,
                patrol_range=patrol_range,
                difficulty_id=self.difficulty,
            )
            mob.spawn_id = spawn_id
            mob.is_outpost = bool(spec.get("is_outpost", False))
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
            if self.is_sans_resolved():
                # Sans is already defeated or spared — NEVER resurrect him on Checkpoint respawn!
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
                    and getattr(self.boss, "difficulty_id", None) == self.difficulty
                ):
                    self.boss.game_map = self.game_map
                    self.boss.spawn_x = float(boss_x)
                    self.boss.spawn_y = float(floor_y)
                    self.boss.reset()
                else:
                    self.spawn_boss(boss_cls=Sans, floor_y=floor_y, start_x=boss_x)
        elif self.is_mohg_arena():
            # Hidden Sewer Boss Arena: Mohg, Lord of Blood (Cocoon of the Empyrean)
            self.boss = None
            self.sans_boss = None
            self.vergil_boss = None
            self.mohg_encounter_started = False
            self.mohg_bgm_started = False
            self.mohg_left_lock_rect = None
            self.regular_enemies.empty()
            if not self.boss_defeated.get("mohg", False):
                mx, my = MOHG_SPAWN_POS
                floor_y = self.get_floor_y_at(mx, default=int(my), ref_y=my)
                mohg = Mohg(
                    target_player=self.player,
                    start_x=mx,
                    ground_y=floor_y,
                    game_map=self.game_map,
                    difficulty_id=self.difficulty,
                    arena_bounds=(MOHG_ARENA_LEFT_X, MOHG_ARENA_RIGHT_X, MOHG_ARENA_CEILING_Y, floor_y),
                )
                self.boss = mohg
                self.level_cleared = False
                self.stage_cleared = False
                self._rebuild_sprite_groups()
            else:
                self.boss = None
                self.level_cleared = True
                self.stage_cleared = True
                self._rebuild_sprite_groups()
        elif self.is_vergil_arena():
            self.boss = None
            self.sans_boss = None
            self.vergil_boss = None
            self.vergil_encounter_started = False
            self.vergil_left_lock_rect = None
            self.regular_enemies.empty()
            if not self.boss_defeated.get("vergil", False):
                vx, vy = VERGIL_SPAWN_POS
                floor_y = self.get_floor_y_at(vx, default=int(vy), ref_y=vy)
                self.vergil_boss = Vergil(
                    target_player=self.player,
                    start_x=vx,
                    ground_y=floor_y,
                    game_map=self.game_map,
                    difficulty_id=self.difficulty,
                    arena_bounds=(
                        VERGIL_ARENA_LEFT_X,
                        VERGIL_ARENA_RIGHT_X,
                        VERGIL_ARENA_CEILING_Y,
                        floor_y,
                    ),
                )
                self.vergil_boss.start_throne_wait(face_left=True)
                self.boss = self.vergil_boss
                self.level_cleared = False
                self.stage_cleared = False
            else:
                self.boss = None
                self.level_cleared = True
                self.stage_cleared = True
                self.audio.stop_bgm(fadeout_ms=400)
        elif self.is_vestibule():
            if not self.miniboss_defeated:
                self.miniboss_encounter_started = False
                self._unlock_vestibule_left_barrier()
                self._lock_vestibule_right_barrier()
                self._spawn_vestibule_miniboss()
            else:
                self._unlock_vestibule_left_barrier()
                self._unlock_vestibule_right_barrier(play_fx=False)
                self.boss = None
        elif self.is_main_world():
            # Reset 1F Sans Judgement Hall & 4F Throne Room outer gate cleanly on death respawn!
            if not self.is_sans_resolved():
                self.sans_encounter_started = False
                self.sans_bgm_pending = False
                self.dialogue_box.reset()
                self._unlock_judgement_left_barrier()
                self._lock_judgement_right_barrier()
                self._spawn_peaceful_judgement_sans()
            else:
                self._unlock_judgement_left_barrier()
                self._unlock_judgement_right_barrier(play_fx=False)
                for trig in self.triggers:
                    if trig.trigger_mode == "hole_jump":
                        trig.unlocked = True
                        trig.unlock_anim_timer = 0.65
                if self.sans_spared:
                    self._spawn_peaceful_judgement_sans()
                else:
                    self.sans_boss = None

            self.vergil_encounter_started = False
            self.vergil_boss = None
            if not self.throne_room_unlocked and not self.boss_defeated.get("vergil", False):
                self._lock_throne_door_barrier()
            else:
                self._unlock_throne_door_barrier(play_fx=False)

            self.audio.stop_bgm(fadeout_ms=600)
            self.boss = self.sans_boss

        self._rebuild_sprite_groups()

        if self.hud is not None:
            self.hud.boss = self.boss
            self.hud.boss_display_hp = (
                float(self.boss.boss_health) if self.boss is not None else 0.0
            )

    def _lock_judgement_left_barrier(self):
        if self.game_map is None:
            return
        if self.judgement_hall_lock_rect is None:
            self.judgement_hall_lock_rect = pygame.Rect(
                int(SANS_ARENA_LEFT_X),
                int(SANS_ARENA_CEILING_Y),
                int(SANS_ARENA_BARRIER_W),
                int(SANS_ARENA_FLOOR_Y - SANS_ARENA_CEILING_Y),
            )
        if self.judgement_hall_lock_rect not in self.game_map.collisions:
            self.game_map.collisions.append(self.judgement_hall_lock_rect)

    def _unlock_judgement_left_barrier(self):
        if (
            self.game_map is not None
            and self.judgement_hall_lock_rect is not None
            and self.judgement_hall_lock_rect in self.game_map.collisions
        ):
            self.game_map.collisions.remove(self.judgement_hall_lock_rect)
        self.judgement_hall_lock_rect = None

    def _lock_judgement_right_barrier(self):
        if self.game_map is None:
            return
        if self.judgement_hall_right_lock_rect is None:
            self.judgement_hall_right_lock_rect = pygame.Rect(
                int(SANS_ARENA_RIGHT_X),
                int(SANS_ARENA_CEILING_Y),
                int(SANS_ARENA_BARRIER_W),
                int(SANS_ARENA_FLOOR_Y - SANS_ARENA_CEILING_Y),
            )
        if self.judgement_hall_right_lock_rect not in self.game_map.collisions:
            self.game_map.collisions.append(self.judgement_hall_right_lock_rect)

    def _unlock_judgement_right_barrier(self, play_fx=False):
        had_barrier = self.judgement_hall_right_lock_rect is not None
        if (
            self.game_map is not None
            and self.judgement_hall_right_lock_rect is not None
            and self.judgement_hall_right_lock_rect in self.game_map.collisions
        ):
            self.game_map.collisions.remove(self.judgement_hall_right_lock_rect)
        self.judgement_hall_right_lock_rect = None
        if play_fx and had_barrier:
            if self.vfx_group is not None:
                self.vfx_group.add(
                    PortalTeleportVFX(
                        int(SANS_ARENA_RIGHT_X + SANS_ARENA_BARRIER_W * 0.5),
                        int(SANS_ARENA_FLOOR_Y),
                        duration=0.75,
                        mode="arrive",
                    )
                )
            self.audio.play_sfx("level_clear")

    def _draw_energy_barrier(self, surface, rect):
        if rect is None:
            return
        screen_rect = rect.move(-self.camera_x, -self.camera_y)
        if screen_rect.right < 0 or screen_rect.left > WIDTH:
            return
        if screen_rect.bottom < 0 or screen_rect.top > HEIGHT:
            return
        t = pygame.time.get_ticks() * 0.004
        pulse = 0.5 + 0.5 * math.sin(t)
        fill_alpha = int(75 + 40 * pulse)
        edge_alpha = int(170 + 70 * pulse)
        panel = self._get_barrier_surf(screen_rect.width, screen_rect.height)
        panel.fill((35, 195, 255, fill_alpha))
        # Subtle horizontal scanlines for an energy seal look (no text)
        for y in range(0, screen_rect.height, 16):
            pygame.draw.line(
                panel,
                (145, 238, 255, int(45 + 35 * pulse)),
                (2, y),
                (screen_rect.width - 3, y),
                2,
            )
        pygame.draw.rect(
            panel,
            (110, 240, 255, edge_alpha),
            (0, 0, screen_rect.width, screen_rect.height),
            3,
        )
        surface.blit(panel, screen_rect.topleft)

    def _lock_mohg_left_barrier(self):
        if self.game_map is None:
            return
        if self.mohg_left_lock_rect is None:
            self.mohg_left_lock_rect = pygame.Rect(
                int(MOHG_ARENA_LEFT_X - MOHG_BARRIER_W),
                int(MOHG_ARENA_CEILING_Y),
                int(MOHG_BARRIER_W),
                int(MOHG_ARENA_FLOOR_Y - MOHG_ARENA_CEILING_Y),
            )
        if self.mohg_left_lock_rect not in self.game_map.collisions:
            self.game_map.collisions.append(self.mohg_left_lock_rect)

    def _unlock_mohg_left_barrier(self, play_fx=False):
        had = self.mohg_left_lock_rect is not None
        if (
            self.game_map is not None
            and self.mohg_left_lock_rect is not None
            and self.mohg_left_lock_rect in self.game_map.collisions
        ):
            self.game_map.collisions.remove(self.mohg_left_lock_rect)
        self.mohg_left_lock_rect = None
        if play_fx and had and self.vfx_group is not None:
            self.vfx_group.add(
                PortalTeleportVFX(int(MOHG_ARENA_LEFT_X), int(MOHG_ARENA_FLOOR_Y), duration=0.75, mode="arrive")
            )

    def _draw_crimson_barrier(self, surface, rect):
        if rect is None:
            return
        sr = rect.move(-self.camera_x, -self.camera_y)
        if sr.right < 0 or sr.left > WIDTH or sr.bottom < 0 or sr.top > HEIGHT:
            return
        t = pygame.time.get_ticks() * 0.005
        pulse = 0.5 + 0.5 * math.sin(t)
        panel = self._get_barrier_surf(sr.width, sr.height)
        panel.fill((160, 18, 36, int(82 + 42 * pulse)))
        for y in range(0, sr.height, 18):
            pygame.draw.line(panel, (245, 78, 96, int(55 + 40 * pulse)), (2, y), (sr.width - 3, y), 2)
        pygame.draw.rect(panel, (230, 46, 77, int(185 + 60 * pulse)), (0, 0, sr.width, sr.height), 3)
        surface.blit(panel, sr.topleft)

    def _lock_vestibule_left_barrier(self):
        if self.game_map is None:
            return
        if self.vestibule_left_lock_rect is None:
            self.vestibule_left_lock_rect = pygame.Rect(
                int(VESTIBULE_ARENA_LEFT_X),
                int(VESTIBULE_CEILING_Y),
                int(VESTIBULE_BARRIER_W),
                int(VESTIBULE_FLOOR_Y - VESTIBULE_CEILING_Y),
            )
        if self.vestibule_left_lock_rect not in self.game_map.collisions:
            self.game_map.collisions.append(self.vestibule_left_lock_rect)

    def _unlock_vestibule_left_barrier(self):
        if (
            self.game_map is not None
            and self.vestibule_left_lock_rect is not None
            and self.vestibule_left_lock_rect in self.game_map.collisions
        ):
            self.game_map.collisions.remove(self.vestibule_left_lock_rect)
        self.vestibule_left_lock_rect = None

    def _lock_vestibule_right_barrier(self):
        if self.game_map is None:
            return
        if self.vestibule_right_lock_rect is None:
            self.vestibule_right_lock_rect = pygame.Rect(
                int(VESTIBULE_ARENA_RIGHT_X),
                int(VESTIBULE_CEILING_Y),
                int(VESTIBULE_BARRIER_W),
                int(VESTIBULE_FLOOR_Y - VESTIBULE_CEILING_Y),
            )
        if self.vestibule_right_lock_rect not in self.game_map.collisions:
            self.game_map.collisions.append(self.vestibule_right_lock_rect)

    def _unlock_vestibule_right_barrier(self, play_fx=False):
        had_barrier = self.vestibule_right_lock_rect is not None
        if (
            self.game_map is not None
            and self.vestibule_right_lock_rect is not None
            and self.vestibule_right_lock_rect in self.game_map.collisions
        ):
            self.game_map.collisions.remove(self.vestibule_right_lock_rect)
        self.vestibule_right_lock_rect = None
        if play_fx and had_barrier:
            if self.vfx_group is not None:
                self.vfx_group.add(
                    PortalTeleportVFX(
                        int(VESTIBULE_ARENA_RIGHT_X + VESTIBULE_BARRIER_W * 0.5),
                        int(VESTIBULE_FLOOR_Y),
                        duration=0.75,
                        mode="arrive",
                    )
                )
            self.audio.play_sfx("level_clear")

    def _load_throne_room(self):
        """
        Load the 4F Throne Room stone header wall (`header`), double wooden-gold door
        (`id=108`), and chamber shadow (`id=235`) from map/main_world.tmx.
        Keeps local THRONE KEY / FLESH KEY lock rules & Vergil Rift portal intact.
        """
        if self.game_map is not None and self.throne_room.header is not None:
            old_header = self.throne_room.header
            self.game_map.collisions[:] = [
                w for w in self.game_map.collisions if w is not old_header
            ]
        if not self.is_main_world() or self.game_map is None:
            self.throne_room.load(None, None)
            return

        zones_data = getattr(self.game_map, "zones_data", []) or []
        door_data = next(
            (z for z in zones_data if z.get("zone") == "door" and z.get("requires") == "has_throne_key"),
            None,
        )
        room_data = next((z for z in zones_data if z.get("zone") == "hidden_room"), None)
        door_rect = pygame.Rect(door_data["rect"]) if door_data else pygame.Rect(THRONE_DOOR_DEFAULT_RECT)
        room_rect = pygame.Rect(room_data["rect"]) if room_data else pygame.Rect(THRONE_ROOM_DEFAULT_RECT)
        style = "crimson" if self.altar_choice == "sacrifice" or self.throne_key_state == "flesh_key" else "gold"
        is_open = bool(self.throne_room_unlocked or self.boss_defeated.get("vergil", False))
        self.throne_room.load(room_rect, door_rect, opened=is_open, unlock_style=style)
        if self.throne_room.interact_rect is not None:
            self.throne_door_interact_rect = pygame.Rect(self.throne_room.interact_rect)
        if self.throne_room.header is not None and self.throne_room.header not in self.game_map.collisions:
            self.game_map.collisions.append(self.throne_room.header)

    def _start_throne_door_cutscene(self, unlock_style="gold"):
        if not self.throne_room.active:
            return
        p = self.player
        p.stop_block()
        p.cancel_bow_draw()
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
        self._throne_door_player_x = float(p.pos_x)
        self.throne_room.start_cutscene(self.camera_x, self.camera_y, unlock_style=unlock_style)

    def _update_throne_door_cutscene(self, raw_dt):
        p = self.player
        room = self.throne_room
        if not p.on_ground:
            p.update(
                dt=raw_dt,
                raw_dt=raw_dt,
                active_hitboxes=self.active_hitboxes,
                vfx_group=self.vfx_group,
                map_width=self.game_map.width,
            )
            p.pos_x = self._throne_door_player_x
            p.velocity_x = 0.0
        else:
            p.flip = room.door_rect.centerx < p.pos_x
            p.facing_right = not p.flip
            p.animator.play("idle")
            p._prev_anim_state = "idle"
            image = p.animator.update_get_image(p.animation_speed["idle"], dt_scale=raw_dt * 60.0)
            p.image = pygame.transform.flip(image, True, False) if p.flip else image
        p.sync_boxes()

        self.update_camera(raw_dt)
        back_x, back_y = self.camera_x, self.camera_y

        def _req_shake(intensity, duration):
            self.screen_shake_intensity = max(self.screen_shake_intensity, float(intensity))
            self.screen_shake_timer = max(self.screen_shake_timer, float(duration))

        done = room.update_cutscene(raw_dt, self.audio, on_shake=_req_shake)
        self.intro_letterbox_ratio = room.letterbox()
        if not done:
            cx, cy = room.cutscene_camera(back_x, back_y)
            max_cam_x = max(0, self.game_map.width - WIDTH)
            max_cam_y = max(0, self.game_map.height - HEIGHT)
            self.camera_x = int(max(0, min(max_cam_x, round(cx))))
            self.camera_y = int(max(0, min(max_cam_y, round(cy))))
            self._cam_fx, self._cam_fy = float(self.camera_x), float(self.camera_y)
        else:
            self.intro_letterbox_ratio = 0.0
        for vfx in list(self.vfx_group):
            vfx.update(raw_dt)
        self.hud.update(raw_dt)
        self.timed_banners.update(raw_dt, paused=False)

    def _lock_throne_door_barrier(self):
        """Seal the 4F Throne Room double doors until unlocked with THRONE KEY or FLESH KEY."""
        if self.game_map is None:
            return
        door_src = self.throne_room.door_rect if self.throne_room.active else THRONE_DOOR_DEFAULT_RECT
        if self.throne_door_lock_rect is None:
            self.throne_door_lock_rect = pygame.Rect(door_src)
        if self.throne_door_lock_rect not in self.game_map.collisions:
            self.game_map.collisions.append(self.throne_door_lock_rect)
        if self.throne_room.active:
            self.throne_room.opened = False
            self.throne_room.open_k = 0.0

    def _unlock_throne_door_barrier(self, play_fx=False):
        had_door = self.throne_door_lock_rect is not None
        if (
            self.game_map is not None
            and self.throne_door_lock_rect is not None
            and self.throne_door_lock_rect in self.game_map.collisions
        ):
            self.game_map.collisions.remove(self.throne_door_lock_rect)
        self.throne_door_lock_rect = None
        if self.throne_room.active:
            self.throne_room.opened = True
            if not self.throne_room.cutscene:
                self.throne_room.open_k = 1.0
        if play_fx and had_door:
            door_src = self.throne_room.door_rect if self.throne_room.active else THRONE_DOOR_DEFAULT_RECT
            if self.vfx_group is not None:
                self.vfx_group.add(
                    PortalTeleportVFX(
                        int(door_src.centerx),
                        int(door_src.bottom),
                        duration=0.80,
                        mode="arrive",
                    )
                )
                self.vfx_group.add(
                    HealVFX(
                        int(door_src.centerx),
                        int(door_src.bottom),
                        duration=0.85,
                    )
                )

    def _get_barrier_surf(self, w, h):
        key = (max(1, int(w)), max(1, int(h)))
        surf = self._barrier_surf_cache.get(key)
        if surf is None:
            if len(self._barrier_surf_cache) > 16:
                self._barrier_surf_cache.clear()
            surf = pygame.Surface(key, pygame.SRCALPHA)
            self._barrier_surf_cache[key] = surf
        else:
            surf.fill((0, 0, 0, 0))
        return surf

    def _lock_vergil_left_barrier(self):
        if self.game_map is None:
            return
        if self.vergil_left_lock_rect is None:
            self.vergil_left_lock_rect = pygame.Rect(
                int(VERGIL_ARENA_LEFT_X - VERGIL_BARRIER_W),
                int(VERGIL_ARENA_CEILING_Y),
                int(VERGIL_BARRIER_W),
                int(VERGIL_ARENA_FLOOR_Y - VERGIL_ARENA_CEILING_Y),
            )
        if self.vergil_left_lock_rect not in self.game_map.collisions:
            self.game_map.collisions.append(self.vergil_left_lock_rect)

    def _unlock_vergil_left_barrier(self, play_fx=False):
        had = self.vergil_left_lock_rect is not None
        if (
            self.game_map is not None
            and self.vergil_left_lock_rect is not None
            and self.vergil_left_lock_rect in self.game_map.collisions
        ):
            self.game_map.collisions.remove(self.vergil_left_lock_rect)
        self.vergil_left_lock_rect = None
        if play_fx and had and self.vfx_group is not None:
            self.vfx_group.add(
                PortalTeleportVFX(
                    int(VERGIL_ARENA_LEFT_X),
                    int(VERGIL_ARENA_FLOOR_Y),
                    duration=0.75,
                    mode="arrive",
                )
            )

    def _draw_throne_door_barrier(self, surface, rect):
        """Draw the royal obsidian-gold locked gate sealing the 4F Throne Room."""
        if rect is None:
            return
        sr = rect.move(-self.camera_x, -self.camera_y)
        if sr.right < 0 or sr.left > WIDTH or sr.bottom < 0 or sr.top > HEIGHT:
            return
        t = pygame.time.get_ticks() * 0.004
        pulse = 0.5 + 0.5 * math.sin(t)
        has_throne = self.throne_key_state == "throne_key"
        has_flesh = self.throne_key_state == "flesh_key"
        panel = self._get_barrier_surf(sr.width, sr.height)
        if has_flesh:
            fill_col = (88, 14, 28, int(120 + 50 * pulse))
            line_col = (230, 46, 77, int(130 + 60 * pulse))
            border_col = (255, 92, 118, int(205 + 48 * pulse))
        elif has_throne:
            fill_col = (90, 62, 22, int(105 + 45 * pulse))
            line_col = (245, 208, 120, int(120 + 60 * pulse))
            border_col = (255, 218, 130, int(200 + 50 * pulse))
        else:
            fill_col = (34, 16, 26, int(165 + 30 * pulse))
            line_col = (180, 125, 62, int(95 + 35 * pulse))
            border_col = (205, 162, 92, int(195 + 45 * pulse))
        panel.fill(fill_col)
        for y in range(12, sr.height, 28):
            pygame.draw.line(panel, line_col, (3, y), (sr.width - 4, y), 2)
        pygame.draw.rect(panel, border_col, (0, 0, sr.width, sr.height), 3)
        # Keyhole emblem near player eye level
        kh_y = max(24, sr.height - 86)
        cx = sr.width // 2
        pygame.draw.rect(panel, (18, 10, 16, 235), (cx - 6, kh_y - 10, 12, 22))
        pygame.draw.rect(panel, border_col, (cx - 6, kh_y - 10, 12, 22), 2)
        keyhole_col = (
            (255, 96, 120, 245)
            if has_flesh
            else ((255, 220, 135, 240) if has_throne else (210, 52, 74, 220))
        )
        pygame.draw.rect(panel, keyhole_col, (cx - 2, kh_y - 5, 4, 4))
        pygame.draw.rect(panel, keyhole_col, (cx - 1, kh_y, 2, 7))
        surface.blit(panel, sr.topleft)

    def _spawn_vestibule_miniboss(self):
        """Spawn the finalized Sanctum Vestibule Miniboss: RIFT ENFORCER (dormant until trigger line)."""
        boss_x = 1460.0
        floor_y = self.get_floor_y_at(boss_x, default=VESTIBULE_FLOOR_Y)
        self.boss = RiftEnforcer(
            target_player=self.player,
            start_x=boss_x,
            ground_y=floor_y,
            game_map=self.game_map,
            difficulty_id=self.difficulty,
            arena_bounds=(VESTIBULE_ARENA_INNER_LEFT, VESTIBULE_ARENA_RIGHT_X),
        )
        self.sans_boss = None
        self.vergil_boss = None
        self._rebuild_sprite_groups()
        if self.hud is not None:
            self.hud.boss = self.boss
            self.hud.boss_display_hp = float(self.boss.boss_health)

    def _spawn_peaceful_judgement_sans(self):
        """Spawn Sans waiting inside 1F Judgement Hall (x=3080, y=2704) for [E] dialogue."""
        boss_x = 3080.0
        floor_y = self.get_floor_y_at(boss_x, default=SANS_ARENA_FLOOR_Y, ref_y=SANS_ARENA_FLOOR_Y)
        self.sans_boss = Sans(
            self.player,
            start_x=boss_x,
            ground_y=floor_y,
            game_map=self.game_map,
            difficulty_id=self.difficulty,
        )
        self.sans_boss.arena_left_x = SANS_ARENA_INNER_LEFT
        self.sans_boss.arena_right_x = SANS_ARENA_RIGHT_X
        self.sans_boss.arena_ceiling_y = float(SANS_ARENA_CEILING_Y)
        self.sans_boss.arena_floor_y = float(SANS_ARENA_FLOOR_Y)
        self.sans_boss.start_pre_battle_wait()
        self.boss = self.sans_boss
        self._rebuild_sprite_groups()
        if self.hud is not None:
            self.hud.boss = self.boss
            self.hud.boss_display_hp = float(self.boss.boss_health)

    def update_camera(self, raw_dt=None):
        """
        Scheme B Smooth Camera:
        - `raw_dt=None`: instant snap (new game, map switch, respawn, final battle init).
        - `raw_dt>0`: dt-independent floating-point exponential smoothing (`_cam_fx / _cam_fy`)
          with integer rounding (`int(round(...))`) to prevent pixel jitter & battle snap teleports.
        - Preserves ALL local arena locks (Vestibule, Sans, Mohg, Vergil, 4F Throne Room, Final Battle).
        """
        max_cam_x = max(0, self.game_map.width - WIDTH)
        max_cam_y = max(0, self.game_map.height - HEIGHT)

        player_rect = getattr(self.player, "collision_rect", self.player.rect)
        base_cam_x, base_cam_y = self.game_map.get_camera_offset(player_rect, WIDTH, HEIGHT)

        # Apply active arena / room camera bounds to the player-centered base target
        if (
            self.is_vergil_arena()
            and self.vergil_encounter_started
            and not self.boss_defeated.get("vergil", False)
        ):
            min_cam_x = int(VERGIL_ARENA_LEFT_X - VERGIL_BARRIER_W)
            max_arena_cam_x = max(
                min_cam_x,
                min(max_cam_x, int(VERGIL_ARENA_RIGHT_X - WIDTH + 112)),
            )
            base_cam_x = max(min_cam_x, min(max_arena_cam_x, base_cam_x))
        elif (
            self.is_vestibule()
            and self.miniboss_encounter_started
            and not self.miniboss_defeated
        ):
            min_cam_x = int(VESTIBULE_ARENA_LEFT_X)
            max_arena_cam_x = max(
                min_cam_x,
                int(VESTIBULE_ARENA_RIGHT_X + VESTIBULE_BARRIER_W - WIDTH),
            )
            base_cam_x = max(min_cam_x, min(max_arena_cam_x, base_cam_x))
        elif (
            self.is_main_world()
            and self.sans_encounter_started
            and not self.is_sans_resolved()
        ):
            min_cam_x = int(SANS_ARENA_LEFT_X)
            max_arena_cam_x = max(
                min_cam_x,
                int(SANS_ARENA_RIGHT_X + SANS_ARENA_BARRIER_W - WIDTH),
            )
            base_cam_x = max(min_cam_x, min(max_arena_cam_x, base_cam_x))
        elif self.is_main_world() and self.throne_room.active:
            if raw_dt is None and not self.throne_room.cutscene:
                self.throne_room.inside = None
            base_cam_x = self.throne_room.clamp_camera(base_cam_x, self.player, max_cam_x)

        target_x = float(base_cam_x)
        target_y = float(base_cam_y)
        follow_x = CAMERA_FOLLOW_X
        follow_y = CAMERA_FOLLOW_Y

        if self.is_boss_intro_active() and self.boss is not None:
            # Behind ANY Boss's opaque Title Card (Sans / Mohg / Vergil / Final Battle),
            # smoothly settle camera back to the player's locked arena frame -> 0px snap on reveal!
            if (
                getattr(self.boss, "title_card_active", False)
                and getattr(self.boss, "title_card_timer", 0.0) >= 0.30
            ):
                follow_x = 12.0
                follow_y = 10.0
            else:
                boss_rect = getattr(self.boss, "hurtbox", self.boss.rect)
                target_x = max(0.0, min(float(max_cam_x), float(boss_rect.centerx - WIDTH // 2)))
                target_y = max(0.0, min(float(max_cam_y), float(boss_rect.centery - HEIGHT // 2)))
                follow_x = 8.0
                follow_y = 8.0

        if raw_dt is None or not hasattr(self, "_cam_fx"):
            self._cam_fx = float(target_x)
            self._cam_fy = float(target_y)
        else:
            dt = max(0.0, min(0.05, float(raw_dt)))
            step_x = (target_x - self._cam_fx) * (1.0 - math.exp(-follow_x * dt))
            step_y = (target_y - self._cam_fy) * (1.0 - math.exp(-follow_y * dt))
            # Cap single-frame pan velocity (1100 px/s -> <=18px @ 60fps): keeps up with 800px/s Q-Dash
            # while turning 400px arena lock/unlock shifts into a silky 0.35s cinematic glide!
            max_pan = 1100.0 * dt
            step_x = max(-max_pan, min(max_pan, step_x))
            step_y = max(-max_pan, min(max_pan, step_y))
            self._cam_fx += step_x
            self._cam_fy += step_y

        self._cam_fx = max(0.0, min(float(max_cam_x), self._cam_fx))
        self._cam_fy = max(0.0, min(float(max_cam_y), self._cam_fy))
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

        if self.is_sans_arena():
            default_y = 784
        elif self.is_main_world():
            default_y = SANS_ARENA_FLOOR_Y
        else:
            default_y = 656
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
        # Main world: keep the victory checkpoint visible after reloads once Sans is resolved
        # (Tiled ones only: self.triggers still belongs to the previous map here)
        if self.is_main_world() and self.is_sans_resolved():
            for cp in self.checkpoints:
                if cp.is_boss_victory_cp:
                    cp.hidden = False

        if self.is_tutorial:
            self.boss = None
            self.regular_enemies.empty()
            self.enemies = pygame.sprite.Group()
            self.all_sprites = pygame.sprite.Group(self.player)
            self.tutorial_manager = GuidedTutorialManager(self)
            self.tutorial_manager.apply_state(self.tutorial_state)
        elif self.is_sans_arena():
            # Stage 2 Dedicated 1.2x Sans Boss Arena: Spawn SANS only if not yet resolved
            self.regular_enemies.empty()
            if not self.is_sans_resolved() and not self.level_cleared:
                boss_x = 1180.0
                floor_y = self.get_floor_y_at(boss_x, default=784)
                self.spawn_boss(boss_cls=Sans, floor_y=floor_y, start_x=boss_x)
            else:
                self.boss = None
                self.level_cleared = True
                self.stage_cleared = True
                self._rebuild_sprite_groups()
        elif self.is_mohg_arena():
            # Hidden Sewer Boss Arena: Mohg, Lord of Blood (Cocoon of the Empyrean)
            self.boss = None
            self.sans_boss = None
            self.vergil_boss = None
            self.mohg_encounter_started = False
            self.mohg_bgm_started = False
            self.mohg_left_lock_rect = None
            self.regular_enemies.empty()
            if not self.boss_defeated.get("mohg", False):
                mx, my = MOHG_SPAWN_POS
                floor_y = self.get_floor_y_at(mx, default=int(my), ref_y=my)
                mohg = Mohg(
                    target_player=self.player,
                    start_x=mx,
                    ground_y=floor_y,
                    game_map=self.game_map,
                    difficulty_id=self.difficulty,
                    arena_bounds=(MOHG_ARENA_LEFT_X, MOHG_ARENA_RIGHT_X, MOHG_ARENA_CEILING_Y, floor_y),
                )
                self.boss = mohg
                self.level_cleared = False
                self.stage_cleared = False
                self._rebuild_sprite_groups()
            else:
                self.boss = None
                self.level_cleared = True
                self.stage_cleared = True
                self._rebuild_sprite_groups()
        elif self.is_vergil_arena():
            # Standalone Vergil Dimensional Rift Arena (entered from 4F Throne Room portal)
            self.boss = None
            self.sans_boss = None
            self.vergil_boss = None
            self.vergil_encounter_started = False
            self.vergil_left_lock_rect = None
            self.regular_enemies.empty()
            if not self.boss_defeated.get("vergil", False):
                vx, vy = VERGIL_SPAWN_POS
                floor_y = self.get_floor_y_at(vx, default=int(vy), ref_y=vy)
                vergil = Vergil(
                    target_player=self.player,
                    start_x=vx,
                    ground_y=floor_y,
                    game_map=self.game_map,
                    difficulty_id=self.difficulty,
                    arena_bounds=(
                        VERGIL_ARENA_LEFT_X,
                        VERGIL_ARENA_RIGHT_X,
                        VERGIL_ARENA_CEILING_Y,
                        floor_y,
                    ),
                )
                vergil.start_throne_wait(face_left=True)
                self.vergil_boss = vergil
                self.boss = vergil
                self.level_cleared = False
                self.stage_cleared = False
                self._rebuild_sprite_groups()
            else:
                self.boss = None
                self.level_cleared = True
                self.stage_cleared = True
                self._rebuild_sprite_groups()
        elif self.is_vestibule():
            # Connector Stage: Sanctum Vestibule (between Tutorial & Judgement Hall)
            self.boss = None
            self.regular_enemies.empty()
            self.miniboss_encounter_started = False
            self.vestibule_left_lock_rect = None
            self.vestibule_right_lock_rect = None
            if self.miniboss_defeated:
                self.level_cleared = True
                self.stage_cleared = True
                self._rebuild_sprite_groups()
                # Anti-softlock: if Rift Enforcer was defeated earlier but key wasn't picked up, spawn it
                if self.throne_key_state == "none":
                    self.spawn_key_drop("unknown", (1460.0, float(VESTIBULE_FLOOR_Y)))
            else:
                self._lock_vestibule_right_barrier()
                self._spawn_vestibule_miniboss()
        elif self.is_main_world():
            # 4-Floor Castle (origin/map): 1F Outpost + Sans Judgement Hall, Lifts to 2F/3F, 4F Throne Room Vergil!
            self.boss = None
            self.sans_boss = None
            self.vergil_boss = None
            self.sans_encounter_started = False
            self.sans_bgm_pending = False
            self.vergil_encounter_started = False
            self.dialogue_box.active = False
            self.outpost_barrier_rect = None
            self.judgement_hall_lock_rect = None
            self.judgement_hall_right_lock_rect = None
            self.throne_right_lock_rect = None
            self.throne_door_lock_rect = None
            self._load_throne_room()
            self.respawn_regular_enemies()
            if self._outpost_alive_count() == 0:
                self.outpost_cleared = True
            if self.is_sans_resolved():
                self.level_cleared = True
                self.stage_cleared = True
                if self.sans_spared:
                    self._spawn_peaceful_judgement_sans()
            else:
                # Seal the corridor east of 1F Judgement Hall until Sans is defeated or spared
                self._lock_judgement_right_barrier()
                self._spawn_peaceful_judgement_sans()
            if not self.boss_defeated.get("vergil", False):
                if not self.throne_room_unlocked:
                    self._lock_throne_door_barrier()
            else:
                self.throne_room_unlocked = True
            self._rebuild_sprite_groups()
        else:
            self.boss = None
            self.sans_boss = None
            self.vergil_boss = None
            self._load_throne_room()
            self.respawn_regular_enemies()

        if hasattr(self, "minimap") and self.minimap is not None:
            self.minimap.close_enlarged()
        if hasattr(self, "final_retry_modal") and self.final_retry_modal is not None:
            self.final_retry_modal.close()
        if hasattr(self, "ending_cutscene") and self.ending_cutscene is not None:
            self.ending_cutscene.active = False

        if not self.is_main_world():
            self._load_throne_room()
        self.lifts = [
            Lift(d["rect"], d["stops"], d["speed"], d["wait"])
            for d in getattr(self.game_map, "lifts_data", [])
        ]
        self.world_objects.load_for_map(self.game_map, self.map_name(), self)
        self._load_floor_ambience()

        # Sewer Acid Pits (basement.tmx), Pre-Sewer 1F Torch Stand (main_world.tmx) & Mohg Central Blood Altar
        if self.is_basement():
            self.acid_pits = [AcidPit(r) for r in BASEMENT_ACID_PITS]
            self.torch_stand = None
            self.blood_altar = None
            self.flashlight.set_fade(1.0)
        elif self.is_main_world():
            self.acid_pits = []
            tx, ty = TORCH_STAND_POS
            t_floor = self.get_floor_y_at(tx, default=ty, ref_y=ty)
            self.torch_stand = TorchStand(tx, t_floor, price=TORCH_PRICE)
            self.blood_altar = None
            self.flashlight.set_fade(0.0)
        elif self.is_mohg_arena():
            self.acid_pits = []
            self.torch_stand = None
            ax, ay = MOHG_ALTAR_POS
            a_floor = self.get_floor_y_at(ax, default=ay, ref_y=ay)
            self.blood_altar = BloodAltar(ax, a_floor)
            self.flashlight.set_fade(0.0)
        else:
            self.acid_pits = []
            self.torch_stand = None
            self.blood_altar = None
            self.flashlight.set_fade(0.0)

        self.triggers = self._convert_tiled_portals_to_triggers()

        # If this stage was already cleared earlier, keep all Portals permanently unlocked!
        if self.level_cleared:
            for trigger in self.triggers:
                trigger.unlocked = True
                trigger.unlock_anim_timer = 0.65
            if self.is_boss_arena() and not self.is_mohg_arena() and not self.is_vergil_arena():
                self.spawn_boss_victory_checkpoint()
                self.audio.stop_bgm(fadeout_ms=1100)

        # Manage Boss Arena BGM (Sans, Mohg & Vergil all trigger one-shot on exact Title Card reveal!)
        if not self.is_sans_arena():
            self.audio.stop_bgm(fadeout_ms=900)

        if self.hud is not None:
            self.hud.reset(self.player, self.boss, is_tutorial=self.is_tutorial)

        self.npcs = self._build_npcs()

    def _build_npcs(self):
        """Create NPC objects from the current map's Tiled 'npcs' object layer."""
        npcs = []
        for data in getattr(self.game_map, "npcs_data", []):
            rect = pygame.Rect(data["rect"])
            # Snap feet onto the nearest surface on the NPC's own floor (multi-floor safe!)
            floor_y = self.get_floor_y_at(rect.centerx, default=rect.bottom, ref_y=rect.bottom)
            if abs(rect.bottom - floor_y) <= 64:
                rect.bottom = int(floor_y)
            npcs.append(
                NPC(
                    name=data["name"],
                    rect=rect,
                    lines=data["lines"],
                    sprite_path=data.get("sprite"),
                    portrait_path=data.get("portrait"),
                    npc_type=data.get("type", "talk"),
                    npc_id=data.get("npc_id"),
                    frames=data.get("frames", 1),
                    rows=data.get("rows", 1),
                    row=data.get("row", 1),
                    fps=data.get("fps", 6.0),
                    faces_left=data.get("faces_left", False),
                )
            )
        if npcs:
            print(
                "[NPC] Spawned: "
                + ", ".join(f"{n.name}({n.npc_type}) @ {n.rect.midbottom}" for n in npcs)
            )
        return npcs

    def _load_floor_ambience(self):
        """
        Load 2F DarkAreaOverlay, 3F RuinsAmbience (cold mist / drips / tint), and
        4F ThroneAmbience (corruption gradient / vignette / embers / storm / landmark glows)
        strictly for main_world.tmx, and clear them cleanly on every other map.
        """
        self.dark_areas = []
        self.dark_overlay.reset()
        self.cave_fx.reset()
        self._load_chapel_fx()
        if not self.is_main_world() or self.game_map is None:
            self.ruins_fx.load((), (), None)
            self.throne_fx.load((), None, ())
            return

        zd = getattr(self.game_map, "zones_data", []) or []
        mw = max(1, int(self.game_map.width))

        # 2F Library localized twilight darkness (expand thin floor-only TMX id=224 to full 2F chamber y=1456..2144)
        top_2f, bot_2f = MAIN_WORLD_2F_DARK_Y
        for d in zd:
            if d.get("zone") == "dark":
                r = pygame.Rect(d["rect"])
                dk = int(d.get("darkness", DARK_AREA_DEFAULT_DARKNESS) or DARK_AREA_DEFAULT_DARKNESS)
                if r.top >= 1980 or r.height < 200:
                    r = pygame.Rect(0, top_2f, mw, bot_2f - top_2f)
                self.dark_areas.append((r, dk))
        if not self.dark_areas:
            self.dark_areas = [(pygame.Rect(0, top_2f, mw, bot_2f - top_2f), DARK_AREA_DEFAULT_DARKNESS)]

        # 3F Ruins cold mist, cold slate tint, plaster debris & ceiling drips
        cold_areas = [pygame.Rect(d["rect"]) for d in zd if d.get("zone") == "cold"]
        if not cold_areas:
            t3, b3 = MAIN_WORLD_3F_COLD_Y
            cold_areas = [pygame.Rect(0, t3, mw, b3 - t3)]
        leak_datas = [d for d in zd if d.get("zone") == "leak"]
        self.ruins_fx.load(cold_areas, leak_datas, self.game_map)

        # 4F Throne Hall progressive crimson-violet corruption, vignette, embers & eastern storm
        corrupt_areas = [pygame.Rect(d["rect"]) for d in zd if d.get("zone") == "corrupt"]
        if not corrupt_areas:
            t4, b4 = MAIN_WORLD_4F_CORRUPT_Y
            corrupt_areas = [pygame.Rect(0, t4, mw, b4 - t4)]
        storm_areas = [pygame.Rect(d["rect"]) for d in zd if d.get("zone") == "storm"]
        # Focus westward corruption on our local 4F Vergil Rift portal (x=676..764, y=424..560)
        focus = (720.0, 492.0)
        for p in getattr(self.game_map, "portals", []) or []:
            props = p.get("properties") or {}
            if str(props.get("vergil_rift", "")).lower() in ("true", "1", "yes") or bool(props.get("vergil_rift", False)):
                pr = pygame.Rect(p["rect"])
                focus = (float(pr.centerx), float(pr.centery))
                break
        self.throne_fx.load(corrupt_areas, focus, storm_areas)

    def _load_chapel_fx(self):
        """教堂窗光：只有放了 zone=light_shaft 的地圖才有（例如 boss2_arena）。"""
        zd = getattr(self.game_map, "zones_data", []) or []
        light_shafts = [pygame.Rect(d["rect"]) for d in zd if d.get("zone") == "light_shaft"]
        self.chapel_screen_fx.reset()
        self.chapel_fx.load(light_shafts, self.game_map)

    def _get_story_flags(self):
        return {
            "sans_defeated": bool(self.boss_defeated.get("sans", False)),
            "sans_spared": bool(self.sans_spared),
            "sans_resolved": bool(self.is_sans_resolved()),
            "vergil_defeated": bool(self.boss_defeated.get("vergil", False)),
            "miniboss_defeated": bool(self.miniboss_defeated),
            "altar_choice": str(self.altar_choice),
            "throne_key_state": str(self.throne_key_state),
        }

    def _recalculate_player_stats(self, refill_hp=False, refill_flasks=False):
        """
        Single canonical stat derivation (prevents double-deduction across saves, reloads & respawns):
          max_hp           = max(1, 100 + shop_max_hp_purchases * MAX_HP_BONUS - (15 if sacrificed else 0))
          max_flasks       = 3 + shop_max_flask_purchases
          flask_heal_ratio = 0.15 if sacrificed else 0.20  (Option A1: -5 percentage points)
        """
        if not hasattr(self, "player") or self.player is None:
            return
        purchases = self.shop_purchases if isinstance(self.shop_purchases, dict) else {}
        base_max_hp = 100 + int(purchases.get("max_hp", 0)) * MAX_HP_BONUS
        hp_penalty = 15 if self.altar_choice == "sacrifice" else 0
        self.player.max_hp = max(1, base_max_hp - hp_penalty)
        self.player.max_flasks = 3 + int(purchases.get("max_flask", 0))
        self.player.flask_heal_ratio = 0.15 if self.altar_choice == "sacrifice" else 0.20
        if refill_hp:
            self.player.player_hp = self.player.max_hp
        else:
            self.player.player_hp = min(self.player.player_hp, self.player.max_hp)
        if refill_flasks:
            self.player.flasks = self.player.max_flasks
        else:
            self.player.flasks = min(self.player.flasks, self.player.max_flasks)

    def _update_lifts(self, dt):
        """
        Update vertical moving lifts and carry the player via collision-safe delta Y
        ONLY while actively standing on the platform.
        No horizontal position clamping: players can freely walk (A/D), jump (SPACE),
        or dash (Q) off a moving lift at any time without ever being pulled back or
        crushed into adjacent floor slabs.
        """
        if not self.lifts:
            return
        player = self.player
        pr = getattr(player, "collision_rect", player.rect)
        solids = getattr(self.game_map, "collisions", ()) if self.game_map is not None else ()
        for lift in self.lifts:
            riding = (
                player.on_ground
                and not player.is_flying
                and player.drop_through_timer <= 0.0
                and getattr(player, "velocity_y", 0.0) >= 0.0
                and abs(pr.bottom - lift.rect.top) <= 6
                and pr.right > lift.rect.left + 2
                and pr.left < lift.rect.right - 2
            )
            dy = lift.update(dt)
            if riding and abs(dy) > 1e-4:
                new_y = player.pos_y + dy
                delta_int = int(round(new_y - player.pos_y))
                if delta_int != 0 and solids:
                    test_rect = pr.move(0, delta_int)
                    for solid in solids:
                        if not test_rect.colliderect(solid):
                            continue
                        if delta_int < 0:
                            # Rising into an overhanging floor slab: stop cleanly below slab instead of clipping in
                            if pr.top >= solid.bottom - 4:
                                max_up = solid.bottom - pr.top
                                if max_up > delta_int:
                                    new_y = player.pos_y + max_up
                                    test_rect = pr.move(0, int(round(new_y - player.pos_y)))
                        else:
                            # Descending into a solid floor below: rest flush on floor top
                            if pr.bottom <= solid.top + 4:
                                max_down = solid.top - pr.bottom
                                if max_down < delta_int:
                                    new_y = player.pos_y + max_down
                                    test_rect = pr.move(0, int(round(new_y - player.pos_y)))
                player.pos_y = new_y
                player.sync_boxes()
                pr = getattr(player, "collision_rect", player.rect)

    def _can_talk_to_npcs(self):
        """No NPC conversations mid-air or during an active Boss fight."""
        if not self.player.on_ground:
            return False
        if (
            self.is_vestibule()
            and self.miniboss_encounter_started
            and not self.miniboss_defeated
        ):
            return False
        if (
            self.is_main_world()
            and self.sans_encounter_started
            and not self.is_sans_resolved()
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
        self.player.cancel_bow_draw()
        lines = npc.get_lines(self._get_story_flags()) if hasattr(npc, "get_lines") else npc.lines
        self.dialogue_box.start(
            lines,
            on_complete=lambda n=npc: self._on_npc_dialogue_finished(n),
            speaker=npc.name,
            portrait=npc.portrait,
            voice="sans_blip",
            highlight_last=False,
        )

    def _on_npc_dialogue_finished(self, npc):
        if npc.on_finish is not None:
            npc.on_finish()
        if npc.npc_type == "shop":
            self.open_shop(npc)
            return
        if getattr(npc, "npc_id", None) == "old_king" and self.boss_defeated.get("vergil", False):
            self._trigger_ending_route()

    def open_shop(self, npc=None):
        """Open the merchant shop overlay (pauses the game world while active)."""
        self.player.velocity_x = 0.0
        self.player.holding_move_key = False
        self.player.cancel_bow_draw()
        self.shop.open(self.player, self.shop_purchases)
        print(f"[Shop] Opened by '{getattr(npc, 'name', '?')}'")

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
        self.game_map = self.load_map(map_path)

        if spawn_pos is not None:
            spawn_x, spawn_y = float(spawn_pos[0]), float(spawn_pos[1])
        elif is_tutorial:
            spawn_x = 96.0
            spawn_y = float(self.get_floor_y_at(spawn_x, default=640))
        elif self.map_name() == os.path.basename(MAIN_WORLD_PATH).lower():
            spawn_x, spawn_y = MAIN_WORLD_SPAWN  # mid-air: player drops onto the floor below
        else:
            spawn_x = 140.0
            spawn_y = float(self.get_floor_y_at(spawn_x, default=640))

        if not keep_progress:
            self.checkpoints = []
            self.active_checkpoint = None
            self.main_boss_defeated = False
            self.outpost_cleared = False
            self.miniboss_defeated = False
            self.miniboss_encounter_started = False
            self.sans_encounter_started = False
            self.sans_bgm_pending = False
            self.vergil_encounter_started = False
            self.mohg_encounter_started = False
            self.mohg_bgm_started = False
            self.mohg_intro_seen = False
            self.mohg_left_lock_rect = None
            self.mohg_return_respawn = None
            self.vergil_left_lock_rect = None
            self.vergil_return_respawn = None
            self.throne_key_state = "none"
            self.altar_choice = "none"
            self.ending_variant = "normal"
            self.throne_room_unlocked = False
            self.throne_room_unlocked_by = "none"
            self.endings_unlocked = []
            self.last_ending = ""
            self.final_mohg_boss = None
            self.final_sans_ally = None
            self.final_arena_map = None
            self.final_battle_bgm_started = False
            self.final_battle_victory_triggered = False
            self.throne_door_lock_rect = None
            self.blood_altar = None
            self.slimes_killed = 0
            self.sans_spared = False
            self.opened_chests = set()
            self.broken_zones = set()
            self.lit_torches = set()
            self.cleared_ambushes = set()
            self.world_flags = {}
            self.saved_cleared_enemies = {}
            self.boss_defeated = {"sans": False, "vergil": False, "mohg": False}
            self.cleared_stages = {}
            self.tutorial_state = {}
            self.tutorial_completed = False
            self.level_cleared = False
            self.respawn_map_path = map_path
            self.respawn_position = (spawn_x, spawn_y)
            self.shop_purchases = {}
            self.coin_looted_ids = set()
            self.play_time_seconds = 0.0
            if hasattr(self, "minimap") and self.minimap is not None:
                self.minimap.reset_fog()
        self.checkpoint_msg_timer = 0.0
        self.screen_shake_timer = 0.0
        self.screen_shake_intensity = 7.0
        self.intro_letterbox_ratio = 0.0
        self._clear_active_overlays()
        if hasattr(self, "flashlight") and self.flashlight is not None:
            self.flashlight.set_fade(0.0)
        if hasattr(self, "timed_banners"):
            self.timed_banners.clear()
        if hasattr(self, "charm_drops"):
            self.charm_drops.empty()
        if hasattr(self, "key_drops"):
            self.key_drops.empty()
        if hasattr(self, "karma_particles"):
            self.karma_particles.clear()
        if hasattr(self, "bleed_particles"):
            self.bleed_particles.clear()
        if hasattr(self, "player_arrows"):
            self.player_arrows.clear()
        if hasattr(self, "bow_particles"):
            self.bow_particles.clear()
        if hasattr(self, "player") and self.player is not None:
            self.player.cancel_bow_draw()

        # CONTINUE / map switch (keep_progress) builds a fresh Player: carry coins & charms over
        old_player = getattr(self, "player", None)
        carried_coins = getattr(old_player, "coins", 0) if keep_progress else 0
        carried_owned = list(getattr(old_player, "owned_charms", [])) if keep_progress else []
        carried_equipped = list(getattr(old_player, "equipped_charms", [])) if keep_progress else []
        carried_max_slots = int(getattr(old_player, "max_charm_slots", 3)) if keep_progress else 3

        self.player = Player.Player(start_x=spawn_x, ground_y=spawn_y)
        self.player.coins = int(carried_coins)
        self.player.owned_charms = carried_owned
        self.player.equipped_charms = [c for c in carried_equipped if c in carried_owned][:carried_max_slots]
        self.player.max_charm_slots = carried_max_slots
        self._recalculate_player_stats(refill_hp=True, refill_flasks=True)
        self.shop.close()
        self.player.god_mode = self.debug_mode
        self.player.difficulty_id = self.difficulty
        self.player.disable_fly()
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
        self.hitstop_timer = 0.0
        self.screen_dim_timer = 0.0
        self.zoom_scale = 1.0
        self.is_transitioning = False
        self.transition_cooldown = 0.0
        # Cancel any in-flight fade/respawn transition so Restart / New Game never phantom-teleports!
        if hasattr(self, "transition") and self.transition is not None:
            self.transition.state = "IDLE"
            self.transition.alpha = 0.0
            self.transition.pending_trigger = None
            self.transition.banner_text = ""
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

    def handle_map_switch(self, trigger):
        """
        Executed at the peak of a transition (full black screen or closed Iris Wipe):
        - If is_death_respawn: teleport player to last saved Checkpoint, restore full HP, and reset Boss/enemies
        - Otherwise: switch to target map, position player, and play arrival particle VFX
        """
        if hasattr(self, "waygate_modal"):
            self.waygate_modal.close()
        if hasattr(self, "altar_modal"):
            self.altar_modal.close()
        if hasattr(self, "inventory_ui"):
            self.inventory_ui.open_flag = False
        if hasattr(self, "timed_banners"):
            self.timed_banners.clear()
        if hasattr(self, "bleed_particles"):
            self.bleed_particles.clear()
        if hasattr(self, "player_arrows"):
            self.player_arrows.clear()
        if hasattr(self, "bow_particles"):
            self.bow_particles.clear()
        if hasattr(self, "player") and self.player is not None:
            self.player.cancel_bow_draw()
        if hasattr(self, "karma_particles"):
            self.karma_particles.clear()
        if hasattr(self, "key_drops"):
            self.key_drops.empty()
        if getattr(trigger, "is_death_respawn", False):
            # If the player fell inside Mohg's or Vergil's standalone portal arena, safely respawn right
            # outside the portal (full HP/flasks, preserving session progress without overwriting save slots!)
            if getattr(trigger, "is_mohg_safe_respawn", False) or getattr(trigger, "is_vergil_safe_respawn", False):
                # Cleanly tear down ALL active Boss attacks, VFX, hitboxes, arena locks & slow-mo state
                if self.boss is not None and hasattr(self.boss, "clear_owned_attacks"):
                    self.boss.clear_owned_attacks()
                for vfx in list(self.vfx_group):
                    if hasattr(vfx, "destroy"):
                        vfx.destroy()
                    else:
                        vfx.kill()
                self.vfx_group.empty()
                for hb in list(self.active_hitboxes):
                    hb.destroy()
                self.active_hitboxes.clear()
                if hasattr(self, "charm_drops"):
                    self.charm_drops.empty()
                self.mohg_left_lock_rect = None
                self.mohg_encounter_started = False
                self.mohg_bgm_started = False
                self.vergil_left_lock_rect = None
                self.vergil_encounter_started = False
                self.time_scale = 1.0
                self.hitstop_timer = 0.0
                self.bullet_time_timer = 0.0
                self.zoom_scale = 1.0
                self.screen_dim_timer = 0.0
                self.screen_shake_timer = 0.0
                self.screen_shake_intensity = 0.0
                self.intro_letterbox_ratio = 0.0
                self.dialogue_box.reset()

                sx, sy = trigger.spawn_pos
                target_resolved = self.resolve_map_path(trigger.target_map)
                try:
                    new_map = self.load_map(target_resolved)
                except Exception as exc:
                    print(f"[Portal Safe Respawn] Failed loading {target_resolved}: {exc}")
                else:
                    self.current_map_path = target_resolved
                    self.game_map = new_map
                    self.player.game_map = self.game_map
                    self.setup_map_state()
                floor_y = self.get_floor_y_at(sx, default=int(sy), ref_y=sy)
                self.player.ground_y = float(floor_y)
                self.player.disable_fly()
                self.player.reset_state_on_respawn(sx, floor_y)
                self._reset_basement_intro()
                self.audio.stop_bgm(fadeout_ms=500)
                if self.hud is not None:
                    self.hud.reset(self.player, self.boss, is_tutorial=self.is_tutorial)
                self.vfx_group.add(HealVFX(self.player.pos_x, self.player.pos_y, duration=0.95))
                self.update_camera()
                self.transition_cooldown = 0.85
                return

            # Restore from the active slot's persisted save snapshot for 100% parity with CONTINUE
            status, save_data = save_manager.load_slot(self.active_slot_id)
            if status == save_manager.STATUS_VALID and save_data is not None:
                self._apply_world_state_from_save(save_data)
                p_data = save_data.get("player", {})
                target_resolved = self.resolve_map_path(p_data.get("map_path", trigger.target_map))
                sp = p_data.get("spawn_pos", trigger.spawn_pos)
                sx, sy = float(sp[0]), float(sp[1])
                cp_order = p_data.get("checkpoint_order")
                saved_coins = int(p_data.get("coins", 0))
                saved_owned = list(p_data.get("owned_charms", [])) if isinstance(p_data.get("owned_charms"), list) else []
                saved_equipped = list(p_data.get("equipped_charms", [])) if isinstance(p_data.get("equipped_charms"), list) else []
                saved_max_slots = max(1, int(p_data.get("max_charm_slots", 3)))
            else:
                sx, sy = trigger.spawn_pos
                target_resolved = self.resolve_map_path(trigger.target_map)
                cp_order = self.active_checkpoint.order if self.active_checkpoint else None
                saved_coins = int(getattr(self.player, "coins", 0))
                saved_owned = list(getattr(self.player, "owned_charms", []))
                saved_equipped = list(getattr(self.player, "equipped_charms", []))
                saved_max_slots = max(1, int(getattr(self.player, "max_charm_slots", 3)))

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
            else:
                # Re-sync map clear / portal / checkpoint states against restored save flags
                self.setup_map_state()

            self._bind_active_checkpoint_by_order(cp_order)
            if sy is None:
                sy = float(self.get_floor_y_at(sx, default=640))
            self.player.coins = saved_coins
            self.player.owned_charms = [str(c) for c in saved_owned if str(c) in CHARM_DEFS]
            self.player.max_charm_slots = saved_max_slots
            self.player.equipped_charms = [
                str(c) for c in saved_equipped if str(c) in self.player.owned_charms
            ][:saved_max_slots]
            self._backfill_defeated_boss_charms()
            self.player.difficulty_id = self.difficulty
            self._recalculate_player_stats(refill_hp=True, refill_flasks=True)
            self.player.ground_y = float(self.get_floor_y_at(sx, default=int(sy), ref_y=sy))
            self.player.disable_fly()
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
            floor_y = self.get_floor_y_at(sx, default=int(sy), ref_y=sy)
            self.player.ground_y = float(floor_y)
            self.player.teleport(sx, min(float(sy), float(floor_y)))
            self.player.in_acid = False
            self.player.acid_tick_timer = 0.0
            self.player.acid_flash_timer = 0.0
            self._backfill_defeated_boss_charms()
            if self.miniboss_defeated and self.throne_key_state == "none":
                self.throne_key_state = "unknown"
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
        self.player.cancel_bow_draw()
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
        if self.blood_altar is not None and self.blood_altar.ritual_active:
            return
        if self.altar_modal.active:
            return

        # 00. Pick up nearby Charm Drop or Key Drop immediately on [E]
        if self._try_collect_charm_drops(force_nearby=True):
            return
        if self._try_collect_key_drops(force_nearby=True):
            return

        # 00a. Mohg Arena Central Blood Altar ([E] opens dual-branch AltarChoiceModal after Mohg is defeated)
        if (
            self.is_mohg_arena()
            and self.blood_altar is not None
            and self.blood_altar.can_interact
            and self.boss_defeated.get("mohg", False)
        ):
            if self.throne_key_state == "unknown":
                self.player.velocity_x = 0.0
                self.player.holding_move_key = False
                self.player.stop_block()
                self.altar_modal.open()
                return
            elif self.throne_key_state == "none":
                self.audio.play_sfx("block")
                self.timed_banners.push(
                    "REQUIRES ??? KEY",
                    style="charm",
                    duration=3.5,
                    accent_color=(215, 75, 92),
                )
                return

        # 00a2. Locked 4F Throne Room Gate ([E] LOCKED / [E] UNLOCK)
        if (
            self.is_main_world()
            and self.throne_door_lock_rect is not None
            and not self.throne_room_unlocked
            and self.player.collision_rect.colliderect(self.throne_door_interact_rect)
        ):
            if self.throne_key_state == "flesh_key":
                self.throne_room_unlocked = True
                self.throne_room_unlocked_by = "flesh_key"
                self._unlock_throne_door_barrier(play_fx=True)
                self._start_throne_door_cutscene(unlock_style="crimson")
                self.audio.play_sfx("encounter")
                self.audio.play_sfx("level_clear")
                self.screen_shake_timer = max(self.screen_shake_timer, 0.45)
                self.screen_shake_intensity = max(self.screen_shake_intensity, 9.0)
                self.player.bloodloss_proc_flash = max(self.player.bloodloss_proc_flash, 0.35)
                self.timed_banners.push(
                    "THE SEAL YIELDS TO BLOOD...",
                    subtitle="VERGIL AWAITS BEYOND",
                    style="boss",
                    duration=4.0,
                    accent_color=(230, 46, 77),
                )
                print("[4F Throne Room] Unlocked with FLESH KEY!")
            elif self.throne_key_state == "throne_key":
                self.throne_room_unlocked = True
                self.throne_room_unlocked_by = "throne_key"
                self._unlock_throne_door_barrier(play_fx=True)
                self._start_throne_door_cutscene(unlock_style="gold")
                self.audio.play_sfx("checkpoint_heal")
                self.audio.play_sfx("level_clear")
                self.timed_banners.push(
                    "THRONE ROOM UNLOCKED",
                    subtitle="VERGIL AWAITS BEYOND",
                    style="boss",
                    duration=4.0,
                    accent_color=(245, 208, 120),
                )
                print("[4F Throne Room] Unlocked with THRONE KEY!")
            elif self.throne_key_state == "unknown":
                self.throne_room.trigger_locked_shake()
                self.audio.play_sfx("block")
                self.timed_banners.push(
                    "??? KEY DOES NOT FIT",
                    style="charm",
                    duration=3.5,
                    accent_color=(220, 95, 110),
                )
            else:
                self.throne_room.trigger_locked_shake()
                self.audio.play_sfx("block")
                self.timed_banners.push(
                    "THRONE KEY REQUIRED",
                    style="charm",
                    duration=3.5,
                    accent_color=(220, 95, 110),
                )
            return

        # 00b. Pre-Sewer 1F Torch Stand Purchase ([E] TORCH - 25)
        if self.torch_stand is not None and self.torch_stand.can_interact:
            res = self.torch_stand.try_purchase(self.player)
            if res == "BOUGHT_EQUIPPED":
                self.timed_banners.push(
                    "CHARM ACQUIRED & EQUIPPED: TORCH [B]",
                    style="charm",
                    duration=3.5,
                    accent_color=(255, 165, 65),
                )
                self.vfx_group.add(HealVFX(self.torch_stand.pos_x, self.torch_stand.pos_y, duration=0.80))
            elif res == "BOUGHT_ONLY":
                self.timed_banners.push(
                    "CHARM ACQUIRED: TORCH [B]",
                    style="charm",
                    duration=3.5,
                    accent_color=(255, 165, 65),
                )
                self.vfx_group.add(HealVFX(self.torch_stand.pos_x, self.torch_stand.pos_y, duration=0.80))
            if res != "ALREADY_OWNED":
                return

        # 0. Active [E] Talk Interaction with Peaceful Sans in 1F Judgement Hall
        if (
            self.is_main_world()
            and not self.sans_encounter_started
            and not self.boss_defeated.get("sans", False)
            and not self.sans_spared
            and self.sans_boss is not None
            and isinstance(self.sans_boss, Sans)
            and self.sans_boss.can_talk(self.player)
        ):
            self._trigger_seamless_sans_encounter()
            return

        # 0b. [E] Talk to a nearby NPC (shop NPCs open the shop when the talk ends)
        if self._can_talk_to_npcs():
            for npc in self.npcs:
                if npc.can_interact:
                    self._start_npc_dialogue(npc)
                    return

        # 0c. Curated World Objects ([E] Chests, Wall Torches, 2F Shortcut Switch & Elevator)
        if self.world_objects.handle_interact(self):
            return

        # 1. Checkpoint Interaction ([E] -> Open 3-Slot Save Panel)
        for cp in self.checkpoints:
            if cp.can_interact:
                self._open_save_panel(cp)
                return

        # 2. Portal Interaction ([E] Enter Portal / Waygate Examine)
        if self.transition_cooldown <= 0.0:
            portal_trigger = find_interactable_portal(
                self.player, self.triggers, self.boss
            )
            if portal_trigger is not None:
                if self.is_tutorial:
                    self.start_tutorial_rift_cutscene()
                    return
                if getattr(portal_trigger, "portal_style", "default") == "waygate":
                    self.player.velocity_x = 0.0
                    self.player.holding_move_key = False
                    self.player.stop_block()
                    self.waygate_modal.open(portal_trigger)
                    return
                if getattr(portal_trigger, "portal_style", "default") == "waygate_return":
                    self.begin_map_transition(portal_trigger, mode="WAYGATE")
                    return
                if getattr(portal_trigger, "portal_style", "default") == "vergil_rift":
                    self.vergil_return_respawn = VERGIL_THRONE_SAFE_RETURN
                    self.begin_map_transition(portal_trigger, mode="PORTAL")
                    return
                if getattr(portal_trigger, "portal_style", "default") == "vergil_return":
                    if self.boss_defeated.get("vergil", False):
                        self._trigger_ending_route()
                    else:
                        self.begin_map_transition(portal_trigger, mode="PORTAL")
                    return
                if self.is_vestibule() and self.miniboss_defeated and self.throne_key_state == "none":
                    self._try_collect_key_drops(force_nearby=True)
                    if self.throne_key_state == "none":
                        self.throne_key_state = "unknown"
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

        for npc in self.npcs:
            was_in = npc.can_interact
            npc.update(raw_dt, player_rect)
            if not was_in and npc.can_interact:
                self.audio.play_sfx("prompt_pop")

        for trigger in self.triggers:
            was_in = trigger.can_interact
            trigger.update(raw_dt, player_rect)
            if not was_in and trigger.can_interact and trigger.unlocked:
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
        """Trigger Soul-like death respawn transition to last saved Checkpoint (or Waygate door for Mohg)"""
        if self.isTransitioning:
            return

        if self.is_mohg_arena():
            target_map, spawn_pos = self.mohg_return_respawn or MOHG_WAYGATE_SAFE_RETURN
            respawn_trigger = MapTrigger(
                rect=(0, 0, 0, 0),
                target_map=target_map,
                spawn_pos=spawn_pos,
            )
            respawn_trigger.is_death_respawn = True
            respawn_trigger.is_mohg_safe_respawn = True
            self.is_transitioning = True
            self.player.is_teleporting = True
            self.transition.start(
                respawn_trigger,
                mode="RESPAWN",
                banner_text="YOU DIED — Returning to the Waygate...",
            )
            print(f"[Mohg Safe Respawn] Returning to {target_map} {spawn_pos}")
            return

        if self.is_vergil_arena():
            target_map, spawn_pos = self.vergil_return_respawn or VERGIL_THRONE_SAFE_RETURN
            respawn_trigger = MapTrigger(
                rect=(0, 0, 0, 0),
                target_map=target_map,
                spawn_pos=spawn_pos,
            )
            respawn_trigger.is_death_respawn = True
            respawn_trigger.is_vergil_safe_respawn = True
            self.is_transitioning = True
            self.player.is_teleporting = True
            self.transition.start(
                respawn_trigger,
                mode="RESPAWN",
                banner_text="YOU DIED — Returning to the Throne Room...",
            )
            print(f"[Vergil Safe Respawn] Returning to {target_map} {spawn_pos}")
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
        self.player.cancel_bow_draw()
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
        self._clear_active_overlays()
        status, save_data = save_manager.load_slot(self.active_slot_id)
        if status == save_manager.STATUS_VALID and save_data is not None:
            self._restore_from_save(self.active_slot_id, save_data)
        elif self.is_tutorial:
            self.new_game(map_path=TUTORIAL_PATH, is_tutorial=True)
        else:
            self.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)
        self.state = State.PLAYING

    # ------------------------------------------------------------------
    # Perfect Parry: Bullet Time, 1.15x Camera Zoom & Speed Lines
    # ------------------------------------------------------------------
    def trigger_bullet_time(self, focus_x=None, focus_y=None):
        self.hitstop_timer = HITSTOP_DURATION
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
        if self.time_scale >= 0.95 and self.hitstop_timer <= 0.0:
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
        z = float(self.zoom_scale)
        if z <= 1.001 or z != z:  # <= 1.0 or NaN fallback
            self.screen.blit(self.world_surface, (0, 0))
            return

        sw, sh = self.world_surface.get_size()
        crop_w = max(1, min(sw, int(round(sw / z))))
        crop_h = max(1, min(sh, int(round(sh / z))))

        fx = self.zoom_focus_world[0] - self.camera_x
        fy = self.zoom_focus_world[1] - self.camera_y

        crop_x = max(0, min(sw - crop_w, int(round(fx - crop_w * 0.5))))
        crop_y = max(0, min(sh - crop_h, int(round(fy - crop_h * 0.5))))

        sub_view = self.world_surface.subsurface((crop_x, crop_y, crop_w, crop_h))
        pygame.transform.scale(sub_view, (WIDTH, HEIGHT), self.screen)

    def screen_to_world(self, sx, sy):
        """Convert screen-space mouse coordinates into world-space coordinates (zoom-aware)."""
        z = float(self.zoom_scale)
        if z > 1.001 and z == z:
            sw, sh = self.world_surface.get_size()
            crop_w = max(1, min(sw, int(round(sw / z))))
            crop_h = max(1, min(sh, int(round(sh / z))))
            fx = self.zoom_focus_world[0] - self.camera_x
            fy = self.zoom_focus_world[1] - self.camera_y
            crop_x = max(0, min(sw - crop_w, int(round(fx - crop_w * 0.5))))
            crop_y = max(0, min(sh - crop_h, int(round(fy - crop_h * 0.5))))
            wx = self.camera_x + crop_x + (float(sx) / max(1, WIDTH)) * crop_w
            wy = self.camera_y + crop_y + (float(sy) / max(1, HEIGHT)) * crop_h
            return wx, wy
        return float(sx) + float(self.camera_x), float(sy) + float(self.camera_y)

    # ------------------------------------------------------------------
    # Persistent 3-Slot Local JSON Save System
    # ------------------------------------------------------------------
    def _refresh_slots_cache(self):
        self._slots_cache = save_manager.list_slots()
        return self._slots_cache

    def _bind_active_checkpoint_by_order(self, cp_order):
        self.active_checkpoint = None
        if cp_order is None:
            return
        for cp in self.checkpoints:
            if cp.order == cp_order:
                self.active_checkpoint = cp
                return

    def _build_save_snapshot(self, cp):
        if self.tutorial_manager is not None:
            self.tutorial_state = self.tutorial_manager.export_state()
        cleared_serialized = {
            k: sorted(list(v)) for k, v in self.saved_cleared_enemies.items()
        }
        return {
            "difficulty": normalize_difficulty(self.difficulty),
            "player_name": save_manager.normalize_player_name(self.player_name),
            "play_time_seconds": float(self.play_time_seconds),
            "player": {
                "player_name": save_manager.normalize_player_name(self.player_name),
                "map_path": self.current_map_path,
                "checkpoint_order": int(cp.order),
                "checkpoint_name": str(cp.name),
                "spawn_pos": [float(cp.respawn_pos[0]), float(cp.respawn_pos[1])],
                "max_hp": int(self.player.max_hp),
                "hp": int(self.player.player_hp),
                "max_flasks": int(self.player.max_flasks),
                "flasks": int(self.player.flasks),
                "coins": int(getattr(self.player, "coins", 0)),
                "owned_charms": list(getattr(self.player, "owned_charms", [])),
                "equipped_charms": list(getattr(self.player, "equipped_charms", [])),
                "max_charm_slots": int(getattr(self.player, "max_charm_slots", 3)),
            },
            "world": {
                "cleared_enemies": cleared_serialized,
                "coin_looted_ids": sorted(list(self.coin_looted_ids)),
                "shop_purchases": {
                    str(k): int(v) for k, v in self.shop_purchases.items()
                },
                "outpost_cleared": bool(self.outpost_cleared),
                "miniboss_defeated": bool(self.miniboss_defeated),
                "slimes_killed": int(self.slimes_killed),
                "sans_spared": bool(self.sans_spared),
                "opened_chests": sorted(list(self.opened_chests)),
                "broken_zones": sorted(list(self.broken_zones)),
                "lit_torches": sorted(list(self.lit_torches)),
                "cleared_ambushes": sorted(list(self.cleared_ambushes)),
                "world_flags": {str(k): bool(v) for k, v in self.world_flags.items()},
                "throne_key_state": str(self.throne_key_state),
                "altar_choice": str(self.altar_choice),
                "throne_room_unlocked": bool(self.throne_room_unlocked),
                "throne_room_unlocked_by": str(self.throne_room_unlocked_by),
                "endings_unlocked": list(self.endings_unlocked),
                "last_ending": str(self.last_ending),
                "mohg_defeated": bool(self.boss_defeated.get("mohg", False)),
                "mohg_intro_seen": bool(self.mohg_intro_seen),
                "boss_defeated": {
                    "sans": bool(self.boss_defeated.get("sans", False)),
                    "vergil": bool(self.boss_defeated.get("vergil", False)),
                    "mohg": bool(self.boss_defeated.get("mohg", False)),
                },
                "cleared_stages": {
                    str(k): bool(v) for k, v in self.cleared_stages.items()
                },
                "tutorial_state": dict(self.tutorial_state) if isinstance(self.tutorial_state, dict) else {},
                "tutorial_completed": bool(self.tutorial_completed),
                "main_boss_defeated": bool(self.main_boss_defeated),
            },
        }

    def _apply_world_state_from_save(self, save_data):
        player_data = save_data.get("player", {}) if isinstance(save_data, dict) else {}
        world_data = save_data.get("world", {}) if isinstance(save_data, dict) else {}

        raw_cleared = world_data.get("cleared_enemies", {})
        self.saved_cleared_enemies = {}
        if isinstance(raw_cleared, dict):
            for k, ids in raw_cleared.items():
                if isinstance(ids, list):
                    self.saved_cleared_enemies[str(k)] = set(str(i) for i in ids)

        raw_looted = world_data.get("coin_looted_ids", [])
        self.coin_looted_ids = set(str(i) for i in raw_looted) if isinstance(raw_looted, list) else set()

        raw_shop = world_data.get("shop_purchases", {})
        self.shop_purchases = (
            {str(k): int(v) for k, v in raw_shop.items()} if isinstance(raw_shop, dict) else {}
        )

        self.outpost_cleared = bool(world_data.get("outpost_cleared", False))
        self.miniboss_defeated = bool(world_data.get("miniboss_defeated", False))
        self.player_name = save_manager.normalize_player_name(
            player_data.get("player_name", save_data.get("player_name"))
        )
        try:
            self.slimes_killed = max(0, int(world_data.get("slimes_killed", 0)))
        except Exception:
            self.slimes_killed = 0
        self.sans_spared = bool(world_data.get("sans_spared", False))
        self.opened_chests = set(str(x) for x in world_data.get("opened_chests", [])) if isinstance(world_data.get("opened_chests"), list) else set()
        self.broken_zones = set(str(x) for x in world_data.get("broken_zones", [])) if isinstance(world_data.get("broken_zones"), list) else set()
        self.lit_torches = set(str(x) for x in world_data.get("lit_torches", [])) if isinstance(world_data.get("lit_torches"), list) else set()
        self.cleared_ambushes = set(str(x) for x in world_data.get("cleared_ambushes", [])) if isinstance(world_data.get("cleared_ambushes"), list) else set()
        raw_wf = world_data.get("world_flags", {})
        self.world_flags = {str(k): bool(v) for k, v in raw_wf.items()} if isinstance(raw_wf, dict) else {}
        raw_key = str(world_data.get("throne_key_state", "none")).lower()
        if raw_key not in ("none", "unknown", "throne_key", "flesh_key"):
            raw_key = "none"
        if self.miniboss_defeated and raw_key == "none":
            raw_key = "unknown"
        self.throne_key_state = raw_key
        raw_altar = str(world_data.get("altar_choice", "")).lower()
        if raw_altar not in ("none", "sacrifice", "polish"):
            if self.throne_key_state == "flesh_key":
                raw_altar = "sacrifice"
            elif self.throne_key_state == "throne_key":
                raw_altar = "polish"
            else:
                raw_altar = "none"
        self.altar_choice = raw_altar
        self.throne_room_unlocked = bool(world_data.get("throne_room_unlocked", False))
        raw_uby = str(world_data.get("throne_room_unlocked_by", "") or "").lower()
        if raw_uby not in ("none", "throne_key", "flesh_key"):
            if self.throne_room_unlocked:
                raw_uby = "flesh_key" if (self.altar_choice == "sacrifice" or self.throne_key_state == "flesh_key") else "throne_key"
            else:
                raw_uby = "none"
        self.throne_room_unlocked_by = raw_uby
        raw_ends = world_data.get("endings_unlocked", [])
        self.endings_unlocked = [str(e) for e in raw_ends if str(e) in VALID_ENDINGS] if isinstance(raw_ends, list) else []
        raw_le = str(world_data.get("last_ending", "") or "")
        self.last_ending = raw_le if raw_le in VALID_ENDINGS else ""
        self.mohg_intro_seen = bool(world_data.get("mohg_intro_seen", False))
        bosses = world_data.get("boss_defeated", {})
        mohg_flag = bool(world_data.get("mohg_defeated", False)) or (
            bool(bosses.get("mohg", False)) if isinstance(bosses, dict) else False
        )
        self.boss_defeated = {
            "sans": bool(bosses.get("sans", False)) if isinstance(bosses, dict) else False,
            "vergil": bool(bosses.get("vergil", False)) if isinstance(bosses, dict) else False,
            "mohg": mohg_flag,
        }
        raw_stages = world_data.get("cleared_stages", {})
        self.cleared_stages = (
            {str(k): bool(v) for k, v in raw_stages.items()} if isinstance(raw_stages, dict) else {}
        )
        raw_tut = world_data.get("tutorial_state", {})
        self.tutorial_state = dict(raw_tut) if isinstance(raw_tut, dict) else {}
        self.tutorial_completed = bool(
            world_data.get("tutorial_completed", self.tutorial_state.get("tutorial_completed", False))
        )
        self.main_boss_defeated = bool(world_data.get("main_boss_defeated", False))
        self.difficulty = normalize_difficulty(save_data.get("difficulty", DEFAULT_DIFFICULTY))
        self.play_time_seconds = float(save_data.get("play_time_seconds", 0.0))

        map_path = str(player_data.get("map_path", MAIN_WORLD_PATH))
        spawn_pos = player_data.get("spawn_pos", [140.0, 640.0])
        self.respawn_map_path = map_path
        self.respawn_position = (float(spawn_pos[0]), float(spawn_pos[1]))

    def _restore_from_save(self, slot_id, save_data):
        """Restore complete game state from a persisted slot snapshot (used by CONTINUE)."""
        self.active_slot_id = int(slot_id)
        self._apply_world_state_from_save(save_data)
        p_data = save_data.get("player", {})
        target_map = str(p_data.get("map_path", MAIN_WORLD_PATH))
        sp = p_data.get("spawn_pos", [140.0, 640.0])
        spawn_pos = (float(sp[0]), float(sp[1]))
        is_tut = "tutorial" in os.path.basename(target_map).lower()

        # Pre-seed current player's coins & charms so new_game(keep_progress=True) carries them
        # into setup_map_state() immediately (e.g. TorchStand sees owned 'torch' on frame 0!).
        raw_owned = p_data.get("owned_charms", [])
        raw_eq = p_data.get("equipped_charms", [])
        max_slots = max(1, int(p_data.get("max_charm_slots", 3)))
        clean_owned = [str(c) for c in raw_owned if str(c) in CHARM_DEFS] if isinstance(raw_owned, list) else []
        clean_eq = [str(c) for c in raw_eq if str(c) in clean_owned][:max_slots] if isinstance(raw_eq, list) else []
        if hasattr(self, "player") and self.player is not None:
            self.player.coins = int(p_data.get("coins", 0))
            self.player.owned_charms = list(clean_owned)
            self.player.max_charm_slots = max_slots
            self.player.equipped_charms = list(clean_eq)

        self.new_game(
            map_path=target_map,
            is_tutorial=is_tut,
            spawn_pos=spawn_pos,
            keep_progress=True,
        )
        self.player.coins = int(p_data.get("coins", 0))
        self.player.owned_charms = list(clean_owned)
        self.player.max_charm_slots = max_slots
        self.player.equipped_charms = list(clean_eq)
        self._backfill_defeated_boss_charms()
        self._recalculate_player_stats(refill_hp=True, refill_flasks=True)
        self.player.full_heal()
        self._bind_active_checkpoint_by_order(p_data.get("checkpoint_order"))
        self.mohg_return_respawn = MOHG_WAYGATE_SAFE_RETURN
        self.vergil_return_respawn = VERGIL_THRONE_SAFE_RETURN
        if not self.is_basement():
            self.flashlight.set_fade(0.0)
        self.update_camera()
        print(f"[SaveManager] Loaded slot {slot_id}: {target_map} @ {spawn_pos}")

    # ------------------------------------------------------------------
    # Data-Driven Charm Drops, Backfill, KARMA DoT & Slash Wave Helpers
    # ------------------------------------------------------------------
    def _backfill_defeated_boss_charms(self):
        """Safety net: grant charms for any Boss already marked defeated in save data."""
        if not hasattr(self, "player") or self.player is None:
            return
        for boss_key, charm_id in BOSS_CHARM_REWARDS.items():
            if self.boss_defeated.get(boss_key, False) and charm_id in CHARM_DEFS:
                if self.player.grant_charm(charm_id):
                    print(f"[Charms] Backfilled '{charm_id}' for defeated boss '{boss_key}'.")
        if self.sans_spared and "true_soul" in CHARM_DEFS:
            if self.player.grant_charm("true_soul"):
                print("[Charms] Backfilled 'true_soul' for spared Sans.")

    def spawn_charm_drop(self, charm_id, pos):
        """Spawn a glowing bobbing charm drop if not already owned or already on the map."""
        cid = str(charm_id)
        if cid not in CHARM_DEFS:
            return None
        if cid in getattr(self.player, "owned_charms", []):
            return None
        for existing in self.charm_drops:
            if existing.charm_id == cid and not existing.collected:
                return existing
        dx, dy = float(pos[0]), float(pos[1])
        floor_y = float(self.get_floor_y_at(dx, default=int(dy), ref_y=dy))
        drop = CharmDrop(cid, dx, floor_y)
        self.charm_drops.add(drop)
        self.audio.play_sfx("portal_warp")
        print(f"[Charms] Dropped '{cid}' at ({int(dx)}, {int(floor_y)})")
        return drop

    def _try_collect_charm_drops(self, force_nearby=False):
        collected_any = False
        for drop in list(self.charm_drops):
            if drop.collected:
                continue
            in_range = drop.can_pickup(self.player)
            if not in_range and force_nearby:
                dist = math.hypot(self.player.pos_x - drop.pos_x, self.player.pos_y - drop.base_y)
                in_range = dist <= 88.0
            if in_range:
                drop.collected = True
                drop.kill()
                self.player.grant_charm(drop.charm_id)
                cdef = CHARM_DEFS.get(drop.charm_id, {})
                self.timed_banners.push(
                    f"CHARM ACQUIRED: {cdef.get('name', drop.charm_id.upper())} [B]",
                    style="charm",
                    duration=3.5,
                    accent_color=cdef.get("accent_color", (0, 216, 255)),
                )
                self.audio.play_sfx("level_clear")
                self.vfx_group.add(HealVFX(drop.pos_x, drop.base_y + 24.0, duration=0.80))
                collected_any = True
        return collected_any

    def spawn_key_drop(self, key_state, pos):
        """Spawn a glowing bobbing Key Item Drop (e.g. ??? KEY from Rift Enforcer)."""
        kstate = str(key_state)
        if kstate == "unknown" and self.throne_key_state in ("unknown", "throne_key", "flesh_key"):
            return None
        if kstate in ("throne_key", "flesh_key") and self.throne_key_state in ("throne_key", "flesh_key"):
            return None
        for existing in self.key_drops:
            if existing.key_state == kstate and not existing.collected:
                return existing
        dx, dy = float(pos[0]), float(pos[1])
        floor_y = float(self.get_floor_y_at(dx, default=int(dy), ref_y=dy))
        drop = KeyItemDrop(kstate, dx, floor_y)
        self.key_drops.add(drop)
        self.audio.play_sfx("portal_warp")
        print(f"[KeyItems] Dropped '{kstate}' at ({int(dx)}, {int(floor_y)})")
        return drop

    def _try_collect_key_drops(self, force_nearby=False):
        collected_any = False
        for drop in list(self.key_drops):
            if drop.collected:
                continue
            in_range = drop.can_pickup(self.player)
            if not in_range and force_nearby:
                dist = math.hypot(self.player.pos_x - drop.pos_x, self.player.pos_y - drop.base_y)
                in_range = dist <= 92.0
            if in_range:
                drop.collected = True
                drop.kill()
                if drop.key_state == "throne_key" or self.throne_key_state == "none":
                    self.throne_key_state = drop.key_state
                label = "THRONE KEY" if drop.key_state == "throne_key" else "??? KEY"
                accent = (245, 205, 115) if drop.key_state == "throne_key" else (150, 225, 255)
                self.timed_banners.push(
                    f"KEY ACQUIRED: {label}",
                    subtitle="CHECK INVENTORY [B]",
                    style="charm",
                    duration=4.0,
                    accent_color=accent,
                )
                self.audio.play_sfx("level_clear")
                self.vfx_group.add(HealVFX(drop.pos_x, drop.base_y + 24.0, duration=0.80))
                collected_any = True
        return collected_any

    def _spawn_player_charm_wave(self):
        y_params = get_yamato_params(self.player)
        if y_params is None:
            return
        diff_mult = float(get_difficulty_config(self.difficulty).get("player_damage_mult", 1.0))
        debug_mult = 3.0 if self.debug_mode else 1.0
        wave_dmg = round(
            self.player.base_attack_damage
            * diff_mult
            * float(y_params.get("damage_mult", 1.25))
            * float(y_params.get("wave_damage_mult", 0.85))
            * debug_mult,
            2,
        )
        wave = CharmSlashWaveVFX(
            x=self.player.pos_x + self.player.facing_dir * 34.0,
            y=self.player.pos_y - 30.0,
            direction=self.player.facing_dir,
            damage=wave_dmg,
            active_hitboxes=self.active_hitboxes,
        )
        self.vfx_group.add(wave)
        self.audio.play_sfx("yamato_slash")

    def _update_karma_dots(self, dt):
        for enemy in list(self.enemies):
            if not enemy.alive():
                continue
            k_timer = float(getattr(enemy, "_karma_timer", 0.0))
            if k_timer <= 0.0:
                continue
            if getattr(enemy, "state", "") == "DYING" or getattr(enemy, "waiting_for_dialogue", False):
                enemy._karma_timer = 0.0
                continue
            enemy._karma_timer = max(0.0, k_timer - dt)
            k_tick = float(getattr(enemy, "_karma_tick", 0.0)) - dt
            k_interval = float(getattr(enemy, "_karma_interval", 0.5))
            k_dmg = float(getattr(enemy, "_karma_damage", 2.0))
            if k_tick <= 0.0:
                enemy._karma_tick = k_interval
                # Apply DoT safely without triggering Boss dodge stamina drain or 0-HP zombie bugs
                if hasattr(enemy, "hp") and enemy.hp > 0:
                    # Respect lethal check for Sans (only kill once stamina is 0)
                    if isinstance(enemy, Sans) and getattr(enemy, "stamina", 0) > 0:
                        pass
                    elif isinstance(enemy, (Slimer, Bat, Mushroom)):
                        # Route through take_damage(ignore_invuln=True) so hp<=0 cleanly kills & cleans hitboxes!
                        enemy.take_damage(k_dmg, vfx_group=self.vfx_group, ignore_invuln=True)
                    else:
                        enemy.hp = max(0.0, round(enemy.hp - k_dmg, 2))
                        if enemy.hp <= 0.0:
                            if hasattr(enemy, "begin_death_sequence"):
                                enemy.begin_death_sequence()
                            elif hasattr(enemy, "_enter_dying_state"):
                                enemy._enter_dying_state()
                            elif hasattr(enemy, "die"):
                                enemy.die(vfx_group=self.vfx_group)
                            else:
                                enemy.kill()
                # Spawn violet-blue pixel KARMA particles on enemy body
                hb = getattr(enemy, "hurtbox", enemy.rect)
                for _ in range(3):
                    self.karma_particles.append([
                        random.uniform(hb.left, hb.right),
                        random.uniform(hb.top, hb.bottom),
                        random.uniform(-22, 22),
                        random.uniform(-65, -28),
                        0.45,
                    ])
            else:
                enemy._karma_tick = k_tick

        # Update floating KARMA particles
        alive_p = []
        for p in self.karma_particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
            if p[4] > 0.0:
                alive_p.append(p)
        self.karma_particles = alive_p

    def _spawn_bleed_burst_particles(self, cx, cy, count=14):
        for _ in range(count):
            ang = random.uniform(0.0, math.tau)
            spd = random.uniform(90.0, 260.0)
            col = random.choice(((230, 32, 56), (175, 16, 36), (255, 130, 140)))
            self.bleed_particles.append([
                float(cx) + random.uniform(-10.0, 10.0),
                float(cy) + random.uniform(-16.0, 16.0),
                math.cos(ang) * spd,
                math.sin(ang) * spd - 55.0,
                random.uniform(0.28, 0.52),
                col,
            ])
        if len(self.bleed_particles) > 80:
            self.bleed_particles = self.bleed_particles[-80:]

    def _update_bleed_particles(self, dt):
        alive_b = []
        for p in self.bleed_particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 420.0 * dt
            p[4] -= dt
            if p[4] > 0.0:
                alive_b.append(p)
        self.bleed_particles = alive_b

    def _open_save_panel(self, cp):
        self._refresh_slots_cache()
        self.pending_save_checkpoint = cp
        self.save_panel_open = True
        self.player.stop_block()
        self.player.velocity_x = 0.0
        self.player.holding_move_key = False
        self.save_slot_menu.open(
            mode="SAVE",
            default_slot_id=self.active_slot_id,
            active_slot_id=self.active_slot_id,
        )
        self.audio.play_sfx("prompt_pop")

    def _commit_checkpoint_save(self, slot_id):
        cp = self.pending_save_checkpoint
        if cp is None:
            self.save_panel_open = False
            return
        self.active_slot_id = int(slot_id)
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
        # resurrect on Checkpoint heal, death respawn, or restart + CONTINUE!
        map_key = self.map_name()
        if self.tutorial_manager is not None:
            self.tutorial_state = self.tutorial_manager.export_state()
            all_ids = {"tutorial.tmx:slimer_0", "tutorial.tmx:slimer_1"}
        else:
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

        snapshot = self._build_save_snapshot(cp)
        save_manager.save_slot(self.active_slot_id, snapshot)
        self._refresh_slots_cache()
        self.save_panel_open = False
        self.pending_save_checkpoint = None
        print(
            f"[Checkpoint] Saved slot {self.active_slot_id} & Healed at {cp.name} {cp.spawn_pos}; persisted {len(self.saved_cleared_enemies.get(map_key, ()))} cleared enemies."
        )

    def has_saved_checkpoint(self):
        """True when at least one of Save Slots 1..3 holds a valid persistent save."""
        return save_manager.has_any_valid_save(self._slots_cache)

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
        self._fullscreen_fx_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.in_menu_settings = False
        self.in_menu_slots = False
        self.in_menu_difficulty = False
        self.in_menu_name = False
        try:
            pygame.key.stop_text_input()
        except (pygame.error, AttributeError) as exc:
            print(f"[Main] Warning: stop_text_input failed in menu fade: {exc}")
        self._disable_windows_ime()
        if isinstance(action, tuple):
            kind = action[0]
            if kind == "NEW_SLOT":
                slot_id = int(action[1])
                diff_id = normalize_difficulty(action[2] if len(action) >= 3 else DEFAULT_DIFFICULTY)
                pname = save_manager.normalize_player_name(
                    action[3] if len(action) >= 4 else save_manager.DEFAULT_PLAYER_NAME
                )
                save_manager.delete_slot(slot_id)
                self._refresh_slots_cache()
                self.active_slot_id = slot_id
                self.difficulty = diff_id
                self.player_name = pname
                self.play_time_seconds = 0.0
                self.new_game(map_path=TUTORIAL_PATH, is_tutorial=True)
                self.state = State.PLAYING
                return
            if kind == "LOAD_SLOT":
                slot_id = int(action[1])
                status, data = save_manager.load_slot(slot_id)
                if status == save_manager.STATUS_VALID and data is not None:
                    self._restore_from_save(slot_id, data)
                    self.state = State.PLAYING
                else:
                    self._refresh_slots_cache()
                    self.state = State.MENU
                return
        if action == "NEW_TUTORIAL":
            self.new_game(map_path=TUTORIAL_PATH, is_tutorial=True)
            self.state = State.PLAYING
        elif action == "NEW_WORLD":
            self.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)
            self.state = State.PLAYING
        elif action == "CONTINUE":
            sid = save_manager.get_latest_valid_slot_id(self._slots_cache)
            if sid is not None:
                status, data = save_manager.load_slot(sid)
                if status == save_manager.STATUS_VALID and data is not None:
                    self._restore_from_save(sid, data)
                    self.state = State.PLAYING

    def handle_events(self):
        _ev_focus = getattr(pygame, "WINDOWFOCUSGAINED", -1)
        _ev_min = getattr(pygame, "WINDOWMINIMIZED", -1)
        _ev_rest = getattr(pygame, "WINDOWRESTORED", -1)
        _ev_exp = getattr(pygame, "WINDOWEXPOSED", -1)
        _ev_size = getattr(pygame, "WINDOWSIZECHANGED", -1)
        _ev_resz = getattr(pygame, "WINDOWRESIZED", -1)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                continue
            if event.type == _ev_focus:
                if not self.in_menu_name:
                    self._disable_windows_ime()
                continue
            if event.type == _ev_min:
                self.viewport.set_minimized(True)
                self._transition_dt_guard = True
                continue
            if event.type in (_ev_rest, _ev_exp):
                cur_surf = pygame.display.get_surface()
                if cur_surf is not None:
                    self.window_surface = cur_surf
                    self.viewport.update_window_size(*cur_surf.get_size())
                self._transition_dt_guard = True
                continue
            if event.type == pygame.VIDEORESIZE:
                ev_w = getattr(event, "w", None)
                ev_h = getattr(event, "h", None)
                if ev_w is None or ev_h is None:
                    sz = getattr(event, "size", (0, 0))
                    ev_w, ev_h = sz[0], sz[1]
                self._handle_window_resize(ev_w, ev_h)
                continue
            if event.type in (_ev_size, _ev_resz):
                self._handle_window_resize(getattr(event, "x", 0), getattr(event, "y", 0))
                continue
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                if not (self.state == State.MENU and self.in_menu_name):
                    self.toggle_fullscreen()
                continue
            if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                event = self._remap_mouse_event(event)
                if event is None:
                    continue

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
                elif self.in_menu_name:
                    res = self.name_input_menu.handle_event(event)
                    if res is not None:
                        kind, val = res
                        try:
                            pygame.key.stop_text_input()
                        except (pygame.error, AttributeError) as exc:
                            print(f"[Main] Warning: stop_text_input failed on name submit: {exc}")
                        self._disable_windows_ime()
                        if kind == "BACK":
                            self.in_menu_name = False
                            self.in_menu_difficulty = True
                        elif kind == "CONFIRM":
                            self.in_menu_name = False
                            self._start_menu_fade(
                                ("NEW_SLOT", self.pending_new_slot_id, self.pending_new_difficulty, val)
                            )
                elif self.in_menu_difficulty:
                    res = self.difficulty_menu.handle_event(event)
                    if res is not None:
                        kind, diff_id = res
                        if kind == "BACK":
                            self.in_menu_difficulty = False
                            self.in_menu_slots = True
                        elif kind == "SELECT":
                            self.pending_new_difficulty = diff_id
                            self.in_menu_difficulty = False
                            self.in_menu_name = True
                            self.name_input_menu.open(initial_text="")
                            try:
                                pygame.key.start_text_input()
                            except (pygame.error, AttributeError) as exc:
                                print(f"[Main] Warning: start_text_input unavailable: {exc}")
                elif self.in_menu_slots:
                    res = self.save_slot_menu.handle_event(event, self._slots_cache)
                    if res is not None:
                        kind, sid = res
                        if kind == "BACK":
                            self.in_menu_slots = False
                        elif kind == "DELETE":
                            save_manager.delete_slot(sid)
                            self._refresh_slots_cache()
                        elif kind == "SELECT":
                            if self.save_slot_menu.mode == "NEW":
                                self.pending_new_slot_id = int(sid)
                                self.in_menu_slots = False
                                self.in_menu_difficulty = True
                                self.difficulty_menu.open(default_diff="normal")
                            else:
                                self._start_menu_fade(("LOAD_SLOT", sid))
                else:
                    choice = self.main_menu.handle_event(
                        event, has_save=self.has_saved_checkpoint()
                    )
                    if choice == "START GAME":
                        self._refresh_slots_cache()
                        self.in_menu_slots = True
                        self.save_slot_menu.open(
                            mode="NEW",
                            default_slot_id=self.active_slot_id,
                            active_slot_id=self.active_slot_id,
                        )
                    elif choice == "CONTINUE" and self.has_saved_checkpoint():
                        self._refresh_slots_cache()
                        latest = save_manager.get_latest_valid_slot_id(self._slots_cache) or 1
                        self.in_menu_slots = True
                        self.save_slot_menu.open(
                            mode="CONTINUE",
                            default_slot_id=latest,
                            active_slot_id=latest,
                        )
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
                    self.state = self._pause_return_state
                else:
                    choice = self.pause_menu.handle_event(event)
                    if choice == "BACK TO GAME":
                        self.state = self._pause_return_state
                    elif choice == "RESTART":
                        if self._pause_return_state == State.FINAL_BATTLE:
                            self._start_final_battle()
                        else:
                            self.restart_game()
                    elif choice == "MAIN MENU":
                        self.audio.stop_bgm(fadeout_ms=600)
                        self._clear_active_overlays()
                        self.in_menu_settings = False
                        self.in_menu_slots = False
                        self.in_menu_difficulty = False
                        self._refresh_slots_cache()
                        self.state = State.MENU
                    elif choice == "QUIT":
                        self.running = False

            # ---------- 3b. Three Endings Cutscene (Blocks ALL gameplay / B / M / Pause inputs!) ----------
            elif self.state == State.ENDING_CUTSCENE:
                if self.dialogue_box.active:
                    self.dialogue_box.handle_event(event)
                continue

            # ---------- 4. Gameplay & True Ending Final Battle ----------
            elif self.state in (State.PLAYING, State.FINAL_BATTLE):
                # Final Battle instant Retry / Return to Menu modal
                if self.state == State.FINAL_BATTLE and self.final_retry_modal.active:
                    f_res = self.final_retry_modal.handle_event(event)
                    if f_res == "RETRY":
                        self._start_final_battle()
                    elif f_res == "MENU":
                        self.audio.stop_bgm(fadeout_ms=500)
                        self._clear_active_overlays()
                        self._refresh_slots_cache()
                        self.state = State.MENU
                    continue
                # Blood Altar dual-branch ritual modal pauses gameplay & owns all events while open
                if self.altar_modal.active:
                    a_res = self.altar_modal.handle_event(event)
                    if a_res is not None:
                        a_choice, _ = a_res
                        if a_choice == "SACRIFICE" and self.blood_altar is not None:
                            def _finish_sacrifice_ritual():
                                self.altar_choice = "sacrifice"
                                self.throne_key_state = "flesh_key"
                                self._recalculate_player_stats(refill_hp=False, refill_flasks=False)
                                self.audio.play_sfx("encounter")
                                self.audio.play_sfx("yamato_slash")
                                self.screen_shake_timer = max(self.screen_shake_timer, 0.55)
                                self.screen_shake_intensity = max(self.screen_shake_intensity, 10.0)
                                self.player.bloodloss_proc_flash = max(self.player.bloodloss_proc_flash, 0.45)
                                self.timed_banners.push(
                                    "KEY ACQUIRED: FLESH KEY",
                                    subtitle="MAX HP -15  |  HEAL -5%",
                                    style="charm",
                                    duration=4.0,
                                    accent_color=(230, 46, 77),
                                )
                                print(
                                    f"[BloodAltar] SACRIFICE YOURSELF -> FLESH KEY "
                                    f"(max_hp={self.player.max_hp}, flask_heal_ratio={self.player.flask_heal_ratio:.2f})"
                                )

                            self.player.velocity_x = 0.0
                            self.player.holding_move_key = False
                            self.player.stop_block()
                            self.audio.play_sfx("portal_warp")
                            self.blood_altar.start_ritual(
                                on_complete=_finish_sacrifice_ritual, mode="sacrifice"
                            )
                        elif a_choice == "POLISH" and self.blood_altar is not None:
                            def _finish_polish_ritual():
                                self.altar_choice = "polish"
                                self.throne_key_state = "throne_key"
                                self._recalculate_player_stats(refill_hp=False, refill_flasks=False)
                                self.audio.play_sfx("checkpoint_heal")
                                self.audio.play_sfx("level_clear")
                                self.vfx_group.add(
                                    HealVFX(self.blood_altar.pos_x, self.blood_altar.pos_y, duration=0.95)
                                )
                                self.timed_banners.push(
                                    "KEY ACQUIRED: THRONE KEY",
                                    subtitle="SEAL OF THE 4F THRONE ROOM",
                                    style="charm",
                                    duration=4.0,
                                    accent_color=(245, 205, 115),
                                )
                                print("[BloodAltar] POLISH THE KEY -> THRONE KEY")

                            self.player.velocity_x = 0.0
                            self.player.holding_move_key = False
                            self.player.stop_block()
                            self.audio.play_sfx("portal_warp")
                            self.blood_altar.start_ritual(
                                on_complete=_finish_polish_ritual, mode="polish"
                            )
                    continue

                # Blood Waygate confirmation modal pauses gameplay & owns all events while open
                if self.waygate_modal.active:
                    w_res = self.waygate_modal.handle_event(event)
                    if w_res is not None:
                        w_choice, w_trig = w_res
                        if w_choice == "YES" and w_trig is not None:
                            self.mohg_return_respawn = MOHG_WAYGATE_SAFE_RETURN
                            self.audio.play_sfx("encounter")
                            self.begin_map_transition(w_trig, mode="WAYGATE")
                    continue

                # Charm Inventory UI ([B] / [ESC]) pauses gameplay while open
                if self.inventory_ui.open_flag:
                    self.inventory_ui.handle_event(event, self.player)
                    continue

                # Checkpoint 3-Slot Save Panel gets priority while open
                if self.save_panel_open:
                    res = self.save_slot_menu.handle_event(event, self._slots_cache)
                    if res is not None:
                        kind, sid = res
                        if kind == "BACK":
                            self.save_panel_open = False
                            self.pending_save_checkpoint = None
                        elif kind == "DELETE":
                            save_manager.delete_slot(sid)
                            self._refresh_slots_cache()
                        elif kind == "SELECT":
                            self._commit_checkpoint_save(sid)
                    continue

                # Shop overlay gets every event first (Esc closes the shop, not the pause menu)
                if self.shop.active:
                    self.shop.handle_event(event)
                    continue

                if self.dialogue_box.active:
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                        if getattr(self.dialogue_box, "skippable", False):
                            self.dialogue_box.skip()
                        else:
                            self._pause_return_state = self.state
                            self.pause_menu.selected = 0
                            self.state = State.PAUSED
                    else:
                        self.dialogue_box.handle_event(event)
                    continue

                # Enlarged Full Map View ([M] / [ESC] closes cleanly without opening Pause Menu)
                if self.minimap.enlarged:
                    if event.type == pygame.KEYDOWN and event.key in (pygame.K_m, pygame.K_ESCAPE):
                        self.minimap.close_enlarged()
                        self.audio.play_sfx("prompt_pop")
                    continue

                if event.type == pygame.KEYDOWN:
                    if (
                        event.key == pygame.K_m
                        and not self.isTransitioning
                        and not self.is_boss_intro_active()
                        and not self.rift_cutscene_active
                        and not self.basement_intro_active
                        and not self.is_altar_ritual_active()
                        and not self.throne_room.cutscene
                    ):
                        self.player.stop_block()
                        self.player.cancel_bow_draw()
                        self.player.velocity_x = 0.0
                        self.player.holding_move_key = False
                        self.minimap.toggle_enlarged()
                        if self.minimap.enlarged and self.tutorial_manager is not None and hasattr(self.tutorial_manager, "mark_map_opened"):
                            self.tutorial_manager.mark_map_opened()
                        self.audio.play_sfx("prompt_pop")
                        continue
                    if event.key in (pygame.K_F1, pygame.K_TAB):
                        self.debug_mode = not self.debug_mode
                        self.player.god_mode = self.debug_mode
                        if not self.debug_mode:
                            self.player.disable_fly()
                        state_str = (
                            "ON (God Mode Enabled)" if self.debug_mode else "OFF"
                        )
                        print(f"[DEBUG] Debug Mode: {state_str}")

                    # Debug-only [G] Fly / Noclip toggle
                    if (
                        event.key == pygame.K_g
                        and self.debug_mode
                        and not self.isTransitioning
                        and not self.inventory_ui.open_flag
                        and not self.save_panel_open
                        and not self.shop.active
                        and not self.dialogue_box.active
                        and not self.is_altar_ritual_active()
                        and not self.throne_room.cutscene
                    ):
                        flying = self.player.toggle_fly()
                        print(f"[DEBUG] Fly/Noclip Mode: {'ON' if flying else 'OFF'}")

                    # Open Inventory & Charms UI ([B])
                    if (
                        event.key == pygame.K_b
                        and not self.isTransitioning
                        and not self.is_boss_intro_active()
                        and not self.rift_cutscene_active
                        and not self.basement_intro_active
                        and not self.is_altar_ritual_active()
                        and not self.throne_room.cutscene
                    ):
                        self.player.stop_block()
                        self.player.cancel_bow_draw()
                        self.inventory_ui.open()
                        if self.tutorial_manager is not None and hasattr(self.tutorial_manager, "mark_inventory_opened"):
                            self.tutorial_manager.mark_inventory_opened()
                        continue

                    # Debug shortcut: press K to defeat currently active (non-waiting) Boss/enemies
                    if self.debug_mode and event.key == pygame.K_k:
                        for enemy in list(self.enemies):
                            if getattr(enemy, "waiting_for_dialogue", False) or getattr(enemy, "dormant", False):
                                continue
                            if isinstance(enemy, Mohg):
                                if enemy.state == "DYING":
                                    enemy.state_timer = 99.0
                                else:
                                    enemy.force_debug_kill()
                                continue
                            if hasattr(enemy, "screen_blackout_timer"):
                                enemy.screen_blackout_timer = 0.0
                            if hasattr(enemy, "title_card_active"):
                                enemy.title_card_active = False
                            if hasattr(enemy, "dying_dialogue_text"):
                                enemy.dying_dialogue_text = ""
                            if hasattr(enemy, "boss_health"):
                                enemy.boss_health = 0
                            if hasattr(enemy, "hp"):
                                enemy.hp = 0.0
                            if hasattr(enemy, "is_dead"):
                                enemy.is_dead = True
                            if isinstance(enemy, RiftEnforcer) and self.audio.current_bgm == "bgm_rift_enforcer":
                                enemy._bgm_started_this_fight = False
                                self.audio.stop_bgm(fadeout_ms=900)
                            if hasattr(enemy, "clear_owned_attacks"):
                                enemy.clear_owned_attacks()
                            if hasattr(enemy, "_clear_contact_hitbox"):
                                enemy._clear_contact_hitbox()
                            enemy.kill()
                        print("[Debug] All active enemies defeated")

                    if event.key == pygame.K_ESCAPE:
                        if (
                            self.is_mohg_arena()
                            and self.is_boss_intro_active()
                            and isinstance(self.boss, Mohg)
                            and self.mohg_intro_seen
                        ):
                            self.boss.skip_intro_to_fight()
                            self.zoom_scale = 1.0
                            self.intro_letterbox_ratio = 0.0
                            self._transition_dt_guard = True
                            continue
                        if (
                            self.is_vergil_arena()
                            and self.is_boss_intro_active()
                            and isinstance(self.boss, Vergil)
                        ):
                            self.boss.skip_intro_to_fight()
                            self.zoom_scale = 1.0
                            self.intro_letterbox_ratio = 0.0
                            self._transition_dt_guard = True
                            continue
                        if not self.isTransitioning:
                            self.player.stop_block()
                            self.player.cancel_bow_draw()
                            self._pause_return_state = self.state
                            self.pause_menu.selected = 0
                            self.state = State.PAUSED

                    elif (
                        not self.player.is_teleporting
                        and not self.isTransitioning
                        and not self.is_boss_intro_active()
                        and not self.rift_cutscene_active
                        and not self.basement_intro_active
                        and not self.is_altar_ritual_active()
                        and not self.throne_room.cutscene
                    ):
                        if event.key == pygame.K_e:
                            self.handle_interact_key()
                        elif event.key == pygame.K_f:
                            self.player.start_block()
                        elif event.key == pygame.K_q:
                            self.player.start_dash()
                        elif event.key == pygame.K_r:
                            self.player.start_drink_flask()
                        elif event.key == pygame.K_SPACE:
                            if self.player.is_flying:
                                continue
                            keys = pygame.key.get_pressed()
                            down_held = bool(keys[pygame.K_s] or keys[pygame.K_DOWN])
                            if down_held and self.transition_cooldown <= 0.0:
                                hole_trigger = find_hole_interact_trigger(
                                    self.player, self.triggers, self.boss
                                )
                                if hole_trigger is not None:
                                    self.begin_map_transition(hole_trigger)
                                    continue
                            self.player.jump(down_pressed=down_held)

                elif event.type == pygame.KEYUP:
                    if event.key == pygame.K_f:
                        self.player.stop_block()

                elif (
                    event.type == pygame.MOUSEBUTTONDOWN
                    and not self.player.is_teleporting
                    and not self.isTransitioning
                    and not self.is_boss_intro_active()
                    and not self.rift_cutscene_active
                    and not self.basement_intro_active
                    and not self.is_altar_ritual_active()
                    and not self.throne_room.cutscene
                ):
                    if event.button == 1:
                        keys = pygame.key.get_pressed()
                        down_held = bool(keys[pygame.K_s] or keys[pygame.K_DOWN])
                        self.player.attack(down_pressed=down_held)
                    elif event.button == 3:
                        aim_world = self.screen_to_world(*event.pos)
                        self.player.start_bow_draw(aim_world)

                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button == 3 and self.player.is_drawing_bow:
                        aim_world = self.screen_to_world(*event.pos)
                        arrow = self.player.release_bow_draw(aim_world)
                        if arrow is not None:
                            self.player_arrows.append(arrow)
                            if len(self.player_arrows) > MAX_ACTIVE_ARROWS:
                                self.player_arrows = self.player_arrows[-MAX_ACTIVE_ARROWS:]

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
        for b in (self.boss, self.sans_boss, self.vergil_boss):
            if b is not None and b.alive() and hasattr(b, "get_active_hitboxes"):
                for hb in b.get_active_hitboxes():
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

    def _update_player_arrows(self, dt):
        """
        Advance all flying PlayerArrows via swept segment collision (`clipline`),
        honoring solid walls / locked 4F Throne Room gate, Sans dodge/stamina rules,
        and charm procs (BLUE SOUL full-charge KARMA, LORD'S EXULTATION Bleed).
        """
        if self.player_arrows:
            alive_arrows = []
            for arrow in self.player_arrows:
                if not arrow.alive:
                    continue
                res = arrow.step_and_collide(dt, self.game_map, self.enemies)
                if res is None:
                    # Check swept hit against Crystals / Breakable Walls
                    hit_wo, wo_pos = self.world_objects.check_arrow_hit(arrow, self)
                    if hit_wo:
                        arrow.alive = False
                        self.bow_particles.spawn_hit_sparks(wo_pos[0], wo_pos[1], arrow.tint_key, count=8)
                        continue
                    if arrow.alive:
                        alive_arrows.append(arrow)
                    continue
                kind, enemy, hit_pos = res
                if kind == "wall":
                    # Check if the wall struck was a BreakableWall!
                    hit_wo, wo_pos = self.world_objects.check_arrow_hit(arrow, self)
                    if hit_wo:
                        self.bow_particles.spawn_hit_sparks(wo_pos[0], wo_pos[1], arrow.tint_key, count=8)
                    else:
                        self.bow_particles.spawn_wall_debris(
                            hit_pos[0], hit_pos[1], arrow.vx, arrow.vy, arrow.tint_key
                        )
                        self.audio.play_sfx("block")
                elif kind == "enemy" and enemy is not None and enemy.alive():
                    if getattr(enemy, "hit_invuln_timer", 0.0) > 0.0 and getattr(enemy, "stamina", 0) <= 0:
                        self.bow_particles.spawn_hit_sparks(hit_pos[0], hit_pos[1], arrow.tint_key, count=5)
                        continue
                    prev_stamina = getattr(enemy, "stamina", 0)
                    enemy.be_attacked(arrow.damage)
                    dodged = prev_stamina > 0 and getattr(enemy, "stamina", 0) < prev_stamina
                    if not dodged:
                        self.audio.play_sfx("hit")
                        self.bow_particles.spawn_hit_sparks(
                            hit_pos[0],
                            hit_pos[1],
                            arrow.tint_key,
                            count=12 if arrow.is_full_charge else 7,
                        )
                        enemy_still_living = (
                            enemy.alive()
                            and getattr(enemy, "hp", 1.0) > 0.0
                            and getattr(enemy, "state", "") != "DYING"
                        )
                        # BLUE SOUL: full-charged arrows inflict KARMA DoT
                        k_params = get_karma_params(self.player)
                        if k_params is not None and arrow.is_full_charge and enemy_still_living:
                            enemy._karma_timer = float(k_params.get("karma_duration", 2.5))
                            enemy._karma_interval = float(k_params.get("karma_tick_interval", 0.5))
                            enemy._karma_damage = float(k_params.get("karma_tick_damage", 2.0))
                            enemy._karma_tick = enemy._karma_interval
                        # LORD'S EXULTATION: arrows accumulate Bleed (+25 full / +15 uncharged)
                        ex_params = get_exultation_params(self.player)
                        if ex_params is not None and enemy_still_living:
                            bleed_add = (
                                float(ex_params.get("bleed_per_hit", 25.0))
                                if arrow.is_full_charge
                                else 15.0
                            )
                            buildup = float(getattr(enemy, "_bleed_buildup", 0.0)) + bleed_add
                            thresh = float(ex_params.get("bleed_threshold", 100.0))
                            if buildup >= thresh:
                                enemy._bleed_buildup = 0.0
                                e_max_hp = float(
                                    getattr(enemy, "max_hp", getattr(enemy, "max_health", 100.0))
                                )
                                raw_burst = round(e_max_hp * float(ex_params.get("bleed_pct_hp", 0.08)))
                                min_b = float(ex_params.get("bleed_min_damage", 15.0))
                                max_b = float(ex_params.get("bleed_max_damage", 35.0))
                                burst_dmg = max(min_b, min(max_b, float(raw_burst)))
                                if self.debug_mode:
                                    burst_dmg *= 3.0
                                prev_inv = getattr(enemy, "hit_invuln_timer", 0.0)
                                if hasattr(enemy, "hit_invuln_timer"):
                                    enemy.hit_invuln_timer = 0.0
                                enemy.be_attacked(burst_dmg)
                                if hasattr(enemy, "hit_invuln_timer") and enemy.alive():
                                    enemy.hit_invuln_timer = max(prev_inv, 0.04)
                                self.player.exultation_timer = float(
                                    ex_params.get("exultation_duration", 4.5)
                                )
                                self.audio.play_sfx("jce_shatter")
                                self._spawn_bleed_burst_particles(
                                    enemy.hurtbox.centerx, enemy.hurtbox.centery, count=14
                                )
                            else:
                                enemy._bleed_buildup = buildup
                    else:
                        self.bow_particles.spawn_hit_sparks(hit_pos[0], hit_pos[1], arrow.tint_key, count=5)
            self.player_arrows = alive_arrows[-MAX_ACTIVE_ARROWS:]
        self.bow_particles.update(dt)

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
                    if (
                        getattr(enemy, "waiting_for_dialogue", False)
                        or getattr(enemy, "dormant", False)
                        or getattr(enemy, "is_dead", False)
                        or getattr(enemy, "state", "") == "DYING"
                    ):
                        continue
                    if (
                        enemy.alive()
                        and hb.can_hit(enemy)
                        and hb.rect.colliderect(enemy.hurtbox)
                    ):
                        if getattr(enemy, "hit_invuln_timer", 0.0) > 0.0 and getattr(enemy, "stamina", 0) <= 0:
                            continue
                        hb.register_hit(enemy)
                        prev_stamina = getattr(enemy, "stamina", 0)
                        enemy.be_attacked(hb.damage)
                        dodged = (
                            prev_stamina > 0
                            and getattr(enemy, "stamina", 0) < prev_stamina
                        )
                        if not dodged:
                            self.audio.play_sfx("hit")
                            enemy_still_living = enemy.alive() and getattr(enemy, "hp", 1.0) > 0.0 and getattr(enemy, "state", "") != "DYING"
                            k_params = get_karma_params(self.player)
                            if k_params is not None and hb.tag != "yamato_charm_wave" and enemy_still_living:
                                enemy._karma_timer = float(k_params.get("karma_duration", 2.5))
                                enemy._karma_interval = float(k_params.get("karma_tick_interval", 0.5))
                                enemy._karma_damage = float(k_params.get("karma_tick_damage", 2.0))
                                enemy._karma_tick = enemy._karma_interval
                            # LORD'S EXULTATION: accumulate Bleed on enemy & proc crimson burst + +20% DMG buff!
                            ex_params = get_exultation_params(self.player)
                            if ex_params is not None and hb.tag != "yamato_charm_wave" and enemy_still_living:
                                buildup = float(getattr(enemy, "_bleed_buildup", 0.0)) + float(
                                    ex_params.get("bleed_per_hit", 25.0)
                                )
                                thresh = float(ex_params.get("bleed_threshold", 100.0))
                                if buildup >= thresh:
                                    enemy._bleed_buildup = 0.0
                                    e_max_hp = float(
                                        getattr(enemy, "max_hp", getattr(enemy, "max_health", 100.0))
                                    )
                                    raw_burst = round(e_max_hp * float(ex_params.get("bleed_pct_hp", 0.08)))
                                    min_b = float(ex_params.get("bleed_min_damage", 15.0))
                                    max_b = float(ex_params.get("bleed_max_damage", 35.0))
                                    burst_dmg = max(min_b, min(max_b, float(raw_burst)))
                                    if self.debug_mode:
                                        burst_dmg *= 3.0
                                    prev_inv = getattr(enemy, "hit_invuln_timer", 0.0)
                                    if hasattr(enemy, "hit_invuln_timer"):
                                        enemy.hit_invuln_timer = 0.0
                                    enemy.be_attacked(burst_dmg)
                                    if hasattr(enemy, "hit_invuln_timer") and enemy.alive():
                                        enemy.hit_invuln_timer = max(prev_inv, 0.04)
                                    self.player.exultation_timer = float(
                                        ex_params.get("exultation_duration", 4.5)
                                    )
                                    self.audio.play_sfx("jce_shatter")
                                    self._spawn_bleed_burst_particles(
                                        enemy.hurtbox.centerx, enemy.hurtbox.centery, count=14
                                    )
                                else:
                                    enemy._bleed_buildup = buildup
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
                    or self.player.is_flying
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

                    if outcome == "hit":
                        b_amt = float(getattr(hb, "bloodloss_amount", 0.0))
                        if b_amt > 0.0:
                            procced, _ = self.player.add_bloodloss(b_amt, self.difficulty)
                            if procced:
                                self._spawn_bleed_burst_particles(
                                    self.player.hurtbox.centerx, self.player.hurtbox.centery, count=16
                                )
                                self.screen_shake_timer = max(self.screen_shake_timer, 0.28)
                                self.screen_shake_intensity = max(self.screen_shake_intensity, 6.5)

                    if outcome == "parry":
                        focus_x = (
                            self.player.parry_box.centerx * 0.65
                            + attacker.hurtbox.centerx * 0.35
                        )
                        focus_y = self.player.hurtbox.centery
                        self.trigger_bullet_time(focus_x=focus_x, focus_y=focus_y)
                        vfx_owner = getattr(hb, "vfx_owner", None)
                        if vfx_owner is not None and hasattr(vfx_owner, "reflect"):
                            vfx_owner.reflect()
                        elif attacker.alive() and hasattr(attacker, "on_parried"):
                            attacker.on_parried()

    def start_tutorial_rift_cutscene(self):
        """
        Launch Indie Cross Episode 1–inspired Dimensional Cross-Star Rift Swallow Cutscene
        at the end of the Tutorial Level (4-beat pacing, total duration 5.20s).
        """
        if self.rift_cutscene_active:
            return
        self.audio.stop_bgm(fadeout_ms=650)
        self.tutorial_completed = True
        if self.tutorial_manager is not None:
            self.tutorial_state = self.tutorial_manager.export_state()
            self.tutorial_state["tutorial_completed"] = True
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
        self.screen_shake_timer = 1.60
        self.screen_shake_intensity = 2.5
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
                self.screen_shake_timer = max(self.screen_shake_timer, 1.80)
                self.screen_shake_intensity = 5.5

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
                self.screen_shake_timer = max(self.screen_shake_timer, 0.95)
                self.screen_shake_intensity = 11.5

        elif self.rift_cutscene_stage == 3:
            # 3.40s .. 4.30s: Swallowed into core + Red/Black/White Impact Frames & Screen Shatter
            self.player.pos_x = self.rift_pos[0]
            self.player.pos_y = self.rift_pos[1] + 24.0
            self.player.sync_boxes()

            if t >= 4.30:
                # Stage 4: Pitch-black cut with shrinking center cross-star & map switch to main_world.tmx!
                self.rift_cutscene_stage = 4
                self.rift_blackout_alpha = 255
                self.screen_shake_intensity = 7.0
                self.audio.play_sfx("portal_warp")

                spawn_x, spawn_y = VESTIBULE_SPAWN
                target_trigger = MapTrigger(
                    rect=(0, 0, 0, 0),
                    target_map=VESTIBULE_PATH,
                    spawn_pos=(spawn_x, spawn_y),
                )
                change_map(self, target_trigger, GameMap)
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
                self.update_camera(raw_dt)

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

    def _on_mohg_dialogue_finished(self):
        """Advance Mohg from Pre-Battle Dialogue into the MOHG, LORD OF BLOOD Title Card."""
        self.mohg_intro_seen = True
        if self.boss is not None and isinstance(self.boss, Mohg):
            self.boss.on_intro_dialogue_done()

    def _on_sans_dialogue_finished(self):
        """
        Called the instant any hostile Sans dialogue branch finishes:
        start the Sans battle in-place inside 1F Judgement Hall (no map switch),
        launch the 1.40x Intro Cutscene + Title Card (exact-frame BGM), and lock barriers.
        """
        self.sans_encounter_started = True
        self.player.clear_combat_lock_momentum()
        self._transition_dt_guard = True
        self._lock_judgement_left_barrier()
        self._lock_judgement_right_barrier()
        if self.sans_boss is not None and isinstance(self.sans_boss, Sans):
            self.boss = self.sans_boss
            if self.hud is not None:
                self.hud.boss = self.sans_boss
                self.hud.boss_display_hp = float(self.sans_boss.boss_health)
            self.sans_boss.arena_left_x = SANS_ARENA_INNER_LEFT
            self.sans_boss.arena_right_x = SANS_ARENA_RIGHT_X
            self.sans_boss.arena_ceiling_y = float(SANS_ARENA_CEILING_Y)
            self.sans_boss.arena_floor_y = float(SANS_ARENA_FLOOR_Y)
            # Smooth short walk-in if player initiated talk right next to left barrier (zero hard snap!)
            safe_min_x = SANS_ARENA_INNER_LEFT + max(22.0, self.player.collision_rect.width * 0.5 + 4.0)
            if self.player.pos_x < safe_min_x:
                self._sans_walkin_target_x = float(safe_min_x)
            else:
                self._sans_walkin_target_x = None
            self.sans_boss.begin_intro_cutscene()
            self.sans_bgm_pending = False

    # ------------------------------------------------------------------
    # Post-Step Arena Invariant Clamp & Three Endings / Final Battle
    # ------------------------------------------------------------------
    def _apply_boss_screen_shake(self, shake_req):
        """Normalize Boss `pending_screen_shake` (supports both seconds <=1.0 and pixel intensity >1.0)."""
        req = float(shake_req or 0.0)
        if req <= 0.0:
            return
        if req > 1.0:
            dur = min(0.42, 0.14 + req * 0.025)
            intensity = min(12.0, max(4.0, req))
        else:
            dur = min(0.65, req)
            intensity = max(self.screen_shake_intensity, 6.0)
        self.screen_shake_timer = max(self.screen_shake_timer, dur)
        self.screen_shake_intensity = max(self.screen_shake_intensity, intensity)

    def _sync_ambient_bgm(self):
        """Manage M1 (menu_theme), M2 (tutorial_theme), M3 (world_theme) & M4 (basement_theme) without ever overriding Boss BGMs."""
        cur = self.audio.current_bgm
        if self.state == State.MENU:
            if self.menu_fade_active:
                if cur == "menu_theme":
                    self.audio.stop_bgm(fadeout_ms=420)
            else:
                if cur != "menu_theme":
                    self.audio.play_bgm("menu_theme", loops=-1)
            return

        if self.state != State.PLAYING:
            return

        if self.rift_cutscene_active:
            if cur == "tutorial_theme":
                self.audio.stop_bgm(fadeout_ms=650)
            return

        if self.is_tutorial:
            if cur != "tutorial_theme":
                self.audio.play_bgm("tutorial_theme", loops=-1)
            return

        if self.is_main_world():
            sans_active = bool(self.sans_encounter_started and not self.is_sans_resolved())
            if (
                not sans_active
                and not self.dialogue_box.active
                and not self.throne_room.cutscene
                and cur not in ("sans_theme", "vergil_theme", "bgm_mohg", "bgm_rift_enforcer", "bgm_final_battle")
            ):
                if cur != "world_theme":
                    self.audio.play_bgm("world_theme", loops=-1)
            elif sans_active and cur == "world_theme":
                self.audio.stop_bgm(fadeout_ms=450)
            return

        # 地下室（下水道）背景音樂：assets/audio/basement_theme（Crystal Cave - cynicmusic, CC0）
        if self.is_basement():
            if cur not in ("basement_theme", "sans_theme", "vergil_theme", "bgm_mohg", "bgm_rift_enforcer", "bgm_final_battle"):
                self.audio.play_bgm("basement_theme", loops=-1)
            return

        # Leaving main_world / tutorial into Sewer, Vestibule or Boss Arenas -> fade out ambient exploration BGM
        if cur in ("world_theme", "tutorial_theme", "menu_theme", "basement_theme"):
            self.audio.stop_bgm(fadeout_ms=650)
        if cur == "bgm_rift_enforcer" and not self.is_vestibule():
            self.audio.stop_bgm(fadeout_ms=650)

    def _enforce_active_boss_arena_bounds(self):
        """
        Single Last-Word Post-Step Arena Invariant Clamp:
        Runs AFTER all Player physics, Boss teleports, knockback, arrows & world objects
        and BEFORE camera/draw. Guarantees player's collision_rect 4 sides stay 100% inside
        the active boss arena (bypassed ONLY when DEBUG_MODE [G] Fly is active).
        """
        if self.state == State.FINAL_BATTLE:
            if self.player is not None and self.player.alive() and not getattr(self.player, "is_flying", False):
                self._clamp_player_to_box(
                    FINAL_ARENA_LEFT_X,
                    FINAL_ARENA_RIGHT_X,
                    FINAL_ARENA_CEILING_Y,
                    FINAL_ARENA_FLOOR_Y,
                )
            if self.final_mohg_boss is not None and self.final_mohg_boss.alive():
                hw = self.final_mohg_boss.collision_rect.width * 0.5 + 8.0
                self.final_mohg_boss.pos_x = max(
                    FINAL_ARENA_LEFT_X + hw,
                    min(FINAL_ARENA_RIGHT_X - hw, float(self.final_mohg_boss.pos_x)),
                )
                self.final_mohg_boss.pos_y = min(float(FINAL_ARENA_FLOOR_Y), max(float(FINAL_ARENA_CEILING_Y + 40), float(self.final_mohg_boss.pos_y)))
                self.final_mohg_boss.sync_boxes()
            if self.final_sans_ally is not None:
                self.final_sans_ally.pos_x = max(
                    FINAL_ARENA_LEFT_X + 52.0,
                    min(FINAL_ARENA_RIGHT_X - 52.0, float(self.final_sans_ally.pos_x)),
                )
                self.final_sans_ally.pos_y = float(FINAL_ARENA_FLOOR_Y)
                self.final_sans_ally.rect.midbottom = (
                    int(round(self.final_sans_ally.pos_x)),
                    int(round(self.final_sans_ally.pos_y)),
                )
            return

        if self.player is None or not self.player.alive() or getattr(self.player, "is_flying", False):
            return

        if (
            self.is_main_world()
            and self.sans_encounter_started
            and not self.is_sans_resolved()
            and self.sans_boss is not None
            and self.sans_boss.alive()
            and self._sans_walkin_target_x is None
        ):
            self.sans_boss.arena_left_x = SANS_ARENA_INNER_LEFT
            self.sans_boss.arena_right_x = SANS_ARENA_RIGHT_X
            self.sans_boss.arena_ceiling_y = float(SANS_ARENA_CEILING_Y)
            self.sans_boss.arena_floor_y = float(SANS_ARENA_FLOOR_Y)
            self.sans_boss.clamp_player_to_arena()
        elif (
            self.is_sans_arena()
            and not self.boss_defeated.get("sans", False)
            and self.boss is not None
            and isinstance(self.boss, Sans)
            and self.boss.alive()
        ):
            self.boss.clamp_player_to_arena()

    def _clamp_player_to_box(self, left_x, right_x, ceil_y, floor_y):
        p = self.player
        prect = getattr(p, "collision_rect", p.rect)
        half_w = max(14.0, prect.width * 0.5)
        full_h = max(40.0, float(prect.height))
        lo_x = float(left_x) + half_w + 8.0
        hi_x = float(right_x) - half_w - 8.0
        lo_y = float(ceil_y) + full_h + 8.0
        hi_y = float(floor_y)
        changed = False
        nx = max(lo_x, min(hi_x, float(p.pos_x)))
        ny = max(lo_y, min(hi_y, float(p.pos_y)))
        if nx != p.pos_x:
            p.pos_x = nx
            p.velocity_x = 0.0
            p.knockback_vel_x = 0.0
            if getattr(p, "is_dashing", False):
                p.is_dashing = False
                p.dash_timer = 0.0
            changed = True
        if ny != p.pos_y:
            p.pos_y = ny
            if ny == lo_y and p.velocity_y < 0.0:
                p.velocity_y = 0.0
            elif ny == hi_y and p.velocity_y > 0.0:
                p.velocity_y = 0.0
                p.on_ground = True
            changed = True
        if changed:
            p.sync_boxes()

    def _record_ending_unlocked(self, ending_id):
        """Record unlocked ending metadata without overwriting the slot's pre-ending gameplay checkpoint."""
        eid = str(ending_id or "").lower()
        if eid not in VALID_ENDINGS:
            return
        if eid not in self.endings_unlocked:
            self.endings_unlocked.append(eid)
        self.last_ending = eid
        status, existing = save_manager.load_slot(self.active_slot_id)
        if status == save_manager.STATUS_VALID and isinstance(existing, dict):
            w = existing.setdefault("world", {})
            prev_list = w.get("endings_unlocked", [])
            merged = list(prev_list) if isinstance(prev_list, list) else []
            for e in self.endings_unlocked:
                if e not in merged:
                    merged.append(e)
            w["endings_unlocked"] = merged
            w["last_ending"] = eid
            save_manager.save_slot(self.active_slot_id, existing)
            self._refresh_slots_cache()

    def _enter_ending_screen(self, ending_id):
        self.ending_variant = str(ending_id or "normal")
        self.ending_timer = 0.0
        self._clear_active_overlays()
        self.audio.stop_bgm(fadeout_ms=900)
        self.audio.play_sfx("level_clear")
        self._record_ending_unlocked(self.ending_variant)
        self.state = State.ENDING
        print(f"[Ending] Entered '{self.ending_variant}' ending screen (unlocked={self.endings_unlocked}).")

    def _trigger_ending_route(self):
        """Evaluate the Three Endings truth table (independent of mohg_defeated!) and start the cutscene."""
        self._backfill_defeated_boss_charms()
        route = determine_ending_route(
            self.throne_room_unlocked_by,
            getattr(self.player, "owned_charms", ()),
        )
        self._clear_active_overlays()
        self.player.velocity_x = 0.0
        self.player.velocity_y = 0.0
        self.player.holding_move_key = False
        self.player.stop_block()
        self.player.cancel_bow_draw()
        mode = "true_intro" if route == "true" else route
        self.ending_cutscene.start(mode, player=self.player, player_name=self.player_name)
        self.state = State.ENDING_CUTSCENE
        print(
            f"[Ending] Route resolved -> '{route}' "
            f"(unlocked_by={self.throne_room_unlocked_by}, true_soul={'true_soul' in self.player.owned_charms})"
        )

    def _start_final_battle(self):
        """Launch or cleanly retry the True Ending Final Battle (Ascended Mohg + Sans Ally)."""
        self._clear_active_overlays()
        self.final_retry_modal.close()
        self.final_arena_map = FinalArenaMap()
        self.game_map = self.final_arena_map
        self.current_map_path = "final_battle_arena"
        self.is_tutorial = False
        self.player.game_map = self.final_arena_map
        self.player.difficulty_id = self.difficulty
        self._recalculate_player_stats(refill_hp=True, refill_flasks=True)
        self.player.ground_y = float(FINAL_ARENA_FLOOR_Y)
        self.player.disable_fly()
        self.player.reset_state_on_respawn(460.0, float(FINAL_ARENA_FLOOR_Y))
        self.player.flip = False
        self.player.facing_right = True

        self.active_hitboxes.clear()
        self.vfx_group.empty()
        self.player_arrows.clear()
        self.bleed_particles.clear()
        self.karma_particles.clear()
        self.regular_enemies.empty()
        self.checkpoints = []
        self.triggers = []
        self.npcs = []
        self.lifts = []
        self.acid_pits = []
        self.torch_stand = None
        self.blood_altar = None
        self.dark_areas = []
        self.ruins_fx.load((), (), None)
        self.throne_fx.load((), None, ())
        self.cave_fx.reset()
        self.chapel_fx.load((), None)
        self.chapel_screen_fx.reset()
        self.flashlight.set_fade(0.0)

        self.final_sans_ally = SansAlly(start_x=340.0, floor_y=FINAL_ARENA_FLOOR_Y)
        self.final_mohg_boss = spawn_ascended_mohg(
            self.player, self.final_arena_map, difficulty_id=self.difficulty
        )
        self.boss = self.final_mohg_boss
        self.sans_boss = None
        self.vergil_boss = None
        self.final_battle_bgm_started = False
        self.final_battle_victory_triggered = False
        self._rebuild_sprite_groups()
        if self.hud is not None:
            self.hud.reset(self.player, self.boss, is_tutorial=False)
            self.hud.boss_display_hp = float(self.boss.boss_health)
        self.state = State.FINAL_BATTLE
        self._transition_dt_guard = True
        self.update_camera(raw_dt=None)
        print(f"[FinalBattle] Started Ascended Mohg + Sans Ally (difficulty={self.difficulty}, max_hp={self.player.max_hp})")

    def _update_final_battle(self, raw_dt):
        if self.final_retry_modal.active:
            self.final_retry_modal.update(raw_dt)
            self.hud.update(raw_dt)
            return
        if self.inventory_ui.open_flag:
            self.inventory_ui.update(raw_dt)
            self.hud.update(raw_dt)
            return
        if self.minimap.enlarged:
            self.minimap.update(raw_dt)
            self.hud.update(raw_dt)
            return

        self.timed_banners.update(raw_dt, paused=bool(self.dialogue_box.active))
        self.player.god_mode = self.debug_mode

        if self.screen_dim_timer > 0.0:
            self.screen_dim_timer = max(0.0, self.screen_dim_timer - raw_dt)
        if self.screen_shake_timer > 0.0:
            self.screen_shake_timer = max(0.0, self.screen_shake_timer - raw_dt)
        if self.hitstop_timer > 0.0:
            self.hitstop_timer = max(0.0, self.hitstop_timer - raw_dt)
            for vfx in list(self.vfx_group):
                vfx.update(raw_dt * 0.12)
            return

        if self.bullet_time_timer > 0.0:
            self.bullet_time_timer = max(0.0, self.bullet_time_timer - raw_dt)
            self.zoom_scale = PARRY_ZOOM_SCALE
        else:
            if self.time_scale < 1.0:
                self.time_scale = min(1.0, self.time_scale + BULLET_TIME_RECOVERY_SPEED * raw_dt)
            if self.zoom_scale > 1.0:
                self.zoom_scale = max(1.0, self.zoom_scale - PARRY_ZOOM_RECOVERY_SPEED * raw_dt)

        scaled_dt = raw_dt * self.time_scale

        # Update player (locked during dialogue or Boss title card intro -> smooth gravity settle, zero dash burst!)
        if self.dialogue_box.active:
            self.dialogue_box.update(raw_dt)
            self.player.settle_locked_physics(raw_dt, self.game_map.width)
        elif self.is_boss_intro_active():
            self.player.settle_locked_physics(raw_dt, self.game_map.width)
        else:
            if self.player.is_drawing_bow:
                self.player.update_bow_aim(self.screen_to_world(*self.get_virtual_mouse_pos()))
            self.player.update(
                dt=scaled_dt,
                raw_dt=raw_dt,
                active_hitboxes=self.active_hitboxes,
                vfx_group=self.vfx_group,
                map_width=self.game_map.width,
            )

        # Update Ascended Mohg & one-shot BGM
        boss = self.final_mohg_boss
        if boss is not None and boss.alive():
            boss.update(
                dt=scaled_dt,
                active_hitboxes=self.active_hitboxes,
                vfx_group=self.vfx_group,
                map_width=self.game_map.width,
            )
            # Defensive guard: Final Battle NEVER stalls waiting for Sewer Mohg intro dialogue!
            if getattr(boss, "intro_dialogue_requested", False) or (
                getattr(boss, "state", "") == "INTRO" and getattr(boss, "intro_phase", "") == "dialogue"
            ):
                boss.intro_dialogue_requested = False
                boss.on_intro_dialogue_done()

            if getattr(boss, "_bgm_started_this_fight", False):
                self.final_battle_bgm_started = True
            elif (
                not self.final_battle_bgm_started
                and getattr(boss, "state", "") != "DYING"
                and (getattr(boss, "title_card_active", False) or getattr(boss, "state", "") != "INTRO")
            ):
                self.final_battle_bgm_started = True
                boss._bgm_started_this_fight = True
                self._transition_dt_guard = True
                self.audio.play_bgm(getattr(boss, "bgm_track", "bgm_final_battle"), loops=-1)

            shake_req = getattr(boss, "pending_screen_shake", 0.0)
            if shake_req > 0.0:
                self._apply_boss_screen_shake(shake_req)
                boss.pending_screen_shake = 0.0
            death_hs = getattr(boss, "pending_death_hitstop", 0.0)
            if death_hs > 0.0:
                self.hitstop_timer = max(self.hitstop_timer, death_hs)
                boss.pending_death_hitstop = 0.0

            # Prevent mutual-KO soft-lock while Mohg is playing his 2.45s DYING dissolution!
            if getattr(boss, "state", "") == "DYING":
                for hb in list(self.active_hitboxes):
                    if getattr(hb, "owner", "") != "player":
                        hb.destroy()
                for pool in list(getattr(boss, "bloodflame_pools", ())):
                    pool.destroy()
                if self.player.player_hp <= 0:
                    self.player.player_hp = 1

            # NIHIL! pulse — standing inside SansAlly's Cyan Bone Dome reduces damage 70% & blocks bleed!
            pulse = getattr(boss, "pending_nihil_pulse", None)
            if pulse is not None:
                boss.pending_nihil_pulse = None
                if not self.player.is_flying:
                    dmg = int(pulse.get("damage", 12))
                    bleed_amt = float(pulse.get("bleed", 15.0))
                    in_shield = bool(
                        self.final_sans_ally is not None
                        and self.final_sans_ally.is_player_in_shield(self.player)
                    )
                    if in_shield:
                        dmg = max(1, int(round(dmg * 0.30)))
                        bleed_amt = 0.0
                        self.audio.play_sfx("block")
                    elif self.player.is_parrying:
                        dmg = max(1, int(round(dmg * 0.60)))
                        self.audio.play_sfx("perfect_parry")
                    if not self.player.god_mode:
                        self.player.player_hp = max(0, self.player.player_hp - dmg)
                    if bleed_amt > 0.0:
                        self.player.bloodloss_proc_flash = max(self.player.bloodloss_proc_flash, 0.22)
                        self.player.add_bloodloss(bleed_amt, self.difficulty)

            # Burning ground Bloodflame Pools (Fly immune!)
            if not self.player.is_flying and self.player.alive():
                p_rect = getattr(self.player, "collision_rect", self.player.rect)
                in_pool = next(
                    (pool for pool in boss.bloodflame_pools if pool.alive_flag and pool.rect.colliderect(p_rect)),
                    None,
                )
                if in_pool is not None and self.player.bloodflame_tick_timer <= 0.0:
                    self.player.bloodflame_tick_timer = 0.45
                    if not self.player.god_mode:
                        self.player.player_hp = max(0, self.player.player_hp - int(in_pool.base_damage))
                        self.audio.play_sfx("player_hurt")
                    self.player.bloodloss_proc_flash = max(self.player.bloodloss_proc_flash, 0.14)
                    self.player.add_bloodloss(in_pool.bleed_per_tick, self.difficulty)

        # Update Sans Co-Op Ally
        if self.final_sans_ally is not None and not self.dialogue_box.active:
            self.final_sans_ally.update(scaled_dt, self.player, boss, self.active_hitboxes, self.vfx_group)

        # Update VFX, hitboxes, arrows & combat (SansAlly HomingBoneVFX natively uses owner='player')
        if getattr(self.player, "pending_charm_wave", False):
            self.player.pending_charm_wave = False
            self._spawn_player_charm_wave()
        for vfx in list(self.vfx_group):
            vfx.update(scaled_dt)
        for hb in list(self.active_hitboxes):
            hb.update(scaled_dt)
        self._update_karma_dots(scaled_dt)
        self._update_bleed_particles(raw_dt)
        self.resolve_combat_collisions()
        self._update_player_arrows(scaled_dt)

        # Post-Step Arena Invariant Clamp
        self._enforce_active_boss_arena_bounds()
        self.hud.update(raw_dt)
        self.update_camera(raw_dt)

        # Victory Check -> Sans Farewell Dialogue -> True Ending Outro -> TRUE ENDING Screen!
        if (
            not self.final_battle_victory_triggered
            and boss is not None
            and (getattr(boss, "is_dead", False) or not boss.alive())
        ):
            self.final_battle_victory_triggered = True
            self.audio.stop_bgm(fadeout_ms=900)
            self.player.bloodloss = 0.0
            self.player.bloodloss_proc_flash = 0.0
            for pool in list(getattr(boss, "bloodflame_pools", ())):
                pool.destroy()
            if self.hud is not None:
                self.hud.boss = None
            self.timed_banners.push(
                "COVENANT SHATTERED",
                subtitle="THE BLOOD RIFT COLLAPSES",
                style="boss",
                duration=3.5,
                accent_color=(255, 230, 109),
            )

            def _launch_true_outro():
                self.ending_cutscene.start("true_outro", player=self.player, player_name=self.player_name)
                self.state = State.ENDING_CUTSCENE

            self.dialogue_box.start(
                [
                    "* welp, guess that blood pact is officially broken.",
                    f"* take care of that soul, {self.player_name}. see ya around.",
                ],
                on_complete=_launch_true_outro,
                speaker="sans",
                voice="sans_blip",
            )
            return

        # Defeat Check -> Instant Retry Final Battle modal (never triggers if Mohg is already DYING/dead!)
        boss_dying_or_dead = bool(
            boss is not None
            and (getattr(boss, "state", "") == "DYING" or getattr(boss, "is_dead", False) or not boss.alive())
        )
        if (
            self.player.player_hp <= 0
            and not self.debug_mode
            and not self.final_battle_victory_triggered
            and not boss_dying_or_dead
        ):
            self.audio.stop_bgm(fadeout_ms=500)
            self.player.stop_block()
            self.player.cancel_bow_draw()
            self.final_retry_modal.open()

    def _on_sans_spared(self):
        """Pacifist completion (slimes_killed == 0): grant TRUE SOUL, unlock eastern corridor & sewer hole, no battle."""
        self.sans_spared = True
        self.sans_encounter_started = False
        self.level_cleared = True
        self.stage_cleared = True
        self.cleared_stages[self.map_name()] = True
        self._unlock_judgement_left_barrier()
        self._unlock_judgement_right_barrier(play_fx=True)
        # Immediately unlock the 1F sewer hole & stage portals on the pacifist route (without SANS DEFEATED banner!)
        for trig in self.triggers:
            trig.unlocked = True
            trig.unlock_anim_timer = 0.65
        for cp in self.checkpoints:
            if cp.is_boss_victory_cp:
                cp.hidden = False
        self.boss = None
        if self.hud is not None:
            self.hud.boss = None
        newly_granted = self.player.grant_charm("true_soul")
        self.audio.play_sfx("checkpoint_heal")
        self.audio.play_sfx("level_clear")
        if self.sans_boss is not None:
            self.vfx_group.add(HealVFX(self.sans_boss.pos_x, self.sans_boss.pos_y, duration=0.95))
        if newly_granted:
            self.timed_banners.push(
                "CHARM ACQUIRED: TRUE SOUL [B]",
                subtitle="SANS SPARED YOU",
                style="charm",
                duration=4.0,
                accent_color=(255, 230, 109),
            )
        print(f"[Sans Pacifist] Spared! slimes_killed={self.slimes_killed}, granted TRUE SOUL & unlocked corridor.")

    def _trigger_seamless_sans_encounter(self):
        """
        Triggered by pressing [E] near peaceful Sans:
        opens the interactive branching dialogue tree (A是主角_EN.docx) using player_name & slimes_killed.
        """
        self.player.velocity_x = 0.0
        self.player.holding_move_key = False
        self.player.stop_block()
        self.player.cancel_bow_draw()
        if self.sans_boss is None or not isinstance(self.sans_boss, Sans) or not self.sans_boss.alive():
            self._spawn_peaceful_judgement_sans()
        self.sans_boss.start_pre_battle_wait()

        pname = save_manager.normalize_player_name(self.player_name)

        def _start_fight_immediately():
            self.dialogue_box.reset()
            self._on_sans_dialogue_finished()
            return False

        def _check_slime_count():
            return "pacifist" if int(self.slimes_killed) == 0 else "liar"

        nodes = {
            "start": {
                "lines": ["* it's a beautiful day outside ... wait, who are you?"],
                "choices": [
                    {"label": f"i'm {pname}", "next": "r1_name"},
                    {"label": "And who are you?", "next": "r1_who"},
                ],
            },
            "r1_name": {
                "lines": ["* you don't look like you're from this world. how did you get here?"],
                "choices": [
                    {"label": "Please help me get home", "next": "r2_help"},
                    {"label": "I just killed a few slimes, what should I do now?", "next": "r2_kill"},
                ],
            },
            "r1_who": {
                "lines": [
                    "* can't you see my dialogue box? i'm sans. looks like you ended up here by accident. need some help?"
                ],
                "choices": [
                    {"label": "Please help me get home", "next": "r2_help"},
                    {"label": "I just killed a few slimes, what should I do now?", "next": "r2_kill"},
                ],
            },
            "r2_kill": {
                "lines": ['* what do you mean "kill" ?'],
                "highlight_last": True,
                "on_finish": self._on_sans_dialogue_finished,
            },
            "r2_help": {
                "lines": ["* do i look strong to you?"],
                "choices": [
                    {"label": "Yep", "next": "r3_yep"},
                    {"label": "I don't know", "next": "r2_idk"},
                ],
            },
            "r2_idk": {
                "lines": ["* why don't you find out for yourself?"],
                "highlight_last": True,
                "on_finish": self._on_sans_dialogue_finished,
            },
            "r3_yep": {
                "lines": ["* let me think about it. did you kill any slimes on your way here?"],
                "choices": [
                    {"label": "Yes", "on_select": _start_fight_immediately},
                    {"label": "No", "on_select": _check_slime_count},
                ],
            },
            "liar": {
                "lines": ["* you damn liar"],
                "highlight_last": True,
                "on_finish": self._on_sans_dialogue_finished,
            },
            "pacifist": {
                "lines": [
                    "* true, if you'd lied just now, you'd be dead where you stand :)",
                    "* take this",
                ],
                "on_finish": self._on_sans_spared,
            },
        }
        self.dialogue_box.start_tree(nodes, start_id="start", speaker="sans", voice="sans_blip")

    def update(self, raw_dt):
        raw_dt = max(0.0, min(float(raw_dt), 0.05))
        if self._transition_dt_guard:
            self._transition_dt_guard = False
            raw_dt = min(raw_dt, 1.0 / 60.0)
        self._last_dt = raw_dt  # used by draw() (flashlight flicker timing)
        # 1. Update transition animation (Iris Wipe / Respawn Fade)
        was_transitioning = self.transition.is_transitioning
        self.transition.update(raw_dt, on_map_switch=self.handle_map_switch)

        if was_transitioning and not self.transition.is_transitioning:
            self.player.is_teleporting = False
            self.is_transitioning = False

        if self.state in (State.MENU, State.TUTORIAL_PROMPT, State.ENDING):
            self._sync_ambient_bgm()
            self.main_menu.update(raw_dt)
            if self.in_menu_slots:
                self.save_slot_menu.update(raw_dt)
            if self.in_menu_difficulty:
                self.difficulty_menu.update(raw_dt)
            if self.in_menu_name:
                self.name_input_menu.update(raw_dt)
            if self.menu_fade_active:
                self.menu_fade_alpha = min(255.0, self.menu_fade_alpha + (255.0 / 0.42) * raw_dt)
                if self.menu_fade_alpha >= 255.0:
                    self._execute_menu_fade_action()
            return

        if self.state == State.ENDING_CUTSCENE:
            ev = self.ending_cutscene.update(raw_dt, dialogue_box=self.dialogue_box)
            if ev == "ENDING_NORMAL":
                self._enter_ending_screen("normal")
            elif ev == "ENDING_BLOOD_KINGDOM":
                self._enter_ending_screen("blood_kingdom")
            elif ev == "START_FINAL_BATTLE":
                self._start_final_battle()
            elif ev == "ENDING_TRUE":
                self._enter_ending_screen("true")
            return

        if self.state == State.FINAL_BATTLE:
            self._update_final_battle(raw_dt)
            return

        if self.state != State.PLAYING:
            return

        if self.altar_modal.active:
            self.altar_modal.update(raw_dt)
            self.hud.update(raw_dt)
            return

        if self.waygate_modal.active:
            self.waygate_modal.update(raw_dt)
            self.hud.update(raw_dt)
            return

        if self.save_panel_open:
            self.save_slot_menu.update(raw_dt)
            self.hud.update(raw_dt)
            return

        if self.inventory_ui.open_flag:
            self.inventory_ui.update(raw_dt)
            self.hud.update(raw_dt)
            return

        if self.minimap.enlarged:
            self.minimap.update(raw_dt)
            self.hud.update(raw_dt)
            return

        if self.throne_room.cutscene:
            self._update_throne_door_cutscene(raw_dt)
            return

        if self.charm_acquire_timer > 0.0:
            self.charm_acquire_timer = max(0.0, self.charm_acquire_timer - raw_dt)

        self.play_time_seconds += raw_dt
        self._sync_ambient_bgm()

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

        # Shop open: freeze the whole game world, only the shop & HUD keep updating
        if self.shop.active:
            self.shop.update(raw_dt)
            self.hud.update(raw_dt)
            return

        # Advance unified timed defeat & charm banners (pauses automatically during menus/dialogue/modals)
        self.timed_banners.update(raw_dt, paused=bool(self.dialogue_box.active))

        self.player.god_mode = self.debug_mode

        if self.transition_cooldown > 0.0:
            self.transition_cooldown = max(0.0, self.transition_cooldown - raw_dt)

        # 2. Update screen dimming, screen shake & portal unlock banner timers
        if self.screen_dim_timer > 0.0:
            self.screen_dim_timer = max(0.0, self.screen_dim_timer - raw_dt)
        if self.screen_shake_timer > 0.0:
            self.screen_shake_timer = max(0.0, self.screen_shake_timer - raw_dt)
        if self.portal_unlock_banner_timer > 0.0:
            self.portal_unlock_banner_timer = max(
                0.0, self.portal_unlock_banner_timer - raw_dt
            )

        # 3. Hitstop freeze frame on Perfect Parry
        if self.hitstop_timer > 0.0:
            self.hitstop_timer = max(0.0, self.hitstop_timer - raw_dt)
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

        # 5. Update Lifts & Player (lock player controls during Boss INTRO cutscene or Pre-Boss Dialogue)
        self._update_lifts(scaled_dt)
        if self.dialogue_box.active:
            self.dialogue_box.update(raw_dt)
            self.player.settle_locked_physics(raw_dt, self.game_map.width)
        elif self.is_boss_intro_active() or (self.blood_altar is not None and self.blood_altar.ritual_active):
            self.player.settle_locked_physics(raw_dt, self.game_map.width)
            if self._sans_walkin_target_x is not None:
                dx_rem = self._sans_walkin_target_x - self.player.pos_x
                step = min(abs(dx_rem), 150.0 * raw_dt)
                if abs(dx_rem) <= 1.0:
                    self.player.pos_x = self._sans_walkin_target_x
                    self._sans_walkin_target_x = None
                else:
                    self.player.pos_x += step if dx_rem > 0 else -step
                self.player.sync_boxes()
        else:
            self._sans_walkin_target_x = None
            if self.player.is_drawing_bow:
                self.player.update_bow_aim(self.screen_to_world(*self.get_virtual_mouse_pos()))
            self.player.update(
                dt=scaled_dt,
                raw_dt=raw_dt,
                active_hitboxes=self.active_hitboxes,
                vfx_group=self.vfx_group,
                map_width=self.game_map.width,
            )

        # 6. Update Checkpoints, Torch Stand, Blood Altar, Acid Pits & Portals interaction zones
        self.update_checkpoints_and_portals(raw_dt)
        self.throne_room.update(raw_dt)
        self.minimap.update(raw_dt)
        self.flashlight.update_fade(self.is_basement(), raw_dt)
        if self.ruins_fx.active:
            shake_amt = self.screen_shake_intensity if self.screen_shake_timer > 0.0 else 0.0
            self.ruins_fx.update(
                scaled_dt,
                self.camera_x,
                self.camera_y,
                WIDTH,
                HEIGHT,
                player=self.player,
                shake=shake_amt,
            )
        if self.throne_fx.active:
            def _storm_shake(intensity, duration):
                self.screen_shake_intensity = max(self.screen_shake_intensity, float(intensity))
                self.screen_shake_timer = max(self.screen_shake_timer, float(duration))

            self.throne_fx.update(
                scaled_dt,
                self.camera_x,
                self.camera_y,
                WIDTH,
                HEIGHT,
                player=self.player,
                on_shake=_storm_shake,
            )
        if self.is_basement():
            self.cave_fx.update(raw_dt, self.camera_x, self.camera_y, WIDTH, HEIGHT)
        if self.chapel_fx.active:
            self.chapel_screen_fx.update(raw_dt)
            self.chapel_fx.update(
                scaled_dt,
                self.boss,
                [ChapelReward(drop) for drop in self.charm_drops],
                fx=self.chapel_screen_fx,
                player=self.player,
            )
        if self.torch_stand is not None:
            self.torch_stand.update(raw_dt, self.player)
        if self.blood_altar is not None:
            self.blood_altar.update(
                raw_dt,
                self.player,
                bool(self.boss_defeated.get("mohg", False)),
                self.throne_key_state,
            )

        if self.acid_pits:
            prect = getattr(self.player, "collision_rect", self.player.rect)
            phurt = getattr(self.player, "hurtbox", prect)
            touched_pit = None
            for pit in self.acid_pits:
                pit.update(scaled_dt)
                if not self.player.is_flying and (
                    pit.rect.colliderect(prect) or pit.rect.colliderect(phurt)
                ):
                    touched_pit = pit
            if touched_pit is not None:
                self.player.in_acid = True
                if self.player.acid_tick_timer <= 0.0:
                    self.player.acid_tick_timer = touched_pit.tick_interval
                    self.player.acid_flash_timer = 0.16
                    touched_pit.spawn_splash(self.player.pos_x, touched_pit.rect.top)
                    acid_dmg = scale_damage(touched_pit.base_damage, self.difficulty)
                    if not self.player.god_mode:
                        self.player.player_hp = max(0, self.player.player_hp - acid_dmg)
                        self.audio.play_sfx(
                            "player_death" if self.player.player_hp <= 0 else "player_hurt"
                        )
                    else:
                        print(f"[DEBUG GOD MODE] Acid Pit tick prevented {acid_dmg} DMG.")
            else:
                self.player.in_acid = False
        else:
            self.player.in_acid = False

        # 6b. Automatic Collision Portal triggers (sewer 'hole' requires explicit S + SPACE)
        if (
            not self.isTransitioning
            and self.transition_cooldown <= 0.0
            and not self.dialogue_box.active
            and not self.is_boss_intro_active()
            and not self.rift_cutscene_active
        ):
            col_portal = find_collision_portal(
                self.player, self.triggers, self.boss
            )
            if col_portal is not None and self.begin_map_transition(col_portal):
                return

        # 7. Update Bosses (1F Sans, 4F Throne Room Vergil, Vestibule Rift Enforcer), Regular Enemies & Tutorial
        updated_bosses = set()
        for b in (self.boss, self.sans_boss, self.vergil_boss):
            if b is not None and b.alive() and id(b) not in updated_bosses:
                updated_bosses.add(id(b))
                b.update(
                    dt=scaled_dt,
                    active_hitboxes=self.active_hitboxes,
                    vfx_group=self.vfx_group,
                    map_width=self.game_map.width,
                )
                shake_req = getattr(b, "pending_screen_shake", 0.0)
                if shake_req > 0.0:
                    self._apply_boss_screen_shake(shake_req)
                    b.pending_screen_shake = 0.0
                death_hs = getattr(b, "pending_death_hitstop", 0.0)
                if death_hs > 0.0:
                    self.hitstop_timer = max(self.hitstop_timer, death_hs)
                    b.pending_death_hitstop = 0.0

        for mob in list(self.regular_enemies):
            if mob.alive():
                mob.update(
                    dt=scaled_dt,
                    vfx_group=self.vfx_group,
                    map_width=self.game_map.width,
                    raw_dt=raw_dt,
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

        # Sanctum Vestibule Connector Stage: trigger line lock & arena clamping
        if self.is_vestibule() and not self.miniboss_defeated:
            if (
                not self.miniboss_encounter_started
                and not self.player.is_flying
                and self.player.pos_x >= VESTIBULE_TRIGGER_X
            ):
                self.miniboss_encounter_started = True
                self.player.clear_combat_lock_momentum()
                self._transition_dt_guard = True
                self._lock_vestibule_left_barrier()
                self._lock_vestibule_right_barrier()
                if self.boss is not None and hasattr(self.boss, "activate_encounter"):
                    self.boss.activate_encounter()
            if self.miniboss_encounter_started and not self.player.is_flying:
                clamped_px = max(
                    VESTIBULE_ARENA_INNER_LEFT + 20.0,
                    min(VESTIBULE_ARENA_RIGHT_X - 20.0, float(self.player.pos_x)),
                )
                if clamped_px != self.player.pos_x:
                    self.player.pos_x = clamped_px
                    self.player.sync_boxes()

        # Seamless Main World Progression: Outpost Cleared & 1F Sans (Vergil lives inside the 4F Rift Portal!)
        if self.is_main_world():
            if not self.outpost_cleared and self._outpost_alive_count() == 0:
                self.outpost_cleared = True
            if (
                self.sans_encounter_started
                and not self.is_sans_resolved()
                and self.sans_boss is not None
                and self.sans_boss.alive()
                and self._sans_walkin_target_x is None
            ):
                self.sans_boss.clamp_player_to_arena()

        # Standalone Vergil Dimensional Rift Arena (entered via portal inside 4F Throne Room)
        if self.is_vergil_arena():
            if (
                not self.boss_defeated.get("vergil", False)
                and self.vergil_boss is not None
            ):
                if (
                    not self.vergil_encounter_started
                    and not self.player.is_flying
                    and self.player.pos_x >= VERGIL_ARENA_TRIGGER_X
                ):
                    self.vergil_encounter_started = True
                    self.player.clear_combat_lock_momentum()
                    self._transition_dt_guard = True
                    self.portal_unlock_banner_timer = 0.0
                    self.boss = self.vergil_boss
                    if self.hud is not None:
                        self.hud.boss = self.vergil_boss
                        self.hud.boss_display_hp = float(self.vergil_boss.boss_health)
                    self._lock_vergil_left_barrier()
                    for trig in self.triggers:
                        if getattr(trig, "portal_style", "") == "vergil_return":
                            trig.unlocked = False
                    self.vergil_boss.begin_intro_cutscene()

                # One-shot BGM safety guard (e.g. if intro was skipped or jumped directly to active combat)
                if (
                    self.vergil_encounter_started
                    and not getattr(self.vergil_boss, "_bgm_started_this_fight", False)
                    and getattr(self.vergil_boss, "state", "") not in ("INTRO", "DYING")
                ):
                    self.vergil_boss._bgm_started_this_fight = True
                    self._transition_dt_guard = True
                    self.audio.play_bgm("vergil_theme", volume=0.40, loops=-1)

                if self.vergil_encounter_started and not self.player.is_flying:
                    clamped_vx = max(
                        VERGIL_ARENA_LEFT_X + 20.0,
                        min(VERGIL_ARENA_RIGHT_X - 20.0, float(self.player.pos_x)),
                    )
                    if clamped_vx != self.player.pos_x:
                        self.player.pos_x = clamped_vx
                        self.player.sync_boxes()

        # Hidden Sewer Boss Arena: Mohg, Lord of Blood (Trigger -> Barrier -> NIHIL! -> Bloodflame Pools -> Defeat!)
        if self.is_mohg_arena():
            if (
                not self.boss_defeated.get("mohg", False)
                and self.boss is not None
                and isinstance(self.boss, Mohg)
            ):
                if (
                    not self.mohg_encounter_started
                    and not self.player.is_flying
                    and self.player.pos_x >= MOHG_TRIGGER_X
                ):
                    self.mohg_encounter_started = True
                    self.player.clear_combat_lock_momentum()
                    self._transition_dt_guard = True
                    self._lock_mohg_left_barrier()
                    for trig in self.triggers:
                        if getattr(trig, "portal_style", "") == "waygate_return":
                            trig.unlocked = False
                    self.boss.begin_intro_cutscene(quick_retry=self.mohg_intro_seen)
                    if self.hud is not None:
                        self.hud.boss = self.boss
                        self.hud.boss_display_hp = float(self.boss.boss_health)

                if (
                    self.mohg_encounter_started
                    and getattr(self.boss, "intro_dialogue_requested", False)
                    and not self.dialogue_box.active
                ):
                    self.boss.intro_dialogue_requested = False
                    self.dialogue_box.start(
                        MOHG_INTRO_LINES,
                        on_complete=self._on_mohg_dialogue_finished,
                        speaker="MOHG, LORD OF BLOOD",
                        voice="sans_blip",
                        highlight_last=True,
                        theme="mohg",
                        skippable=self.mohg_intro_seen,
                    )

                if self.mohg_encounter_started:
                    # Mohg.on_intro_dialogue_done() & skip_intro_to_fight() trigger bgm_mohg one-shot
                    # on the exact Title Card reveal frame; sync mirror flag with a safe fallback guard.
                    if getattr(self.boss, "_bgm_started_this_fight", False):
                        self.mohg_bgm_started = True
                    elif (
                        not self.mohg_bgm_started
                        and not self.boss_defeated.get("mohg", False)
                        and getattr(self.boss, "state", "") != "DYING"
                        and (
                            getattr(self.boss, "title_card_active", False)
                            or getattr(self.boss, "state", "") != "INTRO"
                        )
                    ):
                        self.mohg_bgm_started = True
                        self.boss._bgm_started_this_fight = True
                        self.audio.play_bgm("bgm_mohg", loops=-1)
                    if (
                        getattr(self.boss, "state", "") == "DYING"
                        and not getattr(self.boss, "_demigod_banner_pushed", False)
                    ):
                        self.boss._demigod_banner_pushed = True
                        self.audio.stop_bgm(fadeout_ms=900)
                        self.timed_banners.push(
                            "DEMIGOD FELLED",
                            style="demigod",
                            duration=4.0,
                        )
                    if not self.player.is_flying:
                        clamped_mx = max(
                            MOHG_ARENA_LEFT_X + 20.0,
                            min(MOHG_ARENA_RIGHT_X - 20.0, float(self.player.pos_x)),
                        )
                        if clamped_mx != self.player.pos_x:
                            self.player.pos_x = clamped_mx
                            self.player.sync_boxes()

                    # Consume mandatory NIHIL! chant pulse (reduced 40% if player times Perfect Parry!)
                    pulse = getattr(self.boss, "pending_nihil_pulse", None)
                    if pulse is not None:
                        self.boss.pending_nihil_pulse = None
                        if not self.player.is_flying:
                            dmg = int(pulse.get("damage", 12))
                            if self.player.is_parrying:
                                dmg = max(1, int(round(dmg * 0.60)))
                                self.audio.play_sfx("perfect_parry")
                            if not self.player.god_mode:
                                self.player.player_hp = max(0, self.player.player_hp - dmg)
                            self.player.bloodloss_proc_flash = max(self.player.bloodloss_proc_flash, 0.25)
                            procced, _ = self.player.add_bloodloss(
                                float(pulse.get("bleed", 15.0)), self.difficulty
                            )
                            self._spawn_bleed_burst_particles(
                                self.player.hurtbox.centerx,
                                self.player.hurtbox.centery,
                                count=14 if procced else 8,
                            )

                    # Tick burning ground Bloodflame Pools (independent 0.45s timer; Fly immune!)
                    if not self.player.is_flying and self.player.alive():
                        p_rect = getattr(self.player, "collision_rect", self.player.rect)
                        in_pool = None
                        for pool in self.boss.bloodflame_pools:
                            if pool.alive_flag and pool.rect.colliderect(p_rect):
                                in_pool = pool
                                break
                        if in_pool is not None and self.player.bloodflame_tick_timer <= 0.0:
                            self.player.bloodflame_tick_timer = 0.45
                            if not self.player.god_mode:
                                self.player.player_hp = max(0, self.player.player_hp - int(in_pool.base_damage))
                                self.audio.play_sfx("player_hurt")
                            self.player.bloodloss_proc_flash = max(self.player.bloodloss_proc_flash, 0.14)
                            procced, _ = self.player.add_bloodloss(in_pool.bleed_per_tick, self.difficulty)
                            if procced:
                                self._spawn_bleed_burst_particles(
                                    self.player.hurtbox.centerx, self.player.hurtbox.centery, count=14
                                )

        # Check Stage Clear Condition -> Persist boss_defeated & level_cleared, Unlock Portals, Spawn Victory CP & Drop Boss Charm!
        if not self.stage_cleared and self.check_stage_clear_condition():
            self.stage_cleared = True
            self.level_cleared = True
            self.cleared_stages[self.map_name()] = True
            dropped_charm = False
            drop_x = self.boss.pos_x if self.boss is not None else self.player.pos_x
            drop_y = self.boss.pos_y if self.boss is not None else self.player.pos_y
            if self.is_vestibule():
                if not self.miniboss_defeated:
                    self.timed_banners.push(
                        "RIFT ENFORCER DEFEATED",
                        subtitle="SEAL BROKEN",
                        style="boss",
                        duration=4.0,
                        accent_color=(0, 216, 255),
                    )
                self.miniboss_defeated = True
                if self.audio.current_bgm == "bgm_rift_enforcer":
                    self.audio.stop_bgm(fadeout_ms=900)
                self._unlock_vestibule_left_barrier()
                self._unlock_vestibule_right_barrier(play_fx=True)
                on_miniboss_defeated(self, self.boss)
                if self.throne_key_state == "none":
                    self.spawn_key_drop("unknown", (drop_x, drop_y))
            elif self.is_sans_arena() or (self.is_main_world() and self.sans_encounter_started):
                if not self.boss_defeated.get("sans", False):
                    self.timed_banners.push(
                        "SANS DEFEATED",
                        subtitle="ASCEND TO THE 4F THRONE ROOM",
                        style="boss",
                        duration=4.0,
                        accent_color=(120, 240, 255),
                    )
                self.boss_defeated["sans"] = True
                self._unlock_judgement_left_barrier()
                self._unlock_judgement_right_barrier(play_fx=self.is_main_world())
                s_x = self.sans_boss.pos_x if self.sans_boss is not None else drop_x
                s_y = self.sans_boss.pos_y if self.sans_boss is not None else drop_y
                if self.spawn_charm_drop(BOSS_CHARM_REWARDS["sans"], (s_x, s_y)) is not None:
                    dropped_charm = True
                if self.is_main_world() and self.vergil_boss is not None and self.vergil_boss.alive():
                    self.boss = self.vergil_boss
                    if self.hud is not None:
                        self.hud.boss = self.vergil_boss
                        self.hud.boss_display_hp = float(self.vergil_boss.boss_health)
            elif self.is_mohg_arena():
                if not self.boss_defeated.get("mohg", False) and not getattr(self.boss, "_demigod_banner_pushed", False):
                    self.timed_banners.push("DEMIGOD FELLED", style="demigod", duration=4.0)
                self.boss_defeated["mohg"] = True
                self._unlock_mohg_left_barrier(play_fx=True)
                self.audio.stop_bgm(fadeout_ms=900)
                self.player.bloodloss = 0.0
                self.player.bloodloss_proc_flash = 0.0
                if self.boss is not None and hasattr(self.boss, "bloodflame_pools"):
                    for pool in list(self.boss.bloodflame_pools):
                        pool.destroy()
                    self.boss.bloodflame_pools.clear()
                if self.hud is not None:
                    self.hud.boss = None
                if self.spawn_charm_drop(BOSS_CHARM_REWARDS["mohg"], (drop_x, drop_y)) is not None:
                    dropped_charm = True
                print("[Mohg Arena] MOHG, LORD OF BLOOD Defeated! Return Waygate unlocked & LORD'S EXULTATION dropped.")
            elif self.is_vergil_arena():
                if not self.boss_defeated.get("vergil", False):
                    self.timed_banners.push(
                        "VERGIL DEFEATED",
                        subtitle="DIMENSIONAL RIFT CLEARED",
                        style="boss",
                        duration=4.0,
                        accent_color=(140, 215, 255),
                    )
                self.boss_defeated["vergil"] = True
                self._unlock_vergil_left_barrier(play_fx=True)
                self.audio.stop_bgm(fadeout_ms=1100)
                if self.hud is not None:
                    self.hud.boss = None
                if self.spawn_charm_drop(BOSS_CHARM_REWARDS["vergil"], (drop_x, VERGIL_ARENA_FLOOR_Y)) is not None:
                    dropped_charm = True
                print("[Vergil Arena] VERGIL Defeated! Return Rift unlocked & YAMATO SHARD dropped.")
            unlocked_any = False
            for trigger in self.triggers:
                if trigger.unlock(vfx_group=self.vfx_group):
                    unlocked_any = True
            if (
                (self.is_boss_arena() and not self.is_mohg_arena() and not self.is_vergil_arena())
                or (self.is_main_world() and self.boss_defeated.get("sans", False))
            ):
                self.spawn_boss_victory_checkpoint()
                self.audio.stop_bgm(fadeout_ms=1100)
            if unlocked_any:
                self.audio.play_sfx("level_clear")
                print(f"[Stage Clear] '{self.map_name()}' Cleared! Portal Unlocked.")

        # 8. Spawn pending Yamato Shard wave, update VFX/Hitboxes/Drops/Coins & KARMA DoTs
        if getattr(self.player, "pending_charm_wave", False):
            self.player.pending_charm_wave = False
            self._spawn_player_charm_wave()
        for vfx in list(self.vfx_group):
            vfx.update(scaled_dt)
        for hb in list(self.active_hitboxes):
            hb.update(scaled_dt)
        for drop in list(self.charm_drops):
            drop.update(raw_dt)
        self._try_collect_charm_drops(force_nearby=False)
        for kdrop in list(self.key_drops):
            kdrop.update(raw_dt)
        self._try_collect_key_drops(force_nearby=False)
        self._update_karma_dots(scaled_dt)
        self._update_bleed_particles(raw_dt)
        update_coins(self.coins_group, scaled_dt, self.player, self.vfx_group)

        # 9. Resolve combat collisions, swept player arrows & curated world traps/crystals
        self.resolve_combat_collisions()
        self._update_player_arrows(scaled_dt)
        self.world_objects.update(scaled_dt, raw_dt, self)

        # 9.5 Single Last-Word Post-Step Arena Invariant Clamp (guarantees 0 out-of-bounds frames!)
        self._enforce_active_boss_arena_bounds()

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
            elif self.in_menu_name:
                self.main_menu.draw_void_background(self.screen)
                self.name_input_menu.draw(self.screen)
            elif self.in_menu_difficulty:
                self.main_menu.draw_void_background(self.screen)
                self.difficulty_menu.draw(self.screen)
            elif self.in_menu_slots:
                self.main_menu.draw_void_background(self.screen)
                self.save_slot_menu.draw(self.screen, self._slots_cache, overlay_only=False)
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
            shake_dx = 0
            shake_dy = 0
            if self.screen_shake_timer > 0.0:
                mag = int(round(self.screen_shake_intensity * min(1.0, self.screen_shake_timer * 2.5)))
                if mag > 0:
                    shake_dx = random.randint(-mag, mag)
                    shake_dy = random.randint(-mag, mag)

            if self.is_sans_arena():
                self.world_surface.blit(self.sans_background, (shake_dx, shake_dy))
            elif self.is_vestibule():
                self.world_surface.blit(self.vestibule_background, (shake_dx, shake_dy))
            elif self.is_main_world():
                # 4-floor main_world.tmx supplies its own per-floor imagelayers (1f/2f/3f/4f); dark stone base prevents gaps
                self.world_surface.fill((12, 10, 16))
            else:
                self.world_surface.blit(self.background, (shake_dx, shake_dy))
            self.game_map.draw(
                self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy
            )

            # 1. Draw Guided Tutorial world elements (gates, spikes, signposts, dummy/guardian UI)
            if self.tutorial_manager is not None:
                self.tutorial_manager.draw_world_elements(
                    self.world_surface, self.camera_x, self.camera_y
                )

            # 1b. Draw Judgement Hall, 4F Throne Room Masonry Wall & Double Doors, Vestibule & Vergil barriers
            if self.is_main_world():
                self._draw_energy_barrier(self.world_surface, self.judgement_hall_lock_rect)
                self._draw_energy_barrier(self.world_surface, self.judgement_hall_right_lock_rect)
                self.throne_room.draw_wall_and_door(
                    self.world_surface,
                    self.camera_x,
                    self.camera_y,
                    key_state=self.throne_key_state,
                )
            elif self.is_vestibule():
                self._draw_energy_barrier(self.world_surface, self.vestibule_left_lock_rect)
                self._draw_energy_barrier(self.world_surface, self.vestibule_right_lock_rect)
            elif self.is_vergil_arena():
                self._draw_energy_barrier(self.world_surface, self.vergil_left_lock_rect)

            # 1c. Mohg Arena Central Blood Altar (rendered behind characters on the temple floor)
            if self.blood_altar is not None:
                self.blood_altar.draw(
                    self.world_surface,
                    self.camera_x,
                    self.camera_y,
                    self.font_prompt,
                    bool(self.boss_defeated.get("mohg", False)),
                    self.throne_key_state,
                )

            # 2. Draw Checkpoints, Torch Stand & Portals (with floating '[E]' prompts)
            for cp in self.checkpoints:
                cp.draw(
                    self.world_surface,
                    self.camera_x,
                    self.camera_y,
                    self.font_prompt,
                    is_active=(cp is self.active_checkpoint),
                    show_prompt=False,
                )
            if self.torch_stand is not None:
                self.torch_stand.draw(
                    self.world_surface,
                    self.camera_x,
                    self.camera_y,
                    self.font_prompt,
                    self.player,
                )
            show_npc_prompt = (
                not self.dialogue_box.active
                and not self.shop.active
                and not self.waygate_modal.active
                and not self.altar_modal.active
                and self._can_talk_to_npcs()
            )
            for npc in self.npcs:
                npc.draw(
                    self.world_surface,
                    self.camera_x,
                    self.camera_y,
                    self.font_prompt,
                    show_prompt=False,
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

            # 3. Perfect Parry background dimming layer
            if self.screen_dim_timer > 0.0 or self.time_scale < 0.95:
                dim_ratio = max(0.0, min(1.0, self.screen_dim_timer / 0.35))
                dim_alpha = (
                    int(130 * dim_ratio)
                    if self.hitstop_timer > 0.0
                    else int(95 * dim_ratio)
                )
                self.parry_dim_overlay.fill((10, 16, 36, max(25, min(255, dim_alpha))))
                self.world_surface.blit(self.parry_dim_overlay, (0, 0))

            # 3a. 教堂：Boss 大招蓄力時壓暗背景（在角色之下）
            if self.chapel_fx.active:
                self.chapel_screen_fx.draw_dim(self.world_surface)

            # 3b. Layer 1 Background Distortion VFX (behind characters, e.g. Vergil Judgement Cut End)
            for vfx in self.vfx_group:
                if hasattr(vfx, "draw_background_layer"):
                    vfx.draw_background_layer(
                        self.world_surface, self.camera_x, self.camera_y
                    )

            # 4. Draw Player & Boss extras (flame aura, afterimages, Sans dodge afterimages, Vergil aura)
            if self.player.alive():
                self.player.draw_extras(
                    self.world_surface, self.camera_x, self.camera_y
                )
            drawn_boss_extras = set()
            for b in (self.boss, self.sans_boss, self.vergil_boss):
                if b is not None and b.alive() and id(b) not in drawn_boss_extras and hasattr(b, "draw_extras"):
                    drawn_boss_extras.add(id(b))
                    b.draw_extras(self.world_surface, self.camera_x, self.camera_y)

            # 4b. Curated World Objects (traps, crystals, chests, torches, bounce pads, light bridges, breakables)
            self.world_objects.draw_world(
                self.world_surface, self.camera_x, self.camera_y, self.font_prompt
            )

            # 5. Draw all active sprites (Player, Boss, Slimers, Tutorial Targets)
            for sprite in self.all_sprites:
                if sprite.alive():
                    self.world_surface.blit(
                        sprite.image,
                        sprite.rect.move(-self.camera_x, -self.camera_y),
                    )
            # 5a. Player Bow (when drawing / recoiling), flying swept arrows & arrow impact particles
            draw_player_bow_in_world(self.world_surface, self.player, self.camera_x, self.camera_y)
            for arrow in self.player_arrows:
                arrow.draw(self.world_surface, self.camera_x, self.camera_y)
            self.bow_particles.draw(self.world_surface, self.camera_x, self.camera_y)
            for pit in self.acid_pits:
                pit.draw(self.world_surface, self.camera_x, self.camera_y)
            for mob in self.regular_enemies:
                if mob.alive() and hasattr(mob, "draw_hp_bar"):
                    mob.draw_hp_bar(self.world_surface, self.camera_x, self.camera_y)
            for coin in self.coins_group:
                coin.draw(self.world_surface, self.camera_x, self.camera_y)
            for drop in self.charm_drops:
                drop.draw(self.world_surface, self.camera_x, self.camera_y)
            for kdrop in self.key_drops:
                kdrop.draw(self.world_surface, self.camera_x, self.camera_y)
            for px, py, _, _, life in self.karma_particles:
                alpha = max(0, min(255, int(255 * (life / 0.45))))
                ps = pygame.Surface((4, 4), pygame.SRCALPHA)
                ps.fill((175, 95, 255, alpha))
                self.world_surface.blit(ps, (int(px - self.camera_x), int(py - self.camera_y)))
            for px, py, _, _, life, col in self.bleed_particles:
                sz = 4 if life > 0.20 else 3
                pygame.draw.rect(
                    self.world_surface, col, (int(px - self.camera_x), int(py - self.camera_y), sz, sz)
                )
            if self.boss is not None and hasattr(self.boss, "draw_world_effects"):
                self.boss.draw_world_effects(self.world_surface, self.camera_x, self.camera_y)
            self._draw_crimson_barrier(self.world_surface, self.mohg_left_lock_rect)

            # 5b. Floating '[E]' prompt above peaceful Sans before battle starts
            if (
                self.is_main_world()
                and not self.sans_encounter_started
                and not self.sans_spared
                and not self.dialogue_box.active
                and self.sans_boss is not None
                and isinstance(self.sans_boss, Sans)
                and self.sans_boss.can_talk(self.player)
            ):
                draw_floating_prompt_box(
                    self.world_surface,
                    self.sans_boss.pos_x,
                    self.sans_boss.hurtbox.top - 22,
                    self.camera_x,
                    self.camera_y,
                    "[E]",
                    self.font_prompt,
                )

            # 6. Draw all VFX (Midground Slashes, Heal particles, Portal particles, Pixel Ink-Splash Parry)
            for vfx in self.vfx_group:
                vfx.draw(self.world_surface, self.camera_x, self.camera_y)

            # 6a. Multi-floor Castle Atmosphere (main_world.tmx ONLY — strictly BELOW Throne Room shadow, [E] prompts & HUD!)
            if self.is_main_world():
                # 6a1. 2F Library localized twilight shadow + lit wall torch warm glow cutouts
                if self.dark_areas:
                    rects_2f = [r for r, _ in self.dark_areas]
                    for torch in self.world_objects.torches:
                        if torch.lit and any(torch.rect.colliderect(r) for r in rects_2f):
                            self.dark_overlay.add_glow(
                                torch.rect.centerx - self.camera_x,
                                torch.rect.centery - self.camera_y,
                                torch.radius,
                                DARK_AREA_TORCH_GLOW,
                            )
                    for cp in self.checkpoints:
                        if not cp.hidden and any(cp.rect.colliderect(r) for r in rects_2f):
                            self.dark_overlay.add_light(
                                cp.rect.centerx - self.camera_x,
                                cp.rect.centery - self.camera_y,
                                radius=75,
                            )
                    for npc in self.npcs:
                        nrect = getattr(npc, "rect", None)
                        if nrect is not None and any(nrect.colliderect(r) for r in rects_2f):
                            self.dark_overlay.add_light(
                                nrect.centerx - self.camera_x,
                                nrect.centery - self.camera_y,
                                radius=75,
                            )
                    self.dark_overlay.draw(
                        self.world_surface,
                        self.dark_areas,
                        self.player,
                        self.camera_x,
                        self.camera_y,
                        dt=getattr(self, "_last_dt", 1 / 60),
                    )
                    for mob in self.regular_enemies:
                        if mob.alive() and hasattr(mob, "draw_glow"):
                            mob.draw_glow(self.world_surface, self.camera_x, self.camera_y)

                # 6a2. 3F Ruins cold mist, cold blue tint, plaster debris & water drips
                if self.ruins_fx.active:
                    self.ruins_fx.draw(self.world_surface, self.camera_x, self.camera_y)

                # 6a3. 4F Throne Hall progressive crimson-violet tint, embers, storm, chandelier/king glow & vignette
                if self.throne_fx.active:
                    self.throne_fx.draw(
                        self.world_surface,
                        self.camera_x,
                        self.camera_y,
                        player=self.player,
                        triggers=self.triggers,
                        npcs=self.npcs,
                        rockfalls=self.world_objects.rockfalls,
                        throne_room_sealed=self.throne_room.sealed,
                    )

            # 6b. 4F Throne Room Chamber Shadow (drawn AFTER 4F ambience, BEFORE locked door prompt)
            if self.is_main_world() and self.throne_room.active:
                self.throne_room.draw_shadow(self.world_surface, self.camera_x, self.camera_y)

            # 6c. Floating '[E] LOCKED' / '[E] UNLOCK' prompt at 4F Throne Room Gate (ALWAYS above room shadow!)
            if (
                self.is_main_world()
                and self.throne_door_lock_rect is not None
                and not self.throne_room_unlocked
                and not self.dialogue_box.active
                and not self.throne_room.cutscene
                and self.player.collision_rect.colliderect(self.throne_door_interact_rect)
            ):
                gate_label = (
                    "[E] UNLOCK"
                    if self.throne_key_state in ("throne_key", "flesh_key")
                    else "[E] LOCKED"
                )
                draw_floating_prompt_box(
                    self.world_surface,
                    self.throne_door_lock_rect.centerx,
                    int(self.throne_door_lock_rect.top) - 18,
                    self.camera_x,
                    self.camera_y,
                    gate_label,
                    self.font_prompt,
                )

            # 6d. 教堂：窗光、灰塵、第 2 階段光點、碎玻璃、勝利金光、碎窗閃光
            if self.chapel_fx.active:
                self.chapel_fx.draw(self.world_surface, self.camera_x, self.camera_y)
                self.chapel_screen_fx.draw_flash(self.world_surface)

            # 7. Draw black radial manga speed lines during Perfect Parry
            self.draw_parry_speed_lines(self.world_surface)

            # 7b. Sewer-only Darkness Overlay (world_surface only -> ALWAYS below HUD, Inventory & Debug UI!)
            if (self.is_basement() or self.flashlight.fade_alpha > 0.01) and not self.debug_mode:
                if self.is_basement():      # 灰塵在黑幕下面：只有光照到的地方看得到
                    self.cave_fx.draw_dust(self.world_surface, self.camera_x, self.camera_y)
                for pit in self.acid_pits:
                    pit.register_ambient_glow(self.flashlight, self.camera_x, self.camera_y)
                for cp in self.checkpoints:
                    if cp.hidden:
                        continue
                    self.flashlight.add_light(
                        cp.rect.centerx - self.camera_x, cp.rect.centery - self.camera_y
                    )
                for trigger in self.triggers:
                    if trigger.unlocked and not trigger.hidden:
                        if getattr(trigger, "portal_style", "default") == "waygate":
                            self.flashlight.add_crimson_light(
                                trigger.rect.centerx - self.camera_x,
                                trigger.rect.centery - self.camera_y,
                                radius=118,
                            )
                        else:
                            self.flashlight.add_light(
                                trigger.rect.centerx - self.camera_x,
                                trigger.rect.centery - self.camera_y,
                            )
                for npc in self.npcs:
                    npc_rect = getattr(npc, "rect", None)
                    if npc_rect is not None:
                        self.flashlight.add_light(
                            npc_rect.centerx - self.camera_x, npc_rect.centery - self.camera_y
                        )
                self.world_objects.register_lights(self.flashlight, self.camera_x, self.camera_y)
                self.flashlight.draw(
                    self.world_surface,
                    self.player,
                    self.camera_x,
                    self.camera_y,
                    shake_dx,
                    shake_dy,
                    getattr(self, "_last_dt", 1 / 60),
                )
                if self.is_basement():      # 螢火蟲在黑幕上面：自己會發光
                    self.cave_fx.draw_fireflies(self.world_surface, self.camera_x, self.camera_y)
                # Render glowing red Bat eyes cleanly above the sewer darkness overlay!
                for mob in self.regular_enemies:
                    if mob.alive() and hasattr(mob, "draw_glow"):
                        mob.draw_glow(self.world_surface, self.camera_x, self.camera_y)

            # 7b1. Glowing Crystals, Light Bridges, Bounce Mushrooms, Wall Torch prompts & Signs above darkness
            if (
                self.state == State.PLAYING
                and not self.dialogue_box.active
                and not self.waygate_modal.active
                and not self.altar_modal.active
            ):
                self.world_objects.draw_above_darkness(
                    self.world_surface, self.camera_x, self.camera_y, self.font_prompt
                )

            # 7b2. Bow reticle, dashed trajectory preview, full-charge star glint, arrow tips & Q2 quiver pips
            # Drawn AFTER sewer darkness overlay so aiming stays crystal-clear even without TORCH!
            if (
                self.state == State.PLAYING
                and not self.dialogue_box.active
                and not self.waygate_modal.active
                and not self.altar_modal.active
                and not self.inventory_ui.open_flag
                and not self.save_panel_open
                and not self.shop.active
            ):
                draw_bow_overlay_above_darkness(
                    self.world_surface,
                    self.player,
                    self.player_arrows,
                    self.camera_x,
                    self.camera_y,
                    self.player.bow_aim_world,
                    elapsed=pygame.time.get_ticks() * 0.001,
                )

            # 7c. Floating Portal, NPC & Checkpoint Prompts ([E], [E] ENTER, [E] RETURN TO 1F, [S + SPACE])
            # Drawn AFTER sewer & 2F darkness overlays so prompts remain crisp with or without TORCH!
            if (
                not self.dialogue_box.active
                and not self.waygate_modal.active
                and not self.altar_modal.active
                and not self.shop.active
                and not self.save_panel_open
            ):
                for cp in self.checkpoints:
                    cp.draw_prompt(
                        self.world_surface,
                        self.camera_x,
                        self.camera_y,
                        self.font_prompt,
                    )
                if show_npc_prompt:
                    for npc in self.npcs:
                        npc.draw_prompt(
                            self.world_surface,
                            self.camera_x,
                            self.camera_y,
                            self.font_prompt,
                        )
            if (
                not self.is_tutorial
                and not self.dialogue_box.active
                and not self.waygate_modal.active
                and not self.altar_modal.active
            ):
                for trigger in self.triggers:
                    trigger.draw_prompt(
                        self.world_surface,
                        self.camera_x,
                        self.camera_y,
                        self.font_prompt,
                        boss=self.boss,
                        player_rect=self.player.collision_rect,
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

            # ==================== Pass 2: Apply Dynamic Camera Zoom (1.40x Boss Intro / 1.15x Parry) onto self.screen ====================
            self._blit_world_with_zoom()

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

            # Top-right minimap (HUD layer: not zoomed, not darkened); hidden in boss arenas, boss intro & enlarged mode
            _mm_crumbles = list(self.world_objects.crumbles) + list(self.world_objects.light_bridges)
            _mm_torches = list(self.world_objects.torches)
            _mm_hidden = self.throne_room.hidden_rects() if self.is_main_world() else ()
            if not self.is_boss_arena() and not self.is_boss_intro_active() and not self.minimap.enlarged:
                self.minimap.draw(
                    self.screen,
                    self.game_map,
                    self.player,
                    self.camera_x,
                    self.camera_y,
                    lifts=self.lifts,
                    crumbles=_mm_crumbles,
                    torches=_mm_torches,
                    hidden=_mm_hidden,
                    checkpoints=self.checkpoints,
                    active_checkpoint=self.active_checkpoint,
                    triggers=self.triggers,
                )

            # 4F Throne Room unlock reveal title overlay
            if self.is_main_world() and self.throne_room.cutscene:
                self.throne_room.draw_title(self.screen, self.font_title_main)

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
                    f"[{mode_str}] Map: {map_name} | Diff: {self.difficulty.upper()} | "
                    f"Player: ({int(self.player.pos_x)}, {int(self.player.pos_y)}) Grounded={self.player.on_ground} | "
                    f"Boss Grounded={boss_ground} | CP: {cp_str} | K: Kill Boss"
                )
                info_surf = self.hud.font_hud.render(
                    pos_info, False, (0, 255, 120)
                )
                self.screen.blit(info_surf, (24, HEIGHT - 36))

            if self.state == State.PAUSED:
                self.screen.blit(self.pause_overlay, (0, 0))
                dcfg = get_difficulty_config(self.difficulty)
                self.pause_menu.draw(
                    self.screen,
                    subtitle=f"DIFFICULTY: {dcfg['label']}",
                    subtitle_color=dcfg["color"],
                )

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

        elif self.state == State.ENDING_CUTSCENE:
            self.ending_cutscene.draw(self.screen, dialogue_box=self.dialogue_box)

        elif self.state == State.FINAL_BATTLE:
            shake_dx = 0
            shake_dy = 0
            if self.screen_shake_timer > 0.0:
                mag = max(1, int(self.screen_shake_intensity))
                shake_dx = random.randint(-mag, mag)
                shake_dy = random.randint(-mag, mag)

            self.world_surface.fill((10, 6, 16))
            if self.final_arena_map is not None:
                self.final_arena_map.draw(self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy)
            if self.final_sans_ally is not None:
                self.final_sans_ally.draw(self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy)
            if self.player.alive():
                self.player.draw_extras(self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy)
            if (
                self.final_mohg_boss is not None
                and self.final_mohg_boss.alive()
                and hasattr(self.final_mohg_boss, "draw_extras")
            ):
                self.final_mohg_boss.draw_extras(self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy)
            for sprite in self.all_sprites:
                if sprite.alive():
                    self.world_surface.blit(
                        sprite.image,
                        sprite.rect.move(-(self.camera_x - shake_dx), -(self.camera_y - shake_dy)),
                    )
            draw_player_bow_in_world(self.world_surface, self.player, self.camera_x - shake_dx, self.camera_y - shake_dy)
            for arrow in self.player_arrows:
                arrow.draw(self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy)
            self.bow_particles.draw(self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy)
            if self.final_mohg_boss is not None and hasattr(self.final_mohg_boss, "draw_world_effects"):
                self.final_mohg_boss.draw_world_effects(self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy)
            for vfx in self.vfx_group:
                vfx.draw(self.world_surface, self.camera_x - shake_dx, self.camera_y - shake_dy)
            self.draw_parry_speed_lines(self.world_surface)
            if not self.dialogue_box.active and not self.final_retry_modal.active and not self.inventory_ui.open_flag:
                draw_bow_overlay_above_darkness(
                    self.world_surface,
                    self.player,
                    self.player_arrows,
                    self.camera_x,
                    self.camera_y,
                    self.player.bow_aim_world,
                    elapsed=pygame.time.get_ticks() * 0.001,
                )
            self._blit_world_with_zoom()
            self.hud.draw_gameplay_hud(self.screen)
            if self.final_mohg_boss is not None and hasattr(self.final_mohg_boss, "draw_screen_overlay"):
                self.final_mohg_boss.draw_screen_overlay(self.screen)
            if self.final_mohg_boss is not None and getattr(self.final_mohg_boss, "title_card_active", False):
                draw_boss_title_card(
                    self.screen,
                    self.title_card_surf,
                    "mohg",
                    getattr(self.final_mohg_boss, "title_card_timer", 0.0),
                    self.font_title_sub,
                    self.font_title_main,
                )
            if self.dialogue_box.active:
                self.dialogue_box.draw(self.screen)
            if not self.inventory_ui.open_flag and not self.minimap.enlarged and not self.dialogue_box.active:
                self.timed_banners.draw(self.screen)
            if self.minimap.enlarged:
                self.minimap.draw_enlarged(
                    self.screen, self.game_map, self.player, self.camera_x, self.camera_y
                )
            if self.inventory_ui.open_flag:
                self.inventory_ui.draw(self.screen, self.player, key_state=self.throne_key_state)
            if self.final_retry_modal.active:
                self.final_retry_modal.draw(self.screen)

        elif self.state == State.ENDING:
            draw_ending_screen(
                self.screen,
                self.ending_variant,
                self.main_menu,
                self.hud,
                self.font_title_sub,
                endings_unlocked=self.endings_unlocked,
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
                self._fullscreen_fx_surf.fill((0, 0, 0, max(0, min(255, self.rift_blackout_alpha))))
                self.screen.blit(self._fullscreen_fx_surf, (0, 0))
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

            # Crimson screen edge flash on Player Bloodloss burst
            if getattr(self.player, "bloodloss_proc_flash", 0.0) > 0.0:
                bf = min(1.0, self.player.bloodloss_proc_flash / 0.45)
                self._fullscreen_fx_surf.fill((0, 0, 0, 0))
                pygame.draw.rect(
                    self._fullscreen_fx_surf,
                    (220, 24, 48, int(130 * bf)),
                    (0, 0, WIDTH, HEIGHT),
                    14,
                )
                self.screen.blit(self._fullscreen_fx_surf, (0, 0))

            # Mohg top-level overlays (MOHG Title Card, TRĒS/DUO/ŪNUS, NIHIL!, DEMIGOD FELLED)
            if self.boss is not None and hasattr(self.boss, "draw_screen_overlay"):
                self.boss.draw_screen_overlay(self.screen)

            # Blood Waygate solemn WARNING confirmation modal
            if self.waygate_modal.active:
                self.waygate_modal.draw(self.screen)

            # Blood Altar dual-branch ritual modal
            if self.altar_modal.active:
                self.altar_modal.draw(self.screen)

            # Unified Programmatic Pixel-Font Boss Title Cards (Sans, Vergil, and Mohg)
            if self.boss is not None and getattr(self.boss, "title_card_active", False):
                tc_t = getattr(self.boss, "title_card_timer", 0.0)
                tc_style = getattr(self.boss, "title_card_style", "sans")
                draw_boss_title_card(
                    self.screen,
                    self.title_card_surf,
                    tc_style,
                    tc_t,
                    self.font_title_sub,
                    self.font_title_main,
                )

        # Unified Timed Defeat & Charm Acquisition Banners (hidden while modals/overlays are open)
        if (
            self.state == State.PLAYING
            and not self.inventory_ui.open_flag
            and not self.minimap.enlarged
            and not self.save_panel_open
            and not self.waygate_modal.active
            and not self.altar_modal.active
            and not self.shop.active
            and not self.dialogue_box.active
        ):
            self.timed_banners.draw(self.screen)

        # Centered Enlarged Full Map View ([M] toggle, strictly above darkness & HUD)
        if self.minimap.enlarged and self.state == State.PLAYING:
            _mm_crumbles = list(self.world_objects.crumbles) + list(self.world_objects.light_bridges)
            _mm_torches = list(self.world_objects.torches)
            _mm_hidden = self.throne_room.hidden_rects() if self.is_main_world() else ()
            self.minimap.draw_enlarged(
                self.screen,
                self.game_map,
                self.player,
                self.camera_x,
                self.camera_y,
                lifts=self.lifts,
                crumbles=_mm_crumbles,
                torches=_mm_torches,
                hidden=_mm_hidden,
                checkpoints=self.checkpoints,
                active_checkpoint=self.active_checkpoint,
                triggers=self.triggers,
            )

        # Inventory & Charms UI overlay ([B])
        if self.inventory_ui.open_flag and self.state == State.PLAYING:
            self.inventory_ui.draw(
                self.screen, self.player, key_state=self.throne_key_state
            )

        # Checkpoint 3-Slot Save Panel overlay (on top of paused gameplay)
        if self.save_panel_open and self.state == State.PLAYING:
            self.save_slot_menu.draw(self.screen, self._slots_cache, overlay_only=True)

        # Smooth fade-out overlay when launching game from INDIE CROSS Main Menu
        if self.menu_fade_alpha > 1.0:
            self._fullscreen_fx_surf.fill((0, 0, 0, max(0, min(255, int(self.menu_fade_alpha)))))
            self.screen.blit(self._fullscreen_fx_surf, (0, 0))

        # Topmost transition overlay (Pixelated Iris Wipe or Respawn Fade)
        self.transition.draw(self.screen)

        if self.viewport.present(self.screen, self.window_surface):
            pygame.display.flip()

    def run(self):
        try:
            while self.running:
                raw_dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
                self.handle_events()
                self.update(raw_dt)
                self.draw()
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as exc:
            log_path = write_crash_log(exc, game=self)
            print(f"[INDIE CROSS] Fatal error recorded to: {log_path}", file=sys.stderr)
            raise
        finally:
            pygame.quit()


if __name__ == "__main__":
    _init_crash_diagnostics()
    game_instance = None
    try:
        game_instance = Game()
        game_instance.run()
    except (KeyboardInterrupt, SystemExit):
        pass
    except BaseException as exc:
        if game_instance is None:
            write_crash_log(exc, game=None)
        sys.exit(1)
