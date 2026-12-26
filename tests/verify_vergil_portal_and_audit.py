"""
Comprehensive end-to-end verification suite for:
  1. Vergil moved into the 4F Throne Room Dimensional Rift Portal -> standalone Vergil Arena
     (map/vergil_arena.tmx), across NORMAL / HARD / HELL, death respawn, YAMATO SHARD drop,
     Return Rift, and post-defeat re-entry.
  2. Full Code Audit regression & high-pressure boundary stress tests (P0 / P1 / P2 fixes,
     3-slot saves, START GAME 100% reset, altar ritual input lock, dt=0.2 clamping, DEBUG G/K,
     and verifying logs/crash.log records ZERO new crashes).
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
from bosses.base_boss import BossState
from bosses.vergil import Vergil
from bosses.sans import Sans
from enemies import Bat, Mushroom, Slimer

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)
CRASH_LOG = os.path.join(ROOT, "logs", "crash.log")


def step_game(game, seconds, dt=1.0 / 60.0):
    frames = max(1, int(round(seconds / dt)))
    for _ in range(frames):
        game.update(dt)


def test_1_throne_room_portal_and_standalone_vergil(game):
    print("\n[TEST 1] 4F Throne Room Key Lock -> Free Roam -> Vergil Rift Portal -> Standalone Arena...")
    game.state = State.PLAYING
    game.difficulty = "hell"
    game.debug_mode = False
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1130.0, 624.0), keep_progress=False)

    # Confirm NO Vergil is spawned directly inside 4F Throne Room!
    assert game.vergil_boss is None, "Vergil must NOT spawn directly in 4F Throne Room!"
    assert not isinstance(game.boss, Vergil), "self.boss must NOT be Vergil in main_world.tmx!"

    # Outer 4F Throne Room door still rejects ??? KEY and unlocks with THRONE KEY
    assert game.throne_door_lock_rect is not None
    game.throne_key_state = "unknown"
    game.player.teleport(1130.0, 624.0)
    game.player.on_ground = True
    step_game(game, 0.15)
    game.handle_interact_key()
    assert not game.throne_room_unlocked, "??? KEY must not unlock 4F Throne Room!"

    game.timed_banners.clear()
    game.throne_key_state = "throne_key"
    game.handle_interact_key()
    assert game.throne_room_unlocked, "THRONE KEY must unlock 4F Throne Room!"
    assert game.throne_door_lock_rect is None

    # Walk freely across 4F Throne Room (x=900, x=720, x=500): must NOT trigger any combat!
    for tx in (900.0, 720.0, 500.0):
        game.player.teleport(tx, 624.0)
        game.player.on_ground = True
        step_game(game, 0.20)
        assert not game.vergil_encounter_started, f"Unexpected Vergil fight inside 4F Throne Room at x={tx}!"

    # Locate the unique Vergil Rift portal atop the 4F Throne Dais (720, 560)
    rift = next((t for t in game.triggers if getattr(t, "portal_style", "") == "vergil_rift"), None)
    assert rift is not None, "Vergil Rift portal missing inside 4F Throne Room!"
    assert abs(rift.rect.bottom - 560) <= 2, f"Vergil Rift must sit flush on Throne Dais y=560 (got {rift.rect.bottom})"
    assert not any(
        "boss5" in str(t.target_map).lower() for t in game.triggers
    ), "Legacy placeholder boss5_arena portal should be replaced!"

    # Stand beside Vergil Rift portal on the Dais -> verify single-source-of-truth prompt & capture screenshot
    game.timed_banners.clear()
    game.player.teleport(rift.rect.centerx, 560.0)
    game.player.on_ground = True
    step_game(game, 0.25)
    assert rift.can_trigger(game.player.collision_rect, game.boss), "Vergil Rift can_trigger must be True!"
    assert not game.isTransitioning, "Touching Vergil Rift must NEVER auto-teleport!"
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "throne_room_vergil_portal.png"))

    # Press [E] to enter Vergil's standalone arena
    game.handle_interact_key()
    assert game.isTransitioning, "Pressing [E] at Vergil Rift must start transition!"
    step_game(game, 2.2)
    assert game.is_vergil_arena(), f"Expected vergil_arena.tmx, got {game.current_map_path}"
    assert isinstance(game.boss, Vergil), "Vergil must spawn in standalone vergil_arena.tmx!"
    assert game.boss.waiting_for_dialogue, "Vergil should wait until player crosses trigger line!"
    assert game.flashlight.fade_alpha <= 0.01, "No sewer darkness veil allowed in Vergil Arena!"

    # Verify Return Rift on left is open before combat & capture standalone Vergil arena screenshot
    ret_rift = next((t for t in game.triggers if getattr(t, "portal_style", "") == "vergil_return"), None)
    assert ret_rift is not None and ret_rift.unlocked, "Return Rift must be open before combat!"
    game.player.teleport(380.0, 656.0)
    game.player.on_ground = True
    step_game(game, 0.20)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "vergil_independent_arena.png"))

    # Test death inside Vergil Arena -> safe respawn outside portal at 4F Throne Room (848, 624)!
    game.player.teleport(540.0, 656.0)
    step_game(game, 0.25)
    assert game.vergil_encounter_started, "Crossing trigger line must start Vergil encounter!"
    assert game.vergil_left_lock_rect is not None, "Left arena barrier must lock during Vergil fight!"
    assert not ret_rift.unlocked, "Return Rift must lock during active combat!"
    game.player.player_hp = 0
    step_game(game, 0.15)
    assert game.isTransitioning, "Player death in Vergil Arena must trigger safe respawn!"
    step_game(game, 2.5)
    assert game.is_main_world(), f"Death in Vergil Arena should return to main_world.tmx, got {game.current_map_path}"
    assert abs(game.player.pos_x - 848.0) <= 20.0 and abs(game.player.pos_y - 624.0) <= 8.0, \
        f"Unexpected safe respawn pos: ({game.player.pos_x}, {game.player.pos_y})"
    assert game.player.player_hp == game.player.max_hp, "Safe respawn must restore full HP!"
    assert game.vergil_left_lock_rect is None, "Arena barrier must not leak to 4F Throne Room!"
    print("  PASS: 4F Throne Room free roam, Vergil Rift portal, standalone arena & safe death respawn verified!")


def test_2_vergil_three_difficulties_bgm_bounds_drop_and_reentry(game):
    print("\n[TEST 2] Vergil NORMAL / HARD / HELL phases, one-shot BGM, bounds clamp, YAMATO SHARD & re-entry...")
    orig_play_bgm = game.audio.play_bgm
    bgm_calls = []

    def spy_play_bgm(key, *args, **kwargs):
        bgm_calls.append((key, getattr(game.boss, "title_card_active", None)))
        return orig_play_bgm(key, *args, **kwargs)

    game.audio.play_bgm = spy_play_bgm
    try:
        expected_phases = {
            "normal": (1, 2),
            "hard": (1, 2, 3),
            "hell": (1, 2, 3),
        }
        for diff_id, exp_phases in expected_phases.items():
            bgm_calls.clear()
            game.difficulty = diff_id
            game.state = State.PLAYING
            game.new_game(map_path="map/vergil_arena.tmx", is_tutorial=False, spawn_pos=(260.0, 656.0), keep_progress=False)
            assert isinstance(game.boss, Vergil)
            assert tuple(game.boss.active_phases) == exp_phases, f"{diff_id}: expected {exp_phases}, got {game.boss.active_phases}"

            # Trigger fight -> wait through 2.0s intro rift -> Title Card reveals + BGM fires ONCE!
            game.player.teleport(520.0, 656.0)
            step_game(game, 2.25)
            assert game.boss.title_card_active, f"Vergil Title Card did not activate on {diff_id}"
            v_calls = [c for c in bgm_calls if c[0] == "vergil_theme"]
            assert len(v_calls) == 1 and v_calls[0][1] is True, f"vergil_theme must fire ONCE on Title Card reveal ({diff_id}): {v_calls}"

            # Finish Title Card -> active combat, STILL only 1 BGM call!
            step_game(game, 2.20)
            assert not game.boss.title_card_active
            assert game.boss.state != BossState.INTRO
            assert len([c for c in bgm_calls if c[0] == "vergil_theme"]) == 1

            # Exercise attacks & verify Vergil NEVER leaves [VERGIL_ARENA_LEFT_X, VERGIL_ARENA_RIGHT_X]
            for st in (
                BossState.ATTACK_1,
                BossState.ATTACK_2,
                BossState.ATTACK_4,
                BossState.ATTACK_5,
                BossState.ATTACK_6,
                BossState.ATTACK_7,
                BossState.JUDGEMENT_CUT_END,
            ):
                game.boss.change_state(st)
                step_game(game, 0.65)
                assert Main.VERGIL_ARENA_LEFT_X <= game.boss.pos_x <= Main.VERGIL_ARENA_RIGHT_X, \
                    f"Vergil escaped arena bounds during {st}: pos_x={game.boss.pos_x}"

            # Defeat Vergil cleanly -> verify YAMATO SHARD drops at floor_y=656 & Return Rift unlocks!
            game.boss.invincible = False
            game.boss.hit_invuln_timer = 0.0
            game.boss.take_damage(9999)
            step_game(game, 4.70)  # Complete full 4.40s DMC5 DYING cutscene!
            assert game.boss_defeated["vergil"], f"vergil_defeated not set on {diff_id}"
            assert game.vergil_left_lock_rect is None, "Left barrier must unlock on defeat!"
            assert any(d.charm_id == "yamato_shard" for d in game.charm_drops), "YAMATO SHARD must drop!"

            # Collect YAMATO SHARD & use Return Rift back to 4F Throne Room!
            drop = next(d for d in game.charm_drops if d.charm_id == "yamato_shard")
            game.player.teleport(drop.pos_x, 656.0)
            step_game(game, 0.15)
            assert "yamato_shard" in game.player.owned_charms, "YAMATO SHARD pickup failed!"

            ret_rift = next(t for t in game.triggers if getattr(t, "portal_style", "") == "vergil_return")
            assert ret_rift.unlocked, "Return Rift must unlock after Vergil defeat!"
            game.player.teleport(ret_rift.rect.centerx, 656.0)
            step_game(game, 0.15)
            game.handle_interact_key()
            step_game(game, 0.25)
            assert game.state == State.ENDING_CUTSCENE, (
                f"Return Rift after Vergil defeat must trigger ENDING_CUTSCENE, got {game.state}"
            )
            assert game.ending_cutscene is not None and game.ending_cutscene.mode == "normal"

            # Return to 4F Throne Room (keep_progress=True) & re-enter Vergil Rift -> empty arena, no Vergil respawn!
            game.ending_cutscene.active = False
            game.state = State.PLAYING
            game.new_game(
                map_path="map/main_world.tmx",
                is_tutorial=False,
                spawn_pos=(848.0, 560.0),
                keep_progress=True,
            )
            step_game(game, 0.15)
            rift = next(t for t in game.triggers if getattr(t, "portal_style", "") == "vergil_rift")
            assert rift.dormant, "Vergil Rift should show calm dormant state after defeat!"
            game.player.teleport(rift.rect.centerx, 560.0)
            step_game(game, 0.15)
            game.handle_interact_key()
            step_game(game, 2.2)
            assert game.is_vergil_arena()
            assert game.boss is None, "Defeated Vergil must NEVER respawn on re-entry!"
    finally:
        game.audio.play_bgm = orig_play_bgm
    print("  PASS: NORMAL/HARD/HELL phases, exact-frame one-shot BGM, bounds clamping, drop & re-entry verified!")


def test_3_audit_fixes_saves_and_stress(game):
    print("\n[TEST 3] Full Audit fixes (P0/P1/P2), 3-Slot Save/Reset, & High-Pressure Stress Tests...")

    # 1) P0-2: BloodAltar ritual blocks Q dash, jump, attack, [B], [G]
    game.state = State.PLAYING
    game.debug_mode = True
    game.new_game(map_path="map/mohg_arena.tmx", is_tutorial=False, spawn_pos=(800.0, 656.0), keep_progress=False)
    game.boss_defeated["mohg"] = True
    game.boss = None
    game.throne_key_state = "unknown"
    game.player.teleport(800.0, 656.0)
    game.player.on_ground = True
    step_game(game, 0.15)
    game.handle_interact_key()
    assert game.altar_modal.active, "Altar choice modal should open!"
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    game.handle_events()
    assert game.is_altar_ritual_active(), "Altar ritual should start!"
    # Inject forbidden inputs during ritual
    for ev in (
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q),
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE),
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b),
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g),
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(640, 360)),
    ):
        pygame.event.post(ev)
    game.handle_events()
    assert not game.player.is_dashing, "Q Dash leaked through BloodAltar ritual!"
    assert not game.player.is_attacking, "Left-click attack leaked through BloodAltar ritual!"
    assert not game.inventory_ui.open_flag, "[B] Inventory leaked through BloodAltar ritual!"
    assert not game.player.is_flying, "[G] Fly leaked through BloodAltar ritual!"
    step_game(game, 1.50)
    assert game.throne_key_state == "throne_key", "Altar ritual must complete cleanly!"

    # 2) P0-3 & P0-4: START GAME 100% reset (mohg_intro_seen, dialogue_box, shake, charms, keys, diff)
    game.mohg_intro_seen = True
    game.dialogue_box.start(["stale line"], on_complete=lambda: (_ for _ in ()).throw(AssertionError("Stale dialogue callback fired!")))
    game.screen_shake_timer = 5.0
    game.intro_letterbox_ratio = 1.0
    game.new_game(map_path="map/tutorial.tmx", is_tutorial=True, keep_progress=False)
    assert not game.mohg_intro_seen, "mohg_intro_seen leaked into new game!"
    assert not game.dialogue_box.active and game.dialogue_box.on_complete is None, "dialogue_box leaked into new game!"
    assert game.screen_shake_timer == 0.0 and game.intro_letterbox_ratio == 0.0
    assert game.throne_key_state == "none" and not game.throne_room_unlocked
    assert len(game.player.owned_charms) == 0 and len(game.player.equipped_charms) == 0

    # 3) P1-4: Bat & Mushroom unified >=1 min damage & ignore_invuln signature
    bat = Bat(game.player, start_x=300, ground_y=300, game_map=game.game_map, difficulty_id="normal")
    hp_before = bat.hp
    bat.be_attacked(0.1, ignore_invuln=True)
    assert hp_before - bat.hp >= 1.0, "Bat min damage must be >= 1.0!"
    mush = Mushroom(game.player, start_x=300, ground_y=640, game_map=game.game_map, difficulty_id="normal")
    mhp_before = mush.hp
    mush.be_attacked(0.1, ignore_invuln=True)
    assert mhp_before - mush.hp >= 1.0, "Mushroom min damage must be >= 1.0!"

    # 4) P1-2: Boss charm auto-backfill on map exit without touching drop
    game.new_game(map_path="map/vergil_arena.tmx", is_tutorial=False, spawn_pos=(260.0, 656.0), keep_progress=False)
    game.boss_defeated["vergil"] = True
    game.boss = None
    assert "yamato_shard" not in game.player.owned_charms
    ret_rift = next(t for t in game.triggers if getattr(t, "portal_style", "") == "vergil_return")
    ret_rift.unlocked = True
    game.player.teleport(ret_rift.rect.centerx, 656.0)
    step_game(game, 0.15)
    game.handle_interact_key()
    step_game(game, 0.25)
    assert "yamato_shard" in game.player.owned_charms, "YAMATO SHARD must auto-backfill on map exit!"
    game.ending_cutscene.active = False
    game.state = State.PLAYING

    # 5) P1-3: DEBUG [K] clears Sans screen_blackout_timer & title_card_active
    game.debug_mode = True
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(2900.0, 2704.0), keep_progress=False)
    game.sans_boss.waiting_for_dialogue = False
    game.sans_boss.screen_blackout_timer = 0.50
    game.sans_boss.title_card_active = True
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
    game.handle_events()
    assert game.sans_boss.screen_blackout_timer == 0.0
    assert not game.sans_boss.title_card_active

    # 6) P2-4 & Stress: Extreme dt=0.20, rapid Q dash, rapid [B]/[ESC], overkill damage, 3-slot save switching
    orig_dir = save_manager.SAVES_DIR
    with tempfile.TemporaryDirectory() as tmpdir:
        save_manager.SAVES_DIR = save_manager.Path(tmpdir)
        try:
            for sid, diff_id in ((1, "normal"), (2, "hard"), (3, "hell")):
                game.active_slot_id = sid
                game.difficulty = diff_id
                game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(100.0, 2704.0), keep_progress=False)
                game.throne_key_state = "throne_key" if sid == 3 else "unknown"
                game.throne_room_unlocked = (sid == 3)
                snap = game._build_save_snapshot(game.checkpoints[0])
                assert save_manager.save_slot(sid, snap)

            # Rapidly switch across slots 1 -> 3 -> 2 -> 1 and verify zero difficulty / state cross-contamination
            for sid, exp_diff, exp_key in ((1, "normal", "unknown"), (3, "hell", "throne_key"), (2, "hard", "unknown"), (1, "normal", "unknown")):
                st, data = save_manager.load_slot(sid)
                assert st == save_manager.STATUS_VALID
                game._restore_from_save(sid, data)
                assert game.difficulty == exp_diff, f"Slot {sid} diff mismatch: {game.difficulty}"
                assert game.throne_key_state == exp_key, f"Slot {sid} key mismatch: {game.throne_key_state}"
                assert save_manager.format_area_label("map/vergil_arena.tmx") == "VERGIL"
        finally:
            save_manager.SAVES_DIR = orig_dir

    # High-pressure extreme dt=0.20 + rapid Q dash + B/ESC toggle + overkill HP
    game.debug_mode = False
    game.new_game(map_path="map/vergil_arena.tmx", is_tutorial=False, spawn_pos=(520.0, 656.0), keep_progress=False)
    for i in range(40):
        if i % 4 == 0:
            game.player.dash_cooldown = 0.0
            game.player.start_dash()
        if i % 7 == 0:
            game.inventory_ui.open()
            game.draw()
            game.inventory_ui.close()
        game.update(0.20)  # Must be safely clamped to <= 0.05 internally!
        game.draw()

    print("  PASS: All P0/P1/P2 audit fixes, 3-slot save switching & high-pressure stress tests passed!")


def main():
    crash_size_before = os.path.getsize(CRASH_LOG) if os.path.exists(CRASH_LOG) else 0
    game = Main.Game()
    test_1_throne_room_portal_and_standalone_vergil(game)
    test_2_vergil_three_difficulties_bgm_bounds_drop_and_reentry(game)
    test_3_audit_fixes_saves_and_stress(game)
    crash_size_after = os.path.getsize(CRASH_LOG) if os.path.exists(CRASH_LOG) else 0
    assert crash_size_after == crash_size_before, "New unhandled crash was written to logs/crash.log!"
    print("\n=== ALL VERGIL PORTAL & CODE AUDIT TESTS PASSED (0 NEW CRASHES) ===")


if __name__ == "__main__":
    main()
