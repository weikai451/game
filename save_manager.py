"""
Local JSON Save Manager (3 Independent Save Slots + Independent Settings).

Files under `<project_root>/saves/`:
  - slot_1.json / slot_2.json / slot_3.json  (one file per slot for corruption isolation)
  - settings.json                            (Master / BGM / SFX audio volumes)

All writes use atomic replacement (*.tmp -> flush + fsync -> os.replace).
"""

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from difficulty import DEFAULT_DIFFICULTY, normalize_difficulty

SAVE_VERSION = 1
NUM_SLOTS = 3
SLOT_IDS = (1, 2, 3)

STATUS_EMPTY = "EMPTY"
STATUS_VALID = "VALID"
STATUS_CORRUPTED = "CORRUPTED"

DEFAULT_AUDIO_SETTINGS = {
    "master": 1.0,
    "bgm": 1.0,
    "sfx": 1.0,
}

SAVES_DIR = Path(__file__).resolve().parent / "saves"
SETTINGS_FILE = SAVES_DIR / "settings.json"


DEFAULT_PLAYER_NAME = "TRAVELER"


def normalize_player_name(raw_name: Any) -> str:
    """Clean player name (strip & clamp 1..12 chars), falling back to TRAVELER."""
    if not isinstance(raw_name, str):
        return DEFAULT_PLAYER_NAME
    cleaned = raw_name.strip()[:12]
    return cleaned if cleaned else DEFAULT_PLAYER_NAME


def slot_path(slot_id: int) -> Path:
    sid = int(slot_id)
    if sid not in SLOT_IDS:
        raise ValueError(f"Invalid save slot_id: {slot_id} (expected 1..{NUM_SLOTS})")
    return SAVES_DIR / f"slot_{sid}.json"


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> bool:
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        last_err = None
        for attempt in range(3):
            try:
                os.replace(tmp_path, path)
                last_err = None
                break
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.02 * (attempt + 1))
        if last_err is not None:
            raise last_err
        return True
    except Exception as exc:
        print(f"[SaveManager] Failed atomic write to {path.name}: {exc}")
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except Exception:
            pass
        return False


def _safe_read_json(path: Path) -> Tuple[str, Optional[Dict[str, Any]]]:
    if not path.exists():
        return STATUS_EMPTY, None
    try:
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            print(f"[SaveManager] WARNING: {path.name} is empty; marking CORRUPTED.")
            return STATUS_CORRUPTED, None
        data = json.loads(raw)
        if not isinstance(data, dict):
            print(f"[SaveManager] WARNING: {path.name} root is not a JSON object; marking CORRUPTED.")
            return STATUS_CORRUPTED, None
        return STATUS_VALID, data
    except Exception as exc:
        print(f"[SaveManager] WARNING: Failed reading {path.name} ({exc}); marking CORRUPTED.")
        return STATUS_CORRUPTED, None


def _validate_slot_data(data: Dict[str, Any]) -> bool:
    if data.get("version") != SAVE_VERSION:
        return False
    player = data.get("player")
    if not isinstance(player, dict):
        return False
    map_path = player.get("map_path")
    spawn_pos = player.get("spawn_pos")
    if not isinstance(map_path, str) or not map_path.strip():
        return False
    if (
        not isinstance(spawn_pos, list)
        or len(spawn_pos) != 2
        or not all(isinstance(v, (int, float)) for v in spawn_pos)
    ):
        return False
    return True


def format_area_label(map_path: str) -> str:
    name = os.path.basename(str(map_path)).lower()
    if "tutorial" in name:
        return "TUTORIAL"
    if "vestibule" in name:
        return "VESTIBULE"
    if "main_world" in name:
        return "MAIN WORLD"
    if "sans_arena" in name:
        return "JUDGEMENT"
    if "boss1" in name or "vergil" in name:
        return "VERGIL"
    if "basement" in name:
        return "SEWER"
    if "mohg" in name:
        return "MOHG"
    if "boss2" in name:
        return "BOSS 2"
    stem = os.path.splitext(name)[0].replace("_", " ").upper()
    return stem or "UNKNOWN"


def format_play_time(seconds: float) -> str:
    total = max(0, int(seconds))
    hours = total // 3600
    minutes = (total % 3600) // 60
    return f"{hours:02d}:{minutes:02d}"


def format_date_label(iso_str: str) -> str:
    if not iso_str:
        return "--"
    try:
        dt = datetime.fromisoformat(str(iso_str))
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return str(iso_str)[:10]


def load_slot(slot_id: int) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Return (status, data) where status is EMPTY, VALID, or CORRUPTED."""
    path = slot_path(slot_id)
    status, data = _safe_read_json(path)
    if status != STATUS_VALID or data is None:
        return status, None
    if not _validate_slot_data(data):
        print(f"[SaveManager] WARNING: {path.name} failed schema validation; marking CORRUPTED.")
        return STATUS_CORRUPTED, None
    # Backward compatibility: legacy saves default missing fields cleanly without crashing
    data["difficulty"] = normalize_difficulty(data.get("difficulty", DEFAULT_DIFFICULTY))
    p_sec = data.get("player")
    if isinstance(p_sec, dict):
        p_name = normalize_player_name(p_sec.get("player_name", data.get("player_name")))
        p_sec["player_name"] = p_name
        data["player_name"] = p_name
    world = data.get("world")
    if isinstance(world, dict):
        if "miniboss_defeated" not in world:
            world["miniboss_defeated"] = False
        if "slimes_killed" not in world:
            world["slimes_killed"] = 0
        else:
            try:
                world["slimes_killed"] = max(0, int(world["slimes_killed"]))
            except Exception:
                world["slimes_killed"] = 0
        if "sans_spared" not in world:
            world["sans_spared"] = False
        else:
            world["sans_spared"] = bool(world["sans_spared"])
        for list_key in ("opened_chests", "broken_zones", "lit_torches", "cleared_ambushes"):
            raw_list = world.get(list_key)
            if isinstance(raw_list, list):
                world[list_key] = [str(x) for x in raw_list]
            else:
                world[list_key] = []
        raw_wf = world.get("world_flags")
        if isinstance(raw_wf, dict):
            world["world_flags"] = {str(k): bool(v) for k, v in raw_wf.items()}
        else:
            world["world_flags"] = {}
        if "mohg_defeated" not in world:
            bd = world.get("boss_defeated")
            world["mohg_defeated"] = bool(bd.get("mohg", False)) if isinstance(bd, dict) else False
        if "tutorial_state" not in world or not isinstance(world.get("tutorial_state"), dict):
            world["tutorial_state"] = {}
        if "tutorial_completed" not in world:
            world["tutorial_completed"] = bool(world["tutorial_state"].get("tutorial_completed", False))
        if "mohg_intro_seen" not in world:
            world["mohg_intro_seen"] = False

        # Backward-compatible migration for 4F Throne Room key & Blood Altar branch progression
        # ('none' -> 'unknown' from Rift Enforcer -> 'throne_key' (polish) or 'flesh_key' (sacrifice))
        bd = world.get("boss_defeated") if isinstance(world.get("boss_defeated"), dict) else {}
        vergil_def = bool(bd.get("vergil", False))
        mohg_def = bool(world.get("mohg_defeated", False) or bd.get("mohg", False))
        mini_def = bool(world.get("miniboss_defeated", False))
        valid_states = ("none", "unknown", "throne_key", "flesh_key")
        raw_key = world.get("throne_key_state")
        if raw_key not in valid_states:
            if vergil_def:
                world["throne_key_state"] = "throne_key"
            elif bool(world.get("has_throne_key", False)):
                world["throne_key_state"] = "throne_key" if mohg_def else "unknown"
            elif mini_def:
                world["throne_key_state"] = "unknown"
            else:
                world["throne_key_state"] = "none"
        raw_altar = world.get("altar_choice")
        if raw_altar not in ("none", "sacrifice", "polish"):
            if world["throne_key_state"] == "flesh_key":
                world["altar_choice"] = "sacrifice"
            elif world["throne_key_state"] == "throne_key":
                world["altar_choice"] = "polish"
            else:
                world["altar_choice"] = "none"
        if "throne_room_unlocked" not in world:
            world["throne_room_unlocked"] = bool(vergil_def)

        # Track which key actually unlocked 4F Throne Room ('none' | 'throne_key' | 'flesh_key')
        raw_unlocked_by = world.get("throne_room_unlocked_by")
        if raw_unlocked_by not in ("none", "throne_key", "flesh_key"):
            if bool(world.get("throne_room_unlocked", False)):
                if world.get("altar_choice") == "sacrifice" or world.get("throne_key_state") == "flesh_key":
                    world["throne_room_unlocked_by"] = "flesh_key"
                else:
                    world["throne_room_unlocked_by"] = "throne_key"
            else:
                world["throne_room_unlocked_by"] = "none"

        valid_endings = ("normal", "blood_kingdom", "true")
        raw_endings = world.get("endings_unlocked")
        if isinstance(raw_endings, list):
            world["endings_unlocked"] = [str(e) for e in raw_endings if str(e) in valid_endings]
        else:
            world["endings_unlocked"] = []
        raw_last = str(world.get("last_ending", "") or "")
        world["last_ending"] = raw_last if raw_last in valid_endings else ""
    return STATUS_VALID, data


def save_slot(slot_id: int, data: Dict[str, Any]) -> bool:
    """Persist one save slot atomically with version, difficulty & updated_at metadata."""
    payload = dict(data)
    payload["version"] = SAVE_VERSION
    payload["difficulty"] = normalize_difficulty(payload.get("difficulty", DEFAULT_DIFFICULTY))
    payload["updated_at"] = _now_iso()
    payload["play_time_seconds"] = round(max(0.0, float(payload.get("play_time_seconds", 0.0))), 2)
    path = slot_path(slot_id)
    ok = _atomic_write_json(path, payload)
    if ok:
        print(f"[SaveManager] Saved slot {slot_id} -> {path}")
    return ok


def delete_slot(slot_id: int) -> bool:
    """Safely remove one save slot JSON file."""
    path = slot_path(slot_id)
    try:
        if path.exists():
            path.unlink()
            print(f"[SaveManager] Deleted slot {slot_id} ({path})")
        return True
    except Exception as exc:
        print(f"[SaveManager] Failed deleting slot {slot_id}: {exc}")
        return False


def list_slots() -> List[Dict[str, Any]]:
    """Return metadata summaries for Save Slots 1..3."""
    summaries: List[Dict[str, Any]] = []
    for sid in SLOT_IDS:
        status, data = load_slot(sid)
        if status == STATUS_VALID and data is not None:
            player = data.get("player", {})
            world = data.get("world", {})
            bosses = world.get("boss_defeated", {}) if isinstance(world, dict) else {}
            cp_order = player.get("checkpoint_order")
            cp_label = f"CP {cp_order}" if cp_order is not None else ""
            updated_at = str(data.get("updated_at", ""))
            play_secs = float(data.get("play_time_seconds", 0.0))
            summaries.append(
                {
                    "slot_id": sid,
                    "status": STATUS_VALID,
                    "data": data,
                    "player_name": normalize_player_name(
                        player.get("player_name", data.get("player_name"))
                    ),
                    "difficulty": normalize_difficulty(data.get("difficulty", DEFAULT_DIFFICULTY)),
                    "area_label": format_area_label(player.get("map_path", "")),
                    "cp_label": cp_label,
                    "boss_sans": bool(bosses.get("sans", False)),
                    "boss_vergil": bool(bosses.get("vergil", False)),
                    "miniboss_defeated": bool(world.get("miniboss_defeated", False)) if isinstance(world, dict) else False,
                    "play_time_seconds": play_secs,
                    "play_time_label": format_play_time(play_secs),
                    "updated_at": updated_at,
                    "date_label": format_date_label(updated_at),
                }
            )
        else:
            summaries.append(
                {
                    "slot_id": sid,
                    "status": status,
                    "data": None,
                    "player_name": "",
                    "difficulty": DEFAULT_DIFFICULTY,
                    "area_label": "",
                    "cp_label": "",
                    "boss_sans": False,
                    "boss_vergil": False,
                    "play_time_seconds": 0.0,
                    "play_time_label": "--:--",
                    "updated_at": "",
                    "date_label": "--",
                }
            )
    return summaries


def get_latest_valid_slot_id(slots: Optional[List[Dict[str, Any]]] = None) -> Optional[int]:
    """Return slot_id with the most recent valid updated_at timestamp, or None."""
    entries = list_slots() if slots is None else slots
    valid = [s for s in entries if s.get("status") == STATUS_VALID]
    if not valid:
        return None
    best = max(valid, key=lambda s: str(s.get("updated_at", "")))
    return int(best["slot_id"])


def has_any_valid_save(slots: Optional[List[Dict[str, Any]]] = None) -> bool:
    return get_latest_valid_slot_id(slots) is not None


def _clamp_vol(val: Any, fallback: float = 1.0) -> float:
    try:
        return round(max(0.0, min(1.0, float(val))), 2)
    except Exception:
        return fallback


def load_settings() -> Dict[str, float]:
    """Load audio settings from saves/settings.json with safe defaults."""
    status, data = _safe_read_json(SETTINGS_FILE)
    if status != STATUS_VALID or data is None:
        return dict(DEFAULT_AUDIO_SETTINGS)
    audio = data.get("audio")
    if not isinstance(audio, dict):
        return dict(DEFAULT_AUDIO_SETTINGS)
    return {
        "master": _clamp_vol(audio.get("master", 1.0)),
        "bgm": _clamp_vol(audio.get("bgm", 1.0)),
        "sfx": _clamp_vol(audio.get("sfx", 1.0)),
    }


def write_settings(master: float, bgm: float, sfx: float) -> bool:
    """Persist audio volume settings independently of game save slots."""
    payload = {
        "version": SAVE_VERSION,
        "updated_at": _now_iso(),
        "audio": {
            "master": _clamp_vol(master),
            "bgm": _clamp_vol(bgm),
            "sfx": _clamp_vol(sfx),
        },
    }
    return _atomic_write_json(SETTINGS_FILE, payload)
