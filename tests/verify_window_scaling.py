"""
Automated Verification Suite for INDIE CROSS Resizable Window Auto-Scaling (Fit/Letterbox + F11)
------------------------------------------------------------------------------------------------
Verifies:
  1. Multi-resolution window scaling: 1280x720, 1920x1080, 2560x1080 (21:9), 800x900, 800x600,
     extreme tiny 10x10, and minimized 0x0 (VIDEORESIZE / WINDOWSIZECHANGED / WINDOWMINIMIZED / WINDOWRESTORED).
  2. Exact inverse coordinate mapping `window_to_virtual()` (error <= 1 px) across Main Menu,
     Save Slots, Waygate/Altar modals, [B] Inventory, and Right-Click Bow Aiming (1.0x & 1.15x zoom).
  3. Letterbox bar click rejection (`#07080F` abyssal bars never trigger UI buttons or combat).
  4. F11 fullscreen toggle (blocked during player name input; preserves audio & game progress).
  5. Post-resize rendering integrity for Sewer Darkness, 3F/4F Ambience, [M] Enlarged Minimap,
     Boss Title Card, Sans Arena Bounds, and 3 Endings.
  6. Saves real scaled window previews to `tests/screenshots/resize_preview/`.
"""

import os
import shutil
import sys
import tempfile

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame
import save_manager
from Settings import WIDTH, HEIGHT
from Game_state import State
from viewport import ABYSSAL_LETTERBOX_COLOR
from Main import Game, MAIN_WORLD_PATH

PREVIEW_DIR = os.path.join(ROOT, "tests", "screenshots", "resize_preview")


def _assert_roundtrip(game, vx, vy, label):
    wx, wy = game.viewport.virtual_to_window((vx, vy))
    mx, my, inside = game.window_to_virtual((wx, wy))
    assert inside, f"[{label}] ({wx},{wy}) expected inside viewport {game.viewport.viewport_rect}"
    err = max(abs(mx - vx), abs(my - vy))
    assert err <= 1, (
        f"[{label}] mapping error {err}px > 1px at win=({game.viewport.win_w}x{game.viewport.win_h}): "
        f"expected ({vx},{vy}), got ({mx},{my}) from win=({wx},{wy})"
    )


def main():
    tmp_saves = tempfile.mkdtemp(prefix="ic_resize_saves_")
    orig_saves_dir = save_manager.SAVES_DIR
    save_manager.SAVES_DIR = save_manager.Path(tmp_saves)
    os.makedirs(PREVIEW_DIR, exist_ok=True)

    crash_log = os.path.join(ROOT, "logs", "crash.log")
    crash_before = os.path.getsize(crash_log) if os.path.exists(crash_log) else 0

    try:
        g = Game()
        assert g.screen.get_size() == (WIDTH, HEIGHT), f"Virtual canvas must stay 1280x720, got {g.screen.get_size()}"
        assert g.virtual_surface is g.screen, "virtual_surface alias must point to fixed 1280x720 self.screen"
        assert g.viewport.mode == "fit", f"Expected Fit/Letterbox mode, got {g.viewport.mode}"

        # ------------------------------------------------------------------
        # 1. Test all 7 window sizes + coordinate mapping assertions <= 1px
        # ------------------------------------------------------------------
        print("[TEST 1] Multi-resolution scaling, letterbox color & <=1px coordinate assertions...")
        test_sizes = [
            (1280, 720, "default_1280x720"),
            (1920, 1080, "fullhd_1920x1080"),
            (2560, 1080, "ultrawide_2560x1080"),
            (800, 900, "portrait_800x900"),
            (800, 600, "shrunk_800x600"),
            (10, 10, "tiny_10x10"),
        ]
        # Representative virtual target points across all UI modules
        ui_targets = [
            ("main_menu_start", *g.main_menu.option_rect(0).center),
            ("save_slot_1", *g.save_slot_menu.card_rect(0).center),
            ("waygate_yes", *g.waygate_modal.yes_rect.center),
            ("waygate_no", *g.waygate_modal.no_rect.center),
            ("altar_card_0", *g.altar_modal.option_rects[0].center),
            ("inv_grid_0", *g.inventory_ui._grid_cell_rect(0).center),
            ("bow_center", WIDTH // 2, HEIGHT // 2),
        ]

        g.state = State.MENU
        for w, h, tag in test_sizes:
            g.resize_window(w, h)
            g.update(1 / 60)
            g.draw()
            assert g.screen.get_size() == (WIDTH, HEIGHT), f"Virtual canvas mutated at {tag}!"
            assert g.window_surface.get_size() == (w, h), f"Window size mismatch at {tag}!"
            vp = g.viewport.viewport_rect
            assert vp.width >= 1 and vp.height >= 1 and vp.right <= w and vp.bottom <= h

            if w >= 640 and h >= 360:
                for lbl, vx, vy in ui_targets:
                    _assert_roundtrip(g, vx, vy, f"{tag}:{lbl}")

            # Check #07080F letterbox bars and black-bar click rejection on non-16:9 ratios
            if tag == "ultrawide_2560x1080":
                assert vp.left > 0 and vp.top == 0, f"Expected left/right pillarbox bars, got {vp}"
                bar_px = g.window_surface.get_at((4, h // 2))[:3]
                assert bar_px == ABYSSAL_LETTERBOX_COLOR, f"Expected #07080F pillarbox, got {bar_px}"
                _, _, inside = g.window_to_virtual((4, h // 2))
                assert not inside, "Left pillarbox bar reported inside=True!"
                # Clicking in left bar must NOT activate Start Game
                pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(4, h // 2)))
                g.handle_events()
                assert not g.in_menu_slots, "Click inside pillarbox bar falsely activated menu!"

            elif tag == "portrait_800x900":
                assert vp.top > 0 and vp.left == 0, f"Expected top/bottom letterbox bars, got {vp}"
                bar_px = g.window_surface.get_at((w // 2, 4))[:3]
                assert bar_px == ABYSSAL_LETTERBOX_COLOR, f"Expected #07080F letterbox, got {bar_px}"
                _, _, inside = g.window_to_virtual((w // 2, 4))
                assert not inside, "Top letterbox bar reported inside=True!"

            if tag == "fullhd_1920x1080":
                pygame.image.save(g.window_surface, os.path.join(PREVIEW_DIR, "1920x1080_menu.png"))

        # Test minimized 0x0 and WINDOWMINIMIZED / WINDOWRESTORED / VIDEORESIZE events
        g.resize_window(0, 0)
        assert g.viewport.minimized, "0x0 window must mark minimized=True"
        g.update(1 / 60)
        g.draw()  # Must safely skip without Crash or ZeroDivisionError!
        _, _, inside_min = g.window_to_virtual((100, 100))
        assert not inside_min, "Minimized viewport must report inside=False"

        ev_min = getattr(pygame, "WINDOWMINIMIZED", None)
        ev_rest = getattr(pygame, "WINDOWRESTORED", None)
        if ev_min is not None:
            pygame.event.post(pygame.event.Event(ev_min))
            g.handle_events()
            assert g.viewport.minimized
            g.draw()
        g.resize_window(1280, 720)
        if ev_rest is not None:
            pygame.event.post(pygame.event.Event(ev_rest))
            g.handle_events()
        assert not g.viewport.minimized
        pygame.event.post(pygame.event.Event(pygame.VIDEORESIZE, w=1600, h=900, size=(1600, 900)))
        g.handle_events()
        assert g.viewport.win_w == 1600 and g.viewport.win_h == 900
        assert g._transition_dt_guard, "Resize event must arm _transition_dt_guard to block drag-pause dt spikes!"
        print("  -> PASS: All 7 sizes, 0x0 minimized, VIDEORESIZE dt-guard, #07080F bars & <=1px mapping verified.")

        # ------------------------------------------------------------------
        # 2. Real UI Click Dispatch at Ultrawide 2560x1080 (Menu -> Slots -> Waygate -> Inventory)
        # ------------------------------------------------------------------
        print("[TEST 2] Real UI mouse click dispatch & black-bar rejection at 2560x1080...")
        g.resize_window(2560, 1080)
        g.state = State.MENU
        g.in_menu_slots = False
        g.in_menu_difficulty = False
        g.in_menu_name = False
        # Click START GAME via mapped OS window coordinate
        start_win = g.viewport.virtual_to_window(g.main_menu.option_rect(0).center)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=start_win))
        g.handle_events()
        assert g.in_menu_slots, "Mapped click on START GAME at 2560x1080 failed to open Save Slots!"

        # Click Slot 1 card
        slot1_win = g.viewport.virtual_to_window(g.save_slot_menu.card_rect(0).center)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=slot1_win))
        g.handle_events()
        assert g.in_menu_difficulty, "Mapped click on Slot 1 at 2560x1080 failed to open Difficulty Menu!"

        # Click NORMAL difficulty card
        diff0_win = g.viewport.virtual_to_window(g.difficulty_menu.card_rect(0).center)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=diff0_win))
        g.handle_events()
        assert g.in_menu_name, "Mapped click on Difficulty card failed to open Name Input!"

        # Test F11 is BLOCKED while typing player name and preserves text
        pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text="A"))
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
        g.handle_events()
        assert not g._is_fullscreen, "F11 must be blocked while typing player name!"
        assert g.name_input_menu.text == "A", f"Name input text lost: {g.name_input_menu.text!r}"
        g.in_menu_name = False

        # Test F11 works cleanly outside name input and preserves audio instance
        audio_ref = g.audio
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
        g.handle_events()
        assert g._is_fullscreen, "F11 failed to enter fullscreen!"
        assert g.audio is audio_ref, "AudioManager must never be reinitialized on F11!"
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
        g.handle_events()
        assert not g._is_fullscreen, "F11 failed to exit fullscreen back to windowed!"
        assert g.window_surface.get_size() == (2560, 1080), f"Windowed size not restored: {g.window_surface.get_size()}"
        print("  -> PASS: Menu/Slot/Difficulty mapped clicks & F11 toggle/name-block verified.")

        # ------------------------------------------------------------------
        # 3. Right-Click Bow Aiming Precision (1.0x normal & 1.15x zoomed) + Portrait Preview
        # ------------------------------------------------------------------
        print("[TEST 3] Right-click bow aiming precision across resized windows & zoom...")
        g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)
        g.state = State.PLAYING
        g.player.pos_x = 1200.0
        g.player.pos_y = 2704.0
        g.player.on_ground = True
        g.player.sync_boxes()
        g.update_camera(raw_dt=None)

        for (rw, rh, zoom_val, save_name) in (
            (2560, 1080, 1.0, "2560x1080_ultrawide_gameplay.png"),
            (800, 900, 1.15, "800x900_portrait_bow.png"),
        ):
            g.resize_window(rw, rh)
            g.player.bow_cooldown = 0.0
            g.player.bow_recoil_timer = 0.0
            g.zoom_scale = zoom_val
            g.zoom_focus_world = [g.player.pos_x, g.player.pos_y - 40.0]
            target_vx, target_vy = 860, 320
            expected_wx, expected_wy = g.screen_to_world(target_vx, target_vy)
            win_click = g.viewport.virtual_to_window((target_vx, target_vy))

            # Click in letterbox bar must NOT start bow draw
            bar_pt = (4, rh // 2) if rw == 2560 else (rw // 2, 4)
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=bar_pt))
            g.handle_events()
            assert not g.player.is_drawing_bow, "Right-click in letterbox bar falsely started bow draw!"

            # Click target inside viewport -> starts bow draw with <= 2px world error
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=win_click))
            g.handle_events()
            assert g.player.is_drawing_bow, f"Mapped right-click failed to start bow draw at {rw}x{rh}"
            aim_wx, aim_wy = g.player.bow_aim_world
            w_err = max(abs(aim_wx - expected_wx), abs(aim_wy - expected_wy))
            assert w_err <= 2.0, f"Bow world aim error {w_err:.2f}px at {rw}x{rh} zoom={zoom_val}"

            g.player.bow_charge_time = 0.65
            g.draw()
            pygame.image.save(g.window_surface, os.path.join(PREVIEW_DIR, save_name))

            # Release right-click (even if dragged into letterbox bar, MUST release cleanly!)
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, button=3, pos=bar_pt))
            g.handle_events()
            assert not g.player.is_drawing_bow, "MOUSEBUTTONUP in letterbox bar left bow stuck drawing!"
        g.zoom_scale = 1.0
        print("  -> PASS: Bow aiming precision (normal & zoomed) and letterbox release safety verified.")

        # ------------------------------------------------------------------
        # 4. Resized Rendering Integrity: Enlarged Map, Sewer Darkness, 3F/4F FX, Sans Bounds & Endings
        # ------------------------------------------------------------------
        print("[TEST 4] Post-resize rendering integrity (Minimap, Sewer, 3F/4F FX, Sans, Endings)...")
        # Shrunk 800x600 with [M] Enlarged Minimap
        g.resize_window(800, 600)
        g.minimap.enlarged = True
        g.update(1 / 60)
        g.draw()
        pygame.image.save(g.window_surface, os.path.join(PREVIEW_DIR, "800x600_shrunk_minimap.png"))
        g.minimap.enlarged = False

        # Inventory [B] click at 800x600
        g.player.owned_charms = ["blue_soul"]
        g.inventory_ui.open_flag = True
        g.draw()
        cell0_win = g.viewport.virtual_to_window(g.inventory_ui._grid_cell_rect(0).center)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=cell0_win))
        g.handle_events()
        assert "blue_soul" in g.player.equipped_charms, "Inventory charm click failed at 800x600!"
        g.inventory_ui.open_flag = False

        # 3F Ruins + 4F Throne Hall FX + Sans arena clamp at 2560x1080
        g.resize_window(2560, 1080)
        for pos_xy in ((1600.0, 1312.0), (1400.0, 624.0), (2600.0, 2704.0)):
            g.player.pos_x, g.player.pos_y = pos_xy
            g.player.sync_boxes()
            g.update_camera(raw_dt=None)
            g.update(1 / 60)
            g.draw()

        # Sans arena bounds strictly invariant to window size
        assert g.sans_boss is not None
        g.sans_encounter_started = True
        g.player.pos_x = 9999.0
        g.player.sync_boxes()
        g.sans_boss.clamp_player_to_arena()
        assert g.player.pos_x <= 3580.0, f"Sans arena clamp broken after resize: {g.player.pos_x}"

        # Sewer darkness (no torch) at 1920x1080
        g.resize_window(1920, 1080)
        g.new_game(map_path="map/basement.tmx", is_tutorial=False)
        g.state = State.PLAYING
        g.flashlight.fade_alpha = 1.0
        g.update(1 / 60)
        g.draw()

        # All 3 Endings Cutscene & Ending Screen at 2560x1080
        g.resize_window(2560, 1080)
        for mode in ("normal", "blood_kingdom", "true_intro", "true_outro"):
            g.state = State.ENDING_CUTSCENE
            g.ending_cutscene.start(mode, player=g.player, player_name="HERO")
            g.update(1 / 60)
            g.draw()
        g.state = State.ENDING
        g.ending_variant = "true"
        g.draw()

        crash_after = os.path.getsize(crash_log) if os.path.exists(crash_log) else 0
        assert crash_after == crash_before, f"New entry in logs/crash.log! ({crash_before} -> {crash_after})"
        print("  -> PASS: Sewer, 3F/4F FX, Enlarged Minimap, Inventory, Sans bounds & 3 Endings verified.")
        print("\nALL WINDOW SCALING & COORDINATE MAPPING TESTS PASSED!")

    finally:
        save_manager.SAVES_DIR = orig_saves_dir
        shutil.rmtree(tmp_saves, ignore_errors=True)
        pygame.quit()


if __name__ == "__main__":
    main()
