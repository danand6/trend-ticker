const trendsEl = document.getElementById("trends");
const sourcesEl = document.getElementById("sources");
const stateFilter = document.getElementById("state-filter");
const sortOrder = document.getElementById("sort-order");
const trendCountEl = document.getElementById("trend-count");

// High limit so the dashboard can render all terms (demo expects ~70+).
const MAX_LIMIT = 500;

const badgeClass = (state) => {
  if (!state) return "stable";
  const s = state.toLowerCase();
  if (s === "trending") return "trending";
  if (s === "declining") return "declining";
  return "stable";
};

async function fetchJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Request failed: ${res.status}`);
  return res.json();
}

function renderTrends(trends) {
  trendsEl.innerHTML = "";
  if (trendCountEl) {
    trendCountEl.textContent = `Showing ${trends.length} terms`;
  }
  trends.forEach((t) => {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
      <div class="term">${t.term}</div>
      <div class="badge ${badgeClass(t.state)}">${t.state}</div>
      <div class="metric"><span>Volume</span><strong>${Math.round(t.current_volume)}</strong></div>
      <div class="metric"><span>Momentum</span><strong>${t.momentum_pct === null ? "–" : t.momentum_pct.toFixed(1) + "%"}</strong></div>
      <div class="metric"><span>Prev</span><strong>${t.previous_volume ?? "–"}</strong></div>
      <div class="metric"><span>Updated</span><span>${t.updated_at}</span></div>
      <div class="spark"></div>
    `;
    card.onclick = async () => showDetail(t.term);
    trendsEl.appendChild(card);
  });
}

function renderSources(sources) {
  sourcesEl.innerHTML = "";
  sources.forEach((s) => {
    const li = document.createElement("li");
    li.className = "source-item";
    li.innerHTML = `
      <div><strong>${s.source}</strong><br/><span>${s.term_count} terms</span></div>
      <div><strong>${Math.round(s.total_volume)}</strong><br/><span>volume</span></div>
    `;
    sourcesEl.appendChild(li);
  });
}

async function loadData() {
  const params = new URLSearchParams({
    limit: MAX_LIMIT,
    sort: sortOrder.value,
  });
  if (stateFilter.value) params.set("state", stateFilter.value);
  const trends = await fetchJSON(`/api/v1/trends/top?${params.toString()}`);
  renderTrends(trends);
  const sources = await fetchJSON("/api/v1/meta/sources");
  renderSources(sources);
}

async function showDetail(term) {
  const detail = await fetchJSON(`/api/v1/terms/${encodeURIComponent(term)}`);
  alert(
    `${detail.term}\nVolume: ${detail.current_volume}\nMomentum: ${detail.momentum_pct?.toFixed(1) ?? "–"}%\nState: ${detail.state}`
  );
}

stateFilter.onchange = loadData;
sortOrder.onchange = loadData;

loadData().catch((err) => {
  console.error(err);
  trendsEl.innerHTML = `<div>Failed to load data. Check API?</div>`;
});
