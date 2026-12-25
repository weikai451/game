"""
Automated Verification & Stress-Test Suite for All 5 Tasks:
  1. Mohg Boss Theme BGM (found file + one-shot across P1->NIHIL->P2 + fadeout + missing-file guard).
  2. Tutorial & Multi-Zone Save/Load Persistence (no tutorial reset, all 8 zones, legacy JSON, new_game reset).
  3. Sans Safe Teleport & 4-Way Arena Bounds Stress Test (60 slams + Q dash across NORMAL/HARD/HELL + Fly respect).
  4. Sans Title Card BGM Exact-Frame Synchronization (1 call on exact Title Card frame, 0 restarts in combat).
  5. GitHub Bat & Mushroom Port (exact coords, 0px grounding, 3 difficulties, charms, coins, debug 3x/fly, screenshots).
"""

import json
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame
from Main import (
    Game,
    MAIN_WORLD_PATH,
    TUTORIAL_PATH,
    MOHG_ARENA_PATH,
    MOHG_WAYGATE_SAFE_RETURN,
    SANS_ARENA_INNER_LEFT,
    SANS_ARENA_RIGHT_X,
    SANS_ARENA_CEILING_Y,
    SANS_ARENA_FLOOR_Y,
)
from Game_state import State
from bosses.base_boss import BossState
from enemies import Slimer, Bat, Mushroom
import save_manager

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step(game, n=1, dt=1 / 60, draw_each=False):
    for _ in range(n):
        game.update(dt)
        if draw_each:
            game.draw()


def test_1_mohg_bgm():
    print("\n[TASK 1] Testing Mohg Boss Theme BGM & Missing-File Guard...")
    g = Game()
    g.state = State.PLAYING

    resolved = g.audio._resolve_bgm_path("bgm_mohg")
    assert resolved is not None and os.path.exists(resolved), f"Mohg BGM file not resolved: {resolved}"
    print(f"  Resolved bgm_mohg -> {resolved}")

    # Spy on play_bgm & stop_bgm calls
    play_log = []
    stop_log = []
    orig_play = g.audio.play_bgm
    orig_stop = g.audio.stop_bgm

    def spy_play(track_name="sans_theme", volume=None, loops=-1):
        play_log.append((track_name, loops))
        return orig_play(track_name, volume=volume, loops=loops)

    def spy_stop(fadeout_ms=900):
        stop_log.append(fadeout_ms)
        return orig_stop(fadeout_ms=fadeout_ms)

    g.audio.play_bgm = spy_play
    g.audio.stop_bgm = spy_stop

    # Enter Mohg Arena & walk past trigger -> emerge -> dialogue -> Title Card
    g.new_game(map_path=MOHG_ARENA_PATH, is_tutorial=False, spawn_pos=(260, 656))
    g.mohg_return_respawn = MOHG_WAYGATE_SAFE_RETURN
    play_log.clear()
    stop_log.clear()

    g.player.pos_x = 520.0
    step(g, 145)  # finish emergence -> dialogue active
    assert g.dialogue_box.active
    assert len([t for t, _ in play_log if t == "bgm_mohg"]) == 0, "BGM started prematurely before Title Card"

    # Advance through all 3 lines -> Title Card appears -> BGM starts ONCE!
    for _ in range(6):
        if g.dialogue_box.active:
            g.dialogue_box.advance()
            step(g, 2)
    step(g, 5)
    mohg_plays = [p for p in play_log if p[0] == "bgm_mohg"]
    assert len(mohg_plays) == 1 and mohg_plays[0][1] == -1, f"Expected 1 looping bgm_mohg call, got {mohg_plays}"

    # Run through Title Card -> Phase 1 -> NIHIL! -> Phase 2: must NOT restart BGM!
    step(g, 110)
    g.boss.hp = g.boss.max_hp * 0.48
    step(g, 260)
    mohg_plays = [p for p in play_log if p[0] == "bgm_mohg"]
    assert len(mohg_plays) == 1, f"BGM restarted during Phase 1->NIHIL->Phase 2: {mohg_plays}"

    # Kill Mohg -> fadeout called!
    stop_before = len(stop_log)
    g.boss.force_debug_kill()
    step(g, 5)
    assert len(stop_log) > stop_before, "stop_bgm was not called on Mohg defeat!"

    # Missing-file safety test (must NOT crash!)
    ok_missing = orig_play("nonexistent_missing_bgm_xyz", loops=-1)
    assert ok_missing is False
    print("  [PASS] Mohg BGM plays once on Title Card, stays seamless across phases, fades on defeat, missing-file safe!")


def test_2_tutorial_and_world_save_persistence():
    print("\n[TASK 2] Testing Tutorial & Full-World Save/Load Persistence...")
    slot_file = save_manager.slot_path(3)
    backup_bytes = slot_file.read_bytes() if slot_file.exists() else None
    try:
        g = Game()
        g.state = State.PLAYING
        g.difficulty = "hard"
        g.new_game(map_path=TUTORIAL_PATH, is_tutorial=True)

        # Progress through ALL 7 Tutorial zones!
        tm = g.tutorial_manager
        tm.crystal.activated = True
        tm.gate1_open = True
        tm.dummy.be_attacked(999)
        tm.turret.on_parried()
        tm.turret.on_parried()
        tm.test_spikes.triggered = True
        tm.test_spikes.retract_ratio = 1.0
        tm.flask_practiced = True
        g.player.pos_x = 3000.0
        tm.slimer_1.take_damage(999)
        tm.slimer_2.take_damage(999)
        step(g, 5)
        assert all((tm.gate1_open, tm.gate2_open, tm.gate3_open, tm.gate4_open, tm.gate5_open))

        # Save at Tutorial Checkpoint into slot 3
        cp = g.checkpoints[-1]
        g.pending_save_checkpoint = cp
        g._commit_checkpoint_save(3)

        # Wipe in-memory state by starting fresh new_game, then load slot 3 via CONTINUE!
        g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False, keep_progress=False)
        assert g.tutorial_state == {} and not g.tutorial_completed
        status, data = save_manager.load_slot(3)
        assert status == save_manager.STATUS_VALID and data is not None
        g._restore_from_save(3, data)

        # Assert Tutorial did NOT reset!
        tm2 = g.tutorial_manager
        assert tm2 is not None
        assert tm2.crystal.activated, "Tutorial crystal reset on load!"
        assert not tm2.dummy.alive(), "Tutorial dummy resurrected on load!"
        assert not tm2.turret.alive(), "Tutorial turret resurrected on load!"
        assert tm2.test_spikes.triggered, "Tutorial spikes reset on load!"
        assert tm2.flask_practiced, "Tutorial flask practice reset on load!"
        assert not tm2.slimer_1.alive() and not tm2.slimer_2.alive(), "Tutorial slimers resurrected on load!"
        assert all((tm2.gate1_open, tm2.gate2_open, tm2.gate3_open, tm2.gate4_open, tm2.gate5_open))
        for gr in (tm2.gate1_rect, tm2.gate2_rect, tm2.gate3_rect, tm2.gate4_rect, tm2.gate5_rect):
            assert gr not in g.game_map.collisions, "Opened tutorial gate collision leaked back!"

        # Multi-zone audit: Main World + TORCH + Bosses + Miniboss + GitHub Bat/Mushroom kills!
        g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False, keep_progress=False)
        g.difficulty = "normal"
        g.miniboss_defeated = True
        g.boss_defeated = {"sans": True, "vergil": True, "mohg": True}
        g.mohg_intro_seen = True
        g.tutorial_completed = True
        g.player.coins = 77
        g.player.grant_charm("torch")
        # Kill 1 Mushroom & 1 Bat and save at CP 0
        mush = next(m for m in g.regular_enemies if isinstance(m, Mushroom))
        bat = next(m for m in g.regular_enemies if isinstance(m, Bat))
        killed_ids = {mush.spawn_id, bat.spawn_id}
        mush.take_damage(999)
        bat.take_damage(999)
        g.pending_save_checkpoint = g.checkpoints[0]
        g._commit_checkpoint_save(3)

        # Fresh game reset check (START GAME must wipe everything!)
        g.new_game(map_path=TUTORIAL_PATH, is_tutorial=True, keep_progress=False)
        assert not g.miniboss_defeated
        assert not any(g.boss_defeated.values())
        assert not g.tutorial_completed
        assert g.tutorial_manager.dummy.alive() and not g.tutorial_manager.gate1_open

        # Load slot 3 back -> verify EVERY zone flag, TORCH stand & killed Bat/Mushroom persist!
        status, data2 = save_manager.load_slot(3)
        assert status == save_manager.STATUS_VALID
        g._restore_from_save(3, data2)
        assert g.difficulty == "normal"
        assert g.miniboss_defeated is True
        assert g.boss_defeated == {"sans": True, "vergil": True, "mohg": True}
        assert g.mohg_intro_seen is True
        assert g.tutorial_completed is True
        assert g.player.coins == 77
        assert g.torch_stand.is_purchased(g.player) is True
        assert not g.timed_banners.is_active, "Defeat banner erroneously re-appeared on load!"
        alive_ids = {m.spawn_id for m in g.regular_enemies if m.alive()}
        assert killed_ids.isdisjoint(alive_ids), f"Cleared Bat/Mushroom resurrected on load: {killed_ids & alive_ids}"

        # Legacy save backward compatibility (missing tutorial_state, mohg_intro_seen, miniboss_defeated)
        legacy = json.loads(slot_file.read_text(encoding="utf-8"))
        legacy["world"].pop("tutorial_state", None)
        legacy["world"].pop("tutorial_completed", None)
        legacy["world"].pop("mohg_intro_seen", None)
        legacy["world"].pop("miniboss_defeated", None)
        slot_file.write_text(json.dumps(legacy), encoding="utf-8")
        st_leg, leg_data = save_manager.load_slot(3)
        assert st_leg == save_manager.STATUS_VALID and leg_data["world"]["tutorial_state"] == {}
        g._restore_from_save(3, leg_data)
        print("  [PASS] Tutorial & all 8 zones persist cleanly across save/load; legacy JSON safe; START GAME resets cleanly!")
    finally:
        if backup_bytes is not None:
            slot_file.write_bytes(backup_bytes)
        elif slot_file.exists():
            slot_file.unlink()


def test_3_sans_teleport_bounds_stress():
    print("\n[TASK 3] Stress-Testing Sans Teleports & 4-Way Arena Bounds (NORMAL / HARD / HELL)...")
    g = Game()
    g.state = State.PLAYING

    for diff in ("normal", "hard", "hell"):
        g.difficulty = diff
        g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False, spawn_pos=(2600, SANS_ARENA_FLOOR_Y))
        g._trigger_seamless_sans_encounter()
        for _ in range(10):
            if g.dialogue_box.active:
                g.dialogue_box.advance()
        step(g, 260)  # finish intro -> active combat
        sans = g.sans_boss
        assert sans is not None and sans.alive()
        assert sans.arena_ceiling_y == float(SANS_ARENA_CEILING_Y)
        assert sans.arena_floor_y == float(SANS_ARENA_FLOOR_Y)

        # Force 20 Attack 4 Telekinesis Slams + 10 Attack 6 Chain Teleports while spamming Q Dash!
        for i in range(20):
            g.player.dash_cooldown = 0.0
            g.player.flip = (i % 2 == 0)
            g.player.start_dash()
            sans.change_state(BossState.ATTACK_4)
            step(g, 45)
            r = g.player.collision_rect
            assert r.left >= SANS_ARENA_INNER_LEFT - 2, f"[{diff}] Player escaped LEFT: {r.left} < {SANS_ARENA_INNER_LEFT}"
            assert r.right <= SANS_ARENA_RIGHT_X + 2, f"[{diff}] Player escaped RIGHT: {r.right} > {SANS_ARENA_RIGHT_X}"
            assert r.top >= SANS_ARENA_CEILING_Y - 2, f"[{diff}] Player escaped CEILING to 2F/3F/4F: {r.top} < {SANS_ARENA_CEILING_Y}"
            assert r.bottom <= SANS_ARENA_FLOOR_Y + 8, f"[{diff}] Player fell below FLOOR: {r.bottom}"

        for i in range(5):
            sans.change_state(BossState.ATTACK_6)
            step(g, 60)
            sr = sans.collision_rect
            assert sr.left >= SANS_ARENA_INNER_LEFT - 10 and sr.right <= SANS_ARENA_RIGHT_X + 10
            assert sr.top >= SANS_ARENA_CEILING_Y - 10

        # Verify DEBUG G-key Fly mode is NOT blocked by arena clamp!
        g.debug_mode = True
        g.player.toggle_fly()
        g.player.pos_x = 1200.0
        g.player.pos_y = 1000.0
        sans.clamp_player_to_arena()
        assert g.player.pos_x == 1200.0 and g.player.pos_y == 1000.0, "Arena clamp broke Debug Fly mode!"
        g.player.disable_fly()
        g.debug_mode = False

    print("  [PASS] 60 Telekinesis Slams + 15 Chain Teleports + Q-Dash spam stayed 100% inside 1F Judgement Hall across all 3 difficulties!")


def test_4_sans_title_card_bgm_sync():
    print("\n[TASK 4] Testing Sans BGM Exact-Frame Sync with Title Card...")
    g = Game()
    g.state = State.PLAYING

    bgm_events = []
    orig_play = g.audio.play_bgm

    def spy_play(track_name="sans_theme", volume=None, loops=-1):
        bgm_events.append((track_name, getattr(g.boss, "title_card_active", False), getattr(g.boss, "state", "")))
        return orig_play(track_name, volume=volume, loops=loops)

    g.audio.play_bgm = spy_play

    for diff in ("normal", "hard", "hell"):
        bgm_events.clear()
        g.difficulty = diff
        g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False, spawn_pos=(2800, SANS_ARENA_FLOOR_Y))
        g._trigger_seamless_sans_encounter()
        for _ in range(10):
            if g.dialogue_box.active:
                g.dialogue_box.advance()

        tc_first_frame = None
        bgm_first_frame = None
        for f in range(300):
            prev_n = len(bgm_events)
            g.update(1 / 60)
            if tc_first_frame is None and getattr(g.sans_boss, "title_card_active", False):
                tc_first_frame = f
            if bgm_first_frame is None and len(bgm_events) > prev_n:
                bgm_first_frame = f

        sans_calls = [e for e in bgm_events if e[0] == "sans_theme"]
        assert len(sans_calls) == 1, f"[{diff}] Expected exactly 1 sans_theme play_bgm call, got {sans_calls}"
        assert tc_first_frame == bgm_first_frame, f"[{diff}] Desync: title_card frame={tc_first_frame}, bgm frame={bgm_first_frame}"
        assert sans_calls[0][1] is True, f"[{diff}] BGM triggered while title_card_active=False"

    print("  [PASS] Sans BGM triggers on the EXACT Title Card frame (1 call, 0 restarts in combat) across NORMAL/HARD/HELL!")


def test_5_github_bat_and_mushroom():
    print("\n[TASK 5] Testing GitHub Bat & Mushroom Spawns, Difficulty, Charms, Debug & Screenshots...")
    g = Game()
    g.state = State.PLAYING

    # 1. Verify Main World exact GitHub spawn counts & coordinates
    g.difficulty = "hell"
    g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)
    bats = [m for m in g.regular_enemies if isinstance(m, Bat)]
    mushrooms = [m for m in g.regular_enemies if isinstance(m, Mushroom)]
    assert len(bats) == 7, f"Expected 7 Bats in main_world.tmx, got {len(bats)}"
    assert len(mushrooms) == 2, f"Expected 2 Mushrooms in main_world.tmx, got {len(mushrooms)}"
    mush_coords = sorted((round(m.spawn_x), round(m.spawn_y)) for m in mushrooms)
    assert mush_coords == [(1740, 1312), (3740, 1312)], f"Unexpected Mushroom coords: {mush_coords}"
    for m in mushrooms:
        assert m.max_hp == 40 and m.attack_damage == 8 and m.body_damage == 4
    for b in bats:
        assert b.max_hp == 16 and b.attack_damage == 6

    # Capture 3F Mushroom screenshot
    g.player.pos_x = 1580.0
    g.player.pos_y = 1312.0
    g.player.sync_boxes()
    g.update_camera()
    step(g, 15, draw_each=True)
    p_mush = os.path.join(SHOT_DIR, "github_mushroom_3f.png")
    pygame.image.save(g.screen, p_mush)
    print("  Saved:", p_mush)

    # Capture 2F Bat screenshot
    g.player.pos_x = 2660.0
    g.player.pos_y = 2000.0
    g.player.sync_boxes()
    g.update_camera()
    step(g, 15, draw_each=True)
    p_bat2 = os.path.join(SHOT_DIR, "github_bat_2f.png")
    pygame.image.save(g.screen, p_bat2)
    print("  Saved:", p_bat2)

    # 2. Verify Difficulty scaling (NORMAL 0.6x / HARD 0.8x / HELL 1.0x)
    for diff, exp_b_hp, exp_m_hp in (("normal", 10, 24), ("hard", 13, 32), ("hell", 16, 40)):
        g.difficulty = diff
        g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)
        b0 = next(m for m in g.regular_enemies if isinstance(m, Bat))
        m0 = next(m for m in g.regular_enemies if isinstance(m, Mushroom))
        assert b0.max_hp == exp_b_hp, f"[{diff}] Bat HP {b0.max_hp} != {exp_b_hp}"
        assert m0.max_hp == exp_m_hp, f"[{diff}] Mushroom HP {m0.max_hp} != {exp_m_hp}"
        assert b0.attack_damage >= 1 and m0.attack_damage >= 1 and m0.body_damage >= 1

    # 3. Verify Charms (BLUE SOUL Karma DoT, LORD'S EXULTATION Bleed, YAMATO SHARD) + Coin drop + Clean death
    g.difficulty = "hell"
    g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False)
    for cid in ("blue_soul", "yamato_shard", "lords_exultation"):
        g.player.grant_charm(cid)
        if cid not in g.player.equipped_charms:
            g.player.equipped_charms.append(cid)
    m0 = next(m for m in g.regular_enemies if isinstance(m, Mushroom))
    m0._karma_timer = 2.5
    m0._karma_interval = 0.2
    m0._karma_damage = 5.0
    m0._karma_tick = 0.05
    hp_before = m0.hp
    step(g, 10)
    assert m0.hp < hp_before, "BLUE SOUL Karma DoT did not damage Mushroom!"
    m0.take_damage(999)
    step(g, 2)
    assert not m0.alive() and m0.is_dead, "Mushroom failed to die cleanly!"
    assert len(g.coins_group) > 0, "Mushroom did not drop coins on death!"

    # 4. Verify Basement (Sewer) Bats & Slimers + Glowing Red Eyes in Dark Sewer!
    g.new_game(map_path="map/basement.tmx", is_tutorial=False, spawn_pos=(1920, 576))
    b_bats = [m for m in g.regular_enemies if isinstance(m, Bat)]
    b_slimes = [m for m in g.regular_enemies if isinstance(m, Slimer)]
    assert len(b_bats) == 2 and len(b_slimes) == 3, f"Expected 2 Bats + 3 Slimers in basement, got {len(b_bats)}B/{len(b_slimes)}S"
    g.player.pos_x = 1920.0
    g.player.pos_y = 576.0
    g.player.sync_boxes()
    g._reset_basement_intro()
    g.update_camera()
    step(g, 15, draw_each=True)
    p_bsew = os.path.join(SHOT_DIR, "github_bat_sewer_dark.png")
    pygame.image.save(g.screen, p_bsew)
    print("  Saved:", p_bsew)

    # Verify DEBUG_MODE G-key Fly ignores Bat contact hitboxes!
    g.debug_mode = True
    g.player.toggle_fly()
    g.player.god_mode = False  # test fly immunity specifically!
    bat0 = b_bats[0]
    g.player.pos_x = bat0.pos_x
    g.player.pos_y = bat0.pos_y
    g.player.sync_boxes()
    hp_pre = g.player.player_hp
    step(g, 15)
    assert g.player.player_hp == hp_pre, "Flying player took contact damage from Bat!"
    print("  [PASS] All GitHub Bat & Mushroom spawns, difficulty scaling, charms, coins, dark glow & Debug Fly verified!")


if __name__ == "__main__":
    test_1_mohg_bgm()
    test_2_tutorial_and_world_save_persistence()
    test_3_sans_teleport_bounds_stress()
    test_4_sans_title_card_bgm_sync()
    test_5_github_bat_and_mushroom()
    print("\n=== ALL 5 TASK VERIFICATION SUITES PASSED ===")
    pygame.quit()
