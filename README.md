# INDIE CROSS

A 2D pixel-art cross-world action platformer & Boss Rush built with Python and Pygame.

## Requirements

- **Python 3.10+** (verified on Python 3.14)
- Third-party packages listed in `requirements.txt` (`pygame-ce`, `PyTMX`)

## Installation & Quick Start

### 1. Clone the repository
```bash
git clone https://github.com/weikai451/game.git
cd game
```

### 2. (Optional) Create and activate a virtual environment
```bash
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies & launch
```bash
pip install -r requirements.txt
python Main.py
```

## Assets & Audio Notes

- All required pixel sprites, Tiled maps (`map/`), fonts, and core sound effects are included in the repository.
- Boss music tracks (including `assets/audio/Mohg-Lord-of-Blood.ogg`, or optional custom `assets/audio/mohg_theme.ogg` / `.mp3` / `.wav`) are loaded automatically by `AudioManager`. If an optional BGM file is absent, the game continues safely without crashing.
- Local save files (`saves/slot_1.json` – `slot_3.json`, `saves/settings.json`) and crash logs (`logs/`) are generated automatically at runtime and excluded from Git.

## Controls

| Action | Key / Mouse |
|---|---|
| Move Left / Right | `A` / `D` |
| Jump | `SPACE` |
| Drop Through One-Way Platform / Enter Sewer | `S + SPACE` |
| Dash (with i-frames) | `Q` |
| Melee Slash | `Left Click` |
| Air Downward Pogo Slash | `S + Left Click` (mid-air) |
| Bow Aim & Shoot (Hold to Charge) | `Right Click` |
| Guard / Perfect Parry | `F` |
| Drink Healing Flask | `R` |
| Interact (Checkpoints, NPCs, Portals, Altars) | `E` |
| Open Charms & Key Items Inventory | `B` |
| Toggle Minimap | `M` |
| Pause / Volume Settings | `ESC` |
