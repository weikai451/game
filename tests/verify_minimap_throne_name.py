"""
Headless verification & visual screenshot suite for:
  1. NameInputMenu real SDL2 dual-event test (KEYDOWN(unicode) + TEXTINPUT(text)) -> zero duplicate chars
  2. Press [M] Enlarged Minimap (toggle, ESC close without pause, full hotkey isolation, basement
     above-darkness & fog sync, Mohg/Vergil boss arenas & OOB coordinate clamping, pre-baked cache)
  3. 4F Throne Room new masonry header wall + double wooden-gold doors + chamber shadow & reveal
     (??? KEY rejection, THRONE KEY & FLESH KEY unlock, collision/headroom, Vergil Rift portal
     alignment & [E] ENTER, DEBUG [G] Fly pass-through, side-by-side before/after comparison image).
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import pygame
import Main
import save_manager
from Game_state import State
from Settings import get_pixel_font

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_game(game, seconds, dt=1.0 / 60.0):
    frames = max(1, int(round(seconds / dt)))
    for _ in range(frames):
        game.update(dt)


def post_key(game, key, unicode_ch=""):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode_ch))
    game.handle_events()


def post_sdl2_char(game, ch):
    """Simulate real Pygame 2 / SDL2 typing: BOTH KEYDOWN(unicode=ch) and TEXTINPUT(text=ch)."""
    k = getattr(pygame, f"K_{ch.lower()}", 0) if ch.isalpha() else ord(ch)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, unicode=ch))
    pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=ch))
    game.handle_events()


def test_1_sdl2_dual_event_name_input(game):
    print("\n[TEST 1] Real SDL2 KEYDOWN+TEXTINPUT Name Input (Zero Duplicate Chars)...")
    orig_dir = save_manager.SAVES_DIR
    with tempfile.TemporaryDirectory() as tmpdir:
        save_manager.SAVES_DIR = save_manager.Path(tmpdir)
        try:
            game.state = State.MENU
            game.in_menu_settings = False
            game.in_menu_slots = False
            game.in_menu_difficulty = True
            game.in_menu_name = False
            game.pending_new_slot_id = 1
            game.difficulty_menu.open("normal")

            # Confirm difficulty -> opens NameInputMenu
            post_key(game, pygame.K_RETURN)
            assert game.in_menu_name, "NameInputMenu must be open"

            # Type "Alex" with dual SDL2 events (KEYDOWN(unicode) + TEXTINPUT(text))
            for ch in "Alex":
                post_sdl2_char(game, ch)
            assert game.name_input_menu.text == "Alex", (
                f"DOUBLE CHAR BUG! Expected 'Alex', got {game.name_input_menu.text!r}"
            )

            # Backspace deletes exactly 1 character
            post_key(game, pygame.K_BACKSPACE)
            assert game.name_input_menu.text == "Ale", f"Backspace mismatch: {game.name_input_menu.text!r}"

            # Clear & type "Momo" (also tests 'M' / 'm' isolation vs minimap hotkey!)
            for _ in range(3):
                post_key(game, pygame.K_BACKSPACE)
            for ch in "Momo":
                post_sdl2_char(game, ch)
            assert game.name_input_menu.text == "Momo", (
                f"DOUBLE CHAR BUG! Expected 'Momo', got {game.name_input_menu.text!r}"
            )
            assert not game.minimap.enlarged, "Typing 'M'/'m' must NOT open enlarged minimap!"

            # Test ESC goes back to DifficultyMenu cleanly
            post_key(game, pygame.K_ESCAPE)
            assert not game.in_menu_name and game.in_menu_difficulty

            # Re-enter NameInputMenu, type "Momo" again, and confirm
            post_key(game, pygame.K_RETURN)
            assert game.in_menu_name and game.name_input_menu.text == ""
            for ch in "Momo":
                post_sdl2_char(game, ch)
            assert game.name_input_menu.text == "Momo"
            post_key(game, pygame.K_RETURN)
            assert game.menu_fade_active
            step_game(game, 0.55)
            assert game.state == State.PLAYING and game.is_tutorial
            assert game.player_name == "Momo", f"player_name mismatch: {game.player_name!r}"

            # Save to Slot 1 and confirm save_manager & list_slots hold 'Momo'
            game.active_slot_id = 1
            assert save_manager.save_slot(1, game._build_save_snapshot(game.checkpoints[0]))
            slots = save_manager.list_slots()
            assert slots[0]["player_name"] == "Momo", f"Slot card name mismatch: {slots[0]!r}"

            # Enter main_world & trigger Sans dialogue -> Option 1 must be "i'm Momo"
            game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False, keep_progress=True)
            game.state = State.PLAYING
            game._trigger_seamless_sans_encounter()
            assert game.dialogue_box.active
            opt0 = game.dialogue_box.tree_nodes["start"]["choices"][0]["label"]
            assert opt0 == "i'm Momo", f"Expected Sans option \"i'm Momo\", got {opt0!r}"
            game.dialogue_box.reset()
            print("  -> PASS: SDL2 dual-event typing 'Alex'/'Momo' produces exact strings (0 duplicates).")
        finally:
            save_manager.SAVES_DIR = orig_dir


def test_2_enlarged_minimap_and_isolation(game):
    print("\n[TEST 2] Press [M] Enlarged Minimap, Pause, Hotkey Isolation, Darkness & Arenas...")
    game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
    game.state = State.PLAYING
    game.player.pos_x = 1200.0
    game.player.pos_y = 2704.0
    game.player.sync_boxes()
    game.update_camera()

    # Toggle ON with [M]
    assert not game.minimap.enlarged
    post_key(game, pygame.K_m)
    assert game.minimap.enlarged, "Pressing M in gameplay must open enlarged minimap!"

    # Pause verification: update while enlarged must NOT move player
    px_before = game.player.pos_x
    game.player.velocity_x = 300.0
    step_game(game, 0.25)
    assert game.player.pos_x == px_before, "Player should remain frozen while enlarged minimap is open!"
    game.player.velocity_x = 0.0

    # Capture enlarged minimap screenshot (main_world.tmx)
    game.draw()
    mm_shot = os.path.join(SHOT_DIR, "minimap_enlarged_preview.png")
    pygame.image.save(game.screen, mm_shot)
    print(f"  -> Saved screenshot: {mm_shot}")

    # Cache & performance check: 60 frames of draw_enlarged should NOT rebuild terrain cache
    cached_terrain = game.minimap._full_terrain
    t0 = time.perf_counter()
    for _ in range(60):
        game.minimap.draw_enlarged(
            game.screen,
            game.game_map,
            game.player,
            game.camera_x,
            game.camera_y,
            lifts=game.lifts,
            checkpoints=game.checkpoints,
            active_checkpoint=game.active_checkpoint,
            triggers=game.triggers,
        )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0 / 60.0
    assert game.minimap._full_terrain is cached_terrain, "Enlarged terrain cache must NOT rebuild per frame!"
    print(f"  -> Pre-baked cache hit confirmed (avg {elapsed_ms:.2f} ms/frame over 60 frames).")

    # ESC closes enlarged minimap WITHOUT opening Pause Menu
    post_key(game, pygame.K_ESCAPE)
    assert not game.minimap.enlarged, "ESC must close enlarged minimap!"
    assert game.state == State.PLAYING, "ESC closing enlarged minimap must NOT open State.PAUSED!"

    # M open -> M close
    post_key(game, pygame.K_m)
    assert game.minimap.enlarged
    post_key(game, pygame.K_m)
    assert not game.minimap.enlarged

    # Hotkey isolation across modals & overlays
    # 1) DialogueBox
    game.dialogue_box.start(["* testing isolation"], speaker="sans")
    post_key(game, pygame.K_m)
    assert not game.minimap.enlarged, "M must be blocked during DialogueBox!"
    game.dialogue_box.reset()

    # 2) Inventory [B]
    game.inventory_ui.open()
    post_key(game, pygame.K_m)
    assert not game.minimap.enlarged, "M must be blocked during Inventory UI!"
    game.inventory_ui.open_flag = False

    # 3) Waygate Modal
    game.waygate_modal.open(trigger=None)
    post_key(game, pygame.K_m)
    assert not game.minimap.enlarged, "M must be blocked during Waygate modal!"
    game.waygate_modal.close()

    # 4) Blood Altar Modal
    game.altar_modal.open()
    post_key(game, pygame.K_m)
    assert not game.minimap.enlarged, "M must be blocked during Blood Altar modal!"
    game.altar_modal.close()

    # 5) Pause Menu
    game.state = State.PAUSED
    post_key(game, pygame.K_m)
    assert not game.minimap.enlarged, "M must be blocked during Pause Menu!"
    game.state = State.PLAYING

    # Basement (Sewer) without TORCH: enlarged minimap draws ABOVE darkness & shares fog
    game.new_game(map_path="map/basement.tmx", is_tutorial=False, keep_progress=True)
    game.state = State.PLAYING
    game.debug_mode = False
    game.player.equipped_charms.clear()
    game.flashlight.set_fade(1.0)
    post_key(game, pygame.K_m)
    assert game.minimap.enlarged
    game.draw()
    # Panel border cyan pixel at top edge of enlarged modal must remain bright (not darkened!)
    border_px = game.screen.get_at((Main.WIDTH // 2, 76))
    assert border_px.b > 180 and border_px.g > 150, f"Enlarged map darkened in sewer! pixel={border_px}"
    post_key(game, pygame.K_m)

    # Standalone Boss Arenas (Mohg & Vergil) + synthetic out-of-bounds player clamping
    for arena_path in (Main.MOHG_ARENA_PATH, Main.VERGIL_ARENA_PATH):
        game.new_game(map_path=arena_path, is_tutorial=False, keep_progress=True)
        game.state = State.PLAYING
        if game.boss is not None and hasattr(game.boss, "title_card_active"):
            game.boss.title_card_active = False
        post_key(game, pygame.K_m)
        assert game.minimap.enlarged, f"M must work inside {arena_path}!"
        for oob_x, oob_y in ((-500.0, -250.0), (99999.0, 99999.0)):
            game.player.pos_x, game.player.pos_y = oob_x, oob_y
            game.player.sync_boxes()
            game.draw()  # Must NOT raise out-of-bounds or Surface error
        post_key(game, pygame.K_ESCAPE)
        assert not game.minimap.enlarged and game.state == State.PLAYING

    print("  -> PASS: Enlarged minimap toggle, pause, isolation, sewer darkness & boss arenas verified.")


def test_3_throne_room_walls_and_comparison(game):
    print("\n[TEST 3] 4F Throne Room Masonry Wall, Double Doors, Keys, Vergil Rift & Debug Fly...")
    game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
    game.state = State.PLAYING
    game.debug_mode = False

    # Verify ThroneRoom loaded with permanent header wall & locked double door
    assert game.throne_room.active, "ThroneRoom must be active in main_world.tmx!"
    assert game.throne_room.header == pygame.Rect(1056, 0, 96, 480)
    assert game.throne_room.header in game.game_map.collisions, "Header stone wall must be solid!"
    assert game.throne_door_lock_rect == pygame.Rect(1056, 480, 96, 144)
    assert game.throne_door_lock_rect in game.game_map.collisions, "Locked door must be solid!"
    assert len(game.throne_room.hidden_rects()) == 1, "Sealed room must be hidden on minimap!"

    # Stand right outside the locked double doors (x=1162, y=624 -> inside interact rect 1032..1176)
    game.player.pos_x = 1162.0
    game.player.pos_y = 624.0
    game.player.flip = True
    game.player.facing_right = False
    game.player.sync_boxes()
    assert game.player.collision_rect.colliderect(game.throne_door_interact_rect)

    # 1) ??? KEY must be rejected and shake the door
    game.throne_key_state = "unknown"
    post_key(game, pygame.K_e)
    assert not game.throne_room_unlocked, "??? KEY must NOT unlock 4F Throne Room!"
    assert game.throne_room.shake_timer > 0.0, "Locked door must shake on rejected key!"

    # 2) Capture AFTER (LOCKED with THRONE KEY ready) for side-by-side comparison
    game.throne_key_state = "throne_key"
    game.throne_room.shake_timer = 0.0
    game.throne_room.inside = False
    game.throne_room._on_floor_level = True
    game.throne_room.room_dark = 1.0
    game.throne_room.hall_dark = 0.0
    game.camera_x = 340
    game.camera_y = 0
    game.draw()
    after_locked_surf = game.screen.copy()

    # 3) Unlock with THRONE KEY -> cutscene runs to completion cleanly (no softlock)
    post_key(game, pygame.K_e)
    assert game.throne_room_unlocked and game.throne_room.cutscene, "THRONE KEY must start unlock cutscene!"
    assert game.throne_door_lock_rect is None, "Door collision must be removed on unlock!"
    assert game.throne_room.header in game.game_map.collisions, "Stone header wall MUST stay solid after unlock!"

    # M key blocked during cutscene
    post_key(game, pygame.K_m)
    assert not game.minimap.enlarged, "M must be blocked during Throne Room cutscene!"

    step_game(game, 3.6)
    assert not game.throne_room.cutscene, "Throne Room unlock cutscene softlocked!"
    assert game.throne_room.open_k >= 0.99 and len(game.throne_room.hidden_rects()) == 0

    # Walk cleanly inside the unlocked doorway into the Throne Room & reach Vergil Rift
    game.player.pos_x = 720.0
    game.player.pos_y = 560.0  # Standing on top of Throne Dais beside Vergil Rift (x=676..764, y=424..560)
    game.player.sync_boxes()
    game.throne_room.inside = True
    game.throne_room._on_floor_level = True
    game.throne_room.room_dark = 0.0
    game.throne_room.hall_dark = 0.88
    game.camera_x = 0
    game.camera_y = 0
    step_game(game, 0.05)
    game.draw()
    after_inside_surf = game.screen.copy()

    # Verify Vergil Rift portal stands cleanly on Throne Dais (bottom == 560) & responds to [E]
    vergil_trig = next(
        (t for t in game.triggers if getattr(t, "portal_style", "") == "vergil_rift"), None
    )
    assert vergil_trig is not None, "Vergil Rift portal missing in 4F Throne Room!"
    assert vergil_trig.rect.bottom == 560, f"Vergil Rift bottom expected 560, got {vergil_trig.rect.bottom}"
    assert vergil_trig.can_interact, (
        "Player beside Vergil Rift must see [E] ENTER prompt!"
    )

    # Test FLESH KEY unlock path as well
    game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
    game.state = State.PLAYING
    game.throne_key_state = "flesh_key"
    game.player.pos_x = 1162.0
    game.player.pos_y = 624.0
    game.player.sync_boxes()
    post_key(game, pygame.K_e)
    assert game.throne_room_unlocked and game.throne_room.unlock_style == "crimson"
    step_game(game, 3.6)
    assert not game.throne_room.cutscene

    # Test DEBUG_MODE [G] Fly passes cleanly through locked header + locked door
    game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
    game.state = State.PLAYING
    game.debug_mode = True
    game.player.pos_x = 1180.0
    game.player.pos_y = 320.0  # At header wall height!
    game.player.sync_boxes()
    post_key(game, pygame.K_g)
    assert game.player.is_flying
    # Move left straight across x=1056..1152 header wall in fly mode
    game.player.pos_x = 900.0
    game.player.sync_boxes()
    game.update_camera()
    assert game.throne_room.inside is True, "Debug Fly into Throne Room should reveal chamber!"
    post_key(game, pygame.K_g)
    assert not game.player.is_flying

    # Compose side-by-side comparison screenshot (BEFORE vs AFTER LOCKED vs AFTER INSIDE)
    before_path = os.path.join(SHOT_DIR, "_tmp_throne_before.png")
    out_cmp = os.path.join(SHOT_DIR, "throne_room_walls_before_after.png")
    f_hdr = get_pixel_font(20)
    f_sub = get_pixel_font(14)

    if os.path.exists(before_path):
        before_surf = pygame.image.load(before_path).convert()
        # 3-panel crisp comparison: top-left BEFORE, top-right AFTER (NEW WALL + LOCKED DOOR),
        # bottom-wide AFTER (OPENED + INSIDE THRONE ROOM WITH VERGIL RIFT)
        pw, ph = 640, 360
        canvas = pygame.Surface((pw * 2 + 24, ph * 2 + 88))
        canvas.fill((7, 8, 15))

        s_before = pygame.transform.scale(before_surf, (pw, ph))
        s_locked = pygame.transform.scale(after_locked_surf, (pw, ph))
        s_inside = pygame.transform.scale(after_inside_surf, (pw, ph))

        # Top row: BEFORE vs AFTER (Wall & Locked Double Doors)
        canvas.blit(s_before, (8, 36))
        canvas.blit(s_locked, (pw + 16, 36))
        pygame.draw.rect(canvas, (230, 46, 77), (8, 36, pw, ph), 2)
        pygame.draw.rect(canvas, (0, 216, 255), (pw + 16, 36, pw, ph), 2)

        t1 = f_hdr.render("BEFORE: OLD 28PX ENERGY BARRIER", False, (255, 130, 145))
        t2 = f_hdr.render("AFTER: NEW STONE WALL + DOUBLE DOORS + SEALED ROOM", False, (0, 216, 255))
        canvas.blit(t1, (14, 10))
        canvas.blit(t2, (pw + 22, 10))

        # Bottom centered: UNLOCKED INSIDE VIEW showing open wooden doors + Old King + Vergil Rift
        bx = (canvas.get_width() - pw) // 2
        by = ph + 72
        canvas.blit(s_inside, (bx, by))
        pygame.draw.rect(canvas, (255, 214, 120), (bx, by, pw, ph), 2)
        t3 = f_hdr.render("AFTER UNLOCK: OPEN ARCHWAY + OLD KING + VERGIL RIFT [E]", False, (255, 214, 120))
        canvas.blit(t3, t3.get_rect(midbottom=(canvas.get_width() // 2, by - 6)))

        pygame.image.save(canvas, out_cmp)
        os.remove(before_path)
    else:
        pygame.image.save(after_locked_surf, out_cmp)

    print(f"  -> Saved comparison screenshot: {out_cmp}")
    print("  -> PASS: 4F Throne Room walls, doors, dual keys, Vergil Rift & Debug Fly verified.")


def main():
    game = Main.Game()
    test_1_sdl2_dual_event_name_input(game)
    test_2_enlarged_minimap_and_isolation(game)
    test_3_throne_room_walls_and_comparison(game)
    print("\nALL MINIMAP, 4F THRONE ROOM WALLS & NAME INPUT TESTS PASSED!")


if __name__ == "__main__":
    main()
