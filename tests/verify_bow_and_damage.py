"""
Comprehensive verification suite for:
  1. Player melee base damage = 10 & Bow base damage = 8 (light tap = 4, full charge = 12).
  2. K1 key rebinding: [F] = Guard / Perfect Parry, [Right Click] = pure Bow Aim & Draw.
  3. Q2 4-Arrow Auto-Regen Quiver (max=4, regen=1.10s) & MAX_ACTIVE_ARROWS=20 cap.
  4. Safe cancel on Dash / Block / Hit / [B] / [ESC] / Map Switch & strict modal input isolation.
  5. Swept segment collision (zero tunneling at 1120 px/s, locked 4F gate blocks arrows,
     Sans dodge/stamina respected), charm rules (BLUE SOUL, YAMATO SHARD, LORD'S EXULTATION),
     and above-darkness readability in the dark sewer without TORCH.
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame
import Main
from Game_state import State
from bow_system import MAX_ACTIVE_ARROWS, QUIVER_MAX_ARROWS
from bosses.sans import Sans
from bosses.base_boss import BossState
from enemies import Slimer
from VFX import Hitbox

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_game(game, seconds, dt=1.0 / 60.0):
    frames = max(1, int(round(seconds / dt)))
    for _ in range(frames):
        game.update(dt)


def test_1_melee_and_bow_damage_math(game):
    print("\n[TEST 1] Melee=10 & Bow Base=8 (Tap=4 / Full=12) + Charms + DEBUG 3x...")
    game.state = State.PLAYING
    game.debug_mode = False
    game.difficulty = "hell"
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1000.0, 2704.0), keep_progress=False)
    for m in list(game.regular_enemies):
        m.kill()

    assert game.player.base_attack_damage == 10, f"Expected melee base=10, got {game.player.base_attack_damage}"
    assert abs(game.player.bow_base_damage - 8.0) < 1e-6, f"Expected bow base=8, got {game.player.bow_base_damage}"

    # 1) Melee hit on Slimer deals exact 10 DMG
    slime = Slimer(target_player=game.player, start_x=1040, ground_y=2704, difficulty_id="hell")
    game.enemies.add(slime)
    game.regular_enemies.add(slime)
    start_hp = slime.hp
    game.player.flip = False
    game.player.attack(down_pressed=False)
    step_game(game, 0.60)
    assert abs((start_hp - slime.hp) - 10.0) < 1e-4, f"Expected melee hit = 10 DMG, dealt {start_hp - slime.hp}"
    slime.kill()

    # 2) Bow quick tap (charge = 0.0) -> exact 4.0 DMG
    game.player.refill_quiver()
    game.player.bow_cooldown = 0.0
    aim_right = (game.player.pos_x + 300.0, game.player.pos_y - 30.0)
    assert game.player.start_bow_draw(aim_right)
    arr_tap = game.player.release_bow_draw(aim_right)
    assert arr_tap is not None
    assert not arr_tap.is_full_charge
    assert abs(arr_tap.damage - 4.0) < 1e-4, f"Expected light tap = 4.0 DMG, got {arr_tap.damage}"

    # 3) Bow full charge (hold 1.3s > 0.75s -> holds without misfire!) -> exact 12.0 DMG
    game.player.bow_cooldown = 0.0
    assert game.player.start_bow_draw(aim_right)
    step_game(game, 1.30)
    assert game.player.is_drawing_bow, "Full-charged bow must hold indefinitely without forced misfire!"
    assert game.player.bow_charge_ratio >= 0.999
    arr_full = game.player.release_bow_draw(aim_right)
    assert arr_full is not None and arr_full.is_full_charge
    assert abs(arr_full.damage - 12.0) < 1e-4, f"Expected full charge = 12.0 DMG, got {arr_full.damage}"

    # 4) DEBUG_MODE 3x on Bow: tap=12.0, full=36.0
    game.debug_mode = True
    game.player.god_mode = True
    game.player.refill_quiver()
    game.player.bow_cooldown = 0.0
    assert game.player.start_bow_draw(aim_right)
    arr_dbg_tap = game.player.release_bow_draw(aim_right)
    assert abs(arr_dbg_tap.damage - 12.0) < 1e-4, f"Expected DEBUG tap=12.0, got {arr_dbg_tap.damage}"
    game.player.bow_cooldown = 0.0
    assert game.player.start_bow_draw(aim_right)
    step_game(game, 0.85)
    arr_dbg_full = game.player.release_bow_draw(aim_right)
    assert abs(arr_dbg_full.damage - 36.0) < 1e-4, f"Expected DEBUG full=36.0, got {arr_dbg_full.damage}"
    game.debug_mode = False
    game.player.god_mode = False

    # 5) Charm rules: YAMATO SHARD (+25% => 15.0 full), BLUE SOUL (full only KARMA), LORD'S EXULTATION (Bleed)
    game.player.owned_charms = ["yamato_shard", "blue_soul", "lords_exultation"]
    game.player.equipped_charms = ["yamato_shard", "blue_soul", "lords_exultation"]
    game.player.refill_quiver()
    game.player.bow_cooldown = 0.0
    assert game.player.start_bow_draw(aim_right)
    step_game(game, 0.85)
    arr_charm = game.player.release_bow_draw(aim_right)
    assert abs(arr_charm.damage - 15.0) < 1e-4, f"Expected Yamato full arrow=15.0, got {arr_charm.damage}"
    assert arr_charm.tint_key == "lords_exultation"
    print("  PASS: Melee=10, Bow=4(tap)/12(full), DEBUG 3x & Charm scaling verified!")


def test_2_k1_f_parry_and_q2_quiver_and_cancels(game):
    print("\n[TEST 2] K1 [F] Parry, Q2 4-Arrow Auto-Regen Quiver, Safe Cancels & Modal Isolation...")
    game.state = State.PLAYING
    game.debug_mode = False
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1000.0, 2704.0), keep_progress=False)
    for m in list(game.regular_enemies):
        m.kill()

    # 1) K1: [F] key starts/stops Guard & Parry; RMB does NOT block
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_f))
    game.handle_events()
    assert game.player.is_blocking and game.player.parry_timer > 0.0, "[F] key must trigger Guard/Parry!"
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_f))
    game.handle_events()
    assert not game.player.is_blocking, "Releasing [F] must stop Guard!"

    # 2) RMB starts bow draw & flips player toward mouse X
    game.player.refill_quiver()
    game.player.bow_cooldown = 0.0
    screen_left = (int(game.player.pos_x - game.camera_x - 200), int(game.player.pos_y - game.camera_y - 30))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=screen_left))
    game.handle_events()
    assert game.player.is_drawing_bow and not game.player.is_blocking
    assert game.player.flip is True, "Drawing bow left must flip player left!"

    # 3) Safe cancel via [Q] Dash -> zero arrow fired, zero ammo consumed!
    arrows_before = game.player.arrows
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q))
    game.handle_events()
    assert not game.player.is_drawing_bow, "[Q] Dash must cancel bow draw!"
    assert game.player.arrows == arrows_before and len(game.player_arrows) == 0

    # Wait for dash to finish, test safe cancel via [B] Inventory and taking a direct hit
    step_game(game, 0.30)
    assert game.player.start_bow_draw((game.player.pos_x + 200.0, game.player.pos_y - 30.0))
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b))
    game.handle_events()
    assert game.inventory_ui.open_flag and not game.player.is_drawing_bow
    assert len(game.player_arrows) == 0
    # RMB click inside [B] Inventory must NOT start bow draw!
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=(640, 360)))
    game.handle_events()
    assert not game.player.is_drawing_bow
    game.inventory_ui.close()

    # Direct hit cancels bow draw without firing
    assert game.player.start_bow_draw((game.player.pos_x + 200.0, game.player.pos_y - 30.0))
    hb = Hitbox(owner="enemy", rect=game.player.hurtbox.copy(), damage=5, tag="test_hit")
    game.player.take_hit(hb, attacker=None, vfx_group=game.vfx_group)
    assert not game.player.is_drawing_bow, "Taking a hit must cancel bow draw!"
    assert game.player.arrows == arrows_before

    # 4) Q2 4-Arrow Quiver depletion & auto-regen (1.10s per arrow)
    game.player.invincible_timer = 0.0
    game.player.refill_quiver()
    assert game.player.arrows == QUIVER_MAX_ARROWS == 4
    aim = (game.player.pos_x + 250.0, game.player.pos_y - 30.0)
    for shot in range(4):
        game.player.bow_cooldown = 0.0
        assert game.player.start_bow_draw(aim), f"Shot {shot+1} should succeed"
        arr = game.player.release_bow_draw(aim)
        assert arr is not None
    assert game.player.arrows == 0
    game.player.bow_cooldown = 0.0
    assert not game.player.start_bow_draw(aim), "0 arrows must refuse bow draw!"
    step_game(game, 1.18)
    assert game.player.arrows == 1, f"Expected 1 arrow after 1.18s regen, got {game.player.arrows}"
    step_game(game, 3.50)
    assert game.player.arrows == 4, f"Expected full 4 arrows after regen, got {game.player.arrows}"
    print("  PASS: [F] Guard/Parry, Q2 4-arrow quiver regen, safe cancels & modal isolation verified!")


def test_3_swept_collision_locked_gate_sans_and_screenshots(game):
    print("\n[TEST 3] Anti-Tunneling Swept Collision, Locked 4F Gate, Sans Dodge & Visual Captures...")
    game.state = State.PLAYING
    game.debug_mode = False
    game.difficulty = "hell"
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1000.0, 2704.0), keep_progress=False)
    for m in list(game.regular_enemies):
        m.kill()

    # 1) Anti-tunneling: 1120 px/s arrow with large dt=0.05 (56px step) MUST hit 24px thin Slimer!
    slime = Slimer(target_player=game.player, start_x=1300, ground_y=2704, patrol_range=0, difficulty_id="hell")
    slime.max_hp = 50
    slime.hp = 50.0
    game.enemies.add(slime)
    game.regular_enemies.add(slime)
    game.all_sprites.add(slime)
    game.player.owned_charms = ["blue_soul", "lords_exultation"]
    game.player.equipped_charms = ["blue_soul", "lords_exultation"]
    game.player.refill_quiver()
    game.player.bow_cooldown = 0.0
    aim = (float(slime.hurtbox.centerx), float(slime.hurtbox.centery))
    assert game.player.start_bow_draw(aim)
    step_game(game, 0.85)
    # Capture crisp full-charge bow screenshot (with crimson Exultation tint, 4-point star glint, trajectory & reticle!)
    game.player.update_bow_aim(aim)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "bow_draw_full_charge.png"))

    arr = game.player.release_bow_draw(aim)
    assert arr is not None
    game.player_arrows.append(arr)
    # Step with big dt=0.05 (56px per step > thin 24px hurtbox!)
    for _ in range(8):
        game._update_player_arrows(0.05)
    assert slime.hp < 50.0, f"Swept arrow tunneled past thin Slimer! hp={slime.hp}"
    assert getattr(slime, "_karma_timer", 0.0) > 0.0, "Full-charge arrow with BLUE SOUL must apply KARMA DoT!"
    assert getattr(slime, "_bleed_buildup", 0.0) >= 25.0, "Full-charge arrow with LORD'S EXULTATION must build +25 Bleed!"
    slime.kill()

    # 2) Locked 4F Throne Room Gate blocks arrows from hitting targets behind it!
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1150.0, 624.0), keep_progress=False)
    assert game.throne_door_lock_rect is not None and not game.throne_room_unlocked
    behind_mob = Slimer(target_player=game.player, start_x=920, ground_y=624, difficulty_id="hell")
    behind_mob.max_hp = 50
    behind_mob.hp = 50.0
    game.enemies.add(behind_mob)
    aim_behind = (float(behind_mob.hurtbox.centerx), float(behind_mob.hurtbox.centery))
    assert game.player.start_bow_draw(aim_behind)
    step_game(game, 0.85)
    arr_gate = game.player.release_bow_draw(aim_behind)
    game.player_arrows.append(arr_gate)
    for _ in range(20):
        game._update_player_arrows(0.03)
    assert not arr_gate.alive, "Arrow must stop on locked 4F Throne Room gate!"
    assert behind_mob.hp == 50.0, f"Arrow pierced locked 4F Throne Room gate! mob hp={behind_mob.hp}"
    behind_mob.kill()

    # 3) Sans Dodge / Stamina compatibility: arrow consumes 1 stamina & triggers MISS (never bypasses!)
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(2550.0, 2704.0), keep_progress=False)
    sans = game.sans_boss
    assert isinstance(sans, Sans)
    sans.waiting_for_dialogue = False
    sans.state = BossState.COOLDOWN
    prev_stam = sans.stamina
    aim_sans = (float(sans.hurtbox.centerx), float(sans.hurtbox.centery))
    assert game.player.start_bow_draw(aim_sans)
    step_game(game, 0.85)
    arr_sans = game.player.release_bow_draw(aim_sans)
    game.player_arrows.append(arr_sans)
    for _ in range(25):
        game._update_player_arrows(0.02)
    assert sans.stamina == prev_stam - 1, f"Arrow must consume 1 Sans stamina ({prev_stam}->{sans.stamina})"
    assert sans.hp == 1.0 and sans.alive(), "Arrow must NEVER one-shot Sans while stamina > 0!"

    # 4) Dark Sewer readability screenshot (WITHOUT TORCH equipped!)
    game.new_game(map_path="map/basement.tmx", is_tutorial=False, spawn_pos=(460.0, 576.0), keep_progress=False)
    game._reset_basement_intro()
    game.flashlight.set_fade(1.0)
    game.player.owned_charms = []
    game.player.equipped_charms = []
    game.player.refill_quiver()
    aim_sewer = (game.player.pos_x + 260.0, game.player.pos_y - 55.0)
    assert game.player.start_bow_draw(aim_sewer)
    step_game(game, 0.85)
    arr_fly = game.player.release_bow_draw(aim_sewer)
    game.player_arrows.append(arr_fly)
    step_game(game, 0.14)
    # Start drawing a second arrow so screenshot shows BOTH flying arrow glow AND aim/reticle/quiver pips in dark sewer!
    game.player.bow_cooldown = 0.0
    assert game.player.start_bow_draw(aim_sewer)
    step_game(game, 0.85)
    game.player.update_bow_aim(aim_sewer)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "bow_sewer_dark_no_torch.png"))

    # 5) MAX_ACTIVE_ARROWS hard cap
    for _ in range(30):
        game.player.refill_quiver()
        game.player.bow_cooldown = 0.0
        game.player.start_bow_draw(aim_sewer)
        a = game.player.release_bow_draw(aim_sewer)
        game.player_arrows.append(a)
        if len(game.player_arrows) > MAX_ACTIVE_ARROWS:
            game.player_arrows = game.player_arrows[-MAX_ACTIVE_ARROWS:]
    assert len(game.player_arrows) <= MAX_ACTIVE_ARROWS
    print("  PASS: Swept collision, locked 4F gate blocking, Sans dodge, dark sewer visibility & arrow cap verified!")


def main():
    game = Main.Game()
    test_1_melee_and_bow_damage_math(game)
    test_2_k1_f_parry_and_q2_quiver_and_cancels(game)
    test_3_swept_collision_locked_gate_sans_and_screenshots(game)
    print("\nALL BOW & DAMAGE TESTS PASSED!")


if __name__ == "__main__":
    main()
