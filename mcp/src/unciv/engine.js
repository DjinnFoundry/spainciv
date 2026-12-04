// Unciv's own engine, headless, through UncivBridge.java (beside this file): a released Unciv.jar (pinned below, checked by its
// SHA-256), its rulesets extracted into the engine folder (console-mode Unciv reads ./jsons and ./mods), the spainciv
// mod beside them, and the bridge compiled with javac the first time. Needs a JDK (java, javac and jar) on PATH or in
// $JAVA_HOME. Everything lives under $SPAINCIV_UNCIV_HOME (default ~/.local/share/spainciv-mcp/unciv):
//   engine/Unciv.jar, engine/jsons/, engine/mods/Spainciv Unciv/, engine/classes/   the engine
//   server/                                                                        the multiplayer files
//   agent.json                                                                     the agent's Unciv user id
import { execFile } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { access, mkdir, readFile, readdir, rename, rm, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const run = promisify(execFile);

/** The Unciv release the bridge is built and tested against (published 30 Nov 2026). */
export const UNCIV = Object.freeze({
  version: "5.0.4",
  url: "https://github.com/yairm210/Unciv/releases/download/5.0.4/Unciv.jar",
  sha256: "fbf9934186a9f3180dfe7bbc1f3a5c8bd9cd6c170540d940f0185f1a438379f6",
});
/** The mod as Unciv's mod manager installs it: the repository's default branch, in a folder named after the repo
 *  with its dashes as spaces (Unciv's Github.kt). */
export const MOD = Object.freeze({
  repo: "DjinnFoundry/Spainciv-Unciv", folder: "Spainciv Unciv",
  zip: "https://codeload.github.com/DjinnFoundry/Spainciv-Unciv/zip/refs/heads/main", map: "España",
});

// Beside this module in the source, beside the bundle in the package (scripts/build.js copies it).
const BRIDGE = fileURLToPath(new URL("./UncivBridge.java", import.meta.url));

export const uncivHome = (env = process.env) => env.SPAINCIV_UNCIV_HOME
  || join(env.XDG_DATA_HOME || join(homedir(), ".local", "share"), "spainciv-mcp", "unciv");

/** The first entry of an archive's listing that would land outside the folder it is unzipped into («zip slip»): an
 *  absolute path, a drive letter or a «..» step. null when every entry stays inside. */
export const unsafeEntry = (names) => names.find((e) => /^[\\/]/.test(e) || /^[A-Za-z]:/.test(e) || e.split(/[\\/]/).includes("..")) ?? null;

/** The most a download may weigh (Unciv.jar 5.0.4 is 58 MB; the mod's archive less). */
export const MAX_DOWNLOAD = 256 * 1024 * 1024;

const exists = (p) => access(p).then(() => true, () => false);
const sha256 = (buf) => createHash("sha256").update(buf).digest("hex");

export function createEngine({ home = uncivHome(), env = process.env, fetchImpl = globalThis.fetch, bridgeSource = BRIDGE } = {}) {
  const dir = join(home, "engine"), serverDir = join(home, "server");
  const jar = env.UNCIV_JAR || join(dir, "Unciv.jar");
  const bin = (tool) => (env.JAVA_HOME ? join(env.JAVA_HOME, "bin", tool) : tool);
  const classes = join(dir, "classes");

  async function download(url, to, sha = null) {
    const res = await fetchImpl(url, { headers: { "user-agent": "spainciv-mcp" } });
    if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
    if (Number(res.headers.get("content-length")) > MAX_DOWNLOAD) throw new Error(`${url}: over ${MAX_DOWNLOAD} bytes`);
    const buf = Buffer.from(await res.arrayBuffer());
    if (buf.length > MAX_DOWNLOAD) throw new Error(`${url}: over ${MAX_DOWNLOAD} bytes`);
    if (sha && sha256(buf) !== sha) throw new Error(`${url}: SHA-256 ${sha256(buf)} is not the pinned ${sha}`);
    await mkdir(dirname(to), { recursive: true });
    await writeFile(`${to}.part`, buf);
    await rename(`${to}.part`, to);
  }

  /** Unzips `zip` into `into` with the JDK's own jar tool (no unzip needed on any system with the JDK). */
  const unzip = async (zip, into, entries = []) => {
    await mkdir(into, { recursive: true });
    await run(bin("jar"), ["xf", zip, ...entries], { cwd: into, maxBuffer: 1 << 26 });
  };

  return {
    home, dir, serverDir, jar,

    /** What is in place and what is missing, without changing anything. */
    async status() {
      const java = await run(bin("java"), ["-version"]).then((r) => (r.stderr || r.stdout).split("\n")[0], () => null);
      const javac = await run(bin("javac"), ["-version"]).then((r) => (r.stdout || r.stderr).trim(), () => null);
      return { home, java, javac, jar: (await exists(jar)) ? jar : null, rulesets: await exists(join(dir, "jsons")),
        mod: await exists(join(dir, "mods", MOD.folder, "maps", MOD.map)), bridge: await exists(join(classes, "UncivBridge.class")),
        unciv_version: env.UNCIV_JAR ? "from UNCIV_JAR (the bridge is tested on " + UNCIV.version + ")" : UNCIV.version };
    },

    /**
     * Puts the engine in place: Unciv.jar (downloaded and checked, unless $UNCIV_JAR names one), its rulesets, the
     * mod (from `modZip`, a local Spainciv-Unciv.zip, else GitHub), and the compiled bridge. Idempotent.
     */
    async setup({ modZip = env.SPAINCIV_UNCIV_MOD || null, refreshMod = false } = {}) {
      const steps = [];
      if (!(await run(bin("javac"), ["-version"]).then(() => true, () => false))) throw new Error("Unciv's engine needs a JDK 17 or newer: java, javac and jar (set JAVA_HOME or put them on PATH)");
      await mkdir(dir, { recursive: true });
      if (!(await exists(jar))) {
        await download(UNCIV.url, jar, UNCIV.sha256);
        steps.push(`downloaded Unciv ${UNCIV.version} (SHA-256 checked)`);
      }
      if (!(await exists(join(dir, "jsons")))) {
        await unzip(jar, dir, ["jsons"]);
        steps.push("extracted Unciv's rulesets");
      }
      const modDir = join(dir, "mods", MOD.folder);
      if (refreshMod || !(await exists(modDir))) {
        const tmp = join(dir, "mods", ".incoming");
        await rm(tmp, { recursive: true, force: true });
        let zip = modZip && resolve(modZip); // the jar tool runs in another folder
        if (!zip) {
          zip = join(dir, "mod.zip");
          await download(MOD.zip, zip);
        }
        // The mod is the repository's default branch, not a pinned file: its archive is checked before it is unzipped.
        const listing = await run(bin("jar"), ["tf", zip], { maxBuffer: 1 << 26 });
        const bad = unsafeEntry(String(listing.stdout).split(/\r?\n/).filter(Boolean));
        if (bad) throw new Error(`${zip}: the entry «${bad}» would land outside the mod's folder; not installed`);
        await unzip(zip, tmp);
        // A local build holds «Spainciv Unciv/»; GitHub's archive «Spainciv-Unciv-main/».
        const [top] = (await readdir(tmp)).filter((n) => !n.startsWith("."));
        await rm(modDir, { recursive: true, force: true });
        await rename(join(tmp, top), modDir);
        await rm(tmp, { recursive: true, force: true });
        steps.push(`installed the mod from ${modZip ? modZip : MOD.repo}`);
      }
      const source = await readFile(bridgeSource);
      const stamp = join(classes, "source.sha256");
      if ((await readFile(stamp, "utf8").catch(() => "")) !== sha256(source)) {
        await rm(classes, { recursive: true, force: true });
        await mkdir(classes, { recursive: true });
        await run(bin("javac"), ["-cp", jar, "-d", classes, bridgeSource], { maxBuffer: 1 << 24 });
        await writeFile(stamp, sha256(source));
        steps.push("compiled the bridge");
      }
      await mkdir(serverDir, { recursive: true });
      return { ...(await this.status()), steps };
    },

    /** One bridge command: its JSON answer, or an Error with Unciv's message. */
    async bridge(args) {
      const { stdout } = await run(bin("java"), ["-Djava.awt.headless=true", "-cp", `${jar}${process.platform === "win32" ? ";" : ":"}${classes}`, "UncivBridge", ...args],
        { cwd: dir, maxBuffer: 1 << 26, timeout: 10 * 60 * 1000 }).catch((err) => ({ stdout: err.stdout || "", err }));
      const line = String(stdout).trim().split("\n").filter((l) => l.startsWith("{")).at(-1);
      const out = line ? JSON.parse(line) : { ok: false, error: "the engine printed nothing" };
      if (!out.ok) throw new Error(`Unciv: ${out.error}`);
      return out;
    },

    /** The agent's Unciv user id, made once: Unciv tells whose turn it is by this id. */
    async agentId() {
      const file = join(home, "agent.json");
      const got = await readFile(file, "utf8").then(JSON.parse).catch(() => null);
      if (got?.userId) return got.userId;
      const userId = randomUUID();
      await mkdir(home, { recursive: true });
      await writeFile(file, JSON.stringify({ userId }));
      return userId;
    },

    /** Writes JSON for a bridge command into the engine folder and returns its path. */
    async scratch(name, obj) {
      const p = join(dir, `${name}.${process.pid}.json`);
      await writeFile(p, JSON.stringify(obj));
      return p;
    },
  };
}
