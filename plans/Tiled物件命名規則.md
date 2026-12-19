# Tiled 物件命名規則（給畫地圖時對照）

2026-12-17 · 依照目前的 `Map.py`、`checkpoint.py`、`Main.py`、`transition_system.py`，以及 `plans/遊戲流程與NPC規劃.md`、`prompts/split/04`、`05` 整理。這次沒有改任何程式。

標記說明：

- ✅ **程式已經會讀**：照做，進遊戲就有效果。
- 🛠 **需要寫程式**：先照這份規則畫好，之後交給 agent 時把這一節貼給它，叫它照這裡的名字讀。

---

## 1. 先記住五件事

1. **程式只看「物件圖層的名字」和「自訂屬性 (Custom Properties)」**。Tiled 物件右邊欄位的 *Class*（舊版叫 *Type*）程式不看，不要把重要資訊放那裡。
2. **圖層名、屬性名一律小寫英文、底線分隔**（`one_way`、`spawn_x`）。圖層名程式不分大小寫，但屬性名有分，`Spawn_X` 讀不到。
3. **座標都是像素**，原點在地圖左上角，y 往下變大。角色的位置是「腳底」：`spawn_y` 要填地板表面的 y。
4. **地圖檔名有意義**，程式靠檔名判斷是哪一關（見第 2 節），不要亂改名。
5. **物件圖層不要放進群組 (Group) 圖層，也不要用物件範本 (Template)**。存檔點是用 XML 直接讀的，群組的位移和範本內容讀不到。

---

## 2. 地圖檔名 ✅

所有 `.tmx` 放在 `map/` 資料夾。程式用檔名裡的關鍵字決定行為：

| 檔名要包含 | 程式拿來做什麼 |
| --- | --- |
| `main_world` | 主世界：金色地板自動繪製、前哨站小怪、Sans、傳送門要打倒 Sans 才開 |
| `tutorial` | 教學關：教學系統、藍色地板自動繪製 |
| `sans_arena` | Sans 競技場 |
| `boss1` / `bass1` | Vergil 競技場 |
| `basement` | 地下室：FALL 轉場、手電筒、小地圖迷霧（小任務 10–15 會用） 🛠 |

注意：`main_world`、`tutorial`、`sans_arena` 這三張圖裡，夠寬的地面 collision 會被程式直接畫上地板磚。你在 Tiled 畫的地板圖塊可能會被蓋住，這是正常的。

---

## 3. 圖層總表

| 物件圖層名 | 放什麼 | 狀態 |
| --- | --- | --- |
| `collisions` | 牆、地板、單向平台、斜坡 | ✅ |
| `checkpoints` | 存檔點 | ✅ |
| `portals`（建議名，見下） | 傳送門、一樓地洞 `hole` | ✅ |
| `npcs` | NPC、商人 | 🛠 小任務 04、05 |
| `chests` | 寶箱 | 🛠 |
| `enemies` | 小怪出生點 | 🛠（目前寫死在程式裡） |
| `zones` | 進度觸發區、暗走廊隱形牆、王座門、電梯開關 | 🛠 |
| `lights` | 地下室額外光源 | 🛠（選用） |

圖塊圖層 (Tile Layer) 和圖片圖層 (Image Layer) 名字隨意，程式照順序全部畫出來。物件圖層本身不會被畫出來，只拿來給程式讀。

> 為什麼傳送門建議放 `portals` 層：程式其實會掃描**除了 `checkpoints` 以外的每個物件圖層**，只要物件有 `target` 屬性就當成傳送門。所以放哪層都會動，但集中在 `portals` 最好找。反過來說，**其他層的物件千萬不要加 `target` 屬性**，不然會變成傳送門（放在 `collisions` 層還會讓那面牆消失）。

---

## 4. 每種物件怎麼畫

### 4.1 牆與地板 `collisions` ✅

| 形狀 | 意思 | 屬性 |
| --- | --- | --- |
| 矩形 | 實心牆／地板（四面都擋） | 不用設 |
| 矩形 + `one_way` | 單向平台：下面可以跳上來，S+空白往下掉 | `one_way` (bool) = true |
| 矩形 + `one_way` + `invisible_art` | 單向平台，但程式不畫石板（你自己用圖塊畫外觀時用） | `invisible_art` (bool) = true |
| 多邊形 (Polygon) | 斜坡，至少 3 個點 | 不用設 |

範例：

```
圖層 collisions
  矩形  x=0    y=704 w=1600 h=64                 ← 一樓地板
  矩形  x=400  y=560 w=160  h=16  one_way=true   ← 書架平台
  多邊形 (600,704) (760,704) (760,640)           ← 斜坡
```

不要用：橢圓（會被當成矩形）、折線 (Polyline)、點（會被忽略）、寬或高是 0 的矩形（會被忽略）。

小提醒：程式找地面高度時會跳過「高 > 300 而且寬 < 120」的矩形（當成牆），所以牆畫得又高又窄、地板畫得寬，出生點才會算得準。

### 4.2 傳送門 `portals` ✅

| 欄位 | 填什麼 | 必填 |
| --- | --- | --- |
| 物件名稱 (Name) | 顯示用的名字，例如 `To Basement Exit`；`hole` 有特別意思（見 4.3） | 建議 |
| `target` (string) | 目標地圖檔名，例如 `basement.tmx`（會自動去 `map/` 找） | ✅ 必填 |
| `spawn_x` (float) | 到了目標地圖的出生 x（像素） | ✅ 必填 |
| `spawn_y` (float) | 到了目標地圖的出生 y＝地板表面 y | ✅ 必填 |

`target_map` 和 `target map` 也讀得到，但統一用 `target`。

範例（地下室出口回 F1 地洞旁）：

```
圖層 portals（在 basement.tmx）
  矩形 x=3000 y=576 w=64 h=128
  Name     = Exit to Castle
  target   = main_world.tmx
  spawn_x  = 820
  spawn_y  = 704
```

要知道的行為：

- 一般傳送門是「站上去按 [E]」。在 `main_world`、`tutorial`、Boss 競技場裡，**傳送門要等該關清完（main_world 是打倒 Sans）才會出現**；其他地圖一開始就是開的。
- 忘了填 `spawn_x`/`spawn_y` 會出生在 (100, 100)，很容易卡牆（小任務 01 會改成用地面高度，但還是請填）。
- 取 `spawn_x`、`spawn_y` 最快的方法：打開**目標地圖**，在出生位置隨手放一個點物件，抄它的 X、Y，然後刪掉。
- 🛠 地下室出口「打倒 Vergil 後才開」目前做不到：`basement` 不在「要清關才開」的名單裡，出口會一開始就開。需要程式加一個屬性，建議叫 `require_boss` (string) = `vergil`。

### 4.3 一樓地洞 `hole` ✅

跟傳送門一樣，只是**物件名稱必須是 `hole`**（不分大小寫）。程式看到這個名字就把它變成隱藏、永遠開著、「站在上面按跳」觸發的入口。

```
圖層 portals（在 main_world.tmx）
  矩形 x=780 y=640 w=96 h=64     ← 蓋住玩家站在地洞口時的身體範圍
  Name     = hole
  target   = basement.tmx
  spawn_x  = 200
  spawn_y  = 640                 ← 地下室 B1 落地點的地板 y
```

- 矩形要蓋住玩家「站在地板上」時的身體，因為判定是「重疊 + 起跳」。
- 地洞本身在畫面上看不到，靠美術和管家的台詞提示。
- 🛠 從空中掉下來（小任務 11）會由程式把玩家放在 `spawn_y` 上方約 200px，所以 `spawn_y` 照樣填地板 y，上方留 200px 以上的空間，不要有天花板。

### 4.4 存檔點 `checkpoints` ✅

| 欄位 | 填什麼 | 必填 |
| --- | --- | --- |
| 形狀 | 用**點**最簡單：點放在地板表面，程式自動展開成 64×128 的範圍；也可以畫矩形 | ✅ |
| 物件名稱 (Name) | 顯示名，例如 `CP1 大廳` | 建議 |
| `order` (int) | 順序 1、2、3…。沒填就用物件 ID 排 | 建議 |

```
圖層 checkpoints（在 main_world.tmx）
  點 x=360 y=704   Name=CP1 大廳   order=1
  點 x=520 y=1984  Name=CP2 鐘樓   order=2
```

- 重生位置＝範圍的底部中央，所以點要剛好在地板上。
- 每張地圖各自編號，從 1 開始。沒存過檔就死，會回到「目前地圖」的第 1 個存檔點（修好小任務 02 之後）。
- 這層的物件不會被當成傳送門，所以不用擔心屬性撞名。

### 4.5 NPC `npcs` 🛠 小任務 04、05

小任務 04 已經規定好要讀的欄位，照這個畫：

| 欄位 | 填什麼 | 必填 |
| --- | --- | --- |
| 形狀 | **矩形**，寬 32–48、高 64，底邊貼地板（不要用點，04 讀的是寬高） | ✅ |
| 物件名稱 (Name) | 對話框上顯示的名字，例如 `管家` | ✅ |
| `dialogue` (string) | 台詞，多句用 `\|` 分開 | ✅ |
| `type` (string) | `talk`（預設）或 `shop`；`shop` 講完會開商店 | 商人必填 |
| `sprite` (string) | 角色圖路徑，例如 `assets/npc/butler.png`；沒有圖會畫像素小人 | 選填 |
| `portrait` (string) | 頭像路徑 | 選填 |
| `npc_id` (string) | 固定代號：`butler`、`merchant`、`librarian`、`knight`、`miner`、`basement_merchant`、`tutor` | 🛠 先填好 |

```
圖層 npcs（在 main_world.tmx）
  矩形 x=600 y=640 w=40 h=64
  Name      = 管家
  npc_id    = butler
  type      = talk
  dialogue  = 您終於來了。|國王被困在頂樓王座，但王座的門需要鑰匙。|大廳角落那個地洞，千萬別靠近。

  矩形 x=420 y=640 w=40 h=64
  Name      = 商人
  npc_id    = merchant
  type      = shop
  dialogue  = 金幣帶夠了嗎？|藥水跟武器都在這。
```

- `type` 是**自訂屬性**，不是 Tiled 右邊的 Class 欄位。
- `dialogue` 是第一次見面的台詞。「台詞隨進度改變」（規劃文件的管家表格）要靠 `npc_id` 去查程式裡的台詞表，小任務 04、05 沒有做到這一步；交給 agent 時要另外說「用 `npc_id` 屬性對應台詞表」。
- 礦工在 B1 和 B3 都會出現：放兩個物件、同一個 `npc_id = miner`，顯示哪一個交給程式看旗標決定。🛠

### 4.6 寶箱 `chests` 🛠

| 欄位 | 填什麼 |
| --- | --- |
| 形狀 | 矩形 32×32，底邊貼地板 |
| `chest_id` (string) | 全遊戲唯一，例如 `f2_bookshelf`、`f3_clock_room` |
| `coins` (int) | 打開給幾枚金幣 |

```
圖層 chests（在 main_world.tmx）
  矩形 x=1200 y=1408 w=32 h=32   chest_id=f2_bookshelf   coins=30
```

`chest_id` 是用來記「開過了」的，死掉重生也不會再開一次，所以不能重複。

### 4.7 小怪 `enemies` 🛠

現在小怪位置寫死在 `Main.py` 的 `_get_regular_enemy_spawn_specs()`，Tiled 放了也沒用。想從地圖讀的話照這個格式先放好：

| 欄位 | 填什麼 |
| --- | --- |
| 形狀 | 點，放在地板表面 |
| `enemy` (string) | 種類，目前只有 `slimer` |
| `patrol_range` (float) | 左右巡邏距離，例如 `90` |
| `is_outpost` (bool) | 是不是 F1 前哨站的怪（決定 `outpost_cleared`，見小任務 08） |

```
圖層 enemies（在 basement.tmx）
  點 x=900 y=1280   enemy=slimer   patrol_range=90
```

### 4.8 觸發區、門、開關 `zones` 🛠

規劃文件裡要用到的「區域」統一放這層，用 `zone` 屬性區分：

| `zone` 值 | 形狀 | 其他屬性 | 用途 |
| --- | --- | --- | --- |
| `flag` | 矩形 | `flag` (string)，例如 `visited_f4` | 玩家走進去就把旗標設成 true |
| `dark_wall` | 矩形（擋住整條走廊高度） | `requires` = `has_flashlight` | 沒手電筒時是隱形牆 |
| `door` | 矩形 | `requires` = `has_throne_key`、`locked_text` = `需要王座之鑰` | 王座門，按 [E] |
| `switch` | 矩形 | `flag` = `elevator_on`、`text` = `電梯已啟動：F1 ⇄ F3` | 電梯開關，按 [E] |

```
圖層 zones（在 main_world.tmx）
  矩形 x=0 y=2400 w=1600 h=320   zone=flag       flag=visited_f4
  矩形 x=1400 y=2560 w=32 h=160  zone=dark_wall  requires=has_flashlight
```

注意：**這層的物件不要加 `target`**，不然會被當成傳送門。

### 4.9 地下室光源 `lights` 🛠（選用）

小任務 13 會自動讓存檔點和傳送門發光，不用另外放。想讓發光蘑菇、營火也有光，就放點：

```
圖層 lights（在 basement.tmx）
  點 x=1500 y=1900   radius=90
```

---

## 5. 屬性名速查

| 屬性 | 型別 | 用在 | 狀態 |
| --- | --- | --- | --- |
| `one_way` | bool | collisions 矩形 | ✅ |
| `invisible_art` | bool | collisions 單向平台 | ✅ |
| `target` | string | 傳送門、hole | ✅ |
| `spawn_x`、`spawn_y` | float | 傳送門、hole | ✅ |
| `order` | int | checkpoints | ✅ |
| `dialogue`、`type`、`sprite`、`portrait` | string | npcs | 🛠 04 |
| `npc_id` | string | npcs | 🛠 |
| `require_boss` | string | 傳送門 | 🛠 |
| `chest_id`、`coins` | string、int | chests | 🛠 |
| `enemy`、`patrol_range`、`is_outpost` | string、float、bool | enemies | 🛠 |
| `zone`、`flag`、`requires`、`locked_text`、`text` | string | zones | 🛠 |
| `radius` | float | lights | 🛠 |

物件名稱 (Name) 有特別意思的只有兩個：`hole`（地洞）、`starting point`（在 collisions 層會被跳過；**不會**變成出生點，開新遊戲的出生點目前寫死在 x=140）。

---

## 6. 交給 agent 之前的檢查清單

- [ ] 檔案在 `map/` 裡，檔名包含正確的關鍵字（`main_world`、`basement`…）。
- [ ] 所有物件圖層在最外層，沒有放進群組，沒有用物件範本。
- [ ] 圖層名、屬性名全是小寫，拼字對照第 5 節（`spawn_x` 不是 `spawnX`）。
- [ ] 屬性是加在「自訂屬性」，不是填在 Class 欄位。
- [ ] `collisions` 只有矩形和多邊形；沒有寬高 0 的物件；牆又高又窄、地板夠寬。
- [ ] 每個傳送門都有 `target`、`spawn_x`、`spawn_y`，`target` 的檔案真的存在、拼字一樣。
- [ ] 打開目標地圖確認 `spawn_x`、`spawn_y` 那裡是地板表面，不在牆裡。
- [ ] 地洞物件名稱是 `hole`；地下室落地點上方 200px 是空的。
- [ ] 傳送門以外的物件都沒有 `target` 屬性。
- [ ] 每張圖的存檔點 `order` 從 1 開始不重複，點在地板表面。
- [ ] NPC 是矩形、底邊貼地板，有 Name、`dialogue`、`npc_id`，商人有 `type = shop`。
- [ ] `chest_id` 全遊戲不重複。
- [ ] 存檔 (Ctrl+S) 之後用遊戲的 debug 模式看一次：綠框＝牆、藍框＝單向平台、橘框＝斜坡、洋紅框＝傳送門，對得上就可以交出去。
- [ ] 交出去時告訴 agent：哪幾層是 🛠，請它「照 `plans/Tiled物件命名規則.md` 的名字讀」。
