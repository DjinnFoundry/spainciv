// Which focused element keeps the arrow keys instead of letting main.js pan the map: a slider steps with them, the
// pop-ups move their own focus, and in a panel (a lens dock, the City view's legend, the city panel) the control uses
// them or the browser scrolls the panel.
export const ARROW_OWNERS = "#lens-picker, #share-pop, #yield-report, .app-dock, .cv-maplegend, #city-panel";

export const ownsArrows = (el) =>
  !!el && el !== globalThis.document?.body && (el.getAttribute?.("role") === "slider" || !!el.closest?.(ARROW_OWNERS));
