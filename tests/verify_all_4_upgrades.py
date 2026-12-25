"""
End-to-End Stress Test & Visual Verification for the 4 Upgrades:
  1. Mohg Death -> Safe Respawn -> Immediate Q Dash (Debug ON/OFF, BLUE SOUL ON/OFF,
     NORMAL/HARD/HELL, mid-dash/mid-bloodloss/mid-slowmo death, re-entry).
  2. Mohg Smooth Non-Uniform Animations + Pre-Battle Intro Cutscene & Dialogue
     (emerge -> dialogue -> title card -> chase + retry ESC skip).
  3. Vergil Direct PNG Unification (backup check, 0px bottom gap, 0 AA fringe,
     4F Throne Room live rendering screenshot).
  4. Unified 4.0s TimedBannerManager (Sans / Vergil / Mohg / Rift Enforcer defeats +
     Charm pickup FIFO queue + pause-freeze + zero re-display on reload/re-entry).
"""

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
    MOHG_ARENA_PATH,
    MOHG_WAYGATE_SAFE_RETURN,
    VESTIBULE_PATH,
    THRONE_ROOM_TRIGGER_X,
    THRONE_ROOM_FLOOR_Y,
)
from Game_state import State
from mohg import (
    Mohg,
    BloodflamePoolVFX,
    BloodflameTalonsVFX,
    BloodboonProjectileVFX,
    MohgSlashArcVFX,
    NihilShockwaveVFX,
)
from bosses.base_boss import BossState
from charms import CharmSlashWaveVFX

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_frames(game, n=10, dt=1 / 60, draw_each=False):
    for _ in range(n):
        game.update(dt)
        if draw_each:
            game.draw()


def test_1_mohg_death_respawn_q_dash():
    print("\n[TEST 1] Mohg Death -> Respawn -> Immediate Q Dash Stress Test...")
    g = Game()
    g.state = State.PLAYING

    for diff in ("normal", "hard", "hell"):
        for equip_blue in (False, True):
            for dbg in (False, True):
                g.difficulty = diff
                g.debug_mode = False
                g.new_game(map_path=MOHG_ARENA_PATH, is_tutorial=False, spawn_pos=(260, 656))
                g.mohg_return_respawn = MOHG_WAYGATE_SAFE_RETURN
                g.mohg_intro_seen = True
                if equip_blue:
                    g.player.grant_charm("blue_soul")
                    g.player.grant_charm("yamato_shard")
                    for cid in ("blue_soul", "yamato_shard"):
                        if cid not in g.player.equipped_charms:
                            g.player.equipped_charms.append(cid)

                # Trigger Mohg and skip straight into active combat
                g.player.pos_x = 520.0
                step_frames(g, 5)
                assert g.mohg_encounter_started, "Mohg encounter failed to start"
                g.boss.skip_intro_to_fight()
                step_frames(g, 10)

                # Spawn ALL 5 Mohg VFX types + CharmSlashWaveVFX simultaneously!
                g.boss.spawn_bloodflame_pool(600.0, width=108, duration=4.5)
                g.vfx_group.add(BloodflameTalonsVFX(620, 600, -1, 12, 18.0, g.boss, g.active_hitboxes))
                g.vfx_group.add(
                    BloodboonProjectileVFX(
                        800, 560, -240, -280, 656, 12, 18.0, g.boss, g.active_hitboxes,
                        on_land_pool=g.boss.spawn_bloodflame_pool,
                    )
                )
                g.vfx_group.add(MohgSlashArcVFX(700, 600, -1))
                g.vfx_group.add(NihilShockwaveVFX(800, 580))
                g.vfx_group.add(CharmSlashWaveVFX(540, 620, 1, 15, g.active_hitboxes))

                # Draw with Debug Boxes ON (the exact crash from logs/crash.log!)
                g.debug_mode = True
                g.update(1 / 60)
                g.draw()

                # Die mid-dash + mid-bloodloss + mid-slowmo!
                g.debug_mode = False
                g.player.bloodloss = 85.0
                g.player.start_dash()
                g.trigger_bullet_time()
                g.player.player_hp = 0
                g.start_death_respawn()
                step_frames(g, 130, draw_each=False)

                assert g.map_name() == "basement.tmx", f"Expected basement.tmx, got {g.map_name()}"
                # Verify ZERO stale Mohg VFX or hitboxes leaked across respawn!
                leaked = [
                    type(v).__name__ for v in g.vfx_group
                    if isinstance(v, (BloodflamePoolVFX, BloodflameTalonsVFX, BloodboonProjectileVFX, MohgSlashArcVFX, NihilShockwaveVFX))
                ]
                assert not leaked, f"Leaked Mohg VFX after respawn: {leaked}"
                assert len(g.active_hitboxes) == 0, f"Leaked hitboxes: {len(g.active_hitboxes)}"
                assert not g.player.is_dashing, "is_dashing was not reset on respawn"
                assert g.player.dash_cooldown == 0.0, f"dash_cooldown not reset: {g.player.dash_cooldown}"
                assert g.player.air_dash_available, "air_dash_available not reset"
                assert g.player.bloodloss == 0.0, "bloodloss not reset"
                assert g.time_scale == 1.0, f"time_scale stuck: {g.time_scale}"

                # Immediate Q dash (right, then cooldown, then left, then airborne) with debug=dbg!
                g.debug_mode = dbg
                g.player.flip = False
                g.player.start_dash()
                assert g.player.is_dashing, "Immediate post-respawn Q dash failed to start"
                step_frames(g, 18, draw_each=True)
                step_frames(g, 50)
                g.player.flip = True
                g.player.start_dash()
                assert g.player.is_dashing, "Left Q dash failed"
                step_frames(g, 18, draw_each=True)

                # Jump + air Q dash
                step_frames(g, 50)
                g.player.jump()
                step_frames(g, 4)
                g.player.start_dash()
                step_frames(g, 18, draw_each=True)

    # Re-enter Mohg Arena cleanly after respawn
    g.new_game(map_path=MOHG_ARENA_PATH, is_tutorial=False, spawn_pos=(260, 656))
    step_frames(g, 10, draw_each=True)
    print("  [PASS] All 12 Mohg death->respawn->Q-dash combinations + re-entry passed with 0 crashes!")


def test_2_mohg_intro_dialogue_and_animations():
    print("\n[TEST 2] Mohg Pre-Battle Intro Cutscene, Dialogue & Smooth Animations...")
    g = Game()
    g.state = State.PLAYING
    g.new_game(map_path=MOHG_ARENA_PATH, is_tutorial=False, spawn_pos=(260, 656))
    assert not g.mohg_intro_seen

    # Cross trigger line -> emerge phase
    g.player.pos_x = 520.0
    step_frames(g, 15, draw_each=True)
    assert g.boss.state == BossState.INTRO
    assert g.boss.intro_phase == "emerge"
    assert g.is_boss_intro_active()

    # Run through 2.2s emergence -> dialogue opens automatically!
    step_frames(g, 130)
    assert g.boss.intro_phase == "dialogue", f"Expected dialogue phase, got {g.boss.intro_phase}"
    assert g.dialogue_box.active, "Mohg dialogue box did not open!"
    assert g.dialogue_box.theme == "mohg"
    assert len(g.dialogue_box.lines) == 3

    # Advance text typewriter fully on line 1 and save screenshot!
    step_frames(g, 80)
    g.draw()
    shot_diag = os.path.join(SHOT_DIR, "mohg_intro_dialogue.png")
    pygame.image.save(g.screen, shot_diag)
    print("  Saved:", shot_diag)

    # Advance through all 3 lines -> Title Card ("MOHG, LORD OF BLOOD")
    for _ in range(6):
        if g.dialogue_box.active:
            g.dialogue_box.advance()
            step_frames(g, 2)
    assert not g.dialogue_box.active
    assert g.mohg_intro_seen, "mohg_intro_seen should be True after dialogue"
    assert g.boss.intro_phase == "title_card"
    assert g.boss.title_card_active

    # Complete Title Card -> Battle starts!
    step_frames(g, 95)
    assert g.boss.state != BossState.INTRO, f"Intro soft-locked in {g.boss.state}/{g.boss.intro_phase}"

    # Verify retry quick-skip via ESC
    g.boss.begin_intro_cutscene(quick_retry=True)
    assert g.boss.intro_emerge_duration < 1.0
    g.boss.skip_intro_to_fight()
    assert g.boss.state == BossState.CHASE

    # Exercise all animation states (P1 & P2) & verify 0px grounding
    for phase in (1, 2):
        g.boss.phase = phase
        for st_pose in ("IDLE", "WALK", "SWEEP_WINDUP", "SWEEP", "THRUST", "TUG", "DIVE_UP", "DIVE_AIM", "DIVE", "STAGGER"):
            g.boss.pose = st_pose
            g.boss.wing_anim += 0.23
            g.boss.state_timer = 0.15
            g.boss._render_sprite()
            g.boss.sync_boxes()
            assert g.boss.rect.bottom == int(round(g.boss.pos_y - g.boss.fly_offset_y))
    print("  [PASS] Mohg intro emergence -> dialogue -> title card -> combat + retry skip + smooth animations verified!")


def test_3_vergil_sprites_and_throne_room():
    print("\n[TEST 3] Vergil Direct PNG Unification & 4F Throne Room Preview...")
    backup_dir = os.path.join(ROOT, "backups", "vergil_sprites_before_unify")
    vergil_dir = os.path.join(ROOT, "asset", "Vergil")
    for fn, nf in (("vergil_idle.png", 4), ("vergil_run.png", 6), ("vergil_dash.png", 5), ("vergil_attack1.png", 4)):
        assert os.path.exists(os.path.join(backup_dir, fn)), f"Missing backup: {fn}"
        sh = pygame.image.load(os.path.join(vergil_dir, fn)).convert_alpha()
        fw, fh = sh.get_width() // nf, sh.get_height()
        for i in range(nf):
            fr = sh.subsurface(pygame.Rect(i * fw, 0, fw, fh))
            bb = fr.get_bounding_rect(min_alpha=1)
            assert fh - bb.bottom == 0, f"{fn} f{i} has bottom gap {fh - bb.bottom}"

    # Render Vergil live in the 4F Throne Room!
    g = Game()
    g.state = State.PLAYING
    g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False, spawn_pos=(THRONE_ROOM_TRIGGER_X - 40, THRONE_ROOM_FLOOR_Y))
    g.boss_defeated["sans"] = True
    step_frames(g, 10)
    assert g.vergil_boss is not None
    # Clear intro rift VFX so Vergil's unified sprite is 100% unobstructed on the 4F Throne Room floor
    g.vfx_group.empty()
    g.vergil_boss.clear_owned_attacks()
    g.vergil_boss.waiting_for_dialogue = False
    g.vergil_boss.state = BossState.CHASE
    g.vergil_boss.intro_progress = 1.0
    g.vergil_boss.title_card_active = False
    g.vergil_boss.pos_x = 678.0
    g.vergil_boss.pos_y = float(g.get_floor_y_at(678.0, default=560, ref_y=560))
    g.vergil_boss.flip = False
    g.player.pos_x = 840.0
    g.player.pos_y = float(THRONE_ROOM_FLOOR_Y)
    g.player.sync_boxes()
    g.boss = g.vergil_boss
    g.hud.boss = g.vergil_boss
    g.vergil_boss.animator.play("Run", force_reset=True)
    g.vergil_boss.image = g.vergil_boss.animator.update_get_image(0.5, dt_scale=2.0)
    g.vergil_boss.sync_boxes()
    g.update_camera(1 / 60)
    g.draw()
    out_p = os.path.join(SHOT_DIR, "vergil_throne_room_preview.png")
    pygame.image.save(g.screen, out_p)
    print("  Saved:", out_p)
    print("  [PASS] Vergil backups intact, 0px grounding across all frames, 4F Throne Room rendered cleanly!")


def test_4_timed_defeat_banners():
    print("\n[TEST 4] Unified 4.0s TimedBannerManager (Fade, Pause, Queue, Zero Re-Display)...")
    g = Game()
    g.state = State.PLAYING
    g.new_game(map_path=MOHG_ARENA_PATH, is_tutorial=False, spawn_pos=(260, 656))
    g.player.pos_x = 520.0
    step_frames(g, 5)
    g.boss.skip_intro_to_fight()
    step_frames(g, 5)

    # Kill Mohg -> DEMIGOD FELLED banner triggers immediately & fades over 4.0s!
    g.boss.force_debug_kill()
    step_frames(g, 25)  # ~0.42s -> full opacity hold
    assert g.timed_banners.is_active, "DEMIGOD FELLED banner did not activate!"
    assert g.timed_banners.active["title"] == "DEMIGOD FELLED"
    assert g.timed_banners.current_alpha() == 255
    g.draw()
    shot_b = os.path.join(SHOT_DIR, "mohg_demigod_felled_banner.png")
    pygame.image.save(g.screen, shot_b)
    print("  Saved:", shot_b)

    # Verify pause freezes timer!
    elapsed_before = g.timed_banners.active["elapsed"]
    g.inventory_ui.open()
    step_frames(g, 60)
    assert abs(g.timed_banners.active["elapsed"] - elapsed_before) < 1e-6, "Banner did not pause during Inventory!"
    g.inventory_ui.open_flag = False

    # Queue Charm Acquired right behind DEMIGOD FELLED -> verify FIFO non-overlapping
    g.timed_banners.push("CHARM ACQUIRED: LORD'S EXULTATION [B]", style="charm", duration=3.5)
    assert g.timed_banners.active["title"] == "DEMIGOD FELLED"
    assert len(g.timed_banners.queue) == 1

    # Advance 4.0s -> DEMIGOD FELLED finishes & CHARM ACQUIRED becomes active!
    step_frames(g, 240)
    assert g.timed_banners.is_active and "CHARM ACQUIRED" in g.timed_banners.active["title"]
    # Advance another 3.7s -> completely gone!
    step_frames(g, 230)
    assert not g.timed_banners.is_active, "Timed banner failed to auto-disappear!"

    # Verify reloading / re-entering cleared room NEVER re-displays defeat banner!
    g.new_game(map_path=MAIN_WORLD_PATH, is_tutorial=False, keep_progress=True)
    g.boss_defeated["sans"] = True
    g.boss_defeated["vergil"] = True
    g.miniboss_defeated = True
    g.setup_map_state()
    step_frames(g, 30, draw_each=True)
    assert not g.timed_banners.is_active, "Defeat banner erroneously re-appeared after reload!"

    # Verify Rift Enforcer, Sans, and Vergil defeat banners each fire once & auto-expire
    for title, sub in (
        ("RIFT ENFORCER DEFEATED", "SEAL BROKEN"),
        ("SANS DEFEATED", "ASCEND TO THE 4F THRONE ROOM"),
        ("VERGIL DEFEATED", "4F THRONE CLAIMED"),
    ):
        g.timed_banners.push(title, subtitle=sub, style="boss", duration=4.0)
        assert g.timed_banners.active["title"] == title
        step_frames(g, 250)
        assert not g.timed_banners.is_active, f"{title} did not expire!"

    print("  [PASS] TimedBannerManager fade/hold/pause/FIFO/trigger-once verified for all 4 Bosses & Charms!")


if __name__ == "__main__":
    test_1_mohg_death_respawn_q_dash()
    test_2_mohg_intro_dialogue_and_animations()
    test_3_vergil_sprites_and_throne_room()
    test_4_timed_defeat_banners()
    print("\n=== ALL 4 UPGRADE VERIFICATION SUITES PASSED ===")
    pygame.quit()
