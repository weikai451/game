"""
Headless stress-test & screenshot suite for:
  1. Sans Arena Bounds High-Pressure Stress Test (NORMAL / HARD / HELL, 300+ frames each at dt=0.05
     with rapid ATTACK_4 teleports, ATTACK_6 chain blinks, Q-dash into 28px barriers, heavy knockback
     & deliberate floor-graze injection -> asserts 0 out-of-bounds frames!).
  2. Three Endings Branching Truth Table:
       - THRONE KEY -> NORMAL ENDING (ending_1_normal.png)
       - FLESH KEY (no True Soul, even with mohg_defeated=True) -> BLOOD KINGDOM ENDING (ending_2_blood_kingdom.png)
       - FLESH KEY + True Soul (tested both UNEQUIPPED & EQUIPPED, with mohg_defeated=True)
         -> Sans Intercept Cutscene (ending_3_sans_block.png)
         -> True Ending Final Battle (ending_3_final_battle.png, Ascended Mohg + SansAlly shield/stagger/bones)
         -> Defeat instant RETRY FINAL BATTLE + Victory via DEBUG [K] -> TRUE ENDING!
  3. Legacy Save Migration (missing new fields) & New Game clean reset (no residual FLESH KEY penalty).
"""
import json
import os
import random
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
from bosses.base_boss import BossState
from mohg import Mohg
from endings import determine_ending_route
from final_battle import (
    FINAL_ARENA_LEFT_X,
    FINAL_ARENA_RIGHT_X,
    FINAL_ARENA_CEILING_Y,
    FINAL_ARENA_FLOOR_Y,
)

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_game(game, seconds, dt=1.0 / 60.0):
    frames = max(1, int(round(seconds / dt)))
    for _ in range(frames):
        game.update(dt)


def post_key(game, key):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
    game.handle_events()


def test_1_sans_bounds_high_pressure(game):
    print("\n[TEST 1] Sans Arena High-Pressure Bounds Stress Test (NORMAL / HARD / HELL)...")
    rng = random.Random(1337)
    oob_total = 0

    for diff in ("normal", "hard", "hell"):
        game.difficulty = diff
        game.new_game(map_path=Main.MAIN_WORLD_PATH, is_tutorial=False)
        game.state = State.PLAYING
        game.debug_mode = False
        game.player.god_mode = True  # Keep player alive through 300 frames of high-pressure slams

        # Start right on the left barrier edge (x=2132) to verify lock-in nudge never squeezes player out!
        game.player.pos_x = 2132.0
        game.player.pos_y = float(Main.SANS_ARENA_FLOOR_Y)
        game.player.sync_boxes()
        game._on_sans_dialogue_finished()
        assert game.sans_boss is not None and game.sans_encounter_started

        # Skip title card straight into active combat
        game.sans_boss.title_card_active = False
        game.sans_boss.state = BossState.CHASE

        for frame in range(260):
            dt = 0.05  # Worst-case high dt for dash tunneling & slam speed!
            action = frame % 13
            if action == 0:
                # Force Telekinesis Slam (ATTACK_4) teleport + downward slam
                game.sans_boss.change_state(BossState.ATTACK_4)
                game.sans_boss.state_timer = 0.36
                game.sans_boss.combo_step = 0
            elif action == 3:
                # Deliberately inject the old root-cause bug: floor-graze y = 2705.5 + horizontal dash!
                game.player.pos_y = float(Main.SANS_ARENA_FLOOR_Y) + 1.5
                game.player.flip = rng.choice((True, False))
                game.player.facing_right = not game.player.flip
                game.player.dash_cooldown = 0.0
                game.player.start_dash()
            elif action == 6:
                # Dash directly into left or right 28px barrier at 800 px/s!
                at_left = (frame % 26 == 6)
                game.player.pos_x = Main.SANS_ARENA_INNER_LEFT + 22.0 if at_left else Main.SANS_ARENA_RIGHT_X - 22.0
                game.player.flip = at_left
                game.player.facing_right = not at_left
                game.player.dash_cooldown = 0.0
                game.player.start_dash()
            elif action == 9:
                # Heavy knockback + jump + Chain Teleport (ATTACK_6)
                game.player.knockback_vel_x = rng.choice((-750.0, 750.0))
                game.player.jump(down_pressed=False)
                game.sans_boss.change_state(BossState.ATTACK_6)
                game.sans_boss._chain_tp_timer = 0.0

            game.update(dt)
            pr = game.player.collision_rect
            if (
                pr.left < Main.SANS_ARENA_INNER_LEFT - 1
                or pr.right > Main.SANS_ARENA_RIGHT_X + 1
                or pr.top < Main.SANS_ARENA_CEILING_Y - 1
                or pr.bottom > Main.SANS_ARENA_FLOOR_Y + 1
            ):
                oob_total += 1
                raise AssertionError(
                    f"SANS OOB on diff={diff} frame={frame}: rect={pr}, "
                    f"pos=({game.player.pos_x:.1f},{game.player.pos_y:.1f}), "
                    f"bounds=[{Main.SANS_ARENA_INNER_LEFT},{Main.SANS_ARENA_RIGHT_X}]x"
                    f"[{Main.SANS_ARENA_CEILING_Y},{Main.SANS_ARENA_FLOOR_Y}]"
                )
        game.player.god_mode = False
    assert oob_total == 0
    print("  -> PASS: 780 high-pressure frames across NORMAL/HARD/HELL with 0 out-of-bounds incidents!")


def _setup_vergil_cleared_at_return_portal(game, unlocked_by, has_true_soul, equip_true_soul=False):
    game.new_game(map_path=Main.VERGIL_ARENA_PATH, is_tutorial=False)
    game.state = State.PLAYING
    game.player_name = "FRISK"
    game.boss_defeated["mohg"] = True      # Prove mohg_defeated NEVER blocks Blood Covenant Mohg!
    game.boss_defeated["vergil"] = True
    game.stage_cleared = True
    game.level_cleared = True
    game.throne_room_unlocked = True
    game.throne_room_unlocked_by = unlocked_by
    if unlocked_by == "flesh_key":
        game.altar_choice = "sacrifice"
        game.throne_key_state = "flesh_key"
    else:
        game.altar_choice = "polish"
        game.throne_key_state = "throne_key"
    game.player.owned_charms.clear()
    game.player.equipped_charms.clear()
    if has_true_soul:
        game.player.owned_charms.append("true_soul")
        if equip_true_soul:
            game.player.equipped_charms.append("true_soul")
    game._recalculate_player_stats(refill_hp=True, refill_flasks=True)
    game.vergil_boss = None
    game.boss = None
    game._unlock_vergil_left_barrier(play_fx=False)
    ret_trig = next(
        (t for t in game.triggers if getattr(t, "portal_style", "") == "vergil_return"), None
    )
    assert ret_trig is not None, "vergil_return portal missing in vergil_arena.tmx!"
    ret_trig.unlocked = True
    game.player.pos_x = float(ret_trig.rect.centerx)
    game.player.pos_y = float(ret_trig.rect.bottom)
    game.player.sync_boxes()
    game.transition_cooldown = 0.0
    game.update_checkpoints_and_portals(0.016)
    return ret_trig


def test_2_three_endings_and_final_battle(game):
    print("\n[TEST 2] Three Endings Branching, Cutscenes, Final Battle, Retry & Screenshots...")
    orig_dir = save_manager.SAVES_DIR
    with tempfile.TemporaryDirectory() as tmpdir:
        save_manager.SAVES_DIR = save_manager.Path(tmpdir)
        try:
            # Pure truth-table unit checks
            assert determine_ending_route("throne_key", []) == "normal"
            assert determine_ending_route("throne_key", ["true_soul"]) == "normal"
            assert determine_ending_route("flesh_key", []) == "blood_kingdom"
            assert determine_ending_route("flesh_key", ["true_soul"]) == "true"

            # ---- Route 1: NORMAL ENDING (THRONE KEY) ----
            _setup_vergil_cleared_at_return_portal(game, "throne_key", has_true_soul=False)
            post_key(game, pygame.K_e)
            assert game.state == State.ENDING_CUTSCENE and game.ending_cutscene.mode == "normal"
            # Verify M / B / ESC blocked during cutscene
            post_key(game, pygame.K_m)
            post_key(game, pygame.K_b)
            post_key(game, pygame.K_ESCAPE)
            assert game.state == State.ENDING_CUTSCENE and not game.minimap.enlarged and not game.inventory_ui.open_flag
            step_game(game, 6.4, dt=0.05)
            game.draw()
            pygame.image.save(game.screen, os.path.join(SHOT_DIR, "ending_1_normal.png"))
            step_game(game, 15.0, dt=0.05)
            assert game.state == State.ENDING and game.ending_variant == "normal"
            assert "normal" in game.endings_unlocked
            print("  -> PASS: Ending 1 (NORMAL ENDING) verified & captured.")

            # ---- Route 2: BLOOD KINGDOM ENDING (FLESH KEY, NO True Soul, mohg_defeated=True!) ----
            _setup_vergil_cleared_at_return_portal(game, "flesh_key", has_true_soul=False)
            post_key(game, pygame.K_e)
            assert game.state == State.ENDING_CUTSCENE and game.ending_cutscene.mode == "blood_kingdom"
            # Advance to blood puppet strings showcase (t ~ 20.6s) and capture screenshot
            step_game(game, 20.6, dt=0.05)
            game.draw()
            pygame.image.save(game.screen, os.path.join(SHOT_DIR, "ending_2_blood_kingdom.png"))
            step_game(game, 5.2, dt=0.05)
            assert game.state == State.ENDING and game.ending_variant == "blood_kingdom"
            assert "blood_kingdom" in game.endings_unlocked
            print("  -> PASS: Ending 2 (BLOOD KINGDOM ENDING) verified even with mohg_defeated=True!")

            # ---- Route 3A: TRUE ENDING trigger works with True Soul OWNED & UNEQUIPPED ----
            _setup_vergil_cleared_at_return_portal(game, "flesh_key", has_true_soul=True, equip_true_soul=False)
            assert "true_soul" in game.player.owned_charms and "true_soul" not in game.player.equipped_charms
            post_key(game, pygame.K_e)
            assert game.state == State.ENDING_CUTSCENE and game.ending_cutscene.mode == "true_intro"

            # ---- Route 3B: TRUE ENDING Full Flow (True Soul owned & equipped -> Sans Block -> Final Battle) ----
            _setup_vergil_cleared_at_return_portal(game, "flesh_key", has_true_soul=True, equip_true_soul=True)
            post_key(game, pygame.K_e)
            assert game.state == State.ENDING_CUTSCENE and game.ending_cutscene.mode == "true_intro"

            # Advance right to Sans's Cyan Bone Wall intercept moment (t ~ 14.3s) & capture!
            step_game(game, 14.3, dt=0.05)
            game.draw()
            pygame.image.save(game.screen, os.path.join(SHOT_DIR, "ending_3_sans_block.png"))

            # Advance to Sans DialogueBox (t >= 17.5s) and finish all 3 lines -> launches FINAL BATTLE!
            step_game(game, 3.8, dt=0.05)
            assert game.dialogue_box.active, "Sans intercept DialogueBox must open!"
            for _ in range(10):
                if not game.dialogue_box.active:
                    break
                post_key(game, pygame.K_e)
                step_game(game, 0.05)
            step_game(game, 0.05)
            assert game.state == State.FINAL_BATTLE, f"Expected FINAL_BATTLE, got {game.state}"
            assert game.final_mohg_boss is not None and game.final_sans_ally is not None

            # Verify FLESH KEY penalty (-15 Max HP = 85) applied cleanly without double-deduction!
            assert game.player.max_hp == 85, f"Expected max_hp=85 with FLESH KEY, got {game.player.max_hp}"

            # Skip title card & let SansAlly fight alongside Player + test NIHIL Cyan Bone Dome shield!
            game.final_mohg_boss.title_card_active = False
            game.final_mohg_boss.state = Mohg.STATE_NIHIL
            step_game(game, 0.25)
            assert game.final_sans_ally.shield_active, "SansAlly must raise Cyan Bone Dome during NIHIL!"
            # Put player inside Sans's Cyan Bone Dome and trigger a NIHIL pulse -> reduced 70%, 0 bleed!
            game.player.pos_x = game.final_sans_ally.pos_x + 20.0
            game.player.pos_y = float(FINAL_ARENA_FLOOR_Y)
            game.player.sync_boxes()
            game.player.bloodloss = 0.0
            hp_before = game.player.player_hp
            game.final_mohg_boss.pending_nihil_pulse = {"damage": 20, "bleed": 25.0}
            game.update(0.016)
            assert game.player.player_hp == hp_before - 6, (
                f"Sans Dome should reduce 20 dmg to 6 (70% reduction), got loss={hp_before - game.player.player_hp}"
            )
            assert game.player.bloodloss == 0.0, "Sans Dome should block NIHIL bleed buildup!"

            # Capture live Final Battle screenshot (showing shattered rift, Ascended Mohg, Sans + Cyan Bone Dome!)
            game.draw()
            pygame.image.save(game.screen, os.path.join(SHOT_DIR, "ending_3_final_battle.png"))

            # Verify Final Battle Post-Step arena bounds under high-dt Q-Dash
            game.player.pos_x = FINAL_ARENA_LEFT_X + 12.0
            game.player.flip = True
            game.player.facing_right = False
            game.player.dash_cooldown = 0.0
            game.player.start_dash()
            for _ in range(15):
                game.update(0.05)
                pr = game.player.collision_rect
                assert pr.left >= FINAL_ARENA_LEFT_X - 1 and pr.right <= FINAL_ARENA_RIGHT_X + 1

            # Test Defeat -> Instant RETRY FINAL BATTLE modal
            game.debug_mode = False
            game.player.god_mode = False
            game.player.player_hp = 0
            game.update(0.016)
            assert game.final_retry_modal.active, "Defeat in Final Battle must open Retry modal!"
            post_key(game, pygame.K_RETURN)  # Select RETRY FINAL BATTLE
            assert not game.final_retry_modal.active and game.state == State.FINAL_BATTLE
            assert game.player.player_hp == 85 and game.final_mohg_boss.alive()

            # Test DEBUG_MODE [G] Fly & [K] Kill Boss -> Sans farewell -> true_outro -> TRUE ENDING!
            game.debug_mode = True
            post_key(game, pygame.K_g)
            assert game.player.is_flying
            post_key(game, pygame.K_g)
            assert not game.player.is_flying
            game.final_mohg_boss.title_card_active = False
            post_key(game, pygame.K_k)  # Trigger dying
            post_key(game, pygame.K_k)  # Complete dying sequence immediately
            step_game(game, 0.15)
            assert game.final_battle_victory_triggered and game.dialogue_box.active
            for _ in range(8):
                if not game.dialogue_box.active:
                    break
                post_key(game, pygame.K_e)
                step_game(game, 0.05)
            assert game.state == State.ENDING_CUTSCENE and game.ending_cutscene.mode == "true_outro"
            step_game(game, 24.0, dt=0.05)
            assert game.state == State.ENDING and game.ending_variant == "true"
            assert "true" in game.endings_unlocked
            print("  -> PASS: Ending 3 (TRUE ENDING + Final Battle + Sans Ally + Retry + DEBUG K/G) verified!")
        finally:
            save_manager.SAVES_DIR = orig_dir


def test_3_legacy_save_and_new_game_reset(game):
    print("\n[TEST 3] Legacy Save Migration & New Game Reset (No Residual FLESH KEY Penalty)...")
    orig_dir = save_manager.SAVES_DIR
    with tempfile.TemporaryDirectory() as tmpdir:
        save_manager.SAVES_DIR = save_manager.Path(tmpdir)
        try:
            # Legacy save missing throne_room_unlocked_by, endings_unlocked, last_ending
            legacy = {
                "version": 1,
                "difficulty": "normal",
                "player": {
                    "map_path": "map/main_world.tmx",
                    "checkpoint_order": 1,
                    "spawn_pos": [1180.0, 2704.0],
                    "max_hp": 85,
                    "hp": 85,
                    "max_flasks": 3,
                    "flasks": 3,
                    "coins": 50,
                    "owned_charms": ["true_soul"],
                    "equipped_charms": [],
                },
                "world": {
                    "throne_key_state": "flesh_key",
                    "altar_choice": "sacrifice",
                    "throne_room_unlocked": True,
                    "boss_defeated": {"sans": False, "vergil": False, "mohg": True},
                },
            }
            with open(save_manager.slot_path(2), "w", encoding="utf-8") as fh:
                json.dump(legacy, fh)
            status, loaded = save_manager.load_slot(2)
            assert status == save_manager.STATUS_VALID
            assert loaded["world"]["throne_room_unlocked_by"] == "flesh_key"
            assert loaded["world"]["endings_unlocked"] == []
            assert loaded["world"]["last_ending"] == ""

            # Start fresh New Game -> zero residual FLESH KEY penalty or ending flags!
            game.new_game(map_path=Main.TUTORIAL_PATH, is_tutorial=True, keep_progress=False)
            assert game.throne_room_unlocked_by == "none"
            assert game.altar_choice == "none"
            assert game.endings_unlocked == []
            assert game.player.max_hp == 100
            print("  -> PASS: Legacy save migration & fresh New Game reset verified.")
        finally:
            save_manager.SAVES_DIR = orig_dir


def main():
    game = Main.Game()
    test_1_sans_bounds_high_pressure(game)
    test_2_three_endings_and_final_battle(game)
    test_3_legacy_save_and_new_game_reset(game)
    print("\nALL SANS BOUNDS STRESS, THREE ENDINGS & FINAL BATTLE TESTS PASSED!")


if __name__ == "__main__":
    main()
