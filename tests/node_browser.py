"""A browser for the extensions' index.js in node (tests/test_timeline_js.py, tests/test_novedades_js.py): `window`,
`location`, a history that Back walks (`stack`, `at`; `listeners` holds the window's hashchange and popstate handlers),
`requestAnimationFrame`, and `node()`, an element whose children are plain objects made on first query. Goes after the
test's imports and before app/api.js is imported."""

BROWSER = """
const listeners = {};
const stack = [''];
let at = 0;
Object.assign(globalThis, {
  window: globalThis,
  addEventListener: (type, fn) => (listeners[type] ||= []).push(fn),
  location: { pathname: '/', search: '', hash: '' },
  history: {
    pushState(_, __, url) { stack.splice(++at, Infinity, url.replace(/^[^#]*/, '')); location.hash = stack[at]; },
    replaceState(_, __, url) { stack[at] = url.replace(/^[^#]*/, ''); location.hash = stack[at]; },
  },
  document: { hidden: false, addEventListener() {}, removeEventListener() {} },
  requestAnimationFrame: (f) => setTimeout(f, 0),
  cancelAnimationFrame: clearTimeout,
});
const node = () => {
  const kids = new Map(), classes = new Set(), attrs = {};
  return { classes, attrs, style: {}, hidden: false, innerHTML: '', textContent: '',
           classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c),
                        toggle: (c, on = !classes.has(c)) => (on ? classes.add(c) : classes.delete(c), on) },
           setAttribute: (k, v) => (attrs[k] = String(v)), removeAttribute: (k) => delete attrs[k], querySelectorAll: () => [],
           querySelector: (s) => (kids.has(s) || kids.set(s, node()), kids.get(s)),
           on: [], addEventListener(type, f) { this.on.push(f); }, removeEventListener(type, f) { this.on = this.on.filter((g) => g !== f); } };
};
"""
