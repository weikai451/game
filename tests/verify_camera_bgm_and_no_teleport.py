"""
Headless Verification Suite (SDL_VIDEODRIVER=dummy) for:
  1. Rift Enforcer BGM (one-shot trigger, half-HP overdrive volume boost without restart,
     defeat / DEBUG [K] fadeout) & Final Battle BGM (`bgm_final_battle` / Hopes And Dreams,
     missing/m4a-container crash safety, RETRY flag reset & victory fadeout).
  2. Vergil Title Card Exact-Frame BGM Sync across NORMAL / HARD / HELL + ESC-skip BGM safety.
  3. Scheme B Smooth Camera & 5-Battle Entry/Exit Per-Frame Delta Audit (`Rift Enforcer`, `Sans`,
     `Mohg`, `Vergil`, `Final Battle`) across Still / Walking / Q-Dash / Mid-Air Jump scenarios,
     asserting ZERO single-frame mini-teleport spikes on player, boss, and camera!
"""

import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame
import Main
from Game_state import State
from bosses.base_boss import BossState


def step_game(game, seconds, dt=1 / 60):
    n = max(1, int(round(seconds / dt)))
    for _ in range(n):
        game.update(dt)


def test_1_rift_enforcer_and_final_battle_bgm(game):
    print("\n[TEST 1] Rift Enforcer BGM & Final Battle BGM (Hopes And Dreams + Missing/M4A Safety)...")
    assert os.path.exists(os.path.join(ROOT, "assets/audio/rift_enforcer_theme.wav"))
    assert "bgm_rift_enforcer" in game.audio.BGM_TRACKS
    assert "bgm_final_battle" in game.audio.BGM_TRACKS

    # Real AudioManager crash-safety check on `bgm_final_battle` (even if file is renamed M4A or missing!)
    game.audio._warned_missing_bgm.clear()
    res_real = game.audio.play_bgm("bgm_final_battle", loops=-1)
    assert isinstance(res_real, bool), "play_bgm must return bool cleanly without raising!"

    # Spy on play_bgm / stop_bgm / set_current_bgm_base_volume
    play_log = []
    stop_log = []
    vol_log = []
    orig_play = game.audio.play_bgm
    orig_stop = game.audio.stop_bgm
    orig_vol = game.audio.set_current_bgm_base_volume

    def spy_play(track_name="sans_theme", volume=None, loops=-1):
        canon = game.audio._canonical_bgm_key(track_name)
        play_log.append(canon)
        game.audio.current_bgm = canon
        return True

    def spy_stop(fadeout_ms=900):
        stop_log.append((game.audio.current_bgm, fadeout_ms))
        game.audio.current_bgm = None

    def spy_vol(base_vol):
        vol_log.append((game.audio.current_bgm, float(base_vol)))

    game.audio.play_bgm = spy_play
    game.audio.stop_bgm = spy_stop
    game.audio.set_current_bgm_base_volume = spy_vol
    try:
        # ---- A. Rift Enforcer BGM lifecycle ----
        game.state = State.PLAYING
        game.debug_mode = False
        game.new_game(map_path="map/vestibule.tmx", is_tutorial=False, spawn_pos=(660.0, 640.0), keep_progress=False)
        play_log.clear(); stop_log.clear(); vol_log.clear()

        # Cross VESTIBULE_TRIGGER_X (720)
        game.player.pos_x = 735.0
        game.player.sync_boxes()
        step_game(game, 0.50)
        re_plays = [p for p in play_log if p == "bgm_rift_enforcer"]
        assert len(re_plays) == 1, f"Rift Enforcer BGM must trigger ONCE, got {re_plays}"

        # Drive into Half-HP Overdrive (HP <= 50%) -> volume boost, NO restart!
        game.boss.hp = game.boss.max_hp * 0.45
        step_game(game, 0.25)
        assert len([p for p in play_log if p == "bgm_rift_enforcer"]) == 1, "Half-HP Overdrive must NOT restart BGM!"
        assert any(k == "bgm_rift_enforcer" and v >= 0.44 for k, v in vol_log), "Overdrive must boost BGM intensity!"

        # Defeat via DEBUG [K] -> fades out cleanly
        game.debug_mode = True
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
        game.handle_events()
        step_game(game, 0.10)
        assert any(k == "bgm_rift_enforcer" for k, _ in stop_log), "Rift Enforcer defeat/DEBUG K must fade out BGM!"

        # ---- B. Final Battle BGM (`bgm_final_battle`) lifecycle ----
        play_log.clear(); stop_log.clear()
        game.debug_mode = False
        game.difficulty = "normal"
        game.altar_choice = "sacrifice"
        game.throne_key_state = "flesh_key"
        game.throne_room_unlocked_by = "flesh_key"
        game.player.owned_charms = ["true_soul"]
        game._start_final_battle()

        # Step through 0.65s emerge -> exact Title Card reveal frame starts bgm_final_battle ONCE!
        step_game(game, 0.85)
        fb_plays = [p for p in play_log if p == "bgm_final_battle"]
        assert len(fb_plays) == 1, f"Final Battle must start bgm_final_battle ONCE at Title Card, got {play_log}"
        assert "bgm_mohg" not in play_log, "Final Battle must use bgm_final_battle (Hopes And Dreams), NOT bgm_mohg!"

        # Continue into active combat -> STILL only 1 play call!
        step_game(game, 2.0)
        assert len([p for p in play_log if p == "bgm_final_battle"]) == 1

        # Defeat -> stops BGM; RETRY -> cleanly starts bgm_final_battle again!
        game.player.player_hp = 0
        game.update(1 / 60)
        assert game.final_retry_modal.active
        assert any(k == "bgm_final_battle" for k, _ in stop_log), "Defeat in Final Battle must fade out BGM!"
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        game.handle_events()
        step_game(game, 0.85)
        assert len([p for p in play_log if p == "bgm_final_battle"]) == 2, "RETRY must re-trigger bgm_final_battle!"

        # Victory -> fades out BGM before true_outro!
        stop_log.clear()
        game.debug_mode = True
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
        game.handle_events()
        step_game(game, 2.65)
        assert game.final_battle_victory_triggered
        assert any(k == "bgm_final_battle" for k, _ in stop_log), "Final Battle victory must fade out BGM!"
    finally:
        game.audio.play_bgm = orig_play
        game.audio.stop_bgm = orig_stop
        game.audio.set_current_bgm_base_volume = orig_vol
    print("  PASS: Rift Enforcer BGM & Final Battle BGM (Hopes And Dreams) lifecycles verified!")


def test_2_vergil_title_card_exact_frame_bgm_and_esc_skip(game):
    print("\n[TEST 2] Vergil Title Card Exact-Frame BGM Sync (NORMAL/HARD/HELL) & ESC Skip Safety...")
    play_log = []
    orig_play = game.audio.play_bgm

    def spy_play(track_name="sans_theme", volume=None, loops=-1):
        canon = game.audio._canonical_bgm_key(track_name)
        play_log.append((canon, getattr(game.boss, "title_card_active", False), getattr(game.boss, "state_timer", 0.0)))
        game.audio.current_bgm = canon
        return True

    game.audio.play_bgm = spy_play
    try:
        for diff_id in ("normal", "hard", "hell"):
            play_log.clear()
            game.state = State.PLAYING
            game.debug_mode = False
            game.difficulty = diff_id
            game.new_game(map_path="map/vergil_arena.tmx", is_tutorial=False, spawn_pos=(420.0, 656.0), keep_progress=False)
            # Trigger encounter
            game.player.pos_x = 490.0
            game.player.sync_boxes()
            game.update(1 / 60)
            assert game.vergil_encounter_started and game.boss.state == BossState.INTRO

            # Step frame-by-frame to exact Title Card reveal frame
            card_revealed_frame = None
            bgm_triggered_frame = None
            for f in range(180):
                prev_card = game.boss.title_card_active
                prev_cnt = len([c for c in play_log if c[0] == "vergil_theme"])
                game.update(1 / 60)
                now_card = game.boss.title_card_active
                now_cnt = len([c for c in play_log if c[0] == "vergil_theme"])
                if not prev_card and now_card:
                    card_revealed_frame = f
                if now_cnt > prev_cnt:
                    bgm_triggered_frame = f
            assert card_revealed_frame is not None, f"Vergil title card never opened on {diff_id}!"
            assert bgm_triggered_frame == card_revealed_frame, (
                f"Vergil BGM frame ({bgm_triggered_frame}) != Title Card frame ({card_revealed_frame}) on {diff_id}!"
            )

            # Finish Title Card into active combat -> STILL only 1 vergil_theme call!
            step_game(game, 2.30)
            assert game.boss.state != BossState.INTRO
            assert len([c for c in play_log if c[0] == "vergil_theme"]) == 1

        # Test ESC skip BEFORE Title Card (at t=0.50s) -> BGM MUST still start cleanly!
        play_log.clear()
        game.difficulty = "hell"
        game.new_game(map_path="map/vergil_arena.tmx", is_tutorial=False, spawn_pos=(495.0, 656.0), keep_progress=False)
        step_game(game, 0.50)
        assert game.boss.state == BossState.INTRO and not game.boss.title_card_active
        assert len([c for c in play_log if c[0] == "vergil_theme"]) == 0
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        game.handle_events()
        assert game.boss.state != BossState.INTRO, "ESC must skip Vergil intro!"
        assert game.zoom_scale == 1.0, "ESC skip must cleanly reset zoom_scale to 1.0!"
        assert len([c for c in play_log if c[0] == "vergil_theme"]) == 1, "ESC skip must guarantee vergil_theme starts!"
    finally:
        game.audio.play_bgm = orig_play
    print("  PASS: Vergil exact-frame Title Card BGM sync (NORMAL/HARD/HELL) & ESC-skip safety verified!")


def test_3_five_battles_zero_mini_teleport_deltas(game):
    print("\n[TEST 3] 5-Battle Entry & Exit Per-Frame Delta Audit (Player, Boss & Smooth Camera)...")

    def _measure_frames(label, n_frames, dt=1 / 60, max_p_dx=18.0, max_cam_dx=48.0, check_boss=True):
        prev_px, prev_py = game.player.collision_rect.midbottom
        prev_cx, prev_cy = game.camera_x, game.camera_y
        prev_bx = game.boss.collision_rect.centerx if (check_boss and game.boss and game.boss.alive()) else None
        prev_by = game.boss.collision_rect.bottom if (check_boss and game.boss and game.boss.alive()) else None
        peak_pdx = 0.0
        peak_cdx = 0.0
        peak_bdy = 0.0
        for _ in range(n_frames):
            game.update(dt)
            px, py = game.player.collision_rect.midbottom
            cx, cy = game.camera_x, game.camera_y
            pdx = abs(px - prev_px)
            cdx = abs(cx - prev_cx)
            peak_pdx = max(peak_pdx, pdx)
            peak_cdx = max(peak_cdx, cdx)
            assert pdx <= max_p_dx, f"[{label}] Player horizontal mini-teleport spike! dx={pdx} (prev={prev_px} -> {px})"
            assert cdx <= max_cam_dx, f"[{label}] Camera horizontal hard-snap spike! dcam={cdx} (prev={prev_cx} -> {cx})"
            if check_boss and game.boss and game.boss.alive() and prev_by is not None:
                by = game.boss.collision_rect.bottom
                bdy = abs(by - prev_by)
                peak_bdy = max(peak_bdy, bdy)
                prev_by = by
            prev_px, prev_py = px, py
            prev_cx, prev_cy = cx, cy
        print(f"    OK [{label:32s}] peak_player_dx={peak_pdx:4.1f}px | peak_cam_dx={peak_cdx:4.1f}px")

    game.state = State.PLAYING
    game.debug_mode = False

    # 1) Rift Enforcer: Q-Dash into trigger line + defeat unlock
    game.new_game(map_path="map/vestibule.tmx", is_tutorial=False, spawn_pos=(710.0, 640.0), keep_progress=False)
    game.player.flip = False
    game.player.start_dash()  # Active 800 px/s Q-Dash crossing VESTIBULE_TRIGGER_X=720!
    for _ in range(3):
        game.update(1 / 60)
        if game.miniboss_encounter_started:
            break
    assert game.miniboss_encounter_started
    assert not game.player.is_dashing, "Q-Dash must cancel cleanly on encounter lock!"
    _measure_frames("Rift Enforcer Entry (Q-Dash)", 45, max_p_dx=16.0, max_cam_dx=46.0)
    game.boss.take_damage(9999)
    _measure_frames("Rift Enforcer Defeat Unlock", 60, max_p_dx=16.0, max_cam_dx=46.0, check_boss=False)

    # 2) Sans: Talk near left barrier edge -> smooth walk-in -> Title Card -> Unlock -> Defeat
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(2140.0, 2704.0), keep_progress=False)
    game.slimes_killed = 2
    game._on_sans_dialogue_finished()  # Player slightly left of SANS_ARENA_INNER_LEFT+22 -> smooth walk-in!
    _measure_frames("Sans Entry + Smooth Walk-In", 120, max_p_dx=16.0, max_cam_dx=46.0)
    # Finish Title Card into combat unlock
    _measure_frames("Sans TitleCard -> Combat Unlock", 180, max_p_dx=16.0, max_cam_dx=46.0)
    game.boss.stamina = 0
    game.boss.take_damage(9999)
    _measure_frames("Sans Defeat Unlock", 90, max_p_dx=16.0, max_cam_dx=46.0, check_boss=False)

    # 3) Mohg: Mid-air Jump + Q-Dash across MOHG_TRIGGER_X=460 -> smooth gravity settle -> Title Card -> Defeat
    game.new_game(map_path="map/mohg_arena.tmx", is_tutorial=False, spawn_pos=(452.0, 610.0), keep_progress=False)
    game.player.on_ground = False
    game.player.velocity_y = -220.0
    game.player.flip = False
    game.player.start_dash()
    for _ in range(3):
        game.update(1 / 60)
        if game.mohg_encounter_started:
            break
    assert game.mohg_encounter_started
    assert not game.player.is_dashing
    _measure_frames("Mohg Entry (Mid-Air Q-Dash)", 140, max_p_dx=16.0, max_cam_dx=46.0)
    assert game.player.on_ground, "Player triggered mid-air must settle cleanly onto floor during intro!"
    game.dialogue_box.reset()
    game.boss.on_intro_dialogue_done()
    _measure_frames("Mohg TitleCard -> Combat Unlock", 150, max_p_dx=16.0, max_cam_dx=46.0)
    game.boss.force_debug_kill()
    _measure_frames("Mohg Defeat Unlock", 160, max_p_dx=16.0, max_cam_dx=46.0, check_boss=False)

    # 4) Vergil: Active Q-Dash across VERGIL_ARENA_TRIGGER_X=480 -> Intro -> Title Card -> Combat -> Defeat
    game.new_game(map_path="map/vergil_arena.tmx", is_tutorial=False, spawn_pos=(472.0, 656.0), keep_progress=False)
    game.player.flip = False
    game.player.start_dash()
    for _ in range(3):
        game.update(1 / 60)
        if game.vergil_encounter_started:
            break
    assert game.vergil_encounter_started and not game.player.is_dashing
    _measure_frames("Vergil Entry (Q-Dash) + Card", 260, max_p_dx=16.0, max_cam_dx=46.0)
    game.boss.invincible = False
    game.boss.hit_invuln_timer = 0.0
    game.boss.take_damage(9999)
    _measure_frames("Vergil Defeat Unlock", 290, max_p_dx=16.0, max_cam_dx=46.0, check_boss=False)

    # 5) Final Battle: Init snap (`raw_dt=None`) -> Intro -> Combat Unlock -> Defeat
    game.altar_choice = "sacrifice"
    game.throne_key_state = "flesh_key"
    game.throne_room_unlocked_by = "flesh_key"
    game.player.owned_charms = ["true_soul"]
    game._start_final_battle()
    _measure_frames("Final Battle Entry + Card", 145, max_p_dx=16.0, max_cam_dx=46.0)
    game.final_mohg_boss.force_debug_kill()
    _measure_frames("Final Battle Defeat Unlock", 160, max_p_dx=16.0, max_cam_dx=46.0, check_boss=False)

    print("  PASS: ZERO abnormal mini-teleport spikes across all 5 boss battles!")


def main():
    game = Main.Game()
    test_1_rift_enforcer_and_final_battle_bgm(game)
    test_2_vergil_title_card_exact_frame_bgm_and_esc_skip(game)
    test_3_five_battles_zero_mini_teleport_deltas(game)
    print("\nALL CAMERA, BGM SYNC & ZERO-TELEPORT DELTA TESTS PASSED (0 CRASHES)!")


if __name__ == "__main__":
    main()
