# 巷見 · 雙北找屋

[開啟網站](https://zero0415.github.io/house_crawler/) · [查看更新紀錄](https://github.com/zero0415/house_crawler/actions/workflows/update.yml)

Python 定時讀取雙北公開列表，將物件及開價歷史整理成 JSON，GitHub Pages 在瀏覽器內篩選。沒有常駐 API、登入或訪客訂閱。按縣市、可複選的行政區（例如只勾中正區與大安區）、總價（萬元）、刊登面積（坪）、房數及有無電梯找屋；卡片標示公寓、華廈、電梯大樓、透天等類型及「含車位」。展開「坪數明細」看各站的建物面積、主建物、陽台、露台、公設、車位及增建等項目，點「價格歷史與來源」查看各站開價與原始連結。「實價登錄」另列成交行情，兩者不混算。

## 覆蓋範圍與限制

每站每市每次最多前三頁列表，**不是全站庫存**。住商與好房網另查這些物件的公開詳情頁。本站只整理數值、概略街道、來源識別碼與原站連結，不收錄廣告標題、文案、照片、門牌、仲介或屋主聯絡資訊。未取得再利用許可的受限來源不會自動抓取。請遵守來源條款與適用法規，公開可讀不等同取得轉載授權。

| 來源 | 本機觀察 | GitHub Actions |
| --- | --- | --- |
| [好房網](https://buy.housefun.com.tw/) | 按上架排序，臺北 89、新北 89 筆 | 未回傳公開列表連結，保留本機取得的 178 筆並顯示舊資料 |
| [住商不動產](https://www.hbhousing.com.tw/) | 按原站排序，排除明列土地與車位，臺北 25、新北 14 筆 | 雙北各 3 頁，臺北 26、新北 14 筆 |
| [樂屋網](https://www.rakuya.com.tw/) | HTTP 403，停止請求 | 取得雙北城市頁，但未辨識到符合解析條件的結構化售屋資料；也曾回覆 HTTP 403 |
| [591 售屋](https://help.591.com.tw/content/74/184/tw/服務條款.html) | 條款要求事先取得自動抓取授權 | 停用，未發請求 |
| [信義房屋](https://www.sinyi.com.tw/tos) | 限制未授權展示資料 | 停用，未發請求 |
| [永慶房屋](https://www.yungching.com.tw/knowhow/2347) | 禁止未經書面同意轉貼節錄 | 停用，未發請求 |
| [台灣房屋](https://www.twhg.com.tw/policies) | 禁止轉載；新北列表曾回覆 Request Rejected | 停用，未發請求 |
| [有巢氏房屋](https://buy.u-trust.com.tw/statement/copy_right) | 須取得書面同意，舊站搜尋曾回覆 500 | 停用，未發請求 |
| [內政部實價登錄](https://plvr.land.moi.gov.tw/DownloadOpenData) | 當期共 1,185 筆有效房地交易 | 成功，1,185 筆有效房地交易 |

[2026-12-19 04:32 臺灣時間的 Actions 紀錄](https://github.com/zero0415/house_crawler/actions/runs/50382536823)：218 組待售樣本中，40 組為當輪取得、178 組為先前本機資料。「1/8 售屋網有更新」指 1 站取得有效列表，另有 2 站未取得、5 站待授權而未請求。實價登錄另計。更新時間指本輪開始時間，不代表每一筆都已更新。

另在本機按該批物件的原站 ID 補查詳情：204 組有坪數細項（住商 40、好房網 164），7 組僅有建物總坪數，6 組詳情頁回覆 HTTP 404，1 組只列土地坪數。203 組有類型標示；186 組可判斷電梯（有 123、無 63），其餘未知；79 組原站明示含車位。補查不會把舊開價標成最新。

表內為單次觀察，不保證將來的可用性。列表可能含非住宅、車位或廣告，缺欄位及估算單價請回原站核對。海外 runner 與本機結果可能不同。「資料來源」顯示最近一輪每市有效筆數、略過筆數、實際頁數、受限原因及保留筆數。遇 403、429 或驗證頁不繼續試探；遵守 robots.txt，請求至少間隔 2 秒，連線失敗或部分 5xx 最多重試一次。單站失敗不阻擋其他站。無任何新鮮待售資料時仍更新狀態頁，但工作流程標為失敗。

## 本機執行（Windows PowerShell）

使用 Python 3.13 或 3.14。從已部署的版本開始可直接執行最後一行預覽。要保留工作樹原始快照，先以 `--root .probe` 試跑；正式更新請勿誤推本機資料覆蓋排程。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -X utf8 -m unittest discover -s tests
.\.venv\Scripts\python -X utf8 -m crawler --sqlite
.\.venv\Scripts\python -m http.server 8000 --bind 127.0.0.1 --directory site
```

開啟 <http://127.0.0.1:8000/>，不要直接雙擊 HTML。`--sqlite` 將歷史匯入本機 `houses.sqlite`，包含 `listings`（各站最後紀錄）及 `prices`（每次觀測），不提交資料庫。省略此參數仍會保存 JSON。`python -m crawler` 不發通知；若要測試真實發送，先在環境變數設定收件資訊，再執行 `python -m crawler.notify`，重複執行會重送這份快照的摘要。

## 排程、部署及通知

1. GitHub Pages 的 **Settings → Pages → Source** 選擇 **GitHub Actions**。允許工作流程寫入預設分支的資料檔。`.github/workflows/update.yml` 每週一次，排定於臺灣時間每週一 08:23（UTC 週一 00:23，GitHub 可能延遲）。要立即爬取，點網站的「[手動更新 ↗](https://github.com/zero0415/house_crawler/actions/workflows/update.yml)」，登入有倉庫寫入權限的 GitHub 帳號，在 **Run workflow** 選擇 `master` 並確認執行。按鈕僅開啟 GitHub，不含權杖；發布完成後重新整理網站即可看到新資料。
2. 每次先測試、抓取，將 `data/history.json` 與 `site/data.json` 一起提交，再部署 `site`。兩個 JSON 及 Git 歷史均公開，不得放機密。不要單獨刪除其中一個；本機開發先同步遠端更新。清空兩份檔案會失去通知基準。Actions 於公開倉庫長期沒有活動時可能停排，請定期查看執行紀錄。
3. 在 **Settings → Secrets and variables → Actions → Secrets** 選填下表。`.env.example` 僅是變數清單，不會自動讀取 `.env`。未設定的管道不傳送，部分設定或傳送失敗會標記失敗，不影響另一管道和已有的網站產物。

| 管道 | Secrets |
| --- | --- |
| LINE Messaging API | `LINE_CHANNEL_ACCESS_TOKEN`（官方帳號 Messaging API channel access token）、`LINE_TO`（可接收此官方帳號推播的使用者或群組 ID） |
| Email | `SMTP_HOST`、`SMTP_PORT`（預設 465，使用隱式 TLS）、`SMTP_USER`（寄件地址）、`SMTP_PASSWORD`（建議應用程式密碼）、`EMAIL_TO` |

僅通知管理者指定的收件人。每個來源／縣市首次取得資料時建立基準；之後只發現先前未見的去重群組才推播，最多列出 15 組及網站連結。這是「本站新發現」，不保證為原站新刊登。單純降價、回到前三頁或新來源重複刊登不重發。通知在持久化後執行，不自動補寄。

**僅在已取得相應自動存取及公開使用授權後**，才可將授權涵蓋的模組名稱加入 Actions **Variables** 的 `LICENSED_SOURCES`（以逗號分隔：`sale591`、`sinyi`、`yungching`、`twhg`、`utrust`）。這些模組未在預設排程驗證，需按授權範圍複核網址、分頁和欄位，不會繞過登入或驗證。591 需要 Playwright，Actions 按需安裝瀏覽器；本機執行 `.\.venv\Scripts\python -m playwright install chromium` 或設定 `$env:BROWSER_CHANNEL='msedge'`。

## 資料口徑

- 篩選、排序、單價和去重使用原站列表的刊登坪數（`area`）。各來源的 `areaDetails` 分開保存，詳情頁的「建物面積」可能與刊登坪數不同，兩者均保留，不視為權狀證明。主＋陽已包含陽台，附屬建物是小計，車位也可能與地下室重疊；不加總、不用差額推算公設，也不把增建加進權狀面積。只有加蓋格局而無坪數時標示「未提供坪數」，其餘未揭露項目省略。
- 明細取得時間（`detailsAt`）與列表開價時間（`seen`）分開。相同來源和物件 ID、地址、樓層、刊登坪數、類型及列表細項相符時，當天（UTC）重用詳情；之後若詳情頁失敗，保留相符的舊詳情及其時間或僅顯示列表欄位。排程不重查未取得列表的舊物件；單獨補查詳情也不代表開價已更新或物件仍在售。
- 類型（`kind`）只採原站標示，正規化為公寓、華廈、電梯大樓、透天、別墅、套房、店面、辦公、廠房、廠辦或車位，其他字樣不顯示。電梯（`elevator`）優先採原站明示：住商詳情的電梯欄、好房網基本資訊的「N部電梯」；原站未明示時，依建物型態定義推定公寓無電梯、華廈與電梯大樓有電梯，透天、店面、套房等則為未知。篩選「有電梯／無電梯」不含未知的物件，清單會列出另有幾組未標示。「含車位」只在原站明示車位（住商詳情的車位欄、好房網的車位數或車位資訊）時顯示；社區抽籤車位不算。
- 同站原始 ID 延續價格歷史。跨站比對正規化後的同街道、樓層、面積差不超過 0.15 坪、價差不超過較低總價的 3%、已知格局不衝突，並核對概略座標；沒有座標時要求房數、面積相同。多個候選或缺街道／樓層不合併。這是估算，仍可能誤合或漏合。各站變價分開保留，單價為總價除以坪數，未扣車位。
- 列表正常更新時只展示當次樣本，未再出現不推斷為下架，歷史仍在。失敗或部分抓取則保留該市該站的舊資料、標出觀測時間，不偽造價格點。地圖採 Leaflet 與 [OpenStreetMap](https://www.openstreetmap.org/copyright)，只顯示有座標的物件，經緯度四捨五入至小數第三位。
- 成交統計來自內政部當期 `lvr_landcsv.zip` 雙北買賣檔（`a_lvr_land_a.csv`、`f_lvr_land_a.csv`），只計交易標的為房地且單價為正的案件。以官方元／平方公尺除以 0.3025、再除以 10,000，按行政區取中位數。公布期不等於成交月份，含不同用途與特殊交易，非估價。資料來源：內政部不動產成交案件實際資訊資料供應系統，依[政府資料開放授權條款 1.0](https://data.gov.tw/license)整理。
