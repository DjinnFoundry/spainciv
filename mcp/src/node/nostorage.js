// Node 26 defines a `localStorage` getter that prints an ExperimentalWarning on first read when no --localstorage-file
// is given. The website's modules the server shares read it to remember the visitor's language (web/js/app/country.js);
// the server has no visitor, so the name is defined as absent before they load and nothing reaches stderr.
Object.defineProperty(globalThis, "localStorage", { value: undefined, configurable: true, writable: true });
