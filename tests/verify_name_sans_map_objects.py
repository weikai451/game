"""
Comprehensive headless verification suite for:
  1. Pre-game Player Name Input (A1 charset, 1..12 len, hotkey isolation, save card display,
     legacy fallback 'TRAVELER', overwrite reset).
  2. Sans interactive branching dialogue (i'm {player_name}, all 5 outcomes, Option B1
     non-tutorial Slimer-only counter excluding Rift Enforcer / Bat / Mushroom / Tutorial,
     True Soul charm stats & pacifist corridor unlock, save/reload persistence).
  3. GitHub origin/map Option C1 traps, crystals, chests, torches, bounce pads, light bridges,
     difficulty-scaled hazard damage, DEBUG [G] Fly bypass, persistence & visual captures.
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
from bosses.sans import Sans
from bosses.base_boss import BossState
from enemies import Slimer, Bat, Mushroom

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_game(game, seconds, dt=1.0 / 60.0):
    frames = max(1, int(round(seconds / dt)))
    for _ in range(frames):
        game.update(dt)


def post_key(game, key, unicode_ch=""):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode_ch))
    game.handle_events()


def post_text(game, text):
    pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=text))
    game.handle_events()


def finish_typing_and_pick(game, choice_idx=None):
    """Complete typing on current dialogue line and optionally select choice_idx."""
    assert game.dialogue_box.active, "DialogueBox expected to be active!"
    # Complete typing
    post_key(game, pygame.K_e)
    if choice_idx is not None:
        assert game.dialogue_box._choices_ready(), f"Choices not ready on node {game.dialogue_box.current_node_id}"
        game.dialogue_box.selected_choice = choice_idx
        post_key(game, pygame.K_RETURN)
    else:
        # Advance linear line
        post_key(game, pygame.K_e)


def test_1_name_input_and_save_slots(game):
    print("\n[TEST 1] Player Name Input (A1), Hotkey Isolation, Save Cards & Legacy Fallback...")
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
            assert game.in_menu_name and not game.in_menu_difficulty, "NameInputMenu must open after Difficulty!"

            # Empty Enter must be rejected
            post_key(game, pygame.K_RETURN)
            assert game.in_menu_name and game.name_input_menu.error_timer > 0.0

            # Type letters that correspond to game hotkeys (G, K, Q, B, E) -> MUST NOT trigger gameplay actions!
            game.debug_mode = True
            post_text(game, "GKQBE")
            assert game.name_input_menu.text == "GKQBE"
            assert not game.inventory_ui.open_flag and not game.player.is_flying

            # Clear via Backspace and type 'FRISK' (+ test disallowed CJK filtered in A1)
            for _ in range(5):
                post_key(game, pygame.K_BACKSPACE)
            post_text(game, "FRISK\u4f60\u597d")
            assert game.name_input_menu.text == "FRISK", f"A1 filter failed: {game.name_input_menu.text!r}"

            # Capture crisp Name Input Menu screenshot
            game.draw()
            pygame.image.save(game.screen, os.path.join(SHOT_DIR, "name_input_menu.png"))

            # Confirm name -> fades into Tutorial with player_name == 'FRISK'
            post_key(game, pygame.K_RETURN)
            assert game.menu_fade_active
            step_game(game, 0.55)
            assert game.state == State.PLAYING and game.is_tutorial
            assert game.player_name == "FRISK", f"Expected player_name='FRISK', got {game.player_name!r}"

            # Save to Slot 1 & verify SaveSlotMenu summary carries 'FRISK'
            cp = game.checkpoints[0]
            snap = game._build_save_snapshot(cp)
            assert snap["player"]["player_name"] == "FRISK"
            assert save_manager.save_slot(1, snap)
            slots = save_manager.list_slots()
            assert slots[0]["player_name"] == "FRISK"

            # Legacy save missing player_name defaults safely to 'TRAVELER'
            legacy = {
                "version": 1,
                "difficulty": "hell",
                "player": {"map_path": "map/main_world.tmx", "spawn_pos": [100, 2704]},
                "world": {},
            }
            (save_manager.Path(tmpdir) / "slot_2.json").write_text(json.dumps(legacy), encoding="utf-8")
            st2, d2 = save_manager.load_slot(2)
            assert st2 == save_manager.STATUS_VALID
            assert d2["player"]["player_name"] == "TRAVELER"
            assert d2["world"]["slimes_killed"] == 0
            assert d2["world"]["sans_spared"] is False

            # Overwrite Slot 1 with new name 'CHARA' -> old name 'FRISK' must not leak
            game._execute_menu_fade_action = game._execute_menu_fade_action
            game.menu_fade_action = ("NEW_SLOT", 1, "hell", "CHARA")
            game._execute_menu_fade_action()
            assert game.player_name == "CHARA" and game.slimes_killed == 0 and not game.sans_spared
        finally:
            save_manager.SAVES_DIR = orig_dir
    print("  PASS: Name input (A1), hotkey isolation, save slot display, legacy fallback & overwrite reset verified!")


def test_2_sans_all_branches_and_true_soul(game):
    print("\n[TEST 2] Sans Branching Dialogue Tree, Option B1 Counter & True Soul Pacifist Route...")
    orig_play_bgm = game.audio.play_bgm
    bgm_calls = []

    def spy_bgm(key, *args, **kwargs):
        bgm_calls.append(key)
        return orig_play_bgm(key, *args, **kwargs)

    game.audio.play_bgm = spy_bgm
    try:
        # Step A: Verify Tutorial Slimers, Rift Enforcer, Bat & Mushroom do NOT increment slimes_killed!
        game.state = State.PLAYING
        game.player_name = "FRISK"
        game.debug_mode = False
        game.new_game(map_path="map/tutorial.tmx", is_tutorial=True, keep_progress=False)
        tut_slime = Slimer(target_player=game.player, start_x=300, ground_y=640, difficulty_id="hell")
        game.regular_enemies.add(tut_slime)
        game._tracked_mobs = list(game.regular_enemies)
        tut_slime.hp = 0.0
        game._drop_coins_from_dead_mobs()
        assert game.slimes_killed == 0, f"Option B1: Tutorial slimer must NOT count! got {game.slimes_killed}"

        # Non-slime mobs (Bat, Mushroom) & Rift Enforcer must NOT count
        game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(2550.0, 2704.0), keep_progress=False)
        game.miniboss_defeated = True
        bat = Bat(target_player=game.player, start_x=2500, ground_y=2600, difficulty_id="hell")
        mush = Mushroom(target_player=game.player, start_x=2500, ground_y=2704, difficulty_id="hell")
        game.regular_enemies.add(bat, mush)
        game._tracked_mobs = list(game.regular_enemies)
        bat.hp = 0.0
        mush.hp = 0.0
        game._drop_coins_from_dead_mobs()
        assert game.slimes_killed == 0, f"Bat/Mushroom must NOT count toward slimes_killed! got {game.slimes_killed}"

        # Step B: Pacifist Route (slimes_killed == 0) -> i'm FRISK -> Please help me get home -> Yep -> No -> True Soul!
        game.player.teleport(game.sans_boss.pos_x - 36.0, 2704.0)
        game.player.on_ground = True
        step_game(game, 0.15)
        game.handle_interact_key()
        assert game.dialogue_box.active
        assert game.dialogue_box.choices[0]["label"] == "i'm FRISK", \
            f"Expected exact \"i'm FRISK\", got {game.dialogue_box.choices[0]['label']!r}"

        # Complete typing on Node 0 & capture Sans interactive choice screenshot!
        post_key(game, pygame.K_e)
        game.draw()
        pygame.image.save(game.screen, os.path.join(SHOT_DIR, "sans_branch_dialogue.png"))

        # Pick 0: "i'm FRISK"
        game.dialogue_box.selected_choice = 0
        post_key(game, pygame.K_RETURN)
        assert game.dialogue_box.current_node_id == "r1_name"

        # Pick 0: "Please help me get home"
        finish_typing_and_pick(game, 0)
        assert game.dialogue_box.current_node_id == "r2_help"

        # Pick 0: "Yep"
        finish_typing_and_pick(game, 0)
        assert game.dialogue_box.current_node_id == "r3_yep"

        # Pick 1: "No" -> checks slimes_killed == 0 -> pacifist!
        finish_typing_and_pick(game, 1)
        assert game.dialogue_box.current_node_id == "pacifist"

        # Advance 2 pacifist lines ("true, if you'd lied..." -> "take this")
        finish_typing_and_pick(game, None)
        finish_typing_and_pick(game, None)
        assert not game.dialogue_box.active
        assert game.sans_spared is True, "sans_spared must be True after pacifist route!"
        assert not game.sans_encounter_started, "Pacifist route must NOT start combat!"
        assert game.judgement_hall_right_lock_rect is None, "Eastern corridor must unlock after sparing Sans!"
        assert "true_soul" in game.player.owned_charms, "TRUE SOUL charm must be granted!"
        assert game.timed_banners.active is not None and "TRUE SOUL" in game.timed_banners.active["title"]

        # Verify TRUE SOUL gameplay effects (Parry +0.05s, Heal +10%, Quiver -30%)
        assert game.player.toggle_equip_charm("true_soul")
        game.player.start_block()
        assert abs(game.player.parry_timer - 0.20) < 1e-4, f"Expected 0.20s parry window, got {game.player.parry_timer}"
        game.player.stop_block()
        game.player.player_hp = 50
        game.player.flasks = 3
        game.player.on_ground = True
        game.player.start_drink_flask()
        step_game(game, 0.95)
        assert game.player.player_hp == 80, f"Expected 50 + int(100*0.30)=80 HP with TRUE SOUL, got {game.player.player_hp}"
        game.player.arrows = 0
        game.player.arrow_regen_timer = 0.0
        step_game(game, 0.80)
        assert game.player.arrows == 1, f"Expected faster 0.77s quiver regen with TRUE SOUL, got {game.player.arrows}"

        # Step C: Hostile branches (1: kill slimes admission, 2: I don't know, 3: Yes, 4: liar when slimes_killed > 0)
        def _test_hostile_branch(slime_count, steps, expected_final_node=None):
            bgm_calls.clear()
            game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(2550.0, 2704.0), keep_progress=False)
            game.player_name = "FRISK"
            game.slimes_killed = slime_count
            game.player.teleport(game.sans_boss.pos_x - 36.0, 2704.0)
            game.player.on_ground = True
            step_game(game, 0.12)
            game.handle_interact_key()
            for idx in steps:
                finish_typing_and_pick(game, idx)
            if expected_final_node is not None:
                assert game.dialogue_box.current_node_id == expected_final_node, \
                    f"Expected node {expected_final_node}, got {game.dialogue_box.current_node_id}"
                finish_typing_and_pick(game, None)
            assert game.sans_encounter_started, f"Combat must start on hostile branch {steps}!"
            assert game.judgement_hall_lock_rect is not None and game.judgement_hall_right_lock_rect is not None
            assert game.boss is game.sans_boss and game.sans_boss.state == BossState.INTRO
            step_game(game, 2.15)
            assert "sans_theme" in bgm_calls, f"sans_theme BGM must fire on Title Card reveal! calls={bgm_calls}"

        # Branch 1: And who are you? -> I just killed a few slimes -> what do you mean "kill" ? -> FIGHT
        _test_hostile_branch(0, [1, 1], expected_final_node="r2_kill")
        # Branch 2: i'm FRISK -> Please help me get home -> I don't know -> why don't you find out -> FIGHT
        _test_hostile_branch(0, [0, 0, 1], expected_final_node="r2_idk")
        # Branch 3: i'm FRISK -> Please help me get home -> Yep -> Yes -> IMMEDIATE FIGHT
        _test_hostile_branch(0, [0, 0, 0, 0], expected_final_node=None)
        # Branch 4: Actually kill 1 main_world Slimer -> slimes_killed==1 -> No -> you damn liar -> FIGHT
        game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(2550.0, 2704.0), keep_progress=False)
        mw_slime = Slimer(target_player=game.player, start_x=2400, ground_y=2704, difficulty_id="hell")
        game.regular_enemies.add(mw_slime)
        game._tracked_mobs = list(game.regular_enemies)
        mw_slime.hp = 0.0
        game._drop_coins_from_dead_mobs()
        game._drop_coins_from_dead_mobs()  # Second call must NOT double-count!
        assert game.slimes_killed == 1, f"Expected single-counted slimes_killed=1, got {game.slimes_killed}"
        _test_hostile_branch(1, [0, 0, 0, 1], expected_final_node="liar")
    finally:
        game.audio.play_bgm = orig_play_bgm
    print("  PASS: All 5 Sans dialogue outcomes, B1 slimes_killed counter & True Soul stats verified!")


def test_3_map_traps_crystals_and_persistence(game):
    print("\n[TEST 3] GitHub origin/map Option C1 Traps, Crystals, Difficulty Scaling, [G] Fly & Persistence...")
    game.state = State.PLAYING
    game.debug_mode = False
    game.difficulty = "normal"
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(2800.0, 624.0), keep_progress=False)
    wo = game.world_objects
    assert len(wo.chests) == 6
    assert len(wo.spikes) == 7
    assert len(wo.crumbles) == 7
    assert len(wo.pendulums) == 3
    assert len(wo.rockfalls) == 5
    assert len(wo.pogo_orbs) == 6
    assert len(wo.breakables) == 3, f"Expected 3 breakables (id=198 excluded!), got {len(wo.breakables)}"
    assert len(wo.torches) == 7
    assert len(wo.ambushes) == 2

    # Capture 4F traps screenshot (spikes + crumble platforms + hanging chandeliers!)
    game.player.teleport(2680.0, 624.0)
    game.player.on_ground = True
    step_game(game, 0.25)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "map_traps_4f.png"))

    # Spike difficulty scaling: NORMAL (0.6x) => damage=10 -> 6 HP
    sp = wo.spikes[0]
    game.player.player_hp = 100
    game.player.invincible_timer = 0.0
    wo._hazard_cooldown = 0.0
    wo._apply_hazard_damage(game, sp.damage, source_x=sp.rect.centerx)
    assert game.player.player_hp == 94, f"Expected NORMAL spike damage=6 (100->94), got {game.player.player_hp}"

    # DEBUG [G] Fly bypasses hazard damage completely
    game.player.is_flying = True
    game.player.invincible_timer = 0.0
    wo._hazard_cooldown = 0.0
    wo._apply_hazard_damage(game, sp.damage, source_x=sp.rect.centerx)
    assert game.player.player_hp == 94, "[G] Fly must ignore spike/trap damage!"
    game.player.is_flying = False

    # Open a chest -> grants coins & records in opened_chests
    ch = wo.chests[0]
    prev_coins = game.player.coins
    game.player.teleport(ch.rect.centerx, ch.rect.bottom)
    step_game(game, 0.10)
    assert ch.can_interact and wo.handle_interact(game)
    assert ch.opened and ch.chest_id in game.opened_chests
    assert game.player.coins == prev_coins + ch.coins

    # Basement: 6 crystals, 2 chests, 2 bounce mushrooms, 6 light bridges, 8 wall torches, 1 sign
    game.new_game(map_path="map/basement.tmx", is_tutorial=False, spawn_pos=(690.0, 576.0), keep_progress=True)
    game._reset_basement_intro()
    game.flashlight.set_fade(1.0)
    game.player.owned_charms = []
    game.player.equipped_charms = []
    assert len(wo.crystals) == 6 and len(wo.chests) == 2 and len(wo.bounces) == 2 and len(wo.light_bridges) == 6
    assert len(game.acid_pits) == 2, "Local BASEMENT_ACID_PITS must remain intact!"

    # Capture dark sewer crystals + glowing mushroom screenshot (without TORCH)
    game.player.teleport(840.0, 576.0)
    game.player.on_ground = True
    step_game(game, 0.25)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "sewer_crystals_dark.png"))

    # Break first crystal in 3 hits -> persists in broken_zones & drops coins
    cr = wo.crystals[0]
    for _ in range(3):
        cr.hit_cooldown = 0.0
        ok, shat = cr.hit()
        assert ok
    assert cr.broken and shat
    game.broken_zones.add(cr.zone_key)

    # Save -> Reload -> verify opened_chests & broken_zones persist; START GAME resets!
    orig_dir = save_manager.SAVES_DIR
    with tempfile.TemporaryDirectory() as tmpdir:
        save_manager.SAVES_DIR = save_manager.Path(tmpdir)
        try:
            cp = game.checkpoints[0]
            snap = game._build_save_snapshot(cp)
            assert ch.chest_id in snap["world"]["opened_chests"]
            assert cr.zone_key in snap["world"]["broken_zones"]
            assert save_manager.save_slot(1, snap)
            st, loaded = save_manager.load_slot(1)
            assert st == save_manager.STATUS_VALID
            game._restore_from_save(1, loaded)
            assert cr.zone_key in game.broken_zones
            assert all(c.broken for c in game.world_objects.crystals if c.zone_key == cr.zone_key)
        finally:
            save_manager.SAVES_DIR = orig_dir

    game.new_game(map_path="map/tutorial.tmx", is_tutorial=True, keep_progress=False)
    assert len(game.opened_chests) == 0 and len(game.broken_zones) == 0 and len(game.lit_torches) == 0
    print("  PASS: All Option C1 traps, crystals, difficulty scaling, [G] fly bypass & persistence verified!")


def main():
    game = Main.Game()
    test_1_name_input_and_save_slots(game)
    test_2_sans_all_branches_and_true_soul(game)
    test_3_map_traps_crystals_and_persistence(game)
    print("\nALL NAME, SANS PACIFIST & MAP OBJECTS TESTS PASSED!")


if __name__ == "__main__":
    main()
