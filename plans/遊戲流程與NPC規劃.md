# 遊戲流程與 NPC 規劃

2026-12-23 更新（舊版線上規劃：https://claude.ai/artifact/K8Bz2rPHEPbyFjCjDND4yX，流程已過時）

## 總覽

只有一種破關順序，每個 Boss 場的門都要先打倒前一隻 Boss 才會開（傳送門屬性 `require_boss`）。NPC 負責告訴玩家下一步去哪。

完整路線：教學關 → main_world 1F → 打 Sans → 2F 打 Vergil 拿手電筒 → 開電梯回 1F → 跳地洞進地下室 → B2 打 Boss 拿王座之鑰 → 回 2F 電梯左邊 → 3F 打 Boss → 4F 用鑰匙開王座門 → 最終 Boss → THE END。

```mermaid
flowchart TD
    T[教學關] --> F1[main_world 1F start<br/>管家 · 商人]
    F1 --> S[1F 審判大廳<br/>Boss 1 Sans]
    S -->|require_boss=sans| B2A[boss2_arena<br/>Boss 2 Vergil → 手電筒寶箱]
    B2A --> F2[2F 圖書管理員<br/>電梯開關 → 電梯]
    F2 -->|電梯直達| H[1F 地洞前 騎士]
    H -->|requires=has_flashlight| B1[basement B1<br/>礦工]
    B1 --> BB2[basement B2<br/>地下商人]
    BB2 -->|require_boss=vergil| B4A[boss4_arena<br/>史萊姆 Boss → 王座之鑰]
    B4A -->|出口回 2F 電梯左邊| F2b[main_world 2F 電梯左邊]
    F2b -->|require_boss=boss4| B3A[boss3_arena<br/>史萊姆 Boss]
    B3A --> F3[3F 守衛：最終 Boss 在 4F]
    F3 --> F4[4F 王座門 requires=has_throne_key]
    F4 -->|require_boss=boss3| B5A[boss5_arena<br/>最終 Boss（暫用史萊姆）]
    B5A --> E[THE END]
```

## 區域順序

| # | 地圖 / 位置 | 怎麼進來 | 玩家做什麼 | 離開條件 |
| --- | --- | --- | --- | --- |
| 1 | tutorial.tmx | 主選單「開始」 | 學操作 | 走進傳送門（時空裂縫過場） |
| 2 | main_world 1F（`start`） | 教學關過場 | 管家說最終目標；商人說地下室可能有需要的東西 | 往右走到審判大廳 |
| 3 | 1F 審判大廳 | 同一張圖 | 跟 Sans 對話 → 打 Sans | 打倒 Sans，主世界的門開始能用 |
| 4 | boss2_arena.tmx | 2F 的門（`require_boss=sans`） | 打 Vergil；打完地上出現寶箱，按 [E] 拿手電筒 | 出口回 2F 門旁 |
| 5 | main_world 2F | boss2 出口 | 圖書管理員提示電梯；按 2F 右邊開關、搭電梯 | 電梯直達 1F 地洞前 |
| 6 | 1F 地洞 | 電梯 | 騎士說可以下去了；站在地洞上按跳 | 有手電筒才跳得下去 |
| 7 | basement.tmx B1 → B2 | 地洞落下（FALL） | B1 礦工說鑰匙在更下面；B2 地下商人補給 | B2 左邊的門（`require_boss=vergil`） |
| 8 | boss4_arena.tmx | B2 的門 | 打史萊姆 Boss；打完地上出現鑰匙，按 [E] 撿起來 | 出口回 main_world 2F 電梯左邊 (376, 2000) |
| 9 | boss3_arena.tmx | 3F 的門（`require_boss=boss4`） | 打史萊姆 Boss | 出口回 3F 門旁 |
| 10 | main_world 3F → 4F | boss3 出口 | 守衛說最終 Boss 在 4F；走右邊平台上 4F，用鑰匙開王座門 | 王座門後的門（`require_boss=boss3`） |
| 11 | boss5_arena.tmx | 4F 的門 | 打最終 Boss（目前用史萊姆代替） | 打倒後 2 秒進 THE END |

## NPC 一覽（都放在 Tiled 的 `npcs` 圖層）

| npc_id | 位置 | 功能 |
| --- | --- | --- |
| `butler` | 1F `start` 旁 | 主線：告訴最終目標，之後每階段提示下一步 |
| `merchant` | 1F | 商店；提示地下室有需要的東西 |
| `knight` | 1F 地洞前 | 沒手電筒：要先去 2F；有手電筒：可以跳下去 |
| `librarian` | 2F boss2 門旁 | Vergil 守著手電筒；之後提示開關和電梯 |
| `guard` | 3F boss3 門旁 | 打倒 boss3 後：最終 Boss 在 4F，用鑰匙開門 |
| `old_king` | 4F 王座前（鬼魂，半透明、戴王冠） | 以前是這座城的國王；搶走王座的東西在王座後的牆後面，打破牆再進去 |
| `miner` | basement B1 | 鑰匙可能在更下面 |
| `basement_merchant` | basement B2 | 商店；提醒前面有大傢伙 |
| `tutor` | 教學關 | 操作教學 |

台詞在 `npc.py` 的 `NPC_DIALOGUE`：每個 NPC 一張「條件 → 台詞」清單，由上往下第一個符合的就用（簡單英文、像素字型）。

## 商店

兩間商店賣同一份商品清單（小任務 07 的 shop.py），差別只在位置：F1 商人在樞紐層，地下商人在地下室中段，讓玩家不用爬回地面就能補給。金幣來自小怪掉落（每隻 3–6 枚）和寶箱。

| 商品 | 效果 | 價錢 | 上限 |
| --- | --- | --- | --- |
| 血瓶補充 | 回滿 flasks | 20 金幣 | 不限（滿了不能買） |
| 血瓶上限 +1 | max_flasks +1 | 60 金幣 | 2 次 |
| 最大血量 +1 | 血量上限 +1 並補滿 | 80 金幣 | 3 次 |

引導小細節：商人第一次對話結束後直接打開商店；如果玩家金幣不夠，商人說「先去打幾隻怪再回來吧。」，順便教玩家金幣從哪來。

## 旗標與 Boss 代號

| 名字 | 何時變 True | 誰會讀它 |
| --- | --- | --- |
| `boss_defeated["sans"]` | 打倒 Sans | 2F 門、管家 |
| `boss_defeated["vergil"]` | 打倒 Vergil | B2 門 |
| `has_flashlight` | 開 boss2 的手電筒寶箱 | 地洞、管家、商人、騎士、圖書管理員 |
| `elevator_on` | 按 2F 電梯開關 | 電梯、圖書管理員 |
| `boss_defeated["boss4"]` | 打倒 B2 的史萊姆 Boss | 3F 門、守衛 |
| `has_throne_key` | 撿起 boss4 的鑰匙 | 4F 王座門、管家、商人、礦工 |
| `boss_defeated["boss3"]` | 打倒 3F 的史萊姆 Boss | 4F 最終 Boss 門、管家、守衛 |
| `boss_defeated["boss5"]` | 打倒最終 Boss | 結局（`throne_boss_defeated`） |
| `talked[npc_id]` | 跟某 NPC 說過話 | 管家第二次講短句 |

## 待補

- 最終 Boss（`boss5_arena`）目前用史萊姆代替，之後換成正式 Boss。
- `boss3_arena` 沒有背景圖。
- `visited_f4`、`dark_wall`、`reached_b3` 這次流程沒用到，程式還留著，可以之後決定要不要用。
