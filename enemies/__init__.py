from enemies.slimer import Slimer
from enemies.bat import Bat
from enemies.mushroom import Mushroom

ENEMY_CLASSES = {
    "slimer": Slimer,
    "bat": Bat,
    "mushroom": Mushroom,
}

__all__ = ["Slimer", "Bat", "Mushroom", "ENEMY_CLASSES"]
