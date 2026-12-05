"""A small DOM for extensions that build their markup with createElement (tests/test_credits_js.py,
tests/test_welcome_js.py, tests/test_topbar_js.py): elements with classes, attributes, children (appended or inserted
before another), focus, events that go through the document's capture listeners, then bubble from the target to the
document and the window, until one stops them (`fire(el, type, init)` returns the event, with `stopped` and
`defaultPrevented`), and querySelector(All) for simple compound selectors (`tag`, `#id`, `.class`, `[attr]`,
`[attr="v"]`, comma lists); `dataset` writes `data-*` attributes. Goes before the modules under test are imported."""

DOM = """
const docListeners = {}, docCapture = {}, winListeners = {};
const capture = (o) => o === true || !!o?.capture;
class El {
  constructor(tag) {
    Object.assign(this, { tagName: String(tag).toUpperCase(), children: [], parentNode: null, attrs: {}, listeners: {},
                          hidden: false, className: '', textContent: '', innerHTML: '', style: {}, type: '' });
    const attr = (k) => 'data-' + String(k).replace(/[A-Z]/g, (c) => '-' + c.toLowerCase());
    this.dataset = new Proxy({}, { get: (_, k) => this.attrs[attr(k)], set: (_, k, v) => ((this.attrs[attr(k)] = String(v)), true) });
  }
  get id() { return this.attrs.id ?? ''; }
  set id(v) { this.attrs.id = String(v); }
  get classList() {
    const el = this, set = () => new Set(el.className.split(/\\s+/).filter(Boolean)), put = (s) => (el.className = [...s].join(' '));
    return { add: (...c) => { const s = set(); c.forEach((x) => s.add(x)); put(s); },
             remove: (...c) => { const s = set(); c.forEach((x) => s.delete(x)); put(s); },
             contains: (c) => set().has(c),
             toggle: (c, on) => { const s = set(); on = on ?? !s.has(c); on ? s.add(c) : s.delete(c); put(s); return on; } };
  }
  setAttribute(k, v) { if (k === 'class') this.className = String(v); else this.attrs[k] = String(v); }
  getAttribute(k) { return k === 'class' ? this.className : this.attrs[k] ?? null; }
  hasAttribute(k) { return this.getAttribute(k) != null; }
  removeAttribute(k) { delete this.attrs[k]; }
  appendChild(c) { c.remove(); c.parentNode = this; this.children.push(c); return c; }
  insertBefore(c, ref) {
    c.remove();
    c.parentNode = this;
    const k = ref ? this.children.indexOf(ref) : -1;
    this.children.splice(k < 0 ? this.children.length : k, 0, c);
    return c;
  }
  append(...cs) { for (const c of cs) this.appendChild(typeof c === 'string' ? Object.assign(new El('#text'), { textContent: c }) : c); }
  remove() {
    const p = this.parentNode;
    if (!p) return;
    p.children.splice(p.children.indexOf(this), 1);
    this.parentNode = null;
  }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  removeEventListener(t, f) { this.listeners[t] = (this.listeners[t] || []).filter((g) => g !== f); }
  focus() { document.activeElement = this; }
  blur() { if (document.activeElement === this) document.activeElement = body; }
  click() { return fire(this, 'click'); }
  get text() { return this.textContent + this.children.map((c) => c.text).join(''); }
  matches(sel) {
    return sel.split(',').some((one) => {
      const s = one.trim();
      const tag = /^[a-z]+/i.exec(s)?.[0];
      if (tag && this.tagName !== tag.toUpperCase()) return false;
      for (const [, id] of s.matchAll(/#([\\w-]+)/g)) if (this.id !== id) return false;
      for (const [, c] of s.matchAll(/\\.([\\w-]+)/g)) if (!this.classList.contains(c)) return false;
      for (const [, k, v] of s.matchAll(/\\[([\\w-]+)(?:="([^"]*)")?\\]/g)) if (v == null ? !this.hasAttribute(k) : this.getAttribute(k) !== v) return false;
      return true;
    });
  }
  querySelectorAll(sel) {
    const out = [];
    const walk = (n) => n.children.forEach((c) => { if (c.matches(sel)) out.push(c); walk(c); });
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] ?? null; }
  closest(sel) { for (let x = this; x instanceof El; x = x.parentNode) if (x.matches(sel)) return x; return null; }
}
function fire(target, type, init = {}) {
  const ev = { type, target, key: init.key, shiftKey: !!init.shiftKey, defaultPrevented: false, stopped: false,
               preventDefault() { this.defaultPrevented = true; }, stopPropagation() { this.stopped = true; } };
  const run = (list) => { if (!ev.stopped) (list || []).slice().forEach((f) => f(ev)); };
  run(docCapture[type]);
  for (let x = target; x instanceof El; x = x.parentNode) run(x.listeners[type]);
  run(docListeners[type]);
  run(winListeners[type]);
  return ev;
}
const body = new El('body');
globalThis.document = {
  body, activeElement: body, hidden: false,
  createElement: (tag) => new El(tag),
  getElementById: (id) => body.querySelector(`#${id}`),
  querySelector: (s) => body.querySelector(s),
  querySelectorAll: (s) => body.querySelectorAll(s),
  contains: (n) => body.contains(n),
  addEventListener: (t, f, o) => ((capture(o) ? docCapture : docListeners)[t] ||= []).push(f),
  removeEventListener: (t, f, o) => { const m = capture(o) ? docCapture : docListeners; m[t] = (m[t] || []).filter((g) => g !== f); },
};
globalThis.window = globalThis;
window.addEventListener = (t, f) => (winListeners[t] ||= []).push(f);
window.removeEventListener = (t, f) => (winListeners[t] = (winListeners[t] || []).filter((g) => g !== f));
globalThis.location = { pathname: '/', search: '', hash: '' };
const el = (tag, attrs = {}, ...kids) => { const e = new El(tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); e.append(...kids); return e; };
const out = (x) => console.log(JSON.stringify(x));
"""
