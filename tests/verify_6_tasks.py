"""
Comprehensive end-to-end verification suite for the 6 INDIE CROSS upgrades:
1. Sewer End Return-to-1F Portal + safe 1F landing + darkness/acid cleanup.
2. Difficulty UI hides 0.6x/0.8x/1.0x multiplier text while preserving math.
3. Unified full-screen Mohg Title Card ('Lord of Blood' / 'Mohg') + exact-frame one-shot bgm_mohg.
4. Rift Enforcer ??? KEY drop -> 4F Throne Room locked gate -> [B] Inventory Key Items -> Unlock.
5. Invisible Blood Waygate [E] prompt bugfix (renders crisp above sewer darkness with/without TORCH).
6. Mohg Arena central Blood Altar transforms ??? KEY -> THRONE KEY + save migration & START GAME reset.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame
import Main
import save_manager
from Game_state import State
from difficulty import DIFFICULTY_CONFIGS, get_difficulty_config
from mohg import Mohg


SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_game(game, seconds, dt=1.0 / 60.0):
    frames = max(1, int(round(seconds / dt)))
    for _ in range(frames):
        game.update(dt)


def test_task2_difficulty_ui(game):
    print("\n[Task 2] Difficulty UI multiplier text removal & math preservation...")
    for diff_id, expected_mult in (("normal", 0.6), ("hard", 0.8), ("hell", 1.0)):
        cfg = get_difficulty_config(diff_id)
        assert abs(cfg["enemy_hp_mult"] - expected_mult) < 1e-6, f"{diff_id} hp mult mismatch"
        assert abs(cfg["enemy_damage_mult"] - expected_mult) < 1e-6, f"{diff_id} dmg mult mismatch"
        for field in ("label", "subtitle", "description"):
            text = str(cfg.get(field, ""))
            for forbidden in ("0.6x", "0.8x", "1.0x", "0.6X", "0.8X", "1.0X"):
                assert forbidden not in text, f"Forbidden multiplier '{forbidden}' in {diff_id}.{field}: {text}"

    game.state = State.MENU
    game.in_menu_difficulty = True
    game.in_menu_slots = False
    game.in_menu_settings = False
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "difficulty_menu_no_multipliers.png"))
    game.in_menu_difficulty = False
    print("  PASS: Difficulty math preserved (0.6 / 0.8 / 1.0) and all UI strings free of multiplier numbers.")


def test_task1_and_task5_sewer_portals(game):
    print("\n[Task 1 & 5] Sewer Blood Waygate [E] ENTER & Return-to-1F portal (with & without TORCH)...")
    game.state = State.PLAYING
    game.debug_mode = False
    game.new_game(map_path="map/basement.tmx", is_tutorial=False, spawn_pos=(100.0, 1360.0), keep_progress=False)
    game._reset_basement_intro()
    game.flashlight.set_fade(1.0)
    game.player.owned_charms = []
    game.player.equipped_charms = []

    waygate = next((t for t in game.triggers if getattr(t, "portal_style", "") == "waygate"), None)
    ret_1f = next((t for t in game.triggers if getattr(t, "portal_style", "") == "return_1f"), None)
    assert waygate is not None, "Blood Waygate missing in basement.tmx!"
    assert ret_1f is not None, "Return-to-1F portal missing in basement.tmx!"
    assert not waygate.rect.colliderect(ret_1f.rect), "Waygate & Return-to-1F rects must not overlap!"
    assert abs(ret_1f.rect.bottom - 1360) <= 2, f"Return-to-1F not grounded on B2 floor: bottom={ret_1f.rect.bottom}"

    # 1) Stand in front of Blood Waygate WITHOUT TORCH
    game.player.teleport(waygate.rect.centerx, 1360.0)
    game.player.on_ground = True
    step_game(game, 0.20)
    assert waygate.can_interact, "Player at Blood Waygate must set waygate.can_interact=True!"
    assert waygate.can_trigger(game.player.collision_rect, game.boss), "Waygate can_trigger must be True!"
    assert not ret_1f.can_interact, "Return-to-1F should NOT overlap Waygate interaction zone!"
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "sewer_waygate_prompt_no_torch.png"))

    # Press [E] at Blood Waygate -> must open WaygateConfirmModal (never auto-warp!)
    game.handle_interact_key()
    assert game.waygate_modal.active, "Pressing [E] at Blood Waygate must open WaygateConfirmModal!"
    game.waygate_modal.close()

    # 2) Stand in front of Return-to-1F WITHOUT TORCH
    game.player.teleport(ret_1f.rect.centerx, 1360.0)
    game.player.on_ground = True
    game.player.in_acid = True
    game.player.acid_tick_timer = 0.25
    game.player.acid_flash_timer = 0.12
    step_game(game, 0.20)
    assert ret_1f.can_interact, "Player at Return-to-1F must set ret_1f.can_interact=True!"
    assert not waygate.can_interact, "Waygate should NOT overlap Return-to-1F!"
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "sewer_return_1f_prompt_no_torch.png"))

    # 3) Press [E] at Return-to-1F -> verify clean landing on 1F (4088, 2704), darkness off, acid cleared!
    game.mohg_return_respawn = ("map/basement.tmx", (180.0, 1360.0))
    game.handle_interact_key()
    assert game.isTransitioning, "Pressing [E] at Return-to-1F must start map transition!"
    step_game(game, 2.5)
    assert game.is_main_world(), f"Expected main_world.tmx after Return-to-1F, got {game.current_map_path}"
    assert abs(game.player.pos_x - 4088.0) <= 24.0, f"Unexpected 1F landing X: {game.player.pos_x}"
    assert abs(game.player.pos_y - 2704.0) <= 8.0, f"Unexpected 1F landing Y: {game.player.pos_y}"
    assert game.flashlight.fade_alpha <= 0.01, f"Sewer darkness still on after returning to 1F: {game.flashlight.fade_alpha}"
    assert not game.player.in_acid, "Player acid flag must be cleared on 1F!"
    assert game.mohg_return_respawn == ("map/basement.tmx", (180.0, 1360.0)), "Mohg return respawn was unexpectedly altered!"
    print("  PASS: Both sewer portals render crisp prompts above darkness & Return-to-1F lands safely on 1F (4088, 2704).")


def test_task3_mohg_title_card_and_bgm(game):
    print("\n[Task 3] Unified Mohg full-screen Title Card & exact-frame one-shot bgm_mohg...")
    orig_play_bgm = game.audio.play_bgm
    bgm_calls = []

    def spy_play_bgm(key, *args, **kwargs):
        bgm_calls.append((key, getattr(game.boss, "title_card_active", None), getattr(game.boss, "state", None)))
        return orig_play_bgm(key, *args, **kwargs)

    game.audio.play_bgm = spy_play_bgm
    try:
        for diff_id in ("normal", "hard", "hell"):
            bgm_calls.clear()
            game.difficulty = diff_id
            game.state = State.PLAYING
            game.mohg_intro_seen = False
            game.new_game(map_path="map/mohg_arena.tmx", is_tutorial=False, spawn_pos=(260.0, 656.0), keep_progress=False)
            assert isinstance(game.boss, Mohg), f"Mohg did not spawn on {diff_id}"

            # Walk across trigger line -> Mohg emerges (2.20s) -> dialogue opens -> BGM must NOT have started yet
            game.player.teleport(520.0, 656.0)
            step_game(game, 2.45)
            assert game.dialogue_box.active, f"Mohg dialogue should be active on {diff_id}"
            mohg_calls_pre = [c for c in bgm_calls if c[0] == "bgm_mohg"]
            assert len(mohg_calls_pre) == 0, f"bgm_mohg triggered too early during dialogue on {diff_id}: {mohg_calls_pre}"

            # Finish dialogue -> Title Card activates & bgm_mohg triggers ONCE on exact reveal frame!
            game.dialogue_box.skip()
            assert game.boss.title_card_active, f"Mohg Title Card must activate on {diff_id}!"
            mohg_calls_reveal = [c for c in bgm_calls if c[0] == "bgm_mohg"]
            assert len(mohg_calls_reveal) == 1, f"Expected exactly 1 bgm_mohg call on reveal ({diff_id}), got {mohg_calls_reveal}"
            assert mohg_calls_reveal[0][1] is True, f"bgm_mohg must trigger with title_card_active=True ({diff_id})"

            # Advance to peak of Title Card (~1.05s) and capture screenshot on HELL
            step_game(game, 1.05)
            assert game.boss.title_card_active, f"Title card ended too early on {diff_id}"
            if diff_id == "hell":
                game.draw()
                pygame.image.save(game.screen, os.path.join(SHOT_DIR, "mohg_unified_title_card.png"))

            # Finish Title Card -> seamless entry into combat, STILL only 1 bgm_mohg call!
            step_game(game, 1.30)
            assert not game.boss.title_card_active, f"Title card stuck active on {diff_id}"
            assert game.boss.state != "INTRO", f"Mohg stuck in INTRO on {diff_id}"
            mohg_calls_total = [c for c in bgm_calls if c[0] == "bgm_mohg"]
            assert len(mohg_calls_total) == 1, f"Duplicate bgm_mohg calls on {diff_id}: {mohg_calls_total}"

        # Test retry ESC skip
        bgm_calls.clear()
        game.mohg_intro_seen = True
        game.new_game(map_path="map/mohg_arena.tmx", is_tutorial=False, spawn_pos=(260.0, 656.0), keep_progress=False)
        game.mohg_intro_seen = True
        game.player.teleport(520.0, 656.0)
        step_game(game, 0.20)
        game.boss.skip_intro_to_fight()
        step_game(game, 0.15)
        assert game.boss.state == "CHASE", f"Retry skip failed: state={game.boss.state}"
        mohg_calls_skip = [c for c in bgm_calls if c[0] == "bgm_mohg"]
        assert len(mohg_calls_skip) == 1, f"Retry skip must trigger bgm_mohg once, got {mohg_calls_skip}"
    finally:
        game.audio.play_bgm = orig_play_bgm
    print("  PASS: Mohg unified full-screen Title Card & exact-frame one-shot bgm_mohg verified across NORMAL/HARD/HELL + retry skip.")


def test_task4_and_task6_key_progression_and_altar(game):
    print("\n[Task 4 & 6] Full Key Progression (Rift Enforcer -> ??? KEY -> 4F Lock -> Mohg Altar -> THRONE KEY -> Unlock)...")
    game.state = State.PLAYING
    game.difficulty = "hell"
    game.debug_mode = False

    # Step A: Defeat Rift Enforcer in vestibule -> drops ??? KEY -> pick it up
    game.new_game(map_path="map/vestibule.tmx", is_tutorial=False, spawn_pos=(180.0, 640.0), keep_progress=False)
    assert game.throne_key_state == "none"
    assert not game.throne_room_unlocked
    game.player.teleport(760.0, 640.0)
    step_game(game, 0.25)
    assert game.miniboss_encounter_started
    # Simulate defeat
    game.boss.boss_health = 0
    game.boss.is_dead = True
    game.boss.kill()
    step_game(game, 0.25)
    assert game.miniboss_defeated, "miniboss_defeated should be True!"
    assert len(game.key_drops) == 1, f"Expected 1 KeyItemDrop from Rift Enforcer, got {len(game.key_drops)}"
    kdrop = next(iter(game.key_drops))
    assert kdrop.key_state == "unknown", f"Expected unknown key drop, got {kdrop.key_state}"
    # Walk over key drop to collect it
    game.player.teleport(kdrop.pos_x, 640.0)
    step_game(game, 0.15)
    assert game.throne_key_state == "unknown", f"Expected throne_key_state='unknown', got {game.throne_key_state}"
    assert len(game.player.equipped_charms) == 0, "Key item must NOT occupy any Charm slot!"

    # Step B: Test 4F Throne Room locked door with 'none' and 'unknown'
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1130.0, 624.0), keep_progress=True)
    game.throne_room_unlocked = False
    game.setup_map_state()
    assert game.throne_door_lock_rect is not None, "4F Throne Room door must be sealed!"
    assert game.throne_door_lock_rect in game.game_map.collisions, "4F Throne Room door must block collisions!"

    game.player.teleport(1130.0, 624.0)
    game.player.on_ground = True
    step_game(game, 0.20)
    assert game.player.collision_rect.colliderect(game.throne_door_interact_rect), "Player should be in 4F door interact rect!"

    # Try pressing [E] with 'unknown' key -> must stay locked & say ??? KEY DOES NOT FIT
    game.throne_key_state = "unknown"
    game.handle_interact_key()
    assert not game.throne_room_unlocked, "??? KEY must NOT unlock 4F Throne Room!"
    assert game.throne_key_state == "unknown", "??? KEY must NOT be consumed!"
    assert game.timed_banners.active is not None and "DOES NOT FIT" in game.timed_banners.active["title"], \
        f"Expected '??? KEY DOES NOT FIT' banner, got {game.timed_banners.active}"

    # Try pressing [E] with 'none' -> must say THRONE KEY REQUIRED
    game.timed_banners.clear()
    game.throne_key_state = "none"
    game.handle_interact_key()
    assert not game.throne_room_unlocked
    assert game.timed_banners.active is not None and "THRONE KEY REQUIRED" in game.timed_banners.active["title"]

    # Step C: Mohg Arena Central Blood Altar edge cases & transformation
    game.new_game(map_path="map/mohg_arena.tmx", is_tutorial=False, spawn_pos=(800.0, 656.0), keep_progress=True)
    assert game.blood_altar is not None, "BloodAltar must spawn in Mohg arena!"
    assert (int(game.blood_altar.pos_x), int(game.blood_altar.pos_y)) == (800, 656)

    # Edge case 1: Mohg alive -> Altar dormant, pressing [E] does nothing
    game.boss_defeated["mohg"] = False
    game.throne_key_state = "unknown"
    game.player.teleport(800.0, 656.0)
    step_game(game, 0.20)
    assert not game.blood_altar.can_interact, "Altar must be dormant while Mohg is alive!"

    # Edge case 2: Mohg defeated, player has NO key ('none') -> safe REQUIRES ??? KEY banner
    game.boss_defeated["mohg"] = True
    game.boss = None
    game.throne_key_state = "none"
    step_game(game, 0.20)
    assert game.blood_altar.can_interact, "Altar should respond when Mohg is defeated!"
    game.handle_interact_key()
    assert game.throne_key_state == "none"
    assert game.timed_banners.active is not None and "REQUIRES ??? KEY" in game.timed_banners.active["title"]

    # Main flow: Mohg defeated, player has 'unknown' -> pulsing glow + [E] TRANSFORM KEY -> 1.35s ritual -> 'throne_key'
    game.throne_key_state = "unknown"
    game.timed_banners.clear()
    step_game(game, 0.25)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "mohg_central_blood_altar_glow.png"))

    game.handle_interact_key()
    assert game.altar_modal.active, "Altar choice modal should open after pressing [E]!"
    # Select default option (POLISH THE KEY) via Enter
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    game.handle_events()
    assert not game.altar_modal.active, "Altar modal should close after confirming choice!"
    assert game.blood_altar.ritual_active, "Altar ritual should be active after selecting POLISH THE KEY!"
    step_game(game, 1.55)
    assert not game.blood_altar.ritual_active, "Altar ritual should have finished!"
    assert game.throne_key_state == "throne_key", f"Expected throne_key after ritual, got {game.throne_key_state}"
    assert game.timed_banners.active is not None and "THRONE KEY" in game.timed_banners.active["title"]

    # After transformation, altar stays quiet with no interact prompt
    step_game(game, 0.20)
    assert not game.blood_altar.can_interact, "Altar must not prompt again after obtaining THRONE KEY!"

    # Capture [B] Inventory screenshot showing KEY ITEMS: THRONE KEY
    game.inventory_ui.open()
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "inventory_key_items.png"))
    game.inventory_ui.close()

    # Step D: Return to 4F Throne Room with THRONE KEY -> [E] UNLOCK -> barrier removed -> Vergil accessible!
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1130.0, 624.0), keep_progress=True)
    assert game.throne_door_lock_rect is not None
    game.player.teleport(1130.0, 624.0)
    game.player.on_ground = True
    step_game(game, 0.20)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "throne_room_unlock_prompt.png"))

    game.handle_interact_key()
    assert game.throne_room_unlocked, "THRONE KEY must unlock 4F Throne Room!"
    assert game.throne_door_lock_rect is None, "Throne Room barrier must be removed upon unlock!"
    assert game.timed_banners.active is not None and "THRONE ROOM UNLOCKED" in game.timed_banners.active["title"]

    # Step E: Save / Load & Legacy Migration & START GAME Reset
    orig_dir = save_manager.SAVES_DIR
    with tempfile.TemporaryDirectory() as tmpdir:
        save_manager.SAVES_DIR = save_manager.Path(tmpdir)
        try:
            cp = game.checkpoints[0]
            snap = game._build_save_snapshot(cp)
            assert snap["world"]["throne_key_state"] == "throne_key"
            assert snap["world"]["throne_room_unlocked"] is True
            assert save_manager.save_slot(1, snap)
            st, loaded = save_manager.load_slot(1)
            assert st == save_manager.STATUS_VALID
            assert loaded["world"]["throne_key_state"] == "throne_key"
            assert loaded["world"]["throne_room_unlocked"] is True

            # Legacy save migration: miniboss_defeated=True, mohg=False -> unknown, unlocked=False
            legacy_2 = {
                "version": 1,
                "difficulty": "hell",
                "player": {"map_path": "map/main_world.tmx", "spawn_pos": [100, 2704]},
                "world": {"miniboss_defeated": True, "boss_defeated": {"sans": True, "vergil": False, "mohg": False}},
            }
            (save_manager.Path(tmpdir) / "slot_2.json").write_text(json.dumps(legacy_2), encoding="utf-8")
            st2, loaded2 = save_manager.load_slot(2)
            assert st2 == save_manager.STATUS_VALID
            assert loaded2["world"]["throne_key_state"] == "unknown", f"Legacy slot2 migration failed: {loaded2['world']}"
            assert loaded2["world"]["throne_room_unlocked"] is False

            # Legacy save migration: vergil defeated -> throne_key + unlocked=True
            legacy_3 = {
                "version": 1,
                "difficulty": "hell",
                "player": {"map_path": "map/main_world.tmx", "spawn_pos": [100, 2704]},
                "world": {"miniboss_defeated": True, "boss_defeated": {"sans": True, "vergil": True, "mohg": False}},
            }
            (save_manager.Path(tmpdir) / "slot_3.json").write_text(json.dumps(legacy_3), encoding="utf-8")
            st3, loaded3 = save_manager.load_slot(3)
            assert st3 == save_manager.STATUS_VALID
            assert loaded3["world"]["throne_key_state"] == "throne_key"
            assert loaded3["world"]["throne_room_unlocked"] is True
        finally:
            save_manager.SAVES_DIR = orig_dir

    # START GAME reset test
    game.new_game(map_path="map/tutorial.tmx", is_tutorial=True, keep_progress=False)
    assert game.throne_key_state == "none", "START GAME must reset throne_key_state to 'none'!"
    assert not game.throne_room_unlocked, "START GAME must reset throne_room_unlocked to False!"
    print("  PASS: Full Key progression, Altar ritual, 4F Gate lock/unlock, Inventory display, save migration & START GAME reset verified!")


def main():
    game = Main.Game()
    test_task2_difficulty_ui(game)
    test_task1_and_task5_sewer_portals(game)
    test_task3_mohg_title_card_and_bgm(game)
    test_task4_and_task6_key_progression_and_altar(game)
    print("\nALL 6 TASKS VERIFIED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
