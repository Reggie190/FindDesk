# FindDesk 智慧尋物室 · CAVIAR、Gemma 4 與 MCP

用三段實拍影片示範包包移走及紙箱留在原地的情境。系統用 OpenCV 分析單一目標，將時間軸與關鍵影格存到電腦，再透過 MCP 讀取指定的分析紀錄。時間軸從剪輯後的片段起點計算。

## 1　Windows 啟動

1. 先用 Ctrl+C 停止舊版。將 ZIP 完整解壓縮，保留獨立的 FindDesk_MCP_Search 資料夾，請勿放進舊專案的 .venv。
2. 在看得到 app.py 的資料夾雙擊 start_windows.cmd。首次會優先使用 Python 3.14，建立專屬 .venv 並連網安裝套件。內建影片已包含在壓縮檔。
3. 保留終端視窗，開啟 http://localhost:8501 。首次分析完畢後，按側欄「測試 MCP 連線」。正常時顯示四個工具，並完成一次位置查詢。
4. 需要 AI 選技能時，開啟 Ollama，確認 `ollama list` 有 `gemma4:latest`。打開「使用本機 AI Agent」，按「測試 Gemma 工具呼叫」。已安裝的模型可直接使用。
5. 按「產生事件調查報告」，核對回覆上方的選擇模式、技能及實際傳輸方式。點「下載調查報告」取得 UTF-8 純文字檔。另可在頁尾下載含 JPEG、CSV 和 JSON 的 ZIP。

若需要手動安裝，請在 FindDesk_MCP_Search 目錄開 PowerShell 執行下列命令。與雙擊啟動方式擇一即可。採用一般版 64 位元 Python。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

若 8501 已占用，最後一行可附加 `--server.port 8503`。只需啟動 Streamlit。每次查詢由程式自動啟動及關閉本機 MCP 子程序，使用標準輸入輸出通訊，不額外開放 MCP 網路連接埠。單獨執行 mcp_server.py 會等待協定訊息。

## 搜尋與攝影機操作

主程式仍為 app.py，原本的 CAVIAR 三段範例、影片上傳、已存紀錄、三項查詢技能及調查報告都在同一個介面。

### 有舊資料的升級方式

先關閉舊程式，備份原本的 database 和 evidence。把新專案解壓縮至另一個可寫入的資料夾，在第一次開啟新版之前，將舊版的 database 與 evidence 兩個完整資料夾一起複製到新版 app.py 旁邊。請勿複製 .venv 或覆蓋已經有資料的目錄。若原本使用 FINDDESK_DATA，請先備份該位置並沿用設定。資料表結構不變，舊資料可直接讀取。沒有舊資料時，首次執行會自動建立所需資料夾。

### 查詢以前分析過的物品

1. 首次啟動預設分析第一段範例，請等畫面出現最後位置。上方「想找什麼物品？」輸入「我的黑色背包最後在哪裡？」並按「搜尋已存紀錄」。
2. 系統透過 search_objects 搜尋本機 SQLite 已存的物品名稱、常見別稱與顏色。若有多筆候選紀錄，請依照日期、來源及縮圖選擇。按「開啟這筆紀錄並查詢」，原本的查詢流程會接手。要看事件或匯出報告，請使用下方「查詢這筆紀錄」。
3. 範例手動標註兩個預設包包為黑色。上傳影片、重新指定的物品及攝影機使用確認過的物品名稱，建議填入顏色，例如「藍色水瓶」。只寫「水瓶」的紀錄不會自動被藍色條件命中。水壺和水瓶、背包和包包等常用別稱可以互查。
4. 一次請描述一種物品。搜尋採規則比對，不會掃描尚未分析的每一段影片，也不推斷品牌、所有人或真實遺失原因。未知類別請使用原先輸入的物品名稱。查詢沒有命中時，下方仍是當前工作區，並非搜尋命中。

### 用自然語言指定新目標

1. 上方輸入「請幫我找桌上的藍色水瓶」，按 Enter 完成輸入。側欄選「上傳影片」並使用「首幀框選」，或在內建範例勾選「重新指定範例中的物品」。目標要在首幀可見。若想用鏡頭，請先擷取參考畫面。
2. 確認本機 Ollama 已啟動並已安裝 gemma4:latest。按「用 Gemma 4 在畫面找物品」時，程式會將描述與一張縮小的參考圖送至本機 http://127.0.0.1:11434/api/chat。此步驟和側欄選擇問答技能的 AI 開關各自獨立。只有按此按鈕才會送出參考圖，最久等待約 120 秒。
3. 從模型建議中選擇目標，核對物品名稱及黃色框，拖曳滑桿修正後再開始分析。若沒有 Ollama、模型找不到物品或框的位置不對，可直接手動框選。分析期間仍用 OpenCV 樣板比對，不會把整段影片送至模型。影像有遮擋、旋轉、相似物品或明顯的光照變化時，請人工核對結果。

### 攝影機

1. 側欄選「攝影機」，內建鏡頭先選 0，USB 鏡頭可試 1 或 2。若無法讀取，請關閉占用鏡頭的程式並確認 Windows 相機隱私權允許桌面應用程式。無設備可勾選「以 CAVIAR 模擬鏡頭」。
2. 按「擷取攝影機畫面」只拍攝一張參考圖。輸入物品名稱、確認框選位置，按「開始監控」才會持續擷取畫面。只拍攝有權使用的範圍，避免攝入旁人。
3. 按「停止監控」或等待時限，自動存入同一套 SQLite 及 evidence 目錄，並開啟已存紀錄。不錄音、不保留整段影像。影像欄位 video_sha256 為空值。位置依左、中、右三區呈現，時間自監控起點計算。即時模式採取樣分析，時間可能與逐幀影片分析略有差異。
4. 請讓網頁保持開啟，切換或關閉前先停止以便存檔。若分頁停止更新超過 5 秒，讀取迴圈會嘗試釋放鏡頭，硬體阻塞可能延後關閉。直接關頁可能無法完成存檔。

## 2　第一次展示

建議保留相似度 0.90、持續 2 秒未偵測才提醒。下表為程式對測試片段的實際輸出，單位為秒。

| 片段 | 水平範圍 | 垂直範圍 | 最後偵測 | 開始未偵測 | 發出提醒 |
|---|---|---|---:|---:|---:|
| CAVIAR_Pickup.mp4 | 260–334 | 75–131 | 9.64 | 9.68 | 11.68 |
| CAVIAR_Chair.mp4 | 198–240 | 193–231 | 15.08 | 15.12 | 17.12 |
| CAVIAR_Box.mp4 | 260–331 | 157–233 | 7.96 | 無 | 無 |

- 第一段先問「包包最後在哪裡？」再按「給我消失前的畫面」。查到的關鍵影格應為 9.64 秒。從下一幀開始未偵測，兩秒後提醒。
- 第二段產生調查報告，核對最近一次未偵測起點、提醒時間及建議回看範圍。再回「已存紀錄」切換第一段，確認資料彼此獨立。
- 第三段查詢消失前影格，應提示未觸發提醒。產生報告時會顯示整段最後一次偵測的畫面。
- 如果更改等待秒數或相似度，會重新分析。這三段為事先框選的功能測試，無法用來推估泛化準確率。遮擋與外觀變化也可能使匹配失敗，請勿據此判定失竊或辨識拿取者。

## 3　系統分工

| 模組 | 工作 |
|---|---|
| app.py | Streamlit 介面、選片、歷史紀錄、影格顯示與匯出 |
| vision.py | 逐幀分析、首幀灰階樣板匹配、三區定位、連續未偵測提醒 |
| database.py | SQLite 保存摘要、逐幀資料、事件。JPEG 按紀錄編號分開儲存 |
| assistant_tools.py | 讓 Gemma 4 選擇技能及查詢範圍，失敗時以規則選擇 |
| skill_loader.py | 讀取 skills 下三個 SKILL.md 的描述、規則關鍵詞及工具順序，限制可執行的工具 |
| mcp_client.py | 以官方 Python SDK 啟動 stdio 子程序，列出工具並呼叫。只由程式指定本次紀錄編號 |
| mcp_server.py、queries.py | 四個唯讀工具。search_objects 搜尋跨紀錄摘要，另三個只讀指定紀錄的位置、事件或 JPEG |
| reporting.py | 用查得的數據套用固定格式，產生可核對的調查報告 |

### 跨紀錄搜尋與三項查詢技能

上方「搜尋已存紀錄」呼叫第四個 MCP 工具 search_objects。使用者選定一筆候選紀錄後，縮圖預覽從本機直接讀取，開啟紀錄時才由原有技能查詢該紀錄。finddesk_query.py 處理標籤比對與本機視覺請求，ui_search.py 顯示候選和框選介面。ui_camera.py 與 finddesk_live.py 負責鏡頭生命週期。

| 技能資料夾 | 例句 | MCP 呼叫 |
|---|---|---|
| object-location | 我的包包最後出現在哪裡？ | get_last_seen |
| event-retrieval | 列出移動紀錄並給我消失前的畫面 | get_object_history，要求畫面時加上 get_last_image |
| investigation-report | 幫我整理成調查報告 | get_object_history、get_last_seen、get_last_image |

每個 SKILL.md 的描述及說明會提供給 Gemma，metadata.tools 指定流程，metadata.keywords 用於規則模式。技能檔只提供設定，新增任意 Markdown 檔不會自動執行程式。模型選技能後，由 Python 依流程透過 MCP 查詢。whole_video 取全片最後一次偵測，before_alert 取最近一次提醒前的最後匹配。調查報告區分兩者。

### 怎麼確認使用了哪些功能

- 「Ollama · gemma4:latest」表示這次由本機模型選擇技能。問題、目標名稱及技能定義送至本機 Ollama，這項文字技能選擇不會送圖。只有另按「用 Gemma 4 在畫面找物品」才會送出一張參考圖。
- 「規則查詢」表示模型未啟用或未完成有效呼叫。即使沒有模型，技能仍透過 MCP 查詢。
- 「MCP · stdio」表示工具確實由 MCP 子程序完成。若 MCP 失敗，畫面會顯示原因及「直接讀取 SQLite」。展示 MCP 時請確認沒有此警告。
- 如果 MCP 測試失敗，請檢查 mcp_server.py 與 app.py 在同一層，並用專案的 Python 重新安裝 requirements.txt。程式使用官方 mcp 2.4.1，舊版 1.x 的介面不同。
- 「測試 Gemma 工具呼叫」只驗證模型能選取位置技能。實際展示請另按查詢按鈕，檢查畫面下方的工具清單。

## 4　儲存與上傳

本專案供單機個人展示使用，沒有多使用者登入。能開啟同一個服務的人可以看到所有已存紀錄。請限本機操作。

分析後，database/events.db 保存原始檔名、片源雜湊、參數、物品名稱、逐幀偵測結果及事件。evidence/紀錄編號 保存最後影格及每次提醒前的 JPEG。預設保留至手動移除。重複分析相同檔名、內容、參數及結果會使用同一筆紀錄。原始上傳影片不另存進資料庫，重新啟動後可讀取紀錄與影格，重新播放需原始影片。內建影片可直接重播。要備份請先停止服務並一併複製 database 和 evidence 兩個資料夾。分享程式碼時避免附上私人紀錄。

自備影片建議為 100 MB 以內、固定鏡頭與幀率的 H.264 MP4。選「上傳影片」後框選第一幀就可見的物品，按「開始分析影片」。YOLO 水瓶為選配，另需 ultralytics 與 yolov8n.pt，首次可能需下載。預設測試完全不需 YOLO 或 GPU。

## 5　測試

在專案資料夾執行以下指令。影像及 UI 測試使用隔離的暫存資料庫。check.py 更新 check_results.csv。

```powershell
.\.venv\Scripts\python.exe check.py
.\.venv\Scripts\python.exe check_gemma.py
.\.venv\Scripts\python.exe check_ui.py
.\.venv\Scripts\python.exe check_search.py
.\.venv\Scripts\python.exe -m unittest -v test_query
```

check.py 使用三段實拍影片與真實 MCP 子程序，驗證 SQLite、時間、影格、報告、匯出與故障回退。check_gemma.py 模擬 Ollama 的回覆。check_ui.py 測試 Streamlit 操作與真實 MCP，模型部分亦採模擬。實機驗證請在啟用 Ollama 的 Windows 電腦執行第一節的連線測試。

check_search.py 使用真實 stdio MCP 與隔離資料庫，測試跨紀錄搜尋、顏色不相符、同名多筆、影片上傳、模擬 Gemma 候選框、模擬鏡頭停止和儲存、MCP 中斷回退。test_query.py 測試別稱、候選座標、模型介面及模擬鏡頭釋放。實體 Windows 攝影機與使用者的 Ollama 模型仍需在本機確認。

## 6　影片來源與授權

來源為 [EC Funded CAVIAR project/IST 2001 37540](https://homepages.inf.ed.ac.uk/rbf/CAVIAR/)，由 [CAVIAR Test Case Scenarios](https://homepages.inf.ed.ac.uk/rbf/CAVIARDATA1/) 公開提供。原頁標示 CC BY-SA。三段剪輯檔採用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。發表時請保留出處、授權與剪輯說明。此影像授權說明僅適用於影片。

| 檔名 | 原始錄影 | 原片時間區間（秒） | 裁切左上角（x, y） |
|---|---|---|---|
| CAVIAR_Pickup.mp4 | LeftBag_PickedUp.mpg | 30–50 | 120, 0 |
| CAVIAR_Chair.mp4 | LeftBag_AtChair.mpg | 21–43 | 0, 52 |
| CAVIAR_Box.mp4 | LeftBox.mpg | 26–34 | 48, 96 |

每段均從原始畫面取 192 × 144 像素區域，放大到 576 × 432，轉為每秒 25 幀的 H.264 MP4，無音軌。原始網址及處理方式也寫在 MP4 中。框選範圍由本專案設定，表中秒數來自程式輸出。


## 技術參考

[官方 MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) · [Ollama 工具呼叫](https://docs.ollama.com/capabilities/tool-calling) · [Gemma 4](https://ollama.com/library/gemma4:latest) · [OpenCV 樣板比對](https://docs.opencv.org/4.x/d4/dc6/tutorial_py_template_matching.html)
