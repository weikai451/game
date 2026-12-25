from enemies.slimer import Slimer
from enemies.bat import Bat
from enemies.mushroom import Mushroom

# Tiled enemies 圖層 enemy 屬性 -> 小怪類別
ENEMY_CLASSES = {
    "slimer": Slimer,
    "bat": Bat,
    "mushroom": Mushroom,
}

__all__ = ["Slimer", "Bat", "Mushroom", "ENEMY_CLASSES"]
