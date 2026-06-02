/**
 * Store Intelligence Dashboard – script.js
 *
 * Responsibilities:
 *  - Poll /analytics/live, /zones, /events, /alerts every 5 s
 *  - Render KPI cards, Chart.js charts, zone cards, events table, alerts
 *  - Handle sidebar navigation (view switching)
 *  - Gracefully handle API unavailability (show demo data)
 */

"use strict";

// ── Config ────────────────────────────────────────────────────────────────────
const API_BASE     = window.location.hostname === "localhost"
                   ? "http://localhost:8000"
                   : "";              // same-origin when served by FastAPI
const POLL_MS      = 5_000;
const DEMO_MODE_THRESHOLD_MS = 3_000; // if API doesn't respond, use demo data

// ── State ─────────────────────────────────────────────────────────────────────
let allEvents  = [];
let allAlerts  = [];
let hourlyChart = null;
let catChart   = null;
let apiLive    = false;

// ── Utilities ─────────────────────────────────────────────────────────────────
const $  = (id) => document.getElementById(id);
const fmt = (n) => typeof n === "number" ? n.toLocaleString("en-IN") : "—";
const fmtMoney = (n) => `₹${fmt(n)}`;
const fmtMin   = (s) => s ? `${Math.floor(s / 60)}m ${s % 60}s` : "—";

function setLive(live) {
  apiLive = live;
  const dot   = $("conn-dot");
  const label = $("conn-label");
  if (live) {
    dot.className   = "status-dot live";
    label.textContent = "Live";
  } else {
    dot.className   = "status-dot";
    label.textContent = "Demo Mode";
  }
}

// ── Clock ─────────────────────────────────────────────────────────────────────
function updateClock() {
  const now = new Date();
  $("live-time").textContent = now.toLocaleTimeString("en-IN", {hour12: false});
}
setInterval(updateClock, 1000);
updateClock();

// ── Navigation ────────────────────────────────────────────────────────────────
document.querySelectorAll(".nav-item").forEach(item => {
  item.addEventListener("click", e => {
    e.preventDefault();
    const view = item.dataset.view;
    document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
    document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
    item.classList.add("active");
    $(`view-${view}`).classList.add("active");
    if (view === "zones")  renderZoneMap();
    if (view === "events") renderEvents();
    if (view === "alerts") renderAlerts();
  });
});

// ── API Fetch wrapper ─────────────────────────────────────────────────────────
async function apiFetch(path) {
  try {
    const r = await fetch(`${API_BASE}${path}`, {signal: AbortSignal.timeout(DEMO_MODE_THRESHOLD_MS)});
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    setLive(true);
    return await r.json();
  } catch (_) {
    setLive(false);
    return null;
  }
}

// ── Demo data generators ──────────────────────────────────────────────────────
function demoLive() {
  const h = new Date().getHours();
  const curve = [2,1,0,0,0,1,3,8,15,22,28,35,30,25,32,40,45,38,28,20,12,8,5,3];
  return {
    total_visitors:    72,
    active_customers:  14,
    crowd_alerts:       2,
    avg_dwell_seconds: 247,
    conversion_rate:   0.31,
    revenue_today:     48320,
    hourly_traffic: Array.from({length: h + 1}, (_, i) => ({
      hour: i,
      visitors: (curve[i] ?? 0) + Math.round((Math.random() - .5) * 3)
    })),
    category_breakdown: {Makeup:38, "Skin Care":27, "Bath & Body":15, "Personal Care":12, Accessories:8},
    zone_stats: {entrance:8, cosmetics:18, skincare:12, fragrance:6, general:14, billing:5},
  };
}

function demoZones() {
  return {zones: [
    {name:"entrance",  display_name:"Entrance",         capacity:15, occupancy:8,  utilisation_pct:53, status:"moderate"},
    {name:"cosmetics", display_name:"Cosmetics & Makeup",capacity:20, occupancy:18, utilisation_pct:90, status:"critical"},
    {name:"skincare",  display_name:"Skin Care",         capacity:18, occupancy:12, utilisation_pct:67, status:"busy"},
    {name:"fragrance", display_name:"Fragrance",         capacity:12, occupancy:6,  utilisation_pct:50, status:"moderate"},
    {name:"general",   display_name:"General Floor",     capacity:30, occupancy:14, utilisation_pct:47, status:"moderate"},
    {name:"billing",   display_name:"Billing Counter",   capacity:8,  occupancy:5,  utilisation_pct:63, status:"busy"},
  ]};
}

function demoEvents() {
  const types = ["zone_entry","zone_exit","zone_entry","zone_entry","crowd_detection"];
  const zones = ["entrance","cosmetics","skincare","billing","fragrance","general"];
  return {events: Array.from({length: 30}, (_, i) => ({
    event_type: types[i % types.length],
    person_id: Math.floor(Math.random() * 80) + 1,
    zone: zones[i % zones.length],
    timestamp: new Date(Date.now() - i * 18_000).toISOString(),
  }))};
}

function demoAlerts() {
  return {alerts: [
    {alert_type:"crowd_density", zone:"cosmetics", message:"Cosmetics zone above 90% capacity (18/20 persons)", severity:"high",   timestamp: new Date().toISOString()},
    {alert_type:"long_wait",     zone:"billing",   message:"Person #47 waiting 4 min at billing counter",       severity:"high",   timestamp: new Date(Date.now()-120_000).toISOString()},
    {alert_type:"loitering",     zone:"skincare",  message:"Person #23 stationary for 6 min in Skin Care",      severity:"medium", timestamp: new Date(Date.now()-240_000).toISOString()},
    {alert_type:"crowd_density", zone:"entrance",  message:"Entrance footfall spike: 12 persons detected",      severity:"medium", timestamp: new Date(Date.now()-480_000).toISOString()},
  ]};
}

// ── KPI Renderer ──────────────────────────────────────────────────────────────
function renderKPIs(data) {
  animCount($("v-total"),   fmt(data.total_visitors));
  animCount($("v-active"),  fmt(data.active_customers));
  animCount($("v-alerts"),  fmt(data.crowd_alerts));
  $("v-dwell").textContent  = fmtMin(data.avg_dwell_seconds);
  $("v-conv").textContent   = data.conversion_rate ? `${(data.conversion_rate*100).toFixed(0)}%` : "—";
  $("v-rev").textContent    = fmtMoney(data.revenue_today);

  // Zone occupancy cards
  const grid = $("zone-cards");
  if (data.zone_stats && Object.keys(data.zone_stats).length) {
    const maxOcc = Math.max(...Object.values(data.zone_stats), 1);
    grid.innerHTML = Object.entries(data.zone_stats).map(([zone, count]) => {
      const pct = Math.round((count / maxOcc) * 100);
      const color = statusColor(pct >= 85 ? "critical" : pct >= 65 ? "busy" : pct >= 40 ? "moderate" : "clear");
      return `
        <div class="zone-card">
          <div class="zone-name">${zone.replace(/_/g," ")}</div>
          <div class="zone-occ" style="color:${color}">${count}</div>
          <div class="zone-bar"><div class="zone-bar-fill" style="width:${pct}%;background:${color}"></div></div>
          <div class="zone-status" style="color:${color}">${pct >= 85 ? "⚠ Critical" : pct >= 65 ? "Busy" : "Active"}</div>
        </div>`;
    }).join("");
  }
}

function animCount(el, target) {
  el.style.transition = "none";
  el.textContent = target;
}

// ── Chart: Hourly Traffic ─────────────────────────────────────────────────────
function renderHourly(data) {
  if (!data?.hourly_traffic?.length) return;
  const labels = data.hourly_traffic.map(p => `${String(p.hour).padStart(2,"0")}:00`);
  const values = data.hourly_traffic.map(p => p.visitors);
  const ctx = $("chart-hourly").getContext("2d");
  const grad = ctx.createLinearGradient(0, 0, 0, 200);
  grad.addColorStop(0, "rgba(124,92,252,.35)");
  grad.addColorStop(1, "rgba(124,92,252,.01)");

  if (hourlyChart) {
    hourlyChart.data.labels = labels;
    hourlyChart.data.datasets[0].data = values;
    hourlyChart.update();
    return;
  }
  hourlyChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [{
        label: "Visitors",
        data: values,
        fill: true,
        backgroundColor: grad,
        borderColor: "#7c5cfc",
        borderWidth: 2,
        pointRadius: 3,
        pointBackgroundColor: "#7c5cfc",
        tension: 0.4,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: "#5a6080", font: { size: 11 } }, grid: { color: "rgba(120,120,200,.06)" } },
        y: { ticks: { color: "#5a6080", font: { size: 11 } }, grid: { color: "rgba(120,120,200,.06)" }, beginAtZero: true },
      },
    },
  });
}

// ── Chart: Category Breakdown ─────────────────────────────────────────────────
function renderCategory(data) {
  if (!data?.category_breakdown) return;
  const labels = Object.keys(data.category_breakdown);
  const values = Object.values(data.category_breakdown);
  const colors = ["#7c5cfc","#3b82f6","#0ea5e9","#22d3a0","#f59e0b"];
  const ctx = $("chart-category").getContext("2d");

  if (catChart) {
    catChart.data.labels = labels;
    catChart.data.datasets[0].data = values;
    catChart.update();
    return;
  }
  catChart = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels,
      datasets: [{
        data: values,
        backgroundColor: colors,
        borderColor: "rgba(14,16,24,.8)",
        borderWidth: 3,
        hoverOffset: 6,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "65%",
      plugins: {
        legend: {
          position: "bottom",
          labels: { color: "#9098c0", font: { size: 11 }, padding: 14, boxWidth: 12 },
        },
      },
    },
  });
}

// ── Zone Map ──────────────────────────────────────────────────────────────────
async function renderZoneMap() {
  const raw  = await apiFetch("/zones");
  const data = raw ?? demoZones();

  const detailGrid = $("zone-detail-grid");
  detailGrid.innerHTML = "";

  data.zones.forEach(z => {
    const pct = z.utilisation_pct;
    const color = statusColor(z.status);

    // Floorplan cell
    const fpCell = $(`fp-${z.name}`);
    if (fpCell) {
      fpCell.className = `fp-zone fp-${z.status}`;
      $(`fp-c-${z.name}`).textContent = z.occupancy;
    }

    // Detail card
    const card = document.createElement("div");
    card.className = "card";
    card.style.padding = "16px";
    card.innerHTML = `
      <div class="card-header" style="margin-bottom:10px">
        <span style="font-size:13px">${z.display_name}</span>
        <span class="zone-status" style="color:${color}">${z.status.toUpperCase()}</span>
      </div>
      <div style="font-size:30px;font-weight:700;color:${color}">${z.occupancy}</div>
      <div style="font-size:12px;color:var(--text3);margin-top:2px">of ${z.capacity} capacity</div>
      <div class="zone-bar" style="margin-top:10px">
        <div class="zone-bar-fill" style="width:${pct}%;background:${color}"></div>
      </div>
      <div style="font-size:11px;color:var(--text3);margin-top:4px">${pct}% utilisation</div>`;
    detailGrid.appendChild(card);
  });
}

// ── Events ────────────────────────────────────────────────────────────────────
async function fetchEvents() {
  const raw  = await apiFetch("/events?limit=80");
  allEvents  = (raw ?? demoEvents()).events;
  renderEvents();
}

function renderEvents() {
  const filter = $("event-filter").value;
  const tbody  = $("event-tbody");
  const list   = filter ? allEvents.filter(e => e.event_type === filter) : allEvents;
  tbody.innerHTML = list.map(e => {
    const cls = `et-${e.event_type}` in {"et-zone_entry":1,"et-zone_exit":1,"et-crowd_detection":1}
              ? `et-${e.event_type}` : "et-default";
    const ts = e.timestamp ? new Date(e.timestamp).toLocaleTimeString("en-IN", {hour12:false}) : "—";
    return `<tr>
      <td style="font-family:var(--mono);font-size:12px">${ts}</td>
      <td><span class="event-type-badge ${cls}">${e.event_type}</span></td>
      <td>#${e.person_id ?? "—"}</td>
      <td>${e.zone ?? "—"}</td>
    </tr>`;
  }).join("") || `<tr><td colspan="4" style="color:var(--text3);padding:20px;text-align:center">No events</td></tr>`;
}

function filterEvents() { renderEvents(); }

// ── Alerts ────────────────────────────────────────────────────────────────────
async function fetchAlerts() {
  const raw  = await apiFetch("/alerts");
  allAlerts  = (raw ?? demoAlerts()).alerts;
  $("alert-badge").textContent = allAlerts.filter(a => a.severity === "high").length;
  renderAlerts();
}

function renderAlerts() {
  const list  = $("alerts-list");
  if (!allAlerts.length) {
    list.innerHTML = `<div class="card" style="padding:30px;text-align:center;color:var(--text3)">✓ No active alerts</div>`;
    return;
  }
  const icons = {high:"⚠️", medium:"🔔", low:"ℹ️"};
  list.innerHTML = allAlerts.map(a => {
    const ts = a.timestamp ? new Date(a.timestamp).toLocaleString("en-IN", {hour12:false}) : "—";
    return `
      <div class="alert-card al-${a.severity}">
        <div class="alert-icon">${icons[a.severity] ?? "📢"}</div>
        <div>
          <div class="alert-title">${a.alert_type.replace(/_/g," ").replace(/\b\w/g,c=>c.toUpperCase())}</div>
          <div class="alert-msg">${a.message}</div>
          <div class="alert-meta">Zone: ${a.zone} · ${ts}</div>
        </div>
      </div>`;
  }).join("");
}

// ── Main fetch cycle ──────────────────────────────────────────────────────────
async function fetchAll() {
  const raw  = await apiFetch("/analytics/live");
  const data = raw ?? demoLive();
  renderKPIs(data);
  renderHourly(data);
  renderCategory(data);
  await fetchAlerts();
  // Only fetch events if that view is active (avoids redundant DOM work)
  if ($("view-events").classList.contains("active")) await fetchEvents();
}

// Initial load
fetchAll();
setInterval(fetchAll, POLL_MS);

// Status helpers
function statusColor(status) {
  return {critical:"#f43f5e", busy:"#f97316", moderate:"#f59e0b", clear:"#22d3a0"}[status] ?? "#9098c0";
}
