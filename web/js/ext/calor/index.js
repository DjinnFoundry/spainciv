// The deaths MoMo attributes to heat, by province and day of each summer, on a map whose data has calor.json (Spain;
// DECISIONS E704-E706, A394-A396).
//
//   lens "calor" in the hazards group, after AEMET's warnings (or the reservoirs): each land hex takes its province's
//     heat-attributed deaths from 16 May to the chosen day per 100,000 residents, on one sqrt scale for every summer;
//     its tooltip names the province and says the deaths to that day and on it, AEMET's heat warning that day and
//     whether MoMo still corrects it
//   mode "calor" (app/lensPanel.js): the standing lead (an estimate, not a count), Spain to that day, the day control
//     (../week.js on daily dates: ◀ ▶ a day, PageUp/PageDown a summer, play «día a día» to the summer's last day), the
//     summer's daily line for Spain or a province (a click on the map or the alphabetical picker) with AEMET's orange
//     and red heat warnings under it, Spain's summers side by side, the exact figures, the notes and the links. No list
//     of provinces in any order of value, anywhere (E706).
//   URL hash: #lens=calor&calor_dia=2022-07-19; the last day of the data, where the panel opens, is not written, and a
//     day outside the summers is ignored
// calor.json loads the first time the lens opens. A new day replaces the lens's values and repaints with refreshLens()
// only, throttled by ../week.js's painter while the slider drags, so A18 and A26 stay intact.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int } from "../../format.js";
import { bindWeekControls, isoDay, parseWeek, syncWeekControls, weekControls, weekPainter } from "../week.js";
import { player as makePlayer, syncPlayControl } from "../playback.js";
import * as M from "./model.js";

const FILE = "calor";
const MODE = "calor";
const LENS_ID = "calor";
const HASH_KEY = "calor_dia";
const PLAY_MS = 260; // a day a step while «día a día» plays at ×1
// Warm and sober (OKLCH hue 60→85): lightness rises evenly from 0.42 to 0.88 and chroma from 0.04 to 0.135, so the
// bottom is a quiet brown (a zero takes it, and it must not pass for the grey outside the country) and the top a pale
// amber, with no alarm red and nothing of the warnings' ramp. DECISIONS E704.
const RAMP = ["#5e4837", "#795c40", "#947049", "#b08751", "#cb9e58", "#e6b65f", "#ffd066"];
const LINE = "#ffd066", ORANGE = "#e08a3c", RED = "#c2453a", NO_ARCHIVE = "rgba(201,164,92,.12)";
const CHART = { w: 328, h: 150, top: 12, left: 30, right: 6, line: 100, strip: [108, 126], axis: 140 };

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const provinceOf = (i) => (i >= 0 && w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null);
  const provinceName = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  const nameOf = (code) => (code === M.SPAIN ? t("calor.spain") : provinceName.get(code) ?? code);
  const fmt = (iso, opts) => new Intl.DateTimeFormat(country().locale, { ...opts, timeZone: "UTC" }).format(new Date(iso + "T00:00:00Z"));
  const longDay = (iso, year = true) => fmt(iso, { day: "numeric", month: "long", ...(year ? { year: "numeric" } : {}) });

  const anchor = app.lensById.get("avisos") ?? app.lensById.get("embalses") ?? app.lensById.get("wildfires");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "hazards", name: t("calor.lens"), emoji: "🌡️", format: "float", decimals: 1,
    scale: "sqrt", domain: [0, 50], higher_is: "bad", unit: t("calor.unit"), source: "isciii_momo",
    description: t("calor.desc"), ramp: RAMP, values: new Array(n).fill(null), null_label: t("calor.loading"),
    click_hint: t("calor.clickHint"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let doc = null, codes = [], cells = null, byCode = new Map();
  let day = null, wanted = null, picked = M.SPAIN, token = 0, dock = null, mark = null, charted = null;
  let chartX = () => 0; // the chart's x of a day of the summer drawn

  const span = (k) => {
    const [a] = M.summerSpan(doc, k);
    return a === k ? longDay(doc.dates[k]) : t("calor.span", { from: longDay(doc.dates[a], false), to: longDay(doc.dates[k]) });
  };
  const yearOf = (k) => doc.summers[M.summerOf(doc, k)];

  // --- the lens ----------------------------------------------------------------------------------------------------
  function draw() {
    M.hexValues(doc, day, cells, codes, lens.values);
    lens.heading = t("calor.heading", { span: span(day) });
    if (ours()) app.refreshLens();
  }
  const painter = weekPainter(draw);

  lens.tip = (i) => {
    const code = provinceOf(i);
    if (!code || !doc || day == null) return null;
    const lines = M.tipLines(doc, day, code, lang(), t);
    return lines.length ? [t("calor.tip", { name: nameOf(code), span: span(day) }), ...lines] : null;
  };

  // --- the panel ---------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, lens, {
    mode: MODE, width: 360, label: t("calor.mode"),
    open(d) {
      dock = d;
      dock.innerHTML = `${panelHead(t("calor.mode"), t("calor.close"))}<p class="muted">${esc(t("calor.loading"))}</p>`;
      load(++token);
    },
    close() {
      token++;
      player.stop();
      painter.cancel();
      unmark();
      wanted = null;
      day = null; // a later opening without a day in its link starts on the last one
      dock = null;
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    if (!data?.dates?.length) {
      dock.innerHTML = `${panelHead(t("calor.mode"), t("calor.close"))}<p class="muted">${esc(t("calor.loadError"))}</p>`;
      return;
    }
    if (!doc) {
      doc = M.prepare(data);
      codes = Object.keys(doc.provinces);
      cells = M.cellIndex(n, provinceOf, codes);
      byCode = new Map(codes.map((c) => [c, []]));
      cells.forEach((j, i) => j >= 0 && byCode.get(codes[j]).push(i));
      lens.domain = doc.domain;
      lens.scale_text = t("calor.scale", { top: int(doc.domain[1]) });
      lens.null_label = null;
    }
    const asked = wanted != null ? parseWeek(wanted, doc.dates, 1) : null;
    wanted = null;
    day = asked ?? day ?? doc.dates.length - 1;
    build();
    update();
    painter.now();
    app.hash.update();
  }

  function setDay(k, { final = true, keepPlay = false } = {}) {
    if (!doc || k == null || k < 0 || k >= doc.dates.length) return;
    if (!keepPlay) player.stop();
    if (k !== day) {
      day = k;
      update();
      app.hash.update();
    }
    painter.schedule(final);
  }

  app.hash.register(HASH_KEY, {
    get: () => (!panel.dock ? null : doc && day != null ? (day === doc.dates.length - 1 ? null : doc.dates[day]) : wanted),
    set(v) {
      if (v == null || !isoDay(v) || app.hash.value("lens") !== LENS_ID) return;
      if (!doc) {
        wanted = v;
        return;
      }
      const k = parseWeek(v, doc.dates, 1);
      if (k != null) setDay(k);
    },
  });

  // --- day by day: from the day shown to its summer's last (from the summer's first when it is there) -------------
  const player = makePlayer({ ms: PLAY_MS, step: (k) => setDay(k, { keepPlay: true }), sync: (on) => syncPlay(on) });
  const syncPlay = (on = player.on) => dock && syncPlayControl(dock, on, t("calor.play"));
  function toggle() {
    if (player.on) return player.stop();
    const [a, end] = M.summerSpan(doc, day);
    let k = day >= end ? a - 1 : day;
    player.start({ next: () => (k < end ? ++k : null), last: (j) => j === end });
  }

  // --- a province for the chart --------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function pick(code) {
    picked = code;
    unmark();
    const list = code === M.SPAIN ? null : byCode.get(code);
    if (list?.length) app.setHighlight((mark = { cells: new Set(list) }));
    charted = null;
    update();
  }
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc) return false;
    const code = provinceOf(ev.city ? ev.city.cell : ev.cell);
    if (code) pick(code);
    return true;
  });

  // --- the dock ------------------------------------------------------------------------------------------------
  const q = (sel) => dock.querySelector(sel);

  function build() {
    if (!dock) return;
    const labels = { slider: t("calor.slider"), prev: t("calor.prev"), next: t("calor.next"), year: t("calor.year"),
      playTitle: t("calor.playTitle") };
    const options = M.provinceOptions(codes.map((c) => [c, nameOf(c)]), country().locale, t("calor.spain"))
      .map(([c, name]) => `<option value="${esc(c)}">${esc(name)}</option>`).join("");
    dock.innerHTML = `
      <div class="wk-top">${panelHead("", t("calor.close"))}
      <p class="wk-big"><span class="wk-where muted" data-where></span></p>
      <p data-spain></p>
      ${weekControls(labels, doc.dates)}</div>
      <p class="cv-caveat">${esc(t("calor.lead"))}</p>
      ${panelKey()}
      <label class="wk-steps"><span class="muted">${esc(t("calor.pick"))}</span>
        <span class="wk-year"><select data-pick aria-label="${esc(t("calor.pick"))}">${options}</select></span></label>
      <p data-picked></p>
      <figure class="wk-chart"><svg viewBox="0 0 ${CHART.w} ${CHART.h}" role="img" data-svg></svg>
        <figcaption class="muted" data-caption></figcaption></figure>
      <h3 class="wk-h3">${esc(t("calor.summers"))}</h3>
      <ol class="wk-list" data-summers></ol>
      <details class="sn-table"><summary>${esc(t("calor.exact"))}</summary><table><tbody data-exact></tbody></table></details>
      <h3 class="wk-h3">${esc(t("calor.notes"))}</h3>
      <ul class="wk-list wk-note muted" data-notes></ul>
      <p class="wk-note" data-links></p>`;
    bindWeekControls(dock, { dates: doc.dates, week: () => day, setWeek: setDay, toggle });
    syncPlay();
    q("[data-pick]").onchange = (e) => pick(e.target.value);
    const svg = q("[data-svg]");
    svg.onclick = (e) => {
      const box = svg.getBoundingClientRect();
      const [a, b] = M.summerSpan(doc, day);
      const x = ((e.clientX - box.left) / box.width) * CHART.w;
      const k = a + Math.round(((x - CHART.left) / (CHART.w - CHART.left - CHART.right)) * Math.max(1, b - a));
      setDay(Math.max(a, Math.min(b, k)));
    };
    q("[data-summers]").onclick = (e) => {
      const y = e.target.closest?.("[data-year]")?.dataset.year;
      if (!y) return;
      const s = doc.summers.indexOf(+y), [a] = M.summerSpan(doc, day);
      const end = (doc.starts[s + 1] ?? doc.dates.length) - 1;
      setDay(Math.min(end, doc.starts[s] + (day - a)));
    };
    const notes = ["model", "estimate", "window", "revisions", "padron", "aemet", "gap", "source"];
    q("[data-notes]").innerHTML = notes.filter((k) => doc.notes[k]).map((k) => `<li>${esc(doc.notes[k])}</li>`).join("");
    charted = null;
  }

  // The line of the summer shown for Spain or the picked province, its AEMET strip and the axis: drawn when the summer
  // or the province changes; a new day inside it moves the cursor only.
  function drawChart() {
    const [a, b] = M.summerSpan(doc, day), year = yearOf(day);
    const s = (picked === M.SPAIN ? doc.spain : doc.provinces[picked]).slice(a, b + 1);
    const top = Math.max(1, ...s);
    const width = CHART.w - CHART.left - CHART.right, len = Math.max(1, b - a);
    const x = (k) => CHART.left + (k / len) * width;
    const y = (v) => CHART.top + (1 - v / top) * (CHART.line - CHART.top);
    const path = s.map((v, k) => `${k ? "L" : "M"}${x(k).toFixed(1)},${y(v).toFixed(1)}`).join("");
    const grid = [0.5, 1].map((p) => `<line class="wk-grid" x1="${CHART.left}" x2="${CHART.w - CHART.right}" y1="${y(p * top)}" y2="${y(p * top)}"/>
      <text class="wk-axis" x="${CHART.left - 4}" y="${y(p * top) + 3}" text-anchor="end">${esc(fixed(p * top, top < 10 ? 1 : 0))}</text>`).join("");
    const months = [];
    for (let k = 0; k <= b - a; k++) if (doc.dates[a + k].endsWith("-01")) months.push(k);
    const axis = months.map((k) => `<text class="wk-axis" x="${x(k)}" y="${CHART.axis}" text-anchor="middle">${esc(fmt(doc.dates[a + k], { month: "short" }))}</text>`).join("");
    const states = s.map((_, k) => M.warning(doc, a + k, picked));
    const cap = picked === M.SPAIN ? Math.max(1, ...states.map((st) => st.o ?? 0)) : states[0].of;
    const [s0, s1] = CHART.strip, bw = Math.max(1, width / (len + 1));
    const strip = states.map((st, k) => {
      const x0 = (x(k) - bw / 2).toFixed(1);
      if (st.state === "noarchive") return `<rect x="${x0}" y="${s0}" width="${bw.toFixed(1)}" height="${s1 - s0}" fill="${NO_ARCHIVE}"/>`;
      if (!st.o) return "";
      const h = M.share(st.o, cap) * (s1 - s0), hr = M.share(st.r, cap) * (s1 - s0);
      return `<rect x="${x0}" y="${(s1 - h).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="${ORANGE}"/>`
        + (st.r ? `<rect x="${x0}" y="${(s1 - hr).toFixed(1)}" width="${bw.toFixed(1)}" height="${hr.toFixed(1)}" fill="${RED}"/>` : "");
    }).join("");
    q("[data-svg]").innerHTML = `${grid}${axis}
      <line x1="${CHART.left}" x2="${CHART.w - CHART.right}" y1="${s1 + 0.5}" y2="${s1 + 0.5}" stroke="rgba(201,164,92,.3)"/>
      ${strip}<path d="${path}" fill="none" stroke="${LINE}" stroke-width="1.5"/>
      <line class="wk-cursor" data-cursor y1="${CHART.top}" y2="${s1}"/>`;
    const name = nameOf(picked);
    q("[data-svg]").setAttribute("aria-label", t("calor.chart", { year, name }));
    const none = states.every((st) => st.state === "noarchive");
    const key = `<span style="color:${ORANGE}">■</span> ${esc(t("calor.strip.orange"))} · <span style="color:${RED}">■</span> ${esc(t("calor.strip.red"))}`;
    q("[data-caption]").innerHTML = `${esc(t("calor.chart", { year, name }))} ${none ? esc(t("calor.strip.noArchive"))
      : `${key}${states.some((st) => st.state === "noarchive") ? ` · <span style="color:${NO_ARCHIVE.replace(".12", ".5")}">■</span> ${esc(t("calor.strip.none"))}` : ""}. `
      + esc(picked === M.SPAIN ? t("calor.strip.spain", { n: int(cap) }) : t("calor.strip.province"))}`;
    charted = `${picked}|${a}`;
    chartX = x;
  }

  function exactRows() {
    const fx = (v) => (v == null ? "–" : t("calor.exact.deaths", { n: fixed(v, 2) }));
    const year = yearOf(day), rows = [];
    for (const code of picked === M.SPAIN ? [M.SPAIN] : [M.SPAIN, picked]) {
      const f = M.figures(doc, day, code), wn = M.warning(doc, day, code), name = nameOf(code);
      rows.push([t("calor.exact.toDate", { name }), fx(f.total)], [t("calor.exact.day", { name }), fx(f.day)],
        [t("calor.exact.rate", { name }), f.rate == null ? "–" : fixed(f.rate, 2)],
        [t("calor.exact.aemet", { name }), wn.o == null ? t("calor.exact.none")
          : t("calor.exact.aemetValue", { o: int(wn.o), of: int(wn.of), r: int(wn.r) })]);
    }
    const outside = String(year) === doc.data_until.slice(0, 4)
      ? t("calor.exact.outsidePartial", { year, date: longDay(doc.data_until) }) : t("calor.exact.outside", { year });
    rows.push([outside, fx(doc.outside[year])], [t("calor.exact.padron"), String(doc.pop_year[year])],
      [t("calor.exact.data"), doc.vintage]);
    return rows.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join("");
  }

  function links(year) {
    const l = doc.links;
    const parts = [[l.panel, t("calor.link.panel")], [l.csv, t("calor.link.csv")], [l.report, t("calor.link.report")]]
      .map(([href, text]) => `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(text)}</a>`);
    if (country().data?.includes("avisos") && String(year) >= doc.avisos.first.slice(0, 4)) {
      parts.push(`<a href="#lens=avisos&amp;avisos_anio=${year}&amp;fenomeno=calor">${esc(t("calor.link.avisos", { year }))}</a>`);
    }
    return parts.join(" · ");
  }

  function update() {
    if (!dock || !doc || day == null || !dock.querySelector("[data-summers]")) return;
    const year = yearOf(day), [a] = M.summerSpan(doc, day), l = lang();
    q(".lens-panel-head h2").textContent = t("calor.title", { year });
    syncWeekControls(dock, day, doc.dates, longDay(doc.dates[day]));
    lens.heading = t("calor.heading", { span: span(day) });
    panel.updateKey(lens, lens.heading);
    q("[data-where]").textContent = t("calor.where", { name: t("calor.spain"), span: span(day) });
    const es = M.figures(doc, day), total = M.sentence(es.total, l);
    q("[data-spain]").textContent = t(`calor.total.${total.key}`, { n: total.n });
    q("[data-pick]").value = picked;
    const f = M.figures(doc, day, picked), rate = M.rateSentence(f.rate, l), d = M.sentence(f.day, l);
    const lines = [t("calor.where", { name: nameOf(picked), span: span(day) }) + "."];
    if (picked !== M.SPAIN) {
      const tt = M.sentence(f.total, l);
      lines.push(t(`calor.total.${tt.key}`, { n: tt.n }));
    }
    if (rate.key !== "zero" && rate.key !== "under") lines.push(t(`calor.rate.${rate.key}`, { n: rate.n }));
    lines.push(t(`calor.day.${d.key}`, { n: d.n }),
      ...(picked === M.SPAIN ? M.spainWarningLines(doc, day, t) : [t(`calor.aviso.${M.warning(doc, day, picked).state}`)]));
    if (M.provisional(doc, day)) lines.push(t("calor.provisional"));
    q("[data-picked]").textContent = lines.join(" ");
    if (charted !== `${picked}|${a}`) drawChart();
    const cur = q("[data-cursor]"), cx = chartX(day - a);
    cur?.setAttribute("x1", cx);
    cur?.setAttribute("x2", cx);
    const totals = M.summerTotals(doc), hi = Math.max(...totals.map((s) => s.total));
    q("[data-summers]").innerHTML = totals.map((s) => `<li><button type="button" class="wk-row wk-fixed" data-year="${s.year}"${s.year === year ? ' aria-current="true"' : ""}>
      <span class="wk-name">${esc(t("calor.summer", { year: s.year }))}</span><span class="wk-val">${esc(int(s.total))}</span>
      <span class="wk-bar"><i style="width:${((100 * s.total) / hi).toFixed(1)}%;background:${RAMP[4]}"></i></span></button></li>`).join("");
    q("[data-exact]").innerHTML = exactRows();
    q("[data-links]").innerHTML = links(year);
  }
}
