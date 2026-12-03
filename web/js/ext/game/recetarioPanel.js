// The recetario in the «Tres ciudades» tab: a site's or border hex's line in the preview, the section under the
// city cards (what the land gives, the recipes made, the near misses), the collection kept in localStorage with its
// «Fuera del recetario» fold, the log lines, the share line and the rules paragraph. partidaPanel.js imports this
// module the first time the tab opens, only on a map whose data has recetario.json, and calls the hooks below; the
// model is recetario.js. It draws nothing on the map (DECISIONS A220).
import { esc } from "../../format.js";
import { t } from "../../i18n.js";
import * as stored from "../../gameStore.js";
import * as R from "./recetario.js";

const WIKIDATA = "https://www.wikidata.org/wiki/";

/**
 * The recetario of the tab, on the game's data and recetario.json. Returns the hooks partidaPanel.js calls:
 * {preview(game, cells), html(game), log(game), shareLine(game), rulesHtml(), record(game), wire(root, rerender)}.
 */
export function recetarioSection(app, data, doc) {
  const rd = R.recetarioData(doc, data);
  const provinces = new Map((app.data.states || []).map((s) => [s.fips, s.name]));
  let open = false; // the collection is shown in place of the section

  const collection = () => R.normalize(stored.loadSaved(R.STORE), rd);
  const lensButton = (id) => (id && app.lensById.has(id) ? `<button type="button" class="adv-mini pt-lens" data-lens="${esc(id)}">${esc(t("game.pt.lens"))}</button>` : "");
  const chip = (p) => `<span class="rc-chip">${esc(R.productText(p))}</span>`;
  const emojis = (r) => rd.products.filter((p) => r.products.includes(p.id)).map((p) => `<span title="${esc(p.name)}">${p.emoji}</span>`).join("");

  // A discovered card: the name, the day, the ingredients (local ones with their products' emoji, the pantry apart),
  // the provinces of the Spanish Wikipedia and the link to the item.
  function card(r, got) {
    if (!got) {
      return `<li class="rc-card"><span class="rc-name">${esc(r.name)}</span>
        <span class="rc-needs">${r.zone != null ? esc(t("game.rc.zoneShort")) : emojis(r)}</span></li>`;
    }
    const local = r.ingredients.filter((i) => i.products.length), pantry = r.ingredients.filter((i) => !i.products.length);
    const mark = (i) => rd.products.filter((p) => i.products.includes(p.id)).map((p) => p.emoji).join("");
    const where = r.provinces.map((f) => provinces.get(f)).filter(Boolean);
    return `<li class="rc-card got"><span class="rc-name">${esc(r.name)}</span>
      <span class="muted rc-day">${esc(got.m === "d" ? t("game.rc.dayDaily", { d: got.d }) : t("game.rc.dayFree"))}</span>
      ${local.length ? `<p class="rc-ing">${local.map((i) => `${mark(i)} ${esc(i.name)}`).join(" · ")}</p>` : ""}
      ${pantry.length ? `<p class="rc-ing muted">${esc(t("game.rc.pantry", { list: pantry.map((i) => i.name).join(" · ") }))}</p>` : ""}
      ${r.zone != null ? `<p class="muted">${esc(t("game.rc.zone"))}</p>` : ""}
      ${where.length ? `<p class="muted">${esc(t("game.rc.wiki", { list: where.join(", ") }))}</p>` : ""}
      <a class="rc-link" href="${WIKIDATA}${esc(r.qid)}" target="_blank" rel="noopener">${esc(t("game.rc.wikidata"))}</a></li>`;
  }

  function collectionHtml() {
    const v = R.collectionView(rd, collection());
    return `<div class="rc-book">
      <button type="button" class="btn rc-toggle" aria-expanded="true">${esc(t("game.rc.close"))}</button>
      <h4>${esc(t("game.rc.book"))} <span class="pt-chip">${esc(t("game.rc.count", { got: v.got, total: v.total }))}</span></h4>
      ${v.groups.map((g) => `<section class="rc-group"><h5>${esc(t(`game.rc.kind.${g.kind}`))} <span class="muted">${esc(t("game.rc.count", { got: g.got, total: g.total }))}</span></h5>
        <ul class="rc-cards">${g.cards.map((c) => card(c.recipe, c.got)).join("")}</ul></section>`).join("")}
      ${v.outside.length ? `<details class="rc-outside"><summary>${esc(t("game.rc.outside"))}</summary>
        <p class="muted">${esc(t("game.rc.outsideNote"))}</p>
        <ul>${v.outside.map((o) => `<li><a href="${WIKIDATA}${esc(o.qid)}" target="_blank" rel="noopener">${esc(o.name)}</a> <span class="muted">${esc(t(`game.rc.reason.${o.reason}`))}</span></li>`).join("")}</ul></details>` : ""}</div>`;
  }

  function sectionHtml(g) {
    const v = R.collectionView(rd, collection());
    const toggle = `<button type="button" class="btn rc-toggle" aria-expanded="false">${esc(t("game.rc.open", { got: v.got, total: v.total }))}</button>`;
    if (!g.cities.length) return toggle;
    const have = R.available(rd, g), found = R.discoveries(rd, g), misses = R.nearMisses(rd, g);
    return `<h4>${esc(t("game.rc.title"))}</h4>
      <p class="rc-sub">${esc(t("game.rc.land"))}</p>
      <div class="pt-chips">${rd.productsOf(have.mask).map(chip).join("") || `<span class="muted">${esc(t("game.rc.noLand"))}</span>`}</div>
      ${found.length ? `<details class="rc-found"><summary>${esc(t("game.rc.found"))} <span class="pt-chip">${found.length}</span></summary>
        <p>${found.map((d) => esc(d.recipe.name)).join(" · ")}</p></details>` : `<p class="muted">${esc(t("game.rc.none"))}</p>`}
      ${misses.length ? `<ul class="pt-res">${misses.map((m) => `<li><span>${esc(R.missLine(m))}</span>${lensButton(m.product.lens)}</li>`).join("")}</ul>` : ""}
      ${toggle}`;
  }

  return {
    /** The preview's lines for `cells` (a site's ring, a border hex): what they bring, the recipes they would make. */
    preview: (g, cells) => R.bringsLines(R.hexBrings(rd, g, cells)).map((s) => `<p class="rc-brings">${esc(s)}</p>`).join(""),
    /** The section under the city cards, or the collection when it is open. */
    html: (g) => `<section class="rc" aria-label="${esc(t("game.rc.book"))}">${open ? collectionHtml() : sectionHtml(g)}</section>`,
    /** The log's lines of the recipes made: [{turn, text}]. */
    log: (g) => R.discoveries(rd, g).map((d) => ({ turn: d.turn, text: R.logLine(d.recipe) })),
    shareLine: (g) => R.shareLine(rd, g),
    rulesHtml: () => `<p>${esc(R.rules(rd).join(" "))}</p>`,
    /** The game's recipes into the collection (an own daily or free game). */
    record(g) {
      const now = collection(), next = R.addDiscoveries(now, g, R.discoveries(rd, g));
      if (Object.keys(next).length !== Object.keys(now).length) stored.save(next, R.STORE);
    },
    wire(root, rerender) {
      root?.querySelectorAll(".rc-toggle").forEach((b) => (b.onclick = () => {
        open = !open;
        rerender();
        root.querySelector(".rc")?.scrollIntoView?.({ block: "start" });
      }));
    },
  };
}
