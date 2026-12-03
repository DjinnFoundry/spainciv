// The column of small cards at the top left of the map (the explore panel, the «España ahora» card): one fixed column
// they stack in, so two never overlap (web/css/style.css .map-cards). Without a full DOM (node tests) a card goes to the
// body.

/** The column's element, made the first time a card asks for it. */
export function mapCards() {
  const doc = globalThis.document;
  if (typeof doc?.getElementById !== "function") return doc?.body;
  let col = doc.getElementById("map-cards");
  if (!col) {
    col = doc.createElement("div");
    col.id = "map-cards";
    col.className = "map-cards";
    doc.body.appendChild(col);
  }
  return col;
}
