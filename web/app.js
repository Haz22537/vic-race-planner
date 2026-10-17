/* VIC Race Planner - static page over web/data/*.json (built by `python -m irpipe build`). */
"use strict";

const S = {
  races: [], byUid: new Map(), changes: [], meta: null, venues: [],
  covered: [],            // merged [startDay, endDay] intervals covered by editions
  sort: { key: "meeting_date", dir: 1 },
  shown: 400,
  ref: null,              // reference race for the similar finder
};
const PAGE = 400;
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];

// ---------------------------------------------------------------- helpers
const dayNum = (iso) => { const [y, m, d] = iso.split("-").map(Number); return Date.UTC(y, m - 1, d) / 864e5; };
const isoOf = (n) => new Date(n * 864e5).toISOString().slice(0, 10);
const todayIso = () => { const t = new Date(); return isoOf(Date.UTC(t.getFullYear(), t.getMonth(), t.getDate()) / 864e5); };
const DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function fmtDate(iso, withYear = false) {
  const d = new Date(dayNum(iso) * 864e5);
  return `${DOW[d.getUTCDay()]} ${d.getUTCDate()} ${MON[d.getUTCMonth()]}${withYear ? " " + d.getUTCFullYear() : ""}`;
}
const money = (v) => v == null ? "" : "$" + Number(v).toLocaleString("en-AU");
const moneyShort = (v) => v == null ? "" : v >= 1e6 ? `$${(v / 1e6).toFixed(v % 1e6 ? 1 : 0)}m` : `$${Math.round(v / 1000)}k`;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Eligibility: ages as [min, max]; sex as a set of F, M, C, G, E
const ageRange = (r) => r.age_min == null ? [2, 99] : [r.age_min, r.age_max == null ? 99 : r.age_max];
const SEX_SETS = { "": "FMCGE", "F&M": "FM", F: "F", M: "M", "C&G": "CG", "C,G&E": "CGE", C: "C", G: "G" };
const sexSet = (r) => SEX_SETS[r.sex_code ?? ""] ?? "FMCGE";
const sexLabel = (r) => r.sex_code || "Open";
const isRated = (r) => r.rating_max != null;
const isJumps = (r) => r.race_kind && r.race_kind !== "Flat";
const vobisAny = (r) => r.vobis_silver || r.vobis_gold || r.vobis_platinum;

const CLASS_GROUPS = [
  ["maiden", "Maiden", (r) => r.class_code === "MDN"],
  ["rated", "Benchmark / rating band", (r) => isRated(r)],
  ["class", "Class 1–6", (r) => /^CL\d/.test(r.class_code)],
  ["open", "Open / age or sex only", (r) => r.class_code === "OPEN"],
  ["stakes", "Group & Listed", (r) => ["G1", "G2", "G3", "LR", "RL"].includes(r.class_code)],
  ["other", "Other (NMW, trophy, restricted)", (r) => true],
];
function classGroup(r) {
  for (const [k, , f] of CLASS_GROUPS) if (f(r)) return k;
  return "other";
}
const classText = (r) => r.class_code === "OPEN" ? "Open" : r.class_code;

// ---------------------------------------------------------------- load
async function load() {
  const get = (p) => fetch(p, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(p); return r.json(); });
  try {
    [S.races, S.changes, S.meta, S.venues] = await Promise.all(
      [get("data/races.json"), get("data/changes.json"), get("data/meta.json"), get("data/venues.json")]);
  } catch (e) {
    $("#meta-line").textContent = "Could not load data (run `python -m irpipe build`, then serve the web folder).";
    return;
  }
  S.races.forEach((r) => { r._day = dayNum(r.meeting_date); r._group = classGroup(r); S.byUid.set(r.race_uid, r); });
  S.covered = mergeCoverage(S.meta.editions);
  const latest = S.meta.editions.at(-1);
  $("#meta-line").textContent =
    `${S.races.length.toLocaleString()} races · latest issue ${latest.edition_id} (${fmtDate(latest.coverage_start, true)} – ${fmtDate(latest.coverage_end, true)}) · updated ${S.meta.built_at.slice(0, 10)}`;

  buildVenueList();
  buildClassList();
  buildChangesControls();
  readHash();
  bind();
  renderAll();
}

function mergeCoverage(editions) {
  const iv = editions.map((e) => [dayNum(e.coverage_start), dayNum(e.coverage_end)]).sort((a, b) => a[0] - b[0]);
  const out = [];
  for (const [s, t] of iv) {
    if (out.length && s <= out.at(-1)[1] + 1) out.at(-1)[1] = Math.max(out.at(-1)[1], t);
    else out.push([s, t]);
  }
  return out;
}
function gaps(from, to) {
  const g = []; let cur = from;
  for (const [s, t] of S.covered) {
    if (t < cur) continue;
    if (s > to) break;
    if (s > cur) g.push([cur, Math.min(s - 1, to)]);
    cur = Math.max(cur, t + 1);
  }
  if (cur <= to) g.push([cur, to]);
  return g;
}
const gapText = (g) => g.map(([a, b]) => a === b ? fmtDate(isoOf(a), true) : `${fmtDate(isoOf(a))} – ${fmtDate(isoOf(b), true)}`).join(", ");

// ---------------------------------------------------------------- multi-selects
function buildVenueList() {
  const names = [...new Map(S.races.map((r) => [r.venue_code, { code: r.venue_code, name: r.venue_name, area: r.ir_category }])).values()]
    .sort((a, b) => a.name.localeCompare(b.name));
  $("#venue-list").innerHTML = names.map((v) =>
    `<label data-name="${esc(v.name.toLowerCase())}"><input type="checkbox" value="${esc(v.code)}"> <span class="area-dot ${v.area}"></span>${esc(v.name)}</label>`).join("");
}
function buildClassList() {
  $("#class-list").innerHTML = CLASS_GROUPS.map(([k, label]) =>
    `<label><input type="checkbox" value="${k}"> ${esc(label)}</label>`).join("");
}
const checked = (id) => $$(`#${id} input:checked`).map((i) => i.value);
function updateMultiCounts() {
  const v = checked("venue-list"), c = checked("class-list");
  $('[data-for="venues"]').textContent = v.length ? `${v.length} selected` : "all";
  $('[data-for="classes"]').textContent = c.length ? `${c.length} selected` : "all";
}

// ---------------------------------------------------------------- filters
const DEFAULTS = () => ({ from: todayIso(), to: isoOf(dayNum(todayIso()) + 90) });
function readFilters() {
  const f = Object.fromEntries(new FormData($("#filters")).entries());
  f.vobis = $("#filters [name=vobis]").checked;
  f.venues = checked("venue-list");
  f.classes = checked("class-list");
  return f;
}
function writeFilters(f) {
  const form = $("#filters");
  for (const el of form.elements) {
    if (!el.name) continue;
    if (el.type === "checkbox") el.checked = !!f[el.name] && f[el.name] !== "0";
    else el.value = f[el.name] ?? "";
  }
  $$("#venue-list input").forEach((i) => { i.checked = (f.venues || []).includes(i.value); });
  $$("#class-list input").forEach((i) => { i.checked = (f.classes || []).includes(i.value); });
  updateMultiCounts();
}

function matchesFilters(r, f) {
  if (f.from && r.meeting_date < f.from) return false;
  if (f.to && r.meeting_date > f.to) return false;
  if (f.area && r.ir_category !== f.area) return false;
  if (f.venues.length && !f.venues.includes(r.venue_code)) return false;
  if (f.dmin && !(r.distance_m >= +f.dmin)) return false;
  if (f.dmax && !(r.distance_m <= +f.dmax)) return false;
  if (f.classes.length && !f.classes.includes(r._group)) return false;
  if ((f.rmin || f.rmax) && !isRated(r)) return false;
  if (f.rmin && r.rating_max < +f.rmin) return false;
  if (f.rmax && r.rating_max > +f.rmax) return false;
  if (f.age) { const [a, b] = ageRange(r); const n = +f.age; if (n < 5 ? !(a <= n && n <= b) : !(b >= 5)) return false; }
  if (f.sex) {
    const s = sexSet(r);
    if (f.sex === "open" && r.sex_code) return false;
    if (f.sex === "fm" && !(r.sex_code && !/[CGE]/.test(s))) return false;
    if (f.sex === "cg" && !(r.sex_code && !/[FM]/.test(s))) return false;
    if (f.sex.startsWith("elig-") && !s.includes(f.sex.slice(5))) return false;
  }
  if (f.pmin && !(r.prizemoney >= +f.pmin)) return false;
  if (f.session && r.session !== f.session) return false;
  if (f.kind === "Flat" && isJumps(r)) return false;
  if (f.kind === "Jumps" && !isJumps(r)) return false;
  if (f.vobis && !vobisAny(r)) return false;
  if (f.q) {
    const hay = `${r.venue_name} ${r.venue_raw} ${r.race_name} ${r.class_code} ${r.distance_m}m ${r.race_text}`.toLowerCase();
    if (!f.q.toLowerCase().split(/\s+/).every((w) => hay.includes(w))) return false;
  }
  return true;
}

// ---------------------------------------------------------------- explore render
function flagPills(r) {
  const p = [];
  if (r.rc_flag) p.push(`<span class="pill ${r.rc_flag.startsWith("ABANDONED") ? "crit" : "warn"}">${esc(r.rc_flag.startsWith("ABANDONED") ? "Abandoned" : r.rc_flag.startsWith("racing.com lists") ? "Venue change?" : "Not on racing.com")}</span>`);
  if (r.session !== "Day") p.push(`<span class="pill">${esc(r.session)}</span>`);
  if (vobisAny(r)) p.push(`<span class="pill good">VOBIS</span>`);
  if (isJumps(r)) p.push(`<span class="pill">${esc(r.race_kind)}</span>`);
  if (r.set_weights) p.push(`<span class="pill">SW</span>`);
  if (r.apprentice_only) p.push(`<span class="pill">Apprentice</span>`);
  return p.join("");
}
function raceRow(r, extra = "", cls = "") {
  return `<tr data-uid="${r.race_uid}" class="${cls}">
    <td class="date"><span class="dow">${fmtDate(r.meeting_date).slice(0, 3)}</span>${fmtDate(r.meeting_date).slice(4)}</td>
    ${extra}
    <td class="venue"><span class="area-dot ${r.ir_category}" title="${r.ir_category}"></span>${esc(r.venue_name)}</td>
    <td class="num">${r.race_number ?? ""}</td>
    <td><span class="race-name">${esc(r.race_name)}</span></td>
    <td class="num">${r.distance_m ?? ""}</td>
    <td>${esc(classText(r))}</td>
    <td>${esc(r.age_label || "—")}</td>
    <td>${esc(sexLabel(r))}</td>
    <td class="num">${moneyShort(r.prizemoney)}</td>
    <td>${flagPills(r)}</td>
  </tr>`;
}

let lastExplore = [];
function renderExplore() {
  const f = readFilters();
  const k = S.sort.key, dir = S.sort.dir;
  const rows = S.races.filter((r) => matchesFilters(r, f)).sort((a, b) => {
    const x = a[k] ?? "", y = b[k] ?? "";
    return (x < y ? -1 : x > y ? 1 : 0) * dir || a._day - b._day || a.venue_name.localeCompare(b.venue_name) || a.race_number - b.race_number;
  });
  lastExplore = rows;
  const meetings = new Set(rows.map((r) => r.meeting_key)).size;
  $("#explore-count").innerHTML = `<strong>${rows.length.toLocaleString()}</strong> races at <strong>${meetings}</strong> meetings`;
  $$("#explore-table th[data-sort]").forEach((th) => {
    th.classList.toggle("sorted", th.dataset.sort === k);
    th.classList.toggle("desc", th.dataset.sort === k && dir < 0);
  });

  const from = f.from ? dayNum(f.from) : S.covered[0]?.[0], to = f.to ? dayNum(f.to) : S.covered.at(-1)?.[1];
  const g = from != null && to != null ? gaps(from, to) : [];
  const note = $("#coverage-note");
  note.hidden = !g.length;
  if (g.length) note.textContent = `No Inside Racing issue held for: ${gapText(g)}. Races on those dates aren't in the data.`;

  const body = $("#explore-table tbody");
  if (!rows.length) { body.innerHTML = `<tr><td colspan="10" class="empty">No races match these filters.</td></tr>`; $("#more").hidden = true; return; }
  let prev = null;
  body.innerHTML = rows.slice(0, S.shown).map((r) => {
    const brk = k === "meeting_date" && prev && prev !== r.meeting_date ? "date-break" : "";
    prev = r.meeting_date;
    return raceRow(r, "", brk);
  }).join("");
  $("#more").hidden = rows.length <= S.shown;
  $("#more").textContent = `Show more (${(rows.length - S.shown).toLocaleString()} left)`;
}

// ---------------------------------------------------------------- detail dialog
function openDetail(uid) {
  const r = S.byUid.get(uid);
  if (!r) return;
  const vobis = [["Silver", r.vobis_silver], ["Gold", r.vobis_gold], ["Platinum", r.vobis_platinum]]
    .filter(([, v]) => v).map(([k, v]) => `${k} ${money(v)}`).join(", ");
  const rows = [
    ["Meeting", `${fmtDate(r.meeting_date, true)} · ${esc(r.venue_raw)} · ${esc(r.session)}`],
    ["Area", `<span class="area-dot ${r.ir_category}"></span>${r.ir_category === "metro" ? "Metropolitan" : "Country"} (Inside Racing)${r.rc_category ? ` · racing.com: ${esc(r.rc_category)}` : ""}`],
    ["Conditions", `${esc(r.header_raw)}`],
    ["Class", `${esc(classText(r))}${r.class_type && r.class_type !== "Open" ? ` (${esc(r.class_type)})` : ""}`],
    ["Age / sex", `${esc(r.age_label || "not stated")} · ${esc(sexLabel(r))}`],
    ["Prizemoney", money(r.prizemoney) || "not found"],
    ["VOBIS", vobis || "—"],
    ["Entries", esc(r.entries_close || "—")],
    ["Acceptances", esc(r.acceptances || "—")],
    ["racing.com", esc([r.rc_status, r.rc_flag].filter(Boolean).join(" · ") || "—")],
    ["Source", `${esc(r.edition_id)}`],
  ];
  $("#race-detail").innerHTML = `
    <h2 class="detail-h">R${r.race_number ?? "?"} ${esc(r.race_name)}</h2>
    <p class="detail-sub">${r.distance_m}m · ${esc(r.venue_name)} · ${fmtDate(r.meeting_date, true)}</p>
    <dl class="kv">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>
    <details><summary>Full text from Inside Racing</summary><pre class="race-text">${esc(r.race_text)}</pre></details>
    <div class="detail-actions">
      <button type="button" class="primary" data-similar="${r.race_uid}">Find similar races</button>
      <button type="button" class="ghost" data-venue="${esc(r.meeting_key)}">Whole meeting</button>
    </div>`;
  $("#race-dialog").showModal();
}

// ---------------------------------------------------------------- similar finder
function readTol() {
  const f = Object.fromEntries(new FormData($("#tolerances")).entries());
  f.kind = $("#tolerances [name=kind]").checked;
  return f;
}
function writeTol(t) {
  for (const el of $("#tolerances").elements) {
    if (!el.name || t[el.name] == null) continue;
    if (el.type === "checkbox") el.checked = t[el.name] === true || t[el.name] === "1";
    else el.value = t[el.name];
  }
}
function isSimilar(ref, x, t, refDay) {
  if (x.race_uid === ref.race_uid) return false;
  if (Math.abs(x._day - refDay) > +t.days) return false;
  if (t.kind && isJumps(x) !== isJumps(ref)) return false;
  if (!(Math.abs((x.distance_m ?? -1e4) - ref.distance_m) <= +t.dist)) return false;
  if (t.cls === "rating") {
    if (isRated(ref) !== isRated(x)) return false;
    if (isRated(ref) && Math.abs(x.rating_max - ref.rating_max) > +t.rpts) return false;
    if (!isRated(ref) && x._group !== ref._group) return false;
    if (ref._group === "class" && x.class_code !== ref.class_code) return false;
  } else if (t.cls === "code" && x.class_code !== ref.class_code) return false;
  else if (t.cls === "type" && x._group !== ref._group) return false;
  // Age not stated in the header (common for Cups / feature handicaps) counts as compatible
  const [a1, b1] = ageRange(ref), [a2, b2] = ageRange(x);
  const ageKnown = ref.age_min != null && x.age_min != null;
  if (t.age === "same" && ageKnown && !(a1 === a2 && b1 === b2)) return false;
  if (t.age === "overlap" && !(a2 <= b1 && a1 <= b2)) return false;
  if (/^\d$/.test(t.age)) { const n = +t.age; if (n < 5 ? !(a2 <= n && n <= b2) : !(b2 >= 5)) return false; }
  const s1 = sexSet(ref), s2 = sexSet(x);
  if (t.sex === "same" && s1 !== s2) return false;
  if (t.sex === "overlap" && ![...s1].some((c) => s2.includes(c))) return false;
  if (/^[FMCGE]$/.test(t.sex) && !s2.includes(t.sex)) return false;
  if (t.where === "area" && x.ir_category !== ref.ir_category) return false;
  if (t.where === "venue" && x.venue_code !== ref.venue_code) return false;
  if (t.ppct !== "" && t.ppct != null && ref.prizemoney && !(Math.abs((x.prizemoney ?? 0) - ref.prizemoney) / ref.prizemoney * 100 <= +t.ppct)) return false;
  return true;
}

function setRef(uid) {
  S.ref = S.byUid.get(uid) || null;
  $("#similar-empty").hidden = !!S.ref;
  $("#similar-body").hidden = !S.ref;
  if (S.ref) {
    // Sensible default: rating tolerance only makes sense for rated races
    const sel = $("#tolerances [name=cls]");
    if (!isRated(S.ref) && sel.value === "rating") sel.value = "type";
    $(".rating-tol").hidden = sel.value !== "rating";
  }
}

function renderSimilar() {
  const ref = S.ref;
  if (!ref) return;
  const t = readTol();
  $(".rating-tol").hidden = t.cls !== "rating";
  $("#ref-card").innerHTML = `
    <div><div class="ref-main">${fmtDate(ref.meeting_date, true)} · ${esc(ref.venue_name)} R${ref.race_number}</div>
    <div class="ref-sub">${esc(ref.race_name)} · ${ref.distance_m}m · ${esc(classText(ref))} · ${esc(ref.age_label || "any age")} · ${esc(sexLabel(ref))} · ${moneyShort(ref.prizemoney)}</div></div>
    <button type="button" class="ghost" id="change-ref">Change race</button>`;

  const days = +t.days;
  const list = S.races.filter((x) => isSimilar(ref, x, t, ref._day)).sort((a, b) => a._day - b._day || a.venue_name.localeCompare(b.venue_name));

  // Same window last year (52 weeks back keeps the weekday)
  const lyDay = ref._day - 364;
  const lyCovered = !gaps(lyDay - days, lyDay + days).length;
  const ly = lyCovered ? S.races.filter((x) => isSimilar(ref, x, t, lyDay)).length : null;

  const perDay = new Map();
  list.forEach((x) => perDay.set(x._day, (perDay.get(x._day) || 0) + 1));
  const busiest = [...perDay.entries()].sort((a, b) => b[1] - a[1])[0];
  const week = list.filter((x) => Math.abs(x._day - ref._day) <= 3).length;
  const g = gaps(ref._day - days, ref._day + days);

  $("#similar-stats").innerHTML = `
    <div class="stat"><div class="v">${list.length}</div><div class="l">similar races within ±${days} days</div></div>
    <div class="stat"><div class="v">${week}</div><div class="l">within ±3 days (same week)</div></div>
    <div class="stat"><div class="v">${busiest ? busiest[1] : 0}</div><div class="l">${busiest ? "busiest day: " + fmtDate(isoOf(busiest[0])) : "busiest day"}</div></div>
    <div class="stat"><div class="v">${ly == null ? "–" : ly}</div><div class="l">same window last year${ly == null ? " (no issue held yet)" : ""}</div></div>`;
  $("#chart-sub").textContent = `${fmtDate(isoOf(ref._day - days))} – ${fmtDate(isoOf(ref._day + days), true)}` +
    (g.length ? ` · not covered: ${gapText(g)}` : "");
  drawChart(ref, list, days);

  const body = $("#similar-table tbody");
  const rows = [...list, ref].sort((a, b) => a._day - b._day || (a === ref ? -1 : 0));
  body.innerHTML = list.length
    ? rows.map((x) => raceRow(x, `<td class="num">${x._day - ref._day > 0 ? "+" : ""}${x._day - ref._day}</td>`, x === ref ? "is-ref" : "")).join("")
    : `<tr><td colspan="11" class="empty">No similar races with these settings - try widening the tolerances.</td></tr>`;
}

function drawChart(ref, list, days) {
  const el = $("#chart");
  const W = Math.max(el.clientWidth, 280), H = 180, m = { t: 18, r: 8, b: 26, l: 28 };
  const n = days * 2 + 1, start = ref._day - days;
  const counts = Array.from({ length: n }, (_, i) => list.filter((x) => x._day === start + i));
  const max = Math.max(2, ...counts.map((c) => c.length));
  const band = (W - m.l - m.r) / n, bw = Math.min(24, Math.max(2, band - 2));
  const y = (v) => m.t + (H - m.t - m.b) * (1 - v / max);
  const step = max <= 5 ? 1 : max <= 10 ? 2 : 5;
  let s = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-label="Similar races per day">`;
  s += `<g class="grid">`;
  for (let v = 0; v <= max; v += step) s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(v)}" y2="${y(v)}"/>`;
  s += `</g><g class="axis">`;
  for (let v = 0; v <= max; v += step) s += `<text x="${m.l - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  const labelEvery = band >= 44 ? 1 : band >= 8 ? 7 : 14;
  for (let i = 0; i < n; i++) {
    const off = i - days;
    if (off % labelEvery !== 0) continue;
    const iso = isoOf(start + i);
    s += `<text x="${m.l + band * (i + 0.5)}" y="${H - 8}" text-anchor="middle">${off === 0 ? "race day" : fmtDate(iso).slice(4)}</text>`;
  }
  s += `</g>`;
  for (let i = 0; i < n; i++) {
    const c = counts[i].length, x = m.l + band * i + (band - bw) / 2;
    const isRef = i === days;
    if (c) {
      const top = y(c), h = y(0) - top, rr = Math.min(4, bw / 2, h);
      s += `<path class="bar${isRef ? " ref" : ""}" d="M${x},${y(0)} V${top + rr} Q${x},${top} ${x + rr},${top} H${x + bw - rr} Q${x + bw},${top} ${x + bw},${top + rr} V${y(0)} Z"/>`;
      if (bw >= 12) s += `<text class="val" x="${x + bw / 2}" y="${top - 4}" text-anchor="middle">${c}</text>`;
    }
    s += `<rect class="hit" data-i="${i}" x="${m.l + band * i}" y="${m.t}" width="${band}" height="${H - m.t - m.b}"/>`;
  }
  // Marker for the reference race's day
  const rx = m.l + band * (days + 0.5);
  s += `<line x1="${rx}" x2="${rx}" y1="${m.t - 6}" y2="${y(0)}" stroke="var(--text-muted)" stroke-width="1"/>`;
  s += `<text class="ref-label" x="${rx + 4}" y="${m.t - 6}">this race</text>`;
  s += `</svg>`;
  el.innerHTML = s;

  const tip = $("#chart-tip");
  $$(".hit", el).forEach((h) => {
    h.addEventListener("mousemove", (ev) => {
      const i = +h.dataset.i, rows = counts[i];
      const iso = isoOf(start + i);
      tip.innerHTML = `<strong>${fmtDate(iso, true)}</strong> · ${rows.length} similar race${rows.length === 1 ? "" : "s"}` +
        (rows.length ? "<br>" + rows.slice(0, 6).map((x) => `${esc(x.venue_name)} R${x.race_number} · ${esc(classText(x))} ${x.distance_m}m`).join("<br>") +
          (rows.length > 6 ? `<br>+${rows.length - 6} more` : "") : "");
      tip.hidden = false;
      const box = el.parentElement.getBoundingClientRect();
      let left = ev.clientX - box.left + 12;
      if (left + 260 > box.width) left = ev.clientX - box.left - 272;
      tip.style.left = `${Math.max(4, left)}px`;
      tip.style.top = `${ev.clientY - box.top + 12}px`;
    });
    h.addEventListener("mouseleave", () => { tip.hidden = true; });
  });
}

function renderRefSearch() {
  const q = $("#ref-search").value.trim().toLowerCase();
  const out = $("#ref-results");
  if (q.length < 2) { out.innerHTML = ""; return; }
  const words = q.split(/\s+/);
  const hits = S.races.filter((r) => {
    const hay = `${r.venue_name} ${r.race_name} ${r.class_code} ${r.distance_m} ${r.meeting_date}`.toLowerCase();
    return words.every((w) => hay.includes(w));
  }).sort((a, b) => Math.abs(a._day - dayNum(todayIso())) - Math.abs(b._day - dayNum(todayIso()))).slice(0, 12);
  out.innerHTML = hits.map((r) => `<li><button type="button" data-ref="${r.race_uid}">${fmtDate(r.meeting_date, true)} · ${esc(r.venue_name)} R${r.race_number} · ${esc(classText(r))} ${r.distance_m}m · ${esc(r.race_name)}</button></li>`).join("")
    || `<li class="hint">No races found.</li>`;
}

// ---------------------------------------------------------------- changes
function buildChangesControls() {
  const eds = S.meta.editions.slice(1);   // the first edition is the baseline
  const sel = $("#edition-select");
  sel.innerHTML = eds.slice().reverse().map((e) => {
    const n = S.changes.filter((c) => c.edition_id === e.edition_id).length;
    return `<option value="${e.edition_id}">${e.edition_id} vs ${S.meta.editions[S.meta.editions.indexOf(e) - 1].edition_id} (${n})</option>`;
  }).join("") || `<option value="">No editions to compare yet</option>`;
}
function renderChanges() {
  const f = Object.fromEntries(new FormData($("#change-filters")).entries());
  const all = S.changes.filter((c) => c.edition_id === f.edition);
  const rows = all.filter((c) => !f.severity || c.severity === f.severity);
  const by = (s) => all.filter((c) => c.severity === s).length;
  const ed = S.meta.editions.find((e) => e.edition_id === f.edition);
  const prev = ed && S.meta.editions[S.meta.editions.indexOf(ed) - 1];
  const overlap = ed && prev && prev.coverage_end >= ed.coverage_start;
  $("#changes-summary").innerHTML = ed ? `
    <div class="stat"><div class="v">${by("material")}</div><div class="l">material changes</div></div>
    <div class="stat"><div class="v">${by("check")}</div><div class="l">need checking</div></div>
    <div class="stat"><div class="v">${by("cosmetic")}</div><div class="l">cosmetic (names, numbers)</div></div>` : "";
  const body = $("#changes-table tbody");
  if (!ed) body.innerHTML = `<tr><td colspan="8" class="empty">Only one edition loaded so far.</td></tr>`;
  else if (!overlap) body.innerHTML = `<tr><td colspan="8" class="empty">${ed.edition_id} doesn't overlap ${prev.edition_id} (which ends ${fmtDate(prev.coverage_end, true)}), so there's nothing to compare. Changes will show once the next issue overlaps this one.</td></tr>`;
  else body.innerHTML = rows.map((c) => {
    const what = c.field ? `${c.change.replace("race ", "").replace("meeting ", "")}: ${c.field.replace(/_/g, " ")}` : c.change;
    return `<tr data-uid="${c.race_uid || ""}">
      <td class="date">${fmtDate(c.meeting_date)}</td><td class="venue">${esc(c.venue_name)}</td>
      <td class="num">${c.race_number ?? ""}</td><td><span class="race-name">${esc(c.race_name || "")}</span></td>
      <td><span class="pill ${c.severity === "material" ? "crit" : c.severity === "check" ? "warn" : ""}">${esc(c.severity)}</span> ${esc(what)}</td>
      <td>${esc(c.old_value)}</td><td>${esc(c.new_value)}</td><td>${esc(c.detail)}</td></tr>`;
  }).join("") || `<tr><td colspan="8" class="empty">No changes of this kind.</td></tr>`;

  const seen = new Map();
  S.races.forEach((r) => { if (r.rc_flag && !seen.has(r.meeting_key)) seen.set(r.meeting_key, r); });
  const cutoff = isoOf(dayNum(todayIso()) - 30);
  const flags = [...seen.values()].filter((r) => r.meeting_date >= cutoff).sort((a, b) => a._day - b._day);
  $("#flags-table tbody").innerHTML = flags.map((r) => `<tr data-uid="${r.race_uid}"><td class="date">${fmtDate(r.meeting_date, true)}</td><td>${esc(r.venue_raw)}</td><td>${esc(r.rc_flag)}</td></tr>`).join("")
    || `<tr><td colspan="3" class="empty">Nothing flagged.</td></tr>`;
}

// ---------------------------------------------------------------- URL state
function currentTab() { return $(".tabs [aria-selected=true]").dataset.tab; }
function showTab(tab) {
  $$(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tab)));
  $$(".tab-panel").forEach((p) => { p.hidden = p.id !== `tab-${tab}`; });
}
function writeHash() {
  const tab = currentTab();
  const p = new URLSearchParams();
  if (tab === "explore") {
    const f = readFilters();
    for (const [k, v] of Object.entries(f)) {
      if (Array.isArray(v)) { if (v.length) p.set(k, v.join(",")); }
      else if (v === true) p.set(k, "1");
      else if (v && v !== false) p.set(k, v);
    }
  } else if (tab === "similar" && S.ref) {
    p.set("ref", S.ref.race_uid);
    for (const [k, v] of Object.entries(readTol())) p.set(k, v === true ? "1" : v === false ? "0" : v);
  }
  history.replaceState(null, "", `#${tab}${p.toString() ? "?" + p : ""}`);
}
function readHash() {
  const [tab, qs] = location.hash.slice(1).split("?");
  const p = new URLSearchParams(qs || "");
  const t = ["explore", "similar", "changes"].includes(tab) ? tab : "explore";
  if (t === "explore" && qs) {
    const f = Object.fromEntries(p.entries());
    f.venues = (f.venues || "").split(",").filter(Boolean);
    f.classes = (f.classes || "").split(",").filter(Boolean);
    writeFilters(f);
  } else writeFilters({ ...DEFAULTS(), venues: [], classes: [] });
  if (t === "similar" && p.get("ref")) {
    writeTol(Object.fromEntries(p.entries()));
    setRef(p.get("ref"));
  } else setRef(null);
  showTab(t);
}

// ---------------------------------------------------------------- events
function renderAll() { renderExplore(); renderSimilar(); renderChanges(); }
function bind() {
  $$(".tabs button").forEach((b) => b.addEventListener("click", () => { showTab(b.dataset.tab); writeHash(); if (b.dataset.tab === "similar") renderSimilar(); }));

  const onFilter = () => { S.shown = PAGE; updateMultiCounts(); renderExplore(); writeHash(); };
  $("#filters").addEventListener("input", onFilter);
  $("#filters").addEventListener("change", onFilter);
  $("#filters").addEventListener("submit", (e) => e.preventDefault());
  $$(".multi-search").forEach((inp) => inp.addEventListener("input", () => {
    const q = inp.value.toLowerCase();
    $$("label", inp.closest(".multi-body")).forEach((l) => { if (l.dataset.name) l.hidden = !l.dataset.name.includes(q); });
  }));
  $$('.multi-actions [data-act="none"]').forEach((b) => b.addEventListener("click", () => {
    $$("input[type=checkbox]", b.closest(".multi-body")).forEach((i) => { i.checked = false; });
    onFilter();
  }));
  document.addEventListener("click", (e) => {   // close open dropdowns when clicking elsewhere
    $$("details.multi[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
  });
  $("#reset-filters").addEventListener("click", () => { writeFilters({ ...DEFAULTS(), venues: [], classes: [] }); onFilter(); });
  $("#more").addEventListener("click", () => { S.shown += PAGE; renderExplore(); });
  $$("#explore-table th[data-sort]").forEach((th) => th.addEventListener("click", () => {
    S.sort = { key: th.dataset.sort, dir: S.sort.key === th.dataset.sort ? -S.sort.dir : 1 };
    renderExplore();
  }));

  // Row clicks open the detail dialog (any table)
  document.addEventListener("click", (e) => {
    const tr = e.target.closest("tbody tr[data-uid]");
    if (tr && tr.dataset.uid) openDetail(tr.dataset.uid);
    const sim = e.target.closest("[data-similar]");
    if (sim) { $("#race-dialog").close(); setRef(sim.dataset.similar); showTab("similar"); renderSimilar(); writeHash(); window.scrollTo(0, 0); }
    const ven = e.target.closest("[data-venue]");
    if (ven) {
      const r = S.races.find((x) => x.meeting_key === ven.dataset.venue);
      $("#race-dialog").close();
      writeFilters({ from: r.meeting_date, to: r.meeting_date, venues: [r.venue_code], classes: [] });
      showTab("explore"); onFilter();
    }
    const pick = e.target.closest("[data-ref]");
    if (pick) { setRef(pick.dataset.ref); renderSimilar(); writeHash(); }
    if (e.target.id === "change-ref") { setRef(null); $("#ref-search").focus(); writeHash(); }
  });

  $("#tolerances").addEventListener("input", () => { renderSimilar(); writeHash(); });
  $("#tolerances").addEventListener("submit", (e) => e.preventDefault());
  $("#ref-search").addEventListener("input", renderRefSearch);
  $("#change-filters").addEventListener("change", renderChanges);

  $("#copy-link").addEventListener("click", async () => {
    writeHash();
    try { await navigator.clipboard.writeText(location.href); $("#copy-link").textContent = "Link copied"; }
    catch { $("#copy-link").textContent = "Copy failed"; }
    setTimeout(() => { $("#copy-link").textContent = "Copy link"; }, 1800);
  });
  $("#download-csv").addEventListener("click", downloadCsv);

  // A pasted link or the back button changes the hash without reloading the page
  window.addEventListener("hashchange", () => { readHash(); renderAll(); });

  let rt;
  window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => { if (currentTab() === "similar") renderSimilar(); }, 150); });
}

function downloadCsv() {
  const cols = ["meeting_date", "venue_name", "venue_raw", "session", "ir_category", "race_number", "race_name", "distance_m",
                "class_code", "class_type", "rating_max", "age_label", "sex_code", "prizemoney", "vobis_silver", "vobis_gold",
                "vobis_platinum", "set_weights", "handicap", "race_kind", "entries_close", "acceptances", "rc_status", "rc_flag", "edition_id"];
  const q = (v) => v == null ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v);
  const csv = [cols.join(","), ...lastExplore.map((r) => cols.map((c) => q(r[c])).join(","))].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = `vic_races_${todayIso()}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

load();
