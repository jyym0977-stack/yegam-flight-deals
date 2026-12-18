"use strict";

const CAPITAL = new Set(["ICN", "GMP"]);
const PAGE_SIZE = 60;
const AIRPORT_ORDER = ["PUS", "CJJ", "TAE", "CJU"];
const AIRPORT_LABEL = { PUS: "부산 출발", CJJ: "청주 출발", TAE: "대구 출발", CJU: "제주 출발" };
const FLAG_LABEL = { new: ["신규", ""], priceDrop: ["가격 하락", "hot"], closingSoon: ["마감 임박", "hot"] };

let data = { deals: [], promos: [], sources: {}, generatedAt: null };
let activeTab = "capital";
let activeRegion = "";
let shown = PAGE_SIZE;

const $ = (id) => document.getElementById(id);
const won = (n) => n.toLocaleString("ko-KR") + "원";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

function formatDateTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleString("ko-KR", {
    month: "long", day: "numeric", hour: "numeric", minute: "2-digit", hour12: true,
  });
}

function currentFilters() {
  return {
    query: $("searchInput").value.trim(),
    region: activeRegion,
    maxPrice: Number($("priceSelect").value) || Infinity,
    sort: $("sortSelect").value,
    solo: $("soloCheck").checked,
  };
}

function filteredDeals() {
  const f = currentFilters();
  const seen = new Set();
  let list = data.deals.filter((d) => {
    const key = [d.source, d.departureCode, d.arrivalCode, d.departDate, d.returnDate, d.price].join("|");
    if (seen.has(key)) return false;
    seen.add(key);
    const isCapital = CAPITAL.has(d.departureCode);
    if (activeTab === "capital" ? !isCapital : isCapital) return false;
    if (f.region && d.region !== f.region) return false;
    if (d.price > f.maxPrice) return false;
    if (f.solo && (d.minPax || 1) > 1) return false;
    if (f.query) {
      const hay = `${d.arrivalName} ${d.arrivalCode} ${d.countryName || ""} ${d.airline} ${d.departureName}`;
      if (!hay.includes(f.query)) return false;
    }
    return true;
  });
  if (f.sort === "date") {
    list.sort((a, b) => (a.departDate || "9999").localeCompare(b.departDate || "9999") || a.price - b.price);
  } else if (f.sort === "discount") {
    list.sort((a, b) => (b.discountRate || 0) - (a.discountRate || 0) || a.price - b.price);
  } else {
    list.sort((a, b) => a.price - b.price);
  }
  return list;
}

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];
function withWeekday(label) {
  return String(label || "").replace(/(\d{4})-(\d{2})-(\d{2})/g, (m, y, mo, da) => {
    const day = new Date(Date.UTC(+y, +mo - 1, +da)).getUTCDay();
    return `${m}(${WEEKDAYS[day]})`;
  });
}

function dealCard(d) {
  const badges = (d.flags || [])
    .filter((flag) => FLAG_LABEL[flag])
    .map((flag) => `<span class="badge ${FLAG_LABEL[flag][1]}">${FLAG_LABEL[flag][0]}</span>`)
    .join("");
  const extra = [];
  if ((d.minPax || 1) > 1) extra.push(`<span class="badge plain">${d.minPax}명 이상 예약</span>`);
  if (d.seatsLeft != null && d.seatsLeft <= 5) extra.push(`<span class="badge plain">잔여 ${d.seatsLeft}석</span>`);
  if (d.discountRate) extra.push(`<span class="badge plain">${d.discountRate}% 할인</span>`);
  const trip = d.tripDays ? ` · ${d.tripDays}일 일정` : "";
  const prev = d.prevPrice ? `<div class="prev-price">${won(d.prevPrice)}</div>` : "";
  return `<article class="card">
    <div class="badges">${badges}${extra.join("")}</div>
    <div class="route">${esc(d.departureName)}<span class="arrow">→</span>${esc(d.arrivalName)}</div>
    <div class="meta">${esc(d.airline)}${trip}<br>${esc(withWeekday(d.dateLabel))}</div>
    <div class="price-row">
      <div>${prev}<div class="price">${won(d.price)}<small>${esc(d.priceNote)}</small></div></div>
      <a class="book" href="${esc(d.url)}" target="_blank" rel="noopener">예약하기</a>
    </div>
  </article>`;
}

function renderPromos() {
  const today = new Date().toISOString().slice(0, 10);
  const promos = data.promos
    .filter((p) => !p.validUntil || p.validUntil >= today)
    .sort((a, b) => (a.validUntil || "9999").localeCompare(b.validUntil || "9999"));
  const show = promos.length > 0;
  $("promoSection").hidden = !show;
  if (!show) return;
  $("promoGrid").innerHTML = promos.map((p) => `<article class="card promo-card">
    <div class="badges"><span class="badge">할인 쿠폰</span>${p.sourceLabel ? `<span class="badge plain">${esc(p.sourceLabel)}</span>` : ""}</div>
    <div class="route">${esc(p.title)}</div>
    ${p.benefit ? `<div class="promo-benefit">${esc(p.benefit)}</div>` : ""}
    <div class="meta">${esc(p.period)}${p.travelPeriod ? `<br>${esc(p.travelPeriod)}` : ""}</div>
    <div class="price-row">
      <div class="meta">결제할 때 쿠폰 적용</div>
      <a class="book" href="${esc(p.url)}" target="_blank" rel="noopener">자세히 보기</a>
    </div>
  </article>`).join("");
}

function render() {
  renderPromos();
  const list = filteredDeals();
  const visible = list.slice(0, shown);
  $("resultCount").textContent = list.length
    ? `특가 ${list.length.toLocaleString("ko-KR")}건 중 ${visible.length.toLocaleString("ko-KR")}건 표시 중`
    : "";
  $("emptyMessage").hidden = list.length > 0;
  $("moreButton").hidden = shown >= list.length;

  if (activeTab === "capital") {
    $("dealList").innerHTML =
      `<div class="section-head"><h2>인천·김포 출발 특가</h2><p>가격이 낮은 순서로 먼저 보여드려요.</p></div>` +
      `<div class="deal-grid">${visible.map(dealCard).join("")}</div>`;
  } else {
    const groups = new Map();
    for (const d of visible) {
      if (!groups.has(d.departureCode)) groups.set(d.departureCode, []);
      groups.get(d.departureCode).push(d);
    }
    const codes = [...groups.keys()].sort((a, b) => {
      const ia = AIRPORT_ORDER.indexOf(a), ib = AIRPORT_ORDER.indexOf(b);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    });
    $("dealList").innerHTML = codes.map((code) => {
      const items = groups.get(code);
      const label = AIRPORT_LABEL[code] || `${items[0].departureName} 출발`;
      const total = list.filter((d) => d.departureCode === code).length;
      return `<div class="airport-head"><h2>${esc(label)}</h2><span>${total.toLocaleString("ko-KR")}건</span></div>` +
        `<div class="deal-grid">${items.map(dealCard).join("")}</div>`;
    }).join("");
  }
}

function resetAndRender() {
  shown = PAGE_SIZE;
  render();
}

async function init() {
  try {
    const res = await fetch("data.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    data = await res.json();
  } catch (e) {
    $("heroMeta").textContent = "데이터를 불러오지 못했어요. 잠시 후 다시 열어주세요.";
    return;
  }

  const capitalCount = data.deals.filter((d) => CAPITAL.has(d.departureCode)).length;
  const localCount = data.deals.length - capitalCount;
  $("tabCapital").textContent = `인천·김포 출발 (${capitalCount.toLocaleString("ko-KR")})`;
  $("tabLocal").textContent = `지방 출발 (${localCount.toLocaleString("ko-KR")})`;
  $("heroMeta").innerHTML =
    `<span>지금 열려 있는 특가 ${data.deals.length.toLocaleString("ko-KR")}건</span><span class="meta-sep"> · </span><span>마지막 확인 ${formatDateTime(data.generatedAt)}</span>`;
  $("footerMeta").textContent =
    `마지막 확인 ${formatDateTime(data.generatedAt)} · 몇 시간마다 자동으로 새로 확인해요.`;

  const REGION_CHIPS = [
    ["", "전체"],
    ["동남아", "동남아"],
    ["일본", "일본"],
    ["중국·대만·홍콩", "중국"],
    ["괌·사이판·남태평양", "남태평양"],
    ["유럽", "유럽"],
    ["미주", "미주"],
    ["오세아니아", "오세아니아"],
    ["기타", "기타"],
  ];
  const presentRegions = new Set(data.deals.map((d) => d.region).filter(Boolean));
  for (const [value, label] of REGION_CHIPS) {
    if (value && !presentRegions.has(value)) continue;
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "region-chip" + (value === activeRegion ? " is-active" : "");
    chip.textContent = label;
    chip.addEventListener("click", () => {
      activeRegion = value;
      document.querySelectorAll(".region-chip").forEach((c) =>
        c.classList.toggle("is-active", c === chip));
      resetAndRender();
    });
    $("regionChips").appendChild(chip);
  }
  if ((data.promos || []).length) {
    const promoChip = document.createElement("button");
    promoChip.type = "button";
    promoChip.className = "region-chip promo-chip";
    promoChip.textContent = "할인쿠폰 ↓";
    promoChip.addEventListener("click", () => {
      $("promoSection").scrollIntoView({ behavior: "smooth", block: "start" });
    });
    $("regionChips").appendChild(promoChip);
  }

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      activeTab = tab.dataset.tab;
      document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("is-active", t === tab));
      resetAndRender();
    });
  });
  ["searchInput", "priceSelect", "sortSelect", "soloCheck"].forEach((id) => {
    $(id).addEventListener("input", resetAndRender);
    $(id).addEventListener("change", resetAndRender);
  });
  $("moreButton").addEventListener("click", () => {
    shown += PAGE_SIZE;
    render();
  });

  render();
}

init();
