// Spanish strings of the pantry (web/js/ext/despensa and the prosperity advisor's pantry section; see web/js/i18n.js).
// The food names and the community names come from despensa.json; "despensa.article.<code>" is the article a
// community's name takes inside a sentence («en el País Vasco»), empty where it takes none.
const ARTICLES = { "04": "las", "10": "la", "13": "la", "14": "la", "16": "el" };
const CODES = Array.from({ length: 19 }, (_, i) => String(i + 1).padStart(2, "0"));

export default {
  ...Object.fromEntries(CODES.map((c) => [`despensa.article.${c}`, ARTICLES[c] ?? ""])),
  "despensa.title": "Despensa",
  "despensa.close": "Cerrar la despensa (Esc)",
  "despensa.loading": "Cargando la despensa…",
  "despensa.loadError": "No se ha podido cargar la despensa.",
  "despensa.sub": "Lo que los hogares compran o llevan a casa, por persona y año, en {year}",
  "despensa.pick": "Alimento",
  "despensa.spain": "España",
  "despensa.ranked": "Por comunidad, {year}",
  "despensa.flyTo": "Ver la comunidad en el mapa",
  "despensa.exact": "Cifras exactas",
  "despensa.tableCaption": "Cifras del MAPA: {unit}",
  "despensa.source": "Fuente: MAPA, Panel de consumo alimentario en hogares {first}-{last}; actualizado el {updated}.",
  "despensa.key": "{food} por persona",
  "despensa.amount.kg": "{v} kg",
  "despensa.amount.l": "{v} l",
  "despensa.amount.u": "{v} huevos",
  // Under the lens's own line, which already gives the figure and its unit.
  "despensa.tip": "{place} · {first}–{last}: {series} · España {spain}",
  // One rounded figure (A129): the community that buys most of the food in the latest year.
  "despensa.say.kg": "En {year}, en {place} se compraron {fig} kilos de {food} por persona para casa, más que en ninguna otra comunidad.",
  "despensa.say.l": "En {year}, en {place} se compraron {fig} litros de {food} por persona para casa, más que en ninguna otra comunidad.",
  "despensa.say.u": "En {year}, en {place} se compraron {fig} huevos por persona para casa, más que en ninguna otra comunidad.",
};
