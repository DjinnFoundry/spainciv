// English strings of the pantry (web/js/ext/despensa and the prosperity advisor's pantry section; see web/js/i18n.js).
// "despensa.article.<code>" is the article a community's name takes inside a sentence ("in the Basque Country"),
// empty where it takes none.
const ARTICLES = { "04": "the", "05": "the", "10": "the", "13": "the", "14": "the", "16": "the" };
const CODES = Array.from({ length: 19 }, (_, i) => String(i + 1).padStart(2, "0"));

export default {
  ...Object.fromEntries(CODES.map((c) => [`despensa.article.${c}`, ARTICLES[c] ?? ""])),
  "despensa.title": "Pantry",
  "despensa.close": "Close the pantry (Esc)",
  "despensa.loading": "Loading the pantry…",
  "despensa.loadError": "The pantry could not be loaded.",
  "despensa.sub": "What households buy or take home, per person a year, in {year}",
  "despensa.pick": "Food",
  "despensa.spain": "Spain",
  "despensa.ranked": "By community, {year}",
  "despensa.flyTo": "Show the community on the map",
  "despensa.exact": "Exact figures",
  "despensa.tableCaption": "MAPA's figures: {unit}",
  "despensa.source": "Source: MAPA, household food consumption panel {first}-{last}; updated {updated}.",
  "despensa.key": "{food} per person",
  "despensa.amount.kg": "{v} kg",
  "despensa.amount.l": "{v} l",
  "despensa.amount.u": "{v} eggs",
  // Under the lens's own line, which already gives the figure and its unit.
  "despensa.tip": "{place} · {first}–{last}: {series} · Spain {spain}",
  "despensa.say.kg": "In {year}, households in {place} bought {fig} kilos of {food} per person to take home, more than in any other community.",
  "despensa.say.l": "In {year}, households in {place} bought {fig} litres of {food} per person to take home, more than in any other community.",
  "despensa.say.u": "In {year}, households in {place} bought {fig} eggs per person to take home, more than in any other community.",
};
