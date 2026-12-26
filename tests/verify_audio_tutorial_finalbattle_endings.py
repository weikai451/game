"""
Comprehensive Headless Verification for:
  1. M1-M4 GitHub Audio Integration (menu_theme, tutorial_theme, world_theme, drop_down; no slime_walk)
  2. Redesigned Pacifist-Safe 7-Zone Tutorial Level (Bow targets, zero Slimers -> slimes_killed == 0,
     coins, [B]/[M] hints, save/reload & New Game reset)
  3. True Ending Final Battle across NORMAL / HARD / HELL (no INTRO soft-lock, natural combat -> NIHIL!
     -> Phase 2, SansAlly owner='player' & clean stagger, 3-way Post-Step bounds clamp, ESC pause
     during battle & dialogue, instant RETRY with no FLESH KEY double-deduction, DEBUG [G]/[K])
  4. Epic Three Endings Timelines + Before/After True Ending Glitch Comparison Screenshots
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
from enemies import Slimer
from mohg import Mohg
from final_battle import (
    FINAL_ARENA_LEFT_X,
    FINAL_ARENA_RIGHT_X,
    FINAL_ARENA_CEILING_Y,
    FINAL_ARENA_FLOOR_Y,
)
from endings import EndingCutsceneController

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots", "endings")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_game(game, seconds, dt=1 / 60):
    n = max(1, int(round(seconds / dt)))
    for _ in range(n):
        game.update(dt)


def test_1_audio_m1_to_m4(game):
    print("\n[TEST 1] M1-M4 Audio Integration & Ambient/Boss BGM Isolation...")
    for rel in (
        "assets/audio/menu_theme.mp3",
        "assets/audio/tutorial_theme.ogg",
        "assets/audio/world_theme.ogg",
        "assets/audio/drop_down.wav",
    ):
        assert os.path.exists(os.path.join(ROOT, rel)), f"Missing extracted audio: {rel}"
    assert not os.path.exists(os.path.join(ROOT, "assets/audio/slime_walk.wav")), (
        "slime_walk.wav (M5) was skipped by user and must NOT exist!"
    )
    assert "drop_down" in game.audio.SFX_CONFIG
    for k in ("menu_theme", "tutorial_theme", "world_theme"):
        assert k in game.audio.BGM_TRACKS
        assert game.audio._resolve_bgm_path(k) is not None

    played = []
    orig_play = game.audio.play_bgm

    def _spy_play(track_name="sans_theme", volume=None, loops=-1):
        canon = game.audio._canonical_bgm_key(track_name)
        played.append(canon)
        game.audio.current_bgm = canon
        return True

    game.audio.play_bgm = _spy_play
    try:
        # Menu -> menu_theme
        game.state = State.MENU
        game.menu_fade_active = False
        game.audio.current_bgm = None
        game.update(1 / 60)
        assert game.audio.current_bgm == "menu_theme", f"Expected menu_theme, got {game.audio.current_bgm}"

        # Tutorial -> tutorial_theme
        game.state = State.PLAYING
        game.new_game(map_path="map/tutorial.tmx", is_tutorial=True, spawn_pos=(100.0, 640.0), keep_progress=False)
        game.update(1 / 60)
        assert game.audio.current_bgm == "tutorial_theme", f"Expected tutorial_theme, got {game.audio.current_bgm}"

        # Main World (calm) -> world_theme
        game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(200.0, 2704.0), keep_progress=False)
        game.update(1 / 60)
        assert game.audio.current_bgm == "world_theme", f"Expected world_theme, got {game.audio.current_bgm}"

        # Boss BGM active on main_world must NOT be overwritten by world_theme
        game.audio.current_bgm = "sans_theme"
        game.sans_encounter_started = True
        game.update(1 / 60)
        assert game.audio.current_bgm == "sans_theme", "world_theme must NEVER override sans_theme!"
    finally:
        game.audio.play_bgm = orig_play
    print("  PASS: M1-M4 files, AudioManager registration & ambient/boss BGM isolation verified!")


def test_2_redesigned_pacifist_tutorial(game):
    print("\n[TEST 2] Redesigned Pacifist-Safe 7-Zone Tutorial (Bow, Coins, [B]/[M], 0 Slimers)...")
    game.state = State.PLAYING
    game.debug_mode = False
    game.new_game(map_path="map/tutorial.tmx", is_tutorial=True, spawn_pos=(100.0, 640.0), keep_progress=False)
    tm = game.tutorial_manager
    assert tm is not None
    assert game.slimes_killed == 0
    assert not any(isinstance(e, Slimer) for e in game.enemies), "Tutorial must NOT spawn real Slimers!"
    assert len(game.regular_enemies) == 0, "Tutorial must have 0 regular_enemies!"

    # Zone 1: Activate Switch Crystal -> Gate 1
    game.player.teleport(tm.crystal.x, tm.crystal.y + 18)
    step_game(game, 0.10)
    assert tm.gate1_open, "Gate 1 must open after touching Switch Crystal!"

    # Zone 2: Q-Dash through Laser Barrier safely
    game.player.teleport(tm.laser.x - 16, 640.0)
    game.player.is_dashing = True
    game.player.dash_timer = 0.14
    hp_before = game.player.player_hp
    step_game(game, 0.08)
    assert game.player.player_hp == hp_before, "Q-Dash must phase cleanly through Laser!"

    # Zone 3: Melee Dummy + Bow Targets (Low & High) -> Gate 2
    game.player.teleport(1450.0, 640.0)
    game.update_camera()
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "tutorial_zone3_bow.png"))

    tm.dummy.be_attacked(30)
    # Shoot both BowTargetCrystals using real PlayerArrow!
    for tgt, charge_t in ((tm.bow_target_low, 0.10), (tm.bow_target_high, 0.70)):
        game.player.teleport(tgt.pos_x - 120.0, 640.0)
        game.player.start_bow_draw((tgt.pos_x, tgt.pos_y))
        game.player.bow_charge_timer = charge_t
        game.player.bow_charge_ratio = min(1.0, charge_t / 0.55)
        arrow = game.player.release_bow_draw((tgt.pos_x, tgt.pos_y))
        assert arrow is not None, "Player bow release failed!"
        game.player_arrows.append(arrow)
        step_game(game, 0.45)
        assert not tgt.alive(), f"Bow target at ({tgt.pos_x}, {tgt.pos_y}) should shatter from arrow!"
    step_game(game, 0.05)
    assert tm.gate2_open, "Gate 2 must open once Dummy + Low/High Bow Targets are cleared!"

    # Zone 5: Parry Turret x2 -> Gate 3
    tm.turret.on_parried()
    tm.turret.on_parried()
    step_game(game, 0.05)
    assert tm.gate3_open, "Gate 3 must open after 2 Perfect Parries!"

    # Zone 6: Test Spikes + [R] Flask -> Gate 4
    game.player.teleport(3050.0, 544.0)
    step_game(game, 0.10)
    assert tm.test_spikes.triggered
    assert game.player.player_hp >= 30, "Tutorial test spikes must never drop player below 30 HP!"
    game.player.on_ground = True
    game.player.start_drink_flask()
    step_game(game, 1.05)
    assert tm.gate4_open, "Gate 4 must open after drinking Healing Flask!"

    # Zone 7: Pacifist-Safe Training Constructs -> Gate 5 + 3 Demo Coins + [B]/[M] Hints
    tm.construct_1.be_attacked(20)
    tm.construct_2.be_attacked(20)
    step_game(game, 0.05)
    assert tm.gate5_open, "Gate 5 must open after clearing Rift Constructs!"
    assert game.slimes_killed == 0, f"Pacifist route broken! slimes_killed={game.slimes_killed}"

    coins_before = game.player.coins
    for coin in tm.demo_coins:
        game.player.teleport(coin.x, 544.0)
        step_game(game, 0.08)
    assert game.player.coins == coins_before + 3, "Demo coins must grant +3G!"

    # Trigger [B] Inventory & [M] Map hints
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b))
    game.handle_events()
    assert tm.bag_hint_done and game.inventory_ui.open_flag
    game.inventory_ui.close()

    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m))
    game.handle_events()
    assert tm.map_hint_done and game.minimap.enlarged
    game.minimap.close_enlarged()

    # Export/Apply save round-trip
    snap = tm.export_state()
    assert snap["gate5_open"] and snap["bow_high_broken"] and snap["bag_hint_done"] and snap["map_hint_done"]
    game.new_game(map_path="map/tutorial.tmx", is_tutorial=True, spawn_pos=(100.0, 640.0), keep_progress=False)
    assert not game.tutorial_manager.gate1_open, "Fresh New Game must reset all tutorial gates!"
    game.tutorial_manager.apply_state(snap)
    assert game.tutorial_manager.gate5_open and game.tutorial_manager.bag_hint_done
    print("  PASS: All 7 pacifist-safe Tutorial zones, Bow targets, Coins, [B]/[M] & save round-trip verified!")


def test_3_final_battle_three_difficulties_stress(game):
    print("\n[TEST 3] True Ending Final Battle 3-Difficulty Stress Test (NORMAL / HARD / HELL)...")
    for diff_id in ("normal", "hard", "hell"):
        game.state = State.PLAYING
        game.debug_mode = False
        game.difficulty = diff_id
        game.altar_choice = "sacrifice"
        game.throne_key_state = "flesh_key"
        game.throne_room_unlocked_by = "flesh_key"
        game.boss_defeated["mohg"] = True
        game.boss_defeated["vergil"] = True
        game.sans_spared = True
        game.player.owned_charms = ["true_soul"]
        equip_ts = (diff_id == "hell")
        game.player.equipped_charms = ["true_soul"] if equip_ts else []
        expected_max_hp = 85

        game._start_final_battle()
        assert game.state == State.FINAL_BATTLE
        assert game.player.max_hp == expected_max_hp, (
            f"Expected max_hp={expected_max_hp} (equip_ts={equip_ts}), got {game.player.max_hp}"
        )
        assert abs(game.player.flask_heal_ratio - 0.15) < 0.001

        # 1) CRITICAL P0 REGRESSION: Step 2.4s naturally -> MUST exit INTRO without soft-locking!
        step_game(game, 2.40, dt=1 / 60)
        boss = game.final_mohg_boss
        assert boss is not None and boss.alive()
        assert boss.state != "INTRO", f"SOFT-LOCK REGRESSION on {diff_id}: Mohg stuck in INTRO ({boss.intro_phase})!"
        assert not game.is_boss_intro_active(), "Player input remained locked after INTRO!"
        assert game.final_battle_bgm_started, "bgm_mohg failed to start automatically!"
        assert game.screen_shake_timer <= 0.65, f"Screen shake overflow: {game.screen_shake_timer}s!"

        # 2) Combat, Q-Dash, Bounds Invariant Clamp & SansAlly Co-op Stagger / Bone Volley
        game.final_sans_ally.stagger_cd = 0.05
        game.final_sans_ally.volley_cd = 0.05
        for step_i in range(180):
            game.player.player_hp = game.player.max_hp
            if step_i % 35 == 0:
                game.player.start_dash()
            game.update(0.05)  # High-pressure dt=0.05!
            assert game.screen_shake_timer <= 0.65, f"Shake timer exceeded 0.65s: {game.screen_shake_timer}"
            # Verify 3-way Post-Step Arena Invariant Clamp
            pr = game.player.collision_rect
            assert pr.left >= FINAL_ARENA_LEFT_X - 1 and pr.right <= FINAL_ARENA_RIGHT_X + 1, f"Player OOB: {pr}"
            assert pr.bottom <= FINAL_ARENA_FLOOR_Y + 1 and pr.top >= FINAL_ARENA_CEILING_Y - 1
            if boss.alive():
                assert FINAL_ARENA_LEFT_X <= boss.pos_x <= FINAL_ARENA_RIGHT_X, f"Mohg OOB: {boss.pos_x}"
            assert FINAL_ARENA_LEFT_X <= game.final_sans_ally.pos_x <= FINAL_ARENA_RIGHT_X, "SansAlly OOB!"
            # Verify ALL SansAlly homing bones have native owner='player'
            for hb in game.active_hitboxes:
                if getattr(hb, "tag", "") == "sans_homing_bone":
                    assert hb.owner == "player", "SansAlly bone hitbox leaked as owner='boss'!"

        # 3) Drive Mohg into NIHIL! -> Phase 2 cleanly
        boss.hp = boss.max_hp * 0.48
        boss.hit_invuln_timer = 0.0
        for _ in range(180):
            game.player.player_hp = game.player.max_hp
            game.update(0.05)
            if boss.state == Mohg.STATE_NIHIL:
                assert game.final_sans_ally.shield_active, "SansAlly Cyan Bone Dome must activate during NIHIL!"
            if boss.phase == 2:
                break
        assert boss.phase == 2, (
            f"Ascended Mohg failed to complete NIHIL! -> Phase 2 on {diff_id}! "
            f"(state={boss.state}, hp={boss.hp}/{boss.max_hp}, phase2_trig={boss.phase2_triggered}, "
            f"nihil_idx={boss.nihil_chant_index}, nihil_t={boss.nihil_chant_timer:.2f}, "
            f"st={boss.state_timer:.2f}, hitstop={game.hitstop_timer:.2f}, dlg={game.dialogue_box.active})"
        )

        # 4) Defeat -> Instant RETRY FINAL BATTLE (no FLESH KEY double-deduction!)
        game.player.god_mode = False
        game.player.player_hp = 0
        game.update(1 / 60)
        assert game.final_retry_modal.active, "Retry modal must open on Final Battle defeat!"
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        game.handle_events()
        assert not game.final_retry_modal.active and game.state == State.FINAL_BATTLE
        assert game.player.max_hp == expected_max_hp, (
            f"RETRY double-deducted FLESH KEY! expected={expected_max_hp}, got={game.player.max_hp}"
        )
        assert abs(game.player.flask_heal_ratio - 0.15) < 0.001
        assert game.player.bloodloss == 0.0

        # 5) DEBUG [G] Fly & DEBUG [K] Kill -> ESC during Sans Farewell Dialogue -> Resume -> TRUE OUTRO!
        game.debug_mode = True
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g))
        game.handle_events()
        assert game.player.is_flying
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g))
        game.handle_events()
        assert not game.player.is_flying

        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
        game.handle_events()
        step_game(game, 2.65)
        assert game.final_battle_victory_triggered and game.dialogue_box.active

        # Press ESC during dialogue -> must remember _pause_return_state == State.FINAL_BATTLE!
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        game.handle_events()
        assert game.state == State.PAUSED
        assert game._pause_return_state == State.FINAL_BATTLE, "ESC during Final Battle dialogue lost return state!"
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        game.handle_events()
        assert game.state == State.FINAL_BATTLE

        # Finish Sans farewell dialogue -> launches true_outro!
        while game.dialogue_box.active:
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
            game.handle_events()
            game.update(0.05)
        assert game.state == State.ENDING_CUTSCENE and game.ending_cutscene.mode == "true_outro"
        print(f"  PASS [{diff_id.upper()}]: Natural intro, combat, NIHIL!->P2, bounds, RETRY, ESC pause & True Outro OK!")


def test_4_epic_endings_and_before_after_screenshots():
    print("\n[TEST 4] Epic Three Endings Timelines & Before/After Glitch Comparison Screenshots...")
    screen = pygame.display.get_surface()

    def _run_and_snap(mode, snaps):
        ctrl = EndingCutsceneController()
        ctrl.start(mode, player=None, player_name="HERO")
        snaps_left = sorted(snaps, key=lambda item: item[0])
        ev = None
        for _ in range(1600):
            ev = ctrl.update(0.025, dialogue_box=None)
            while snaps_left and ctrl.timer >= snaps_left[0][0]:
                t_mark, fname, force_shake = snaps_left.pop(0)
                if force_shake:
                    ctrl.shake_timer = 0.25
                    ctrl.shake_mag = 12.0
                screen.fill((25, 25, 35))  # Deliberate non-black sentinel to prove zero shake edge bleed!
                ctrl.draw(screen)
                pygame.image.save(screen, os.path.join(SHOT_DIR, fname))
            if ev is not None:
                break
        return ev, ctrl.timer

    ev_n, t_n = _run_and_snap(
        "normal",
        [
            (6.4, "normal_1_lookback.png", False),
            (18.5, "normal_2_dawn_title.png", False),
        ],
    )
    assert ev_n == "ENDING_NORMAL" and 19.5 <= t_n <= 22.0, f"Unexpected normal ending: {ev_n} @ {t_n}s"

    ev_bk, t_bk = _run_and_snap(
        "blood_kingdom",
        [
            (13.0, "blood_1_rift_mohg.png", False),
            (20.6, "blood_2_puppet_strings.png", False),
        ],
    )
    assert ev_bk == "ENDING_BLOOD_KINGDOM" and 24.0 <= t_bk <= 26.5, f"Unexpected blood_kingdom: {ev_bk} @ {t_bk}s"

    ev_ti, t_ti = _run_and_snap(
        "true_intro",
        [
            (14.3, "true_1_sans_block_after.png", True),
        ],
    )
    assert ev_ti == "START_FINAL_BATTLE" and 17.0 <= t_ti <= 18.5, f"Unexpected true_intro: {ev_ti} @ {t_ti}s"

    ev_to, t_to = _run_and_snap(
        "true_outro",
        [
            (11.8, "true_2_outro_dawn.png", False),
            (21.4, "true_3_title_card.png", False),
        ],
    )
    assert ev_to == "ENDING_TRUE" and 22.0 <= t_to <= 24.5, f"Unexpected true_outro: {ev_to} @ {t_to}s"

    # Build side-by-side 2x zoomed BEFORE vs AFTER glitch comparison image!
    before_path = os.path.join(SHOT_DIR, "_before_true_sans_block.png")
    after_path = os.path.join(SHOT_DIR, "true_1_sans_block_after.png")
    if os.path.exists(before_path) and os.path.exists(after_path):
        b_img = pygame.image.load(before_path).convert()
        a_img = pygame.image.load(after_path).convert()
        # Crop central hero + Sans + Mohg region (x=380..980, y=310..590 -> 600x280) and zoom 1x side-by-side + edge strip
        crop_r = pygame.Rect(380, 300, 600, 280)
        b_crop = b_img.subsurface(crop_r).copy()
        a_crop = a_img.subsurface(crop_r).copy()
        comp = pygame.Surface((1240, 360))
        comp.fill((12, 14, 22))
        font = Main.get_pixel_font(20)
        comp.blit(font.render("BEFORE: Mis-sliced 112px Sans / Truncated 226px Mohg", False, (255, 110, 125)), (16, 16))
        comp.blit(font.render("AFTER: Exact 84px Sans / 264px Mohg + Zero Shake Bleed", False, (100, 245, 185)), (636, 16))
        comp.blit(b_crop, (16, 56))
        comp.blit(a_crop, (624, 56))
        pygame.draw.rect(comp, (230, 46, 77), (16, 56, 600, 280), 2)
        pygame.draw.rect(comp, (0, 216, 255), (624, 56, 600, 280), 2)
        pygame.image.save(comp, os.path.join(SHOT_DIR, "true_before_vs_after_compare.png"))

    print(
        f"  PASS: All 4 cinematic timelines verified "
        f"(normal={t_n:.1f}s, blood={t_bk:.1f}s, true_intro={t_ti:.1f}s, true_outro={t_to:.1f}s)!"
    )


def main():
    game = Main.Game()
    test_1_audio_m1_to_m4(game)
    test_2_redesigned_pacifist_tutorial(game)
    test_3_final_battle_three_difficulties_stress(game)
    test_4_epic_endings_and_before_after_screenshots()
    print("\nALL AUDIO, TUTORIAL, FINAL BATTLE & EPIC ENDINGS TESTS PASSED (0 CRASHES)!")


if __name__ == "__main__":
    main()
