// Opens a Brave tab over CDP WITHOUT bringing it to the front (Target.createTarget, background: true).
// export: openBackgroundTab(url) → {id, webSocketDebuggerUrl}; closeTab(id)
const base = "http://127.0.0.1:9222";
export async function openBackgroundTab(url = "about:blank") {
  const { webSocketDebuggerUrl } = await (await fetch(`${base}/json/version`)).json();
  const ws = new WebSocket(webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  const res = await new Promise((resolve) => {
    ws.onmessage = (ev) => { const m = JSON.parse(ev.data); if (m.id === 1) resolve(m); };
    ws.send(JSON.stringify({ id: 1, method: "Target.createTarget", params: { url, background: true, newWindow: false } }));
  });
  ws.close();
  const id = res.result.targetId;
  const list = await (await fetch(`${base}/json/list`)).json();
  const t = list.find((x) => x.id === id);
  return { id, webSocketDebuggerUrl: t.webSocketDebuggerUrl };
}
export async function closeTab(id) { await fetch(`${base}/json/close/${id}`); }
