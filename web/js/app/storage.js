// The page's localStorage, or null where a sandbox forbids even reading the property (a blocked iframe, some privacy
// modes). Each caller still wraps getItem/setItem in try/catch: storage that exists can refuse a write.
export function safeStorage() {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}
