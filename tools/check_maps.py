"""
檢查 map/ 底下每張地圖還缺什麼，產生 plans/地圖待補清單_自動.md（不用開遊戲）。

執行方式（在專案根目錄）：
    python tools/check_maps.py

每次執行都會整份重寫清單；在 Tiled 補好的項目，下次執行會自己消失。
要增減檢查項目，請改 Map.py 上方的 EXPECTED_* 常數表。
"""
import os
import sys
from datetime import datetime

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)   # 圖片和地圖都用相對路徑讀
sys.path.insert(0, ROOT)

import pygame
import Map

MAP_DIR = "map"
OUTPUT_PATH = os.path.join("plans", "地圖待補清單_自動.md")
RULES_FILE = "Tiled物件命名規則.md"

# 一定要有的地圖，找不到就列為缺檔
REQUIRED_MAPS = (
    "main_world.tmx", "basement.tmx", "tutorial.tmx",
    "boss2_arena.tmx", "boss3_arena.tmx", "boss4_arena.tmx", "boss5_arena.tmx",
)

# 命名規則的章節 -> 警告裡的關鍵字；看哪個關鍵字最先出現
RULE_SECTIONS = {
    "2 地圖檔名": ("地圖檔",),
    "4.1 牆與地板": ("collisions",),
    "4.2 傳送門": ("傳送門",),
    "4.4 存檔點": ("checkpoints",),
    "4.5 NPC": ("npcs", "NPC"),
    "4.6 寶箱": ("chests", "寶箱"),
    "4.7 小怪": ("enemies", "小怪"),
    "4.8 觸發區、門、開關": ("zones", "觸發區", "隱形牆", "王座門", "電梯開關"),
    "4.10 出生點 start": ("'start'", "圖層 start"),
}


def rule_section(message):
    if "傳送門" in message and "Name=hole" in message:
        return "4.3 一樓地洞 hole"
    found = [
        (message.find(word), section)
        for section, words in RULE_SECTIONS.items()
        for word in words
        if word in message
    ]
    return min(found)[1] if found else "3 圖層總表"


def collect_warnings():
    """回傳 [(地圖檔名, [警告, ...]), ...]，必要的地圖排前面。"""
    existing = []
    if os.path.isdir(MAP_DIR):
        existing = sorted(f for f in os.listdir(MAP_DIR) if f.lower().endswith(".tmx"))
    names = list(REQUIRED_MAPS) + [f for f in existing if f not in REQUIRED_MAPS]

    result = []
    for name in names:
        start = len(Map.MAP_WARNINGS)
        # 缺檔或讀取失敗時會變成暫代地圖，原因一樣存在 MAP_WARNINGS
        Map.GameMap(os.path.join(MAP_DIR, name), allow_placeholder=True)
        result.append((name, [message for _, message in Map.MAP_WARNINGS[start:]]))
    return result


def build_markdown(results):
    total = sum(len(messages) for _, messages in results)
    lines = [
        "# 地圖待補清單（自動產生）",
        "",
        f"{datetime.now():%Y-%m-%d %H:%M} · 共 {total} 項 · "
        "由 `python tools/check_maps.py` 產生。",
        "",
        "請不要手動改這份檔案，下次執行會整份重寫；補好的項目會自己消失。",
        f"每項最後的章節是指 [{RULES_FILE}]({RULES_FILE})。",
    ]
    for name, messages in results:
        lines += ["", f"## {name}（{len(messages)} 項）", ""]
        if messages:
            lines += [f"- [ ] {m}（規則：{rule_section(m)}）" for m in messages]
        else:
            lines.append("沒有缺。")
    return "\n".join(lines) + "\n"


def main():
    pygame.init()
    pygame.display.set_mode((320, 180))   # 讀圖塊需要先有視窗
    results = collect_warnings()
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(build_markdown(results))
    total = sum(len(messages) for _, messages in results)
    print(f"檢查了 {len(results)} 張地圖，共 {total} 項待補，已寫入 {OUTPUT_PATH}")
    pygame.quit()


if __name__ == "__main__":
    main()
