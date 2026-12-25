"""
Centralized Data-Driven 3-Tier Difficulty Configuration (NORMAL / HARD / HELL).

Baseline principle:
  - HELL   = 1.0x (100% identical to original game stats & full 3-phase Boss fights)
  - HARD   = 0.8x enemy HP/damage/projectile speed, Boss Phases [1, 2]
  - NORMAL = 0.6x enemy HP/damage/projectile speed, Boss Phases [2] only
"""

from typing import Dict, Any, Sequence, List

DEFAULT_DIFFICULTY = "hell"
DIFFICULTY_ORDER = ("normal", "hard", "hell")

DIFFICULTY_CONFIGS: Dict[str, Dict[str, Any]] = {
    "normal": {
        "id": "normal",
        "label": "NORMAL",
        "subtitle": "0.6x  |  BOSS: PHASE 2",
        "color": (0, 216, 255),       # Cyan #00D8FF
        "enemy_hp_mult": 0.6,
        "enemy_damage_mult": 0.6,
        "boss_speed_mult": 0.6,
        "cooldown_mult": round(1.0 / 0.6, 3),  # ~1.667
        "boss_phases": [2],
        "player_damage_mult": 1.0,
    },
    "hard": {
        "id": "hard",
        "label": "HARD",
        "subtitle": "0.8x  |  BOSS: PHASE 1-2",
        "color": (255, 176, 32),      # Amber Gold #FFB020
        "enemy_hp_mult": 0.8,
        "enemy_damage_mult": 0.8,
        "boss_speed_mult": 0.8,
        "cooldown_mult": round(1.0 / 0.8, 3),  # 1.25
        "boss_phases": [1, 2],
        "player_damage_mult": 1.0,
    },
    "hell": {
        "id": "hell",
        "label": "HELL",
        "subtitle": "1.0x ORIGINAL  |  BOSS: PHASE 1-3",
        "color": (230, 46, 77),       # Crimson #E62E4D
        "enemy_hp_mult": 1.0,
        "enemy_damage_mult": 1.0,
        "boss_speed_mult": 1.0,
        "cooldown_mult": 1.0,
        "boss_phases": [1, 2, 3],
        "player_damage_mult": 1.0,
    },
}


def normalize_difficulty(diff_id: Any) -> str:
    """Safely normalize any difficulty value; invalid/missing defaults to 'hell'."""
    if isinstance(diff_id, str):
        key = diff_id.strip().lower()
        if key in DIFFICULTY_CONFIGS:
            return key
    return DEFAULT_DIFFICULTY


def get_difficulty_config(diff_id: Any) -> Dict[str, Any]:
    return DIFFICULTY_CONFIGS[normalize_difficulty(diff_id)]


def scale_hp(base_hp: float, diff_id: Any) -> int:
    mult = float(get_difficulty_config(diff_id)["enemy_hp_mult"])
    return max(1, int(round(float(base_hp) * mult)))


def scale_damage(base_damage: float, diff_id: Any) -> int:
    mult = float(get_difficulty_config(diff_id)["enemy_damage_mult"])
    return max(1, int(round(float(base_damage) * mult)))


def resolve_boss_phases(
    diff_id: Any, supported_phases: Sequence[int] = (1, 2, 3)
) -> List[int]:
    """
    Filter configured boss_phases against a Boss's supported phases.
    Safely falls back for future Bosses with fewer than 3 phases (never empty).
    """
    supported = [int(p) for p in supported_phases] if supported_phases else [1]
    desired = [int(p) for p in get_difficulty_config(diff_id)["boss_phases"]]
    filtered = [p for p in desired if p in supported]
    if filtered:
        return filtered
    return [supported[-1]]
