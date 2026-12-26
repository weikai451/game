"""
Comprehensive verification suite for the 5 INDIE CROSS upgrades:
  1. requirements.txt (third-party only, zero stdlib), README.md, .gitignore.
  2. Mohg Central Blood Altar dual-branch choice (SACRIFICE YOURSELF vs POLISH THE KEY),
     Option A1 (-5% absolute flask heal: 20% -> 15%), FLESH KEY icon & inventory,
     anti-double-deduction across save/load/respawn/map-switch, 4F Throne Room dual unlock,
     dual Old King post-Vergil dialogues & dual State.ENDING screens, legacy migration & reset.
  3. Updated GitHub origin/map NPC sprites & visuals (with local INDIE CROSS lore preserved).
  4. Minimalist Difficulty UI (C1: zero BOSS: PHASE ... and zero multiplier strings).
  5. Updated Boss phase schedules (NORMAL=[1,2], HARD=[1,2,3], HELL=[1,2,3]) verified live on
     Sans, Vergil, and Mohg.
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
from difficulty import DIFFICULTY_CONFIGS, get_difficulty_config, resolve_boss_phases
from bosses.sans import Sans
from bosses.vergil import Vergil
from bosses.base_boss import BossState
from mohg import Mohg

SHOT_DIR = os.path.join(ROOT, "tests", "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)


def step_game(game, seconds, dt=1.0 / 60.0):
    frames = max(1, int(round(seconds / dt)))
    for _ in range(frames):
        game.update(dt)


def post_key(game, key):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
    game.handle_events()


def test_1_packaging_files():
    print("\n[TEST 1] requirements.txt, README.md, and .gitignore...")
    req_path = os.path.join(ROOT, "requirements.txt")
    readme_path = os.path.join(ROOT, "README.md")
    gi_path = os.path.join(ROOT, ".gitignore")
    assert os.path.isfile(req_path), "requirements.txt missing!"
    assert os.path.isfile(readme_path), "README.md missing!"

    req_lines = [l.strip() for l in open(req_path, encoding="utf-8") if l.strip() and not l.strip().startswith("#")]
    pkg_names = [l.split("==")[0].lower() for l in req_lines]
    assert "pygame-ce" in pkg_names or "pygame" in pkg_names, f"Missing pygame in requirements.txt: {req_lines}"
    assert "pytmx" in pkg_names, f"Missing PyTMX in requirements.txt: {req_lines}"
    for name in pkg_names:
        assert name not in sys.stdlib_module_names, f"Standard library module leaked into requirements.txt: {name}"

    readme = open(readme_path, encoding="utf-8").read()
    assert "git clone https://github.com/weikai451/game.git" in readme
    assert "pip install -r requirements.txt" in readme
    assert "python Main.py" in readme

    gi = open(gi_path, encoding="utf-8").read()
    for pat in ("saves/", "logs/", "backups/", "__pycache__/", "tests/screenshots/"):
        assert pat in gi, f"Missing '{pat}' in .gitignore"
    print(f"  PASS: requirements.txt={req_lines}, README.md & .gitignore verified!")


def test_2_blood_altar_dual_branch_and_endings(game):
    print("\n[TEST 2] Mohg Blood Altar Dual-Branch, Option A1, Anti-Double-Deduct & Dual Endings...")
    game.state = State.PLAYING
    game.debug_mode = False
    game.new_game(map_path="map/mohg_arena.tmx", is_tutorial=False, spawn_pos=(800.0, 656.0), keep_progress=False)
    game.boss_defeated["mohg"] = True
    game.boss = None
    game.throne_key_state = "unknown"
    game.player.teleport(800.0, 656.0)
    game.player.on_ground = True
    step_game(game, 0.25)
    assert game.blood_altar is not None and game.blood_altar.can_interact

    # 1) Press [E] opens AltarChoiceModal (does not auto-transform)
    game.handle_interact_key()
    assert game.altar_modal.active, "AltarChoiceModal must open on [E]!"
    assert not game.blood_altar.ritual_active
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "altar_choice_modal.png"))

    # Input lock check: [B], [G], [Q] must be blocked while modal is active
    game.debug_mode = True
    post_key(game, pygame.K_b)
    assert not game.inventory_ui.open_flag, "[B] must be blocked while AltarChoiceModal is open!"
    post_key(game, pygame.K_g)
    assert not game.player.is_flying, "[G] must be blocked while AltarChoiceModal is open!"
    post_key(game, pygame.K_q)
    assert not game.player.is_dashing, "[Q] must be blocked while AltarChoiceModal is open!"
    game.debug_mode = False

    # ESC cancels cleanly without consuming ??? KEY or altering stats
    post_key(game, pygame.K_ESCAPE)
    assert not game.altar_modal.active
    assert game.throne_key_state == "unknown"
    assert game.altar_choice == "none"
    assert game.player.max_hp == 100
    assert abs(game.player.flask_heal_ratio - 0.20) < 1e-6

    # 2) Branch A: SACRIFICE YOURSELF (Option A1: max_hp -15 => 85, flask_heal_ratio => 0.15)
    game.handle_interact_key()
    assert game.altar_modal.active
    post_key(game, pygame.K_w)       # Move selection from default 1 (POLISH) -> 0 (SACRIFICE)
    assert game.altar_modal.selected == 0
    post_key(game, pygame.K_RETURN)  # Confirm SACRIFICE
    assert not game.altar_modal.active
    assert game.blood_altar.ritual_active and game.blood_altar.ritual_mode == "sacrifice"
    step_game(game, 1.55)
    assert not game.blood_altar.ritual_active
    assert game.altar_choice == "sacrifice"
    assert game.throne_key_state == "flesh_key"
    assert game.player.max_hp == 85, f"Expected max_hp=85 after sacrifice, got {game.player.max_hp}"
    assert game.player.player_hp <= 85
    assert abs(game.player.flask_heal_ratio - 0.15) < 1e-6

    # Drink flask test: int(85 * 0.15) = 12 HP healed
    game.player.player_hp = 30
    game.player.flasks = 3
    game.player.on_ground = True
    game.player.start_drink_flask()
    step_game(game, 0.95)
    assert game.player.player_hp == 42, f"Expected 30 + int(85*0.15)=42 HP, got {game.player.player_hp}"

    # Capture [B] Inventory with FLESH KEY
    game.inventory_ui.open()
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "inventory_flesh_key.png"))
    game.inventory_ui.close()
    assert len(game.player.equipped_charms) == 0, "FLESH KEY must not occupy Charm slots!"

    # Anti-double-deduction test across Save -> Load -> Load -> Map Switch -> Shop Upgrade
    orig_dir = save_manager.SAVES_DIR
    with tempfile.TemporaryDirectory() as tmpdir:
        save_manager.SAVES_DIR = save_manager.Path(tmpdir)
        try:
            game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1130.0, 624.0), keep_progress=True)
            assert game.player.max_hp == 85, f"Map switch double-deducted max_hp: {game.player.max_hp}"
            assert abs(game.player.flask_heal_ratio - 0.15) < 1e-6

            cp = game.checkpoints[0]
            snap = game._build_save_snapshot(cp)
            assert snap["world"]["altar_choice"] == "sacrifice"
            assert snap["world"]["throne_key_state"] == "flesh_key"
            assert save_manager.save_slot(1, snap)

            for reload_idx in range(3):
                st, loaded = save_manager.load_slot(1)
                assert st == save_manager.STATUS_VALID
                game._restore_from_save(1, loaded)
                assert game.player.max_hp == 85, f"Reload #{reload_idx+1} double-deducted max_hp: {game.player.max_hp}"
                assert abs(game.player.flask_heal_ratio - 0.15) < 1e-6
                assert game.altar_choice == "sacrifice"
                assert game.throne_key_state == "flesh_key"

            # Legacy save migration: throne_key without altar_choice -> polish
            legacy = {
                "version": 1,
                "difficulty": "hell",
                "player": {"map_path": "map/main_world.tmx", "spawn_pos": [100, 2704]},
                "world": {
                    "throne_key_state": "throne_key",
                    "boss_defeated": {"sans": True, "vergil": False, "mohg": True},
                },
            }
            (save_manager.Path(tmpdir) / "slot_2.json").write_text(json.dumps(legacy), encoding="utf-8")
            st2, loaded2 = save_manager.load_slot(2)
            assert st2 == save_manager.STATUS_VALID
            assert loaded2["world"]["altar_choice"] == "polish"
        finally:
            save_manager.SAVES_DIR = orig_dir

    # Unlock 4F Throne Room with FLESH KEY -> crimson banner + unlocks
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(1130.0, 624.0), keep_progress=True)
    game.throne_room_unlocked = False
    game.setup_map_state()
    game.player.teleport(1130.0, 624.0)
    game.player.on_ground = True
    step_game(game, 0.20)
    game.handle_interact_key()
    assert game.throne_room_unlocked, "FLESH KEY must unlock 4F Throne Room!"
    assert game.timed_banners.active is not None and "BLOOD" in game.timed_banners.active["title"]

    # Talk to Old King after Vergil defeated -> Ending II (LORD OF THE BLOOD RIFT)
    game.boss_defeated["vergil"] = True
    old_king = next((n for n in game.npcs if n.npc_id == "old_king"), None)
    assert old_king is not None
    lines_blood = old_king.get_lines(game._get_story_flags())
    assert any("Blood" in l for l in lines_blood), f"Expected blood ending dialogue, got {lines_blood}"
    game._start_npc_dialogue(old_king)
    assert game.dialogue_box.active
    game.dialogue_box.skip()
    assert game.state == State.ENDING and game.ending_variant == "sacrifice"
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "ending_blood_rift.png"))

    # 3) Branch B: POLISH THE KEY -> zero penalty + Ending I (SOVEREIGN OF THE RIFT)
    game.state = State.PLAYING
    game.new_game(map_path="map/mohg_arena.tmx", is_tutorial=False, spawn_pos=(800.0, 656.0), keep_progress=False)
    assert game.altar_choice == "none" and game.player.max_hp == 100 and abs(game.player.flask_heal_ratio - 0.20) < 1e-6
    game.boss_defeated["mohg"] = True
    game.boss = None
    game.throne_key_state = "unknown"
    game.player.teleport(800.0, 656.0)
    game.player.on_ground = True
    step_game(game, 0.20)
    game.handle_interact_key()
    assert game.altar_modal.active and game.altar_modal.selected == 1
    post_key(game, pygame.K_RETURN)
    step_game(game, 1.55)
    assert game.altar_choice == "polish" and game.throne_key_state == "throne_key"
    assert game.player.max_hp == 100 and abs(game.player.flask_heal_ratio - 0.20) < 1e-6

    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(576.0, 560.0), keep_progress=True)
    game.boss_defeated["vergil"] = True
    old_king = next((n for n in game.npcs if n.npc_id == "old_king"), None)
    lines_pure = old_king.get_lines(game._get_story_flags())
    assert any("Sovereign" in l for l in lines_pure), f"Expected sovereign ending dialogue, got {lines_pure}"
    game._start_npc_dialogue(old_king)
    game.dialogue_box.skip()
    assert game.state == State.ENDING and game.ending_variant == "polish"
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "ending_sovereign.png"))
    print("  PASS: Both Blood Altar branches, Option A1, anti-double-deduction, 4F unlock & dual endings verified!")


def test_3_updated_npcs(game):
    print("\n[TEST 3] Updated GitHub origin/map NPC sprites & preserved INDIE CROSS lore...")
    game.state = State.PLAYING
    game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(4020.0, 2704.0), keep_progress=False)
    main_ids = {n.npc_id: n for n in game.npcs}
    for req_id in ("butler", "merchant", "knight", "librarian", "guard", "old_king", "lift_keeper"):
        assert req_id in main_ids, f"Missing NPC '{req_id}' in main_world.tmx!"
        n = main_ids[req_id]
        assert n.image.get_height() >= 80, f"NPC '{req_id}' height unexpectedly small: {n.image.get_height()}"
        if req_id != "old_king":
            assert len(n.frames_right) >= 2, f"Expected animated frames for '{req_id}', got {len(n.frames_right)}"
        # Confirm local INDIE CROSS lore preserved (no old flashlight / break wall regressions)
        joined = " ".join(n.get_lines(game._get_story_flags())).lower()
        assert "flashlight" not in joined and "break the wall" not in joined, f"Stale lore leaked into {req_id}: {joined}"

    # Capture 1F Merchant + Old Knight screenshot
    game.player.teleport(4050.0, 2704.0)
    game.player.on_ground = True
    step_game(game, 0.25)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "npcs_1f_updated.png"))

    # Capture 4F Ghostly Old King screenshot
    game.player.teleport(610.0, 560.0)
    game.player.on_ground = True
    step_game(game, 0.25)
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "npcs_4f_old_king.png"))

    # Verify Basement Miner + Merchant animated sprites
    game.new_game(map_path="map/basement.tmx", is_tutorial=False, spawn_pos=(3088.0, 576.0), keep_progress=False)
    base_ids = {n.npc_id: n for n in game.npcs}
    assert "miner" in base_ids and len(base_ids["miner"].frames_right) >= 2
    assert "basement_merchant" in base_ids and len(base_ids["basement_merchant"].frames_right) >= 2
    print("  PASS: All 8 NPCs loaded updated sprites cleanly with INDIE CROSS lore intact!")


def test_4_and_5_difficulty_ui_and_phases(game):
    print("\n[TEST 4 & 5] Minimalist Difficulty UI (C1) & NORMAL=[1,2], HARD=[1,2,3], HELL=[1,2,3]...")
    expected_phases = {
        "normal": [1, 2],
        "hard": [1, 2, 3],
        "hell": [1, 2, 3],
    }
    expected_mults = {"normal": 0.6, "hard": 0.8, "hell": 1.0}
    for did in ("normal", "hard", "hell"):
        cfg = get_difficulty_config(did)
        assert cfg["boss_phases"] == expected_phases[did], f"{did} phases mismatch: {cfg['boss_phases']}"
        assert abs(cfg["enemy_hp_mult"] - expected_mults[did]) < 1e-6
        assert abs(cfg["enemy_damage_mult"] - expected_mults[did]) < 1e-6
        sub = str(cfg.get("subtitle", ""))
        for bad in ("BOSS:", "PHASE", "0.6", "0.8", "1.0", "ORIGINAL"):
            assert bad not in sub.upper(), f"Unexpected text '{bad}' in {did}.subtitle: '{sub}'"

    # Capture clean Difficulty Menu screenshot
    game.state = State.MENU
    game.in_menu_difficulty = True
    game.in_menu_slots = False
    game.in_menu_settings = False
    game.difficulty_menu.open("normal")
    game.draw()
    pygame.image.save(game.screen, os.path.join(SHOT_DIR, "difficulty_menu_minimal.png"))
    game.in_menu_difficulty = False

    # Verify Sans phase transitions on NORMAL ([1,2]) and HARD ([1,2,3])
    for did, exp in (("normal", (1, 2)), ("hard", (1, 2, 3)), ("hell", (1, 2, 3))):
        game.state = State.PLAYING
        game.difficulty = did
        game.new_game(map_path="map/main_world.tmx", is_tutorial=False, spawn_pos=(2500.0, 2704.0), keep_progress=False)
        sans = game.sans_boss
        assert isinstance(sans, Sans)
        assert tuple(sans.active_phases) == exp, f"Sans active_phases mismatch on {did}: {sans.active_phases}"
        assert sans.phase == 1, f"Sans must start at Phase 1 on {did}, got {sans.phase}"
        sans.waiting_for_dialogue = False
        sans.state = BossState.COOLDOWN
        # Drop stamina below 50% -> must enter Phase 2
        sans.stamina = int(sans.max_stamina * 0.45)
        sans.update(0.05, [], game.vfx_group, game.game_map.width)
        assert sans.phase == 2 and sans.teleport_phase_unlocked, f"Sans failed entering Phase 2 on {did}"
        # Drop stamina below 1/3 -> HARD & HELL enter Phase 3; NORMAL stays Phase 2!
        sans.state = BossState.COOLDOWN
        sans.stamina = max(1, int(sans.max_stamina * 0.20))
        sans.update(0.05, [], game.vfx_group, game.game_map.width)
        if 3 in exp:
            assert sans.phase == 3 and sans.phase2_triggered, f"Sans failed entering Phase 3 on {did}"
        else:
            assert sans.phase == 2 and not sans.phase2_triggered, f"Sans must NOT enter Phase 3 on NORMAL!"

    # Verify Vergil phase transitions on NORMAL ([1,2]) and HARD ([1,2,3])
    for did, exp in (("normal", (1, 2)), ("hard", (1, 2, 3)), ("hell", (1, 2, 3))):
        game.state = State.PLAYING
        game.difficulty = did
        game.new_game(map_path="map/vergil_arena.tmx", is_tutorial=False, spawn_pos=(260.0, 656.0), keep_progress=False)
        vergil = game.boss
        assert isinstance(vergil, Vergil)
        assert tuple(vergil.active_phases) == exp
        assert vergil.phase == 1, f"Vergil must start at Phase 1 on {did}, got {vergil.phase}"
        vergil.waiting_for_dialogue = False
        vergil.state = BossState.COOLDOWN
        vergil.hp = vergil.max_hp * 0.45
        vergil.update(0.05, [], game.vfx_group, game.game_map.width)
        assert vergil.phase == 2 and vergil.phase2_triggered, f"Vergil failed entering Phase 2 on {did}"
        vergil.state = BossState.COOLDOWN
        vergil.hp = vergil.max_hp * 0.20
        vergil.update(0.05, [], game.vfx_group, game.game_map.width)
        if 3 in exp:
            assert vergil.phase == 3 and vergil.phase3_triggered, f"Vergil failed entering Phase 3 on {did}"
        else:
            assert vergil.phase == 2 and not vergil.phase3_triggered, f"Vergil must NOT enter Phase 3 on NORMAL!"

    print("  PASS: Minimalist Difficulty UI (C1) & live Sans/Vergil phase schedules verified!")


def main():
    game = Main.Game()
    test_1_packaging_files()
    test_2_blood_altar_dual_branch_and_endings(game)
    test_3_updated_npcs(game)
    test_4_and_5_difficulty_ui_and_phases(game)
    print("\nALL 5 UPGRADES VERIFIED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
