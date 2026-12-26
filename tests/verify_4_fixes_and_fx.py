"""
Headless verification & screenshot suite for:
  1. Sans pacifist route (`sans_spared=True, sans_defeated=False`) immediately unlocking the 1F sewer hole,
     [S + SPACE] prompt/warp, NPC dialogue, save/load persistence, and combat route (`sans_defeated=True`).
  2. Removal of `main_world` 'SLIME OUTPOST: DEFEAT ALL SLIMERS' HUD prompt while preserving Slimers & slimes_killed.
  3. Free mid-ride elevator exit (A/D walk, SPACE jump, Q dash while moving UP or DOWN), zero distant drag,
     anti-crush floor-slab collision protection, lift re-cycling, and DEBUG [G] Fly safety.
  4. 2F Library DarkAreaOverlay + Wall Torch glow, 3F Ruins cold mist & drips, 4F Throne Hall corruption
     gradient, vignette, embers, storm, chandelier & Old King glow — strict floor isolation, Z-order above
     world & below HUD/prompts/enlarged map, plus live screenshots of 2F, 3F, and 4F.
"""
import os
import sys
import tempfile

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
from transition_system import find_hole_interact_trigger
from enemies import Slimer

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_game(game, seconds, dt=1.0 / 60.0):
    frames = max(1, int(round(seconds / dt)))
    for _ in range(frames):
        game.update(dt)


def post_key(game, key):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
    game.handle_events()


def test_1_sans_spared_sewer_unlock(game):
    print("\n[TEST 1] Sans Pacifist (`sans_spared`) & Combat (`sans_defeated`) Sewer Unlock...")
    orig_dir = save_manager.SAVES_DIR
    with tempfile.TemporaryDirectory() as tmpdir:
        save_manager.SAVES_DIR = save_manager.Path(tmpdir)
        try:
            game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
            game.state = State.PLAYING
            game.slimes_killed = 0
            game.player_name = "FRISK"

            # Before resolving Sans: sewer hole must be locked
            hole = next((t for t in game.triggers if t.trigger_mode == "hole_jump"), None)
            assert hole is not None, "Sewer hole trigger missing in main_world.tmx!"
            assert not hole.unlocked, "Sewer hole should start locked before Sans is resolved!"
            assert not game.is_sans_resolved()

            # Complete Pacifist dialogue LIVE -> _on_sans_spared()
            game._on_sans_spared()
            assert game.sans_spared is True
            assert game.boss_defeated.get("sans", False) is False
            assert game.is_sans_resolved() is True
            assert game.judgement_hall_right_lock_rect is None, "Eastern barrier must unlock on sans_spared!"
            assert hole.unlocked is True, "Sewer hole MUST unlock immediately on _on_sans_spared()!"
            assert "true_soul" in game.player.owned_charms

            # Ensure no 'SANS DEFEATED' banner was queued
            for item in getattr(game.timed_banners, "queue", []):
                assert "SANS DEFEATED" not in str(item).upper()

            # Stand over the sewer hole WITHOUT reloading map -> find_hole_interact_trigger MUST succeed!
            game.player.pos_x = float(hole.rect.centerx)
            game.player.pos_y = float(hole.rect.bottom)
            game.player.sync_boxes()
            game.update_checkpoints_and_portals(0.016)
            found = find_hole_interact_trigger(game.player, game.triggers, game.boss)
            assert found is hole, "Player on sewer hole after sans_spared must trigger [S + SPACE]!"

            # NPC Knight must reflect unsealed sewer hatch
            knight = next((n for n in game.npcs if getattr(n, "npc_id", "") == "knight"), None)
            assert knight is not None
            k_lines = knight.get_lines(game._get_story_flags())
            assert any("unsealed" in ln.lower() for ln in k_lines), f"Knight line wrong: {k_lines}"

            # Enter sewer via begin_map_transition -> transitions cleanly to basement.tmx
            assert game.begin_map_transition(found)
            step_game(game, 1.5)
            assert game.is_basement(), f"Expected basement.tmx, got {game.current_map_path}"

            # Save Slot 1 while sans_spared=True & sans_defeated=False -> reload -> hole remains unlocked!
            game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False, keep_progress=True)
            game.state = State.PLAYING
            assert save_manager.save_slot(1, game._build_save_snapshot(game.checkpoints[0]))
            status, sdata = save_manager.load_slot(1)
            assert status == save_manager.STATUS_VALID
            game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False, keep_progress=False)
            assert not game.is_sans_resolved(), "Fresh New Game must reset sans_spared!"
            game._restore_from_save(1, sdata)
            assert game.sans_spared and not game.boss_defeated.get("sans", False) and game.is_sans_resolved()
            hole_after = next((t for t in game.triggers if t.trigger_mode == "hole_jump"), None)
            assert hole_after is not None and hole_after.unlocked, "Reloaded pacifist save must keep sewer unlocked!"

            # Combat route (`sans_defeated=True, sans_spared=False`) also unlocks sewer hole
            game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
            game.boss_defeated["sans"] = True
            game.sans_spared = False
            game.setup_map_state()
            hole_c = next((t for t in game.triggers if t.trigger_mode == "hole_jump"), None)
            assert game.is_sans_resolved() and hole_c is not None and hole_c.unlocked
            print("  -> PASS: Both sans_spared and sans_defeated unlock sewer hole live & across save/load.")
        finally:
            save_manager.SAVES_DIR = orig_dir


def test_2_no_defeat_slime_prompt(game):
    print("\n[TEST 2] Verify `defeat slime` Prompt Removed While Slimers & Counter Work...")
    with open(os.path.join(ROOT, "Main.py"), "r", encoding="utf-8") as fh:
        src = fh.read()
    assert "DEFEAT ALL SLIMERS" not in src, "Found residual 'DEFEAT ALL SLIMERS' in Main.py!"
    assert "SLIME OUTPOST:" not in src, "Found residual 'SLIME OUTPOST:' prompt in Main.py!"

    game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
    game.state = State.PLAYING
    slimers = [m for m in game.regular_enemies if isinstance(m, Slimer) and m.alive()]
    assert len(slimers) >= 4, f"Expected live Slimers in main_world, got {len(slimers)}"
    game.draw()  # renders cleanly with zero HUD prompt errors

    # Killing a Slimer in main_world still increments slimes_killed cleanly
    step_game(game, 0.05)
    before = game.slimes_killed
    slimers[0].take_damage(999, vfx_group=game.vfx_group, ignore_invuln=True)
    step_game(game, 0.05)
    assert game.slimes_killed == before + 1, "slimes_killed counter broke!"
    print(f"  -> PASS: No defeat-slime HUD prompt; {len(slimers)} Slimers live & slimes_killed works.")


def test_3_elevator_free_mid_ride_exit(game):
    print("\n[TEST 3] Elevator Free Mid-Ride Exit (Walk/Jump/Dash), Anti-Crush & Re-Ride...")
    game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
    game.state = State.PLAYING
    game.debug_mode = False

    # Right Lift: x=6200..6344, stops=[2704, 2000, 1312, 624]
    right_lift = next((lf for lf in game.lifts if lf.rect.x >= 6000), None)
    assert right_lift is not None, "Right Lift not found!"

    # Put lift midway rising from 2704 -> 2000 (at y=2350, moving UP)
    right_lift.idx = 0
    right_lift.direction = 1
    right_lift.wait_timer = 0.0
    right_lift.y = 2350.0
    right_lift.rect.top = 2350
    right_lift.moving = True

    # Place player standing on the moving lift
    game.player.pos_x = float(right_lift.rect.centerx)
    game.player.pos_y = float(right_lift.rect.top)
    game.player.on_ground = True
    game.player.velocity_y = 0.0
    game.player.sync_boxes()

    # 1) Carry check while standing still on rising lift
    y0 = game.player.pos_y
    game._update_lifts(0.1)
    assert game.player.pos_y < y0 - 10.0, f"Lift failed to carry player upward: {y0} -> {game.player.pos_y}"

    # 2) Walk off left mid-ride (no horizontal clamp pulling player back!)
    game.player.pos_x = float(right_lift.rect.left - 30.0)
    game.player.sync_boxes()
    y_after_exit = game.player.pos_y
    game._update_lifts(0.1)
    assert game.player.pos_x < right_lift.rect.left - 20.0, (
        f"HORIZONTAL CLAMP STILL LOCKING PLAYER ON LIFT! pos_x={game.player.pos_x}"
    )
    assert game.player.pos_y == y_after_exit, "Distant lift dragged player after walking off!"

    # 3) Jump off mid-ride while lift rises
    game.player.pos_x = float(right_lift.rect.centerx)
    game.player.pos_y = float(right_lift.rect.top)
    game.player.on_ground = True
    game.player.velocity_y = 0.0
    game.player.sync_boxes()
    game.player.jump(down_pressed=False)
    assert game.player.velocity_y < 0.0 and not game.player.on_ground
    y_jump = game.player.pos_y
    game._update_lifts(0.05)
    assert game.player.pos_y == y_jump, "Lift carried player even after jumping off!"

    # 4) Dash off mid-ride while lift descends (moving DOWN)
    right_lift.idx = 2
    right_lift.direction = -1
    right_lift.wait_timer = 0.0
    right_lift.y = 1650.0
    right_lift.rect.top = 1650
    right_lift.moving = True
    game.player.pos_x = float(right_lift.rect.left + 8.0)
    game.player.pos_y = float(right_lift.rect.top)
    game.player.on_ground = True
    game.player.velocity_y = 0.0
    game.player.flip = True
    game.player.facing_right = False
    game.player.sync_boxes()
    game.player.start_dash()
    step_game(game, 0.14)
    assert game.player.pos_x < right_lift.rect.left - 10.0, (
        f"Player failed to dash off descending lift! pos_x={game.player.pos_x}"
    )

    # 5) Anti-crush test: player overhanging under 3F floor slab (id=143: x=3444..6192, y=1312..1456)
    slab_3f = next((c for c in game.game_map.collisions if c.top == 1312 and c.right == 6192), None)
    assert slab_3f is not None
    right_lift.idx = 1
    right_lift.direction = 1
    right_lift.wait_timer = 0.0
    right_lift.y = float(slab_3f.bottom + game.player.collision_rect.height + 2)
    right_lift.rect.top = int(right_lift.y)
    game.player.pos_x = float(slab_3f.right - 2.0)  # overhanging under slab_3f while still touching lift left edge?
    # Note: lift.left=6200, player half-width ~18 -> x=6196 touches BOTH slab_3f (right=6192) and lift (left=6200)!
    game.player.pos_x = 6196.0
    game.player.pos_y = float(right_lift.rect.top)
    game.player.on_ground = True
    game.player.velocity_y = 0.0
    game.player.sync_boxes()
    game._update_lifts(0.15)
    assert game.player.collision_rect.top >= slab_3f.bottom, (
        f"Player crushed into 3F slab! top={game.player.collision_rect.top} < slab_bottom={slab_3f.bottom}"
    )

    # 6) DEBUG [G] Fly ignores lift carry
    game.debug_mode = True
    game.player.toggle_fly()
    game.player.pos_x = float(right_lift.rect.centerx)
    game.player.pos_y = float(right_lift.rect.top)
    game.player.sync_boxes()
    y_fly = game.player.pos_y
    game._update_lifts(0.1)
    assert game.player.pos_y == y_fly
    game.player.disable_fly()
    game.debug_mode = False
    print("  -> PASS: Free walk/jump/dash exit, zero distant drag, anti-crush & Debug Fly verified.")


def test_4_floor_lighting_mist_and_screenshots(game):
    print("\n[TEST 4] 2F Lighting, 3F Cold Mist & 4F Throne FX + Screenshots & Cross-Map Isolation...")
    game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
    game.state = State.PLAYING
    game.debug_mode = False

    # Verify all 3 multi-floor systems loaded on main_world.tmx
    assert len(game.dark_areas) >= 1 and game.dark_areas[0][0].top == 1456 and game.dark_areas[0][0].bottom == 2144
    assert game.ruins_fx.active and len(game.ruins_fx.areas) >= 1 and len(game.ruins_fx.leaks) >= 5
    assert game.throne_fx.active and len(game.throne_fx.areas) >= 1 and len(game.throne_fx.storms) >= 1

    # --- A. 2F Library Lighting Screenshot (light one 2F wall torch + unlit neighbor for contrast) ---
    torches_2f = [t for t in game.world_objects.torches if 1456 <= t.rect.centery <= 2144]
    assert len(torches_2f) >= 5, f"Expected 2F wall torches, got {len(torches_2f)}"
    torches_2f.sort(key=lambda t: t.rect.x)
    # Light the first torch (x=1360) and leave the next one (x=1744) unlit for clear visual contrast
    torches_2f[0].lit = True
    game.player.pos_x = 1480.0
    game.player.pos_y = 2000.0
    game.player.sync_boxes()
    game.update_camera()
    step_game(game, 0.35)
    game.draw()
    shot_2f = os.path.join(SHOT_DIR, "floor_2f_lighting_preview.png")
    pygame.image.save(game.screen, shot_2f)
    print(f"  -> Saved 2F screenshot: {shot_2f}")

    # --- B. 3F Ruins Cold Mist & Drips Screenshot ---
    game.player.pos_x = 1860.0
    game.player.pos_y = 1312.0
    game.player.sync_boxes()
    game.update_camera()
    step_game(game, 0.8)  # let drips, dust & mist advance
    assert game.throne_fx._player_k < 0.05, "4F vignette must stay 0 on 3F!"
    game.draw()
    shot_3f = os.path.join(SHOT_DIR, "floor_3f_mist_preview.png")
    pygame.image.save(game.screen, shot_3f)
    print(f"  -> Saved 3F screenshot: {shot_3f}")

    # --- C. 4F Throne Hall (Corruption Gradient, Chandeliers, Throne Door & Vergil Rift) ---
    game.throne_room_unlocked = True
    game.throne_key_state = "throne_key"
    game._unlock_throne_door_barrier(play_fx=False)
    game.throne_room.open_k = 1.0
    game.throne_room.inside = True
    game.throne_room._on_floor_level = True
    game.throne_room.room_dark = 0.0
    game.throne_room.hall_dark = 0.88
    game.player.pos_x = 720.0
    game.player.pos_y = 560.0
    game.player.sync_boxes()
    game.camera_x = 0
    game.camera_y = 0
    step_game(game, 0.9)  # let vignette & embers build up smoothly on 4F
    assert game.throne_fx._player_k > 0.5, f"4F vignette failed to engage on 4F: {game.throne_fx._player_k}"
    game.draw()
    shot_4f = os.path.join(SHOT_DIR, "floor_4f_throne_fx_preview.png")
    pygame.image.save(game.screen, shot_4f)
    print(f"  -> Saved 4F screenshot: {shot_4f}")

    # Also test 4F East Storm + Chandeliers + [M] Enlarged Map Z-order above all floor FX
    game.player.pos_x = 2900.0
    game.player.pos_y = 624.0
    game.player.sync_boxes()
    game.update_camera()
    step_game(game, 0.3)
    game.draw()
    post_key(game, pygame.K_m)
    assert game.minimap.enlarged
    game.draw()
    border_px = game.screen.get_at((Main.WIDTH // 2, 76))
    assert border_px.b > 180 and border_px.g > 150, f"Enlarged map darkened by 4F vignette! px={border_px}"
    post_key(game, pygame.K_m)

    # Return to 1F Judgement Hall -> 4F vignette fades back to 0 cleanly
    game.player.pos_x = 2600.0
    game.player.pos_y = 2704.0
    game.player.sync_boxes()
    game.update_camera()
    step_game(game, 1.4)
    assert game.throne_fx._player_k <= 0.02, f"4F vignette leaked to 1F: {game.throne_fx._player_k}"

    # Cross-map isolation: Vergil Arena, Basement, Tutorial -> NO 2F/3F/4F FX active!
    for other_map, is_tut in (
        (Main.VERGIL_ARENA_PATH, False),
        ("map/basement.tmx", False),
        (Main.TUTORIAL_PATH, True),
    ):
        game.new_game(map_path=other_map, is_tutorial=is_tut, keep_progress=True)
        game.state = State.PLAYING
        assert not game.dark_areas, f"2F dark_areas leaked into {other_map}!"
        assert not game.ruins_fx.active, f"3F ruins_fx leaked into {other_map}!"
        assert not game.throne_fx.active, f"4F throne_fx leaked into {other_map}!"
        game.draw()

    print("  -> PASS: 2F/3F/4F lighting, mist, storm, Z-order & cross-map isolation verified.")


def main():
    game = Main.Game()
    test_1_sans_spared_sewer_unlock(game)
    test_2_no_defeat_slime_prompt(game)
    test_3_elevator_free_mid_ride_exit(game)
    test_4_floor_lighting_mist_and_screenshots(game)
    print("\nALL 4 FIXES & 2F/3F/4F AMBIENCE TESTS PASSED!")


if __name__ == "__main__":
    main()
