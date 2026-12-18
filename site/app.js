"use strict";

const $ = id => document.getElementById(id);
const format = n => n.toLocaleString("zh-TW", { maximumFractionDigits: 2 });
const date = s => new Date(s).toLocaleString("zh-TW", {
  timeZone: "Asia/Taipei", month: "numeric", day: "numeric", year: "numeric",
  hour: "2-digit", minute: "2-digit", hour12: false
});
function el(tag, text = "", cls = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  return node;
}
function link(offer, label) {
  const a = el("a", label + " ↗");
  if (offer.url.startsWith("https://")) a.href = offer.url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

let data, matches, map, layer, shown;
let market = false;
const scope = $("scope").textContent;
const pageSize = 20;

function areaDetail(offer) {
  const box = el("div", "", "detail");
  const header = el("div", "", "row");
  header.append(link(offer, offer.source),
    el("span", `刊登 ${format(offer.area)} 坪${offer.stale ? "（舊資料）" : ""}`));
  box.append(header);
  const parts = offer.areaDetails;
  if (!parts) {
    box.append(el("p", "尚未取得坪數明細"));
    return box;
  }
  const list = el("dl", "", "measurements");
  const floor = /^(B?\d+)(?:\/\d+)?$/.exec(offer.floor)?.[1];
  for (const [name, value] of Object.entries(parts)) {
    let label = name, cls = "";
    if (name === "建物面積") cls = "total";
    if (name === "主建物" && floor) label = `主建物（${floor}樓）`;
    if (name === "主+陽") label = "主建物＋陽台";
    if (name === "附屬建物") label = "附屬建物（小計）";
    if (parts["附屬建物"] && ["陽台", "露台", "平台", "雨遮", "花台", "其他"].includes(name)) cls = "part";
    if (["頂樓增建", "增建", "加蓋"].includes(name)) cls = "addition";
    list.append(el("dt", label, cls), el("dd", value === null ? "未提供坪數" : `${value.toFixed(2)} 坪`, cls));
  }
  box.append(list);
  if (offer.detailsAt) box.append(el("p", `明細取得 ${date(offer.detailsAt)}`));
  return box;
}

function areas(offers) {
  if (!offers.some(r => r.areaDetails)) return el("p", "尚未取得坪數明細", "no-areas");
  const box = el("details", "", "areas");
  const heading = el("summary", "坪數明細");
  const parts = offers[0].areaDetails;
  const preview = ["主建物", "主+陽", "公設"].filter(k => parts?.[k])
    .map(k => `${k} ${format(parts[k])} 坪`);
  if (parts?.["建物面積"] && Object.keys(parts).length === 1) preview.push("僅有建物總坪數");
  if (preview.length) heading.append(el("span", preview.join(" · ")));
  box.append(heading, ...offers.map(areaDetail),
    el("p", "明細可能重疊，不另加總。權狀面積請以謄本為準。"));
  return box;
}

function detail(offer) {
  const box = el("div", "", "detail");
  const header = el("div", "", "row");
  header.append(link(offer, offer.source), el("span", `最後觀測 ${date(offer.seen)}`));
  box.append(header);
  if (offer.stale) box.append(el("span", "本次未取得，顯示舊資料", "tag warn"));
  const max = Math.max(...offer.changes.map(([, price]) => price));
  for (const [stamp, price] of offer.changes) {
    const row = el("div");
    const bar = el("span", "", "bar");
    bar.style.width = `${price / max * 27}%`;
    row.append(bar, `${date(stamp)}　${format(price)} 萬`);
    box.append(row);
  }
  if (offer.changes.length === 1) box.append(el("p", "僅觀測到一個開價"));
  return box;
}

function card(home) {
  const r = home.offers[0];
  const node = el("article");
  const header = el("div", "", "row");
  header.append(el("h3", r.address), el("span", `${format(r.price)} 萬`, "price"));
  const facts = [`刊登 ${format(r.area)} 坪`, `${format(r.unit)} 萬／坪`];
  if (r.rooms !== null) facts.push(`${r.rooms} 房`);
  if (r.floor) facts.push(`${r.floor} 樓`);
  if (r.age !== null) facts.push(`${r.age} 年`);
  const row = el("div", "", "row");
  const tags = el("div", "", "tags");
  const known = name => home.offers.map(o => o[name]).find(v => v != null);
  const kind = known("kind"), lift = known("elevator");
  if (kind) tags.append(el("span", kind, "tag kind"));
  if (lift != null) tags.append(el("span", lift ? "有電梯" : "無電梯", "tag kind"));
  if (known("parking") && kind !== "車位") tags.append(el("span", "含車位", "tag kind"));
  if (r.stale) tags.append(el("span", "舊資料 " + date(r.seen), "tag warn"));
  else if (home.new) tags.append(el("span", "新發現", "tag fresh"));
  if (home.offers.length > 1) tags.append(el("span", `${home.offers.length} 個來源`, "tag"));
  if (r.changes.length > 1) {
    const change = r.price - r.changes.at(-2)[1];
    tags.append(el("span", `${change > 0 ? "漲" : "降"} ${format(Math.abs(change))} 萬`, "tag"));
  }
  row.append(tags, link(r, r.source));
  const history = el("details");
  history.append(el("summary", "價格歷史與來源"), ...home.offers.map(detail));
  node.append(header, el("div", facts.join("　·　"), "meta"), row, areas(home.offers), history);
  return node;
}

function drawMap() {
  if (market || $("geo").hidden) return;
  if (!window.L) {
    $("map").hidden = true;
    $("mapNote").textContent = "地圖元件載入失敗，仍可使用物件清單。";
    return;
  }
  if (!map) {
    map = L.map("map", { scrollWheelZoom: false }).setView([25.04, 121.52], 11);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
    }).on("tileerror", () => { $("mapNote").textContent = "部分圖磚載入失敗，位置僅供參考。"; }).addTo(map);
    layer = L.featureGroup().addTo(map);
  }
  map.invalidateSize();
  layer.clearLayers();
  const points = new Map();
  let count = 0;
  for (const { offers } of matches) {
    const r = offers.find(x => x.lat && x.lon);
    if (!r) continue;
    const id = `${r.lat},${r.lon}`;
    if (!points.has(id)) {
      const popup = el("div");
      points.set(id, popup);
      L.circleMarker([r.lat, r.lon], {
        radius: 7, weight: 2, color: "white", fillColor: r.stale ? "#ad621b" : "#116452", fillOpacity: 0.88
      }).bindPopup(popup).addTo(layer);
    }
    points.get(id).append(link(r, `${r.address} · ${format(r.price)} 萬${r.stale ? "（舊）" : ""}`));
    count++;
  }
  if (count) map.fitBounds(layer.getBounds(), { padding: [24, 24], maxZoom: 15 });
  $("mapNote").textContent = `${count} 組有座標 · 位置為概略值，不代表門牌。點選標記看原站。`;
}

function more() {
  const next = matches.slice(shown, shown + pageSize);
  $("cards").append(...next.map(card));
  shown += next.length;
  $("more").hidden = shown >= matches.length;
}

function chosenDistricts() {
  return new Set(Array.from(document.querySelectorAll("#districtList input:checked"), i => i.value));
}

function summarizeDistricts() {
  const names = Array.from(chosenDistricts(), v => v.split("|")[1]);
  $("districtSummary").textContent = !names.length ? "全部區域" :
    names.length <= 2 ? names.join("、") : `${names.slice(0, 2).join("、")} 等 ${names.length} 區`;
}

function inArea(r, chosen = chosenDistricts()) {
  return (!$("city").value || r.city === $("city").value) &&
    (!chosen.size || chosen.has(`${r.city}|${r.district}`));
}

function render() {
  if (!data) return;
  summarizeDistricts();
  const chosen = chosenDistricts();
  if (market) {
    const sales = data.sales.filter(r => inArea(r, chosen));
    $("salesNote").textContent = data.salesDate
      ? `最近取得 ${date(data.salesDate)} · ${sales.reduce((n, r) => n + r.count, 0)} 筆成交`
      : "未取得成交資料，請查看資料來源。";
    if (data.salesDate && data.salesDate !== data.updated) $("salesNote").textContent += "（本次更新失敗，顯示舊資料）";
    $("sales").replaceChildren(...sales.map(r => {
      const tr = el("tr");
      tr.append(...[r.city, r.district, format(r.count), format(r.unit)].map(value => el("td", value)));
      return tr;
    }));
    return;
  }
  const rooms = Number($("rooms").value);
  const lift = $("elevator").value;
  const sort = $("sort").value;
  const minPrice = Number($("minPrice").value), maxPrice = Number($("maxPrice").value || Infinity);
  const minArea = Number($("minArea").value), maxArea = Number($("maxArea").value || Infinity);
  matches = [];
  let unknown = 0;
  for (const home of data.homes) {
    const fit = home.offers.filter(r => inArea(r, chosen) && r.price >= minPrice && r.price <= maxPrice &&
      r.area >= minArea && r.area <= maxArea && (!rooms || (rooms === 4 ? r.rooms >= 4 : r.rooms === rooms)));
    const offers = lift ? fit.filter(r => r.elevator === (lift === "yes")) : fit;
    if (offers.length) matches.push({ ...home, offers });
    else if (fit.some(r => r.elevator == null)) unknown++;
  }
  matches.sort((a, b) => {
    const x = a.offers[0], y = b.offers[0];
    if (!!x.stale !== !!y.stale) return x.stale ? 1 : -1;
    if (sort === "new") return Number(b.new) - Number(a.new);
    return sort === "area" ? y.area - x.area : x[sort] - y[sort];
  });
  const cached = matches.filter(h => h.offers[0].stale).length;
  $("count").textContent = `${matches.length} 組物件${cached ? `（含 ${cached} 組舊資料）` : ""}` +
    (unknown ? ` · 另有 ${unknown} 組未標示電梯` : "");
  $("cards").replaceChildren();
  if (!matches.length) {
    const message = minPrice > maxPrice || minArea > maxArea ? "範圍下限不能高於上限。" :
      data.homes.length ? "沒有符合條件的物件，請調整篩選。" : "沒有可用的待售資料，請查看資料來源。";
    $("cards").append(el("p", message));
  }
  shown = 0;
  more();
  drawMap();
}

function districts() {
  const rows = market ? data.sales : data.homes.flatMap(h => h.offers);
  const chosen = chosenDistricts();
  const groups = new Map();
  for (const r of rows) {
    if ($("city").value && r.city !== $("city").value) continue;
    if (!groups.has(r.city)) groups.set(r.city, new Set());
    groups.get(r.city).add(r.district);
  }
  const boxes = ["臺北市", "新北市"].filter(city => groups.has(city)).map(city => {
    const box = el("fieldset");
    box.append(el("legend", city));
    for (const name of Array.from(groups.get(city)).sort((a, b) => a.localeCompare(b, "zh-TW"))) {
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = `${city}|${name}`;
      input.checked = chosen.has(input.value);
      const label = el("label");
      label.append(input, name);
      box.append(label);
    }
    return box;
  });
  $("districtList").replaceChildren(...boxes);
  summarizeDistricts();
}

function switchView(sold) {
  market = sold;
  $("list").setAttribute("aria-pressed", !sold);
  $("sold").setAttribute("aria-pressed", sold);
  $("market").hidden = !sold;
  $("offers").hidden = sold;
  document.querySelectorAll(".range,.offerOnly").forEach(node => { node.hidden = sold; });
  $("title").textContent = sold ? "雙北成交行情" : "在雙北，找個家";
  $("scope").textContent = sold ? "內政部當期公布的房地買賣，按行政區計算有效成交單價中位數，非待售開價。" : scope;
  districts();
  render();
}

function toggleMap(visible) {
  $("geo").hidden = !visible;
  $("toggle").setAttribute("aria-pressed", visible);
  $("layout").classList.toggle("wide", !visible);
  drawMap();
}

async function init() {
  const response = await fetch("data.json", { cache: "no-cache" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  data = await response.json();
  $("stamp").textContent = "更新 " + date(data.updated);
  const labels = { ok: "已更新", partial: "部分取得", restricted: "待授權", error: "未取得" };
  const available = new Set();
  for (const s of data.statuses) {
    const item = el("section");
    const head = el("div", "", "row");
    head.append(el("strong", `${s.name} ${s.city || ""}`), el("span", labels[s.state], s.state === "ok" ? "tag" : "tag warn"));
    const parts = [s.note, `${s.count} 筆`];
    if (s.pages) parts.push(`${s.pages} 頁`);
    if (s.cached) parts.push(`保留 ${s.cached} 筆舊資料`);
    if (s.skipped) parts.push(`略過 ${s.skipped} 筆欄位不全`);
    item.append(head, el("p", parts.join(" · ")));
    $("reports").append(item);
    if (s.city && s.count) available.add(s.name);
  }
  $("statusButton").disabled = false;
  $("statusButton").textContent = `資料來源 · ${available.size}/8 售屋網有更新 ↗`;
  $("statusButton").onclick = () => $("status").showModal();
  $("list").onclick = () => switchView(false);
  $("sold").onclick = () => switchView(true);
  $("filters").onsubmit = event => event.preventDefault();
  $("filters").oninput = event => {
    if (event.target.id === "city") districts();
    render();
  };
  $("filters").onreset = () => requestAnimationFrame(() => { districts(); render(); });
  $("sort").onchange = render;
  $("more").onclick = more;
  $("toggle").onclick = () => toggleMap($("geo").hidden);
  $("clearDistricts").onclick = () => {
    document.querySelectorAll("#districtList input").forEach(input => { input.checked = false; });
    render();
  };
  document.addEventListener("click", event => {
    if (!$("districtPicker").contains(event.target)) $("districtPicker").open = false;
  });
  $("districtPicker").addEventListener("keydown", event => {
    if (event.key === "Escape" && $("districtPicker").open) {
      $("districtPicker").open = false;
      $("districtSummary").focus();
    }
  });
  districts();
  $("geo").hidden = true;
  render();
  toggleMap(innerWidth > 740);
}

init().catch(error => {
  $("stamp").textContent = "載入失敗";
  $("error").hidden = false;
  $("error").textContent = `無法載入資料（${error.message}）。請確認已完成更新，並使用 HTTP 開啟本站。`;
});
