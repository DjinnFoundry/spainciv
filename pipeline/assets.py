"""Content-hashed asset URLs for a packaged site (DECISIONS A437), and the module graph of the first load (A438).

A country with a `page` (Spain) is packaged with every file in a folder of the site (scripts, styles, data, the Unciv
page's screenshots) copied to `a/<folder>/<name>.<hash>.<ext>`, where the hash covers the file and everything it
references, so its URL changes whenever what it serves changes and a browser may keep it a year (`_headers`, HEADERS).
What must keep its URL stays where it is and revalidates on every visit, Pages' default: the pages, at the root or in
a folder (the lenses' share pages, lente/<id>.html), the other files at the root (robots.txt, sitemap.xml,
og-image.png, the emblem's icons, the source zip, LICENSE, NOTICE), the Unciv downloads that Unciv and the mod's
repository link to (STABLE), and data/, which the MCP server (mcp/src/node/fetch.js, mcp/worker) and anyone else read
by name; data/ is copied, not moved.

References are rewritten in place, keeping each file's folder under a/, so a relative path still resolves:

* in scripts and styles, every quoted relative path (`"./x.js"`, `"../../../css/x.css"`): static imports, `import()`,
  the extension list of web/js/ext/index.js and the `new URL(…, import.meta.url)` of a stylesheet alike; and `url(…)`
  in styles. A relative path to a file the site does not have stops the package;
* in the pages, `src` and `href` that name a file under a/, from the page's own folder (`../a/…` in lente/).

The data URLs are built in the browser (web/js/app/data.js), so the index page's settings carry `data_hashes`
({path in data/ without .json: hash}) and data.js fetches `a/data/<path>.<hash>.json`; the first paint's preloads point
at the same URLs. The index page also gets a `<link rel="modulepreload">` per entry script (ENTRIES) and per module it
imports statically, directly or not (first_load_modules), so the browser asks for the whole chain at once instead of
one level per round trip. Rewriting the files was chosen over an import map: it works in every browser that runs the
modules (an import map needs Safari 16.4) and covers the stylesheets the scripts link, which an import map does not
see.

Everything here is deterministic: the same files give the same names and bytes.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path, PurePosixPath

from . import play

ASSETS = "a"  # the folder of the hashed copies
DATA = "data"  # copied to a/data/, and kept as it is for those who read it by name
STABLE = frozenset({play.MOD_ZIP, play.MAP_FILE, play.PREVIEW})  # Unciv and the mod's repository link to these
HASH_LEN = 10
TEXT = {".js", ".mjs", ".css"}  # the files whose references are rewritten
IMMUTABLE = "public, max-age=31536000, immutable"
ENTRIES = ("js/boot.js", "js/main.js")  # the index page's module scripts, preloaded with their static imports
# Cloudflare Pages headers: the hashed copies are kept a year; the rest keeps Pages' default, revalidated on each visit.
HEADERS = f"/{ASSETS}/*\n  Cache-Control: {IMMUTABLE}\n"

# A quoted relative path in a script or a style, and a style's url(…).
_QUOTED = re.compile(r"""(["'`])(\.\.?/[^"'`\s$]+)\1""")
_CSS_URL = re.compile(r"""url\(\s*(["']?)([^"')\s]+)\1\s*\)""")
# A static import or re-export: `import … from "x"`, `import "x"`, `export … from "x"`; not `import("x")`.
_STATIC = re.compile(r"""(?:^|[;}\s])(?:import|export)\s*(?:[\w*{}\s,$]+?\s*from\s*)?(["'])([^"']+)\1""", re.M)
_COMMENT = re.compile(r"/\*.*?\*/|(?<![:\"'`\\])//[^\n]*", re.S)
_HTML_REF = re.compile(r'(\s(?:src|href)=")([^"#?:]+)(")')


def _resolve(base: PurePosixPath, ref: str) -> str:
    """`ref` relative to the folder `base`, as a path from the site's root ("" when it climbs above it)."""
    parts: list[str] = []
    for part in (*base.parts, *ref.split("/")):
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                return ""
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def references(rel: str, text: str) -> list[tuple[str, str]]:
    """(as written, path from the root) of each relative reference in the script or style at `rel`."""
    base = PurePosixPath(rel).parent
    found = [m.group(2) for m in _QUOTED.finditer(text)]
    if rel.endswith(".css"):
        found += [m.group(2) for m in _CSS_URL.finditer(text) if not re.match(r"(data:|#|[a-z]+://|/)", m.group(2))]
    return [(ref, _resolve(base, ref)) for ref in dict.fromkeys(found)]


def static_imports(rel: str, text: str) -> list[str]:
    """The modules a script imports statically, as paths from the root, in their order; comments are skipped."""
    base = PurePosixPath(rel).parent
    code = _COMMENT.sub(" ", text)
    return list(dict.fromkeys(_resolve(base, m.group(2)) for m in _STATIC.finditer(code) if m.group(2).startswith(".")))


def first_load_modules(root: Path, entry: str = "js/main.js") -> list[str]:
    """`entry` and every module it imports statically, directly or not, breadth first: what the browser fetches before
    main.js runs. `import()` is left out: it loads later, when it is reached."""
    order, seen = [entry], {entry}
    for rel in order:
        for dep in static_imports(rel, (root / rel).read_text(encoding="utf-8")):
            if not (root / dep).is_file():
                raise ValueError(f"{rel}: imports {dep}, which the site does not have")
            if dep not in seen:
                seen.add(dep)
                order.append(dep)
    return order


def hashed_name(rel: str, digest: str) -> str:
    """data/world.json → a/data/world.<digest>.json; lenses.en.json keeps its .en."""
    p = PurePosixPath(rel)
    return f"{ASSETS}/{p.with_name(f'{p.stem}.{digest}{p.suffix}')}"


def is_asset(rel: str) -> bool:
    """A file served under a hashed URL: in a folder of the site, and not a page or one of the STABLE downloads."""
    return "/" in rel and not rel.endswith(".html") and rel not in STABLE and not rel.startswith(f"{ASSETS}/")


def data_hashes(names: dict[str, str]) -> dict[str, str]:
    """{path in data/ without .json: hash} of the hashed data files, as web/js/app/data.js reads them."""
    out = {}
    for rel, new in names.items():
        if rel.startswith(f"{DATA}/") and rel.endswith(".json"):
            out[rel.removeprefix(f"{DATA}/").removesuffix(".json")] = PurePosixPath(new).suffixes[-2][1:]
    return out


def fingerprint(site: Path, first: list[str] = ()) -> dict[str, str]:
    """Copy each asset of the packaged site at `site` to its hashed name with its references rewritten, delete the
    originals but data/'s, and rewrite the pages (the index page also gets `data_hashes` and its module preloads,
    site.hashed_index, `first`'s before the entries'). Returns {path: hashed path}."""
    from .site import hashed_index  # site imports this module for HEADERS

    files = sorted(p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file())
    have = set(files)
    assets = [rel for rel in files if is_asset(rel)]
    # The entry scripts and what they import statically, boot.js's first: the page names the entries at the end of its
    # body, so without their own preload the parser reaches them last (A488).
    entries = [m for e in ENTRIES if (site / e).is_file() for m in first_load_modules(site, e)]
    modules = list(dict.fromkeys([*first, *entries]))
    raw = {rel: (site / rel).read_bytes() for rel in assets}
    refs: dict[str, list[tuple[str, str]]] = {}
    for rel in assets:
        if PurePosixPath(rel).suffix in TEXT:
            refs[rel] = references(rel, raw[rel].decode("utf-8"))
            if bad := [ref for ref, target in refs[rel] if target not in have or not is_asset(target)]:
                raise ValueError(f"{rel}: {', '.join(bad)}: not an asset of the site")

    own = {rel: hashlib.sha256(raw[rel]).hexdigest() for rel in assets}

    def reach(rel: str) -> set[str]:
        out, todo = {rel}, [rel]
        while todo:
            for _, dep in refs.get(todo.pop(), ()):
                if dep not in out:
                    out.add(dep)
                    todo.append(dep)
        return out

    # A file's name covers its bytes and those of everything it reaches, cycles included: what it serves once its
    # references are rewritten depends on all of them.
    names = {}
    for rel in assets:
        h = hashlib.sha256()
        for dep in sorted(reach(rel)):
            h.update(f"{dep}\0{own[dep]}\n".encode())
        names[rel] = hashed_name(rel, h.hexdigest()[:HASH_LEN])

    for rel in assets:
        body = raw[rel]
        if rel in refs:
            # The folder is kept under a/, so a reference keeps its relative path and changes its file's name only.
            swap = {ref: f"{ref.rsplit('/', 1)[0]}/{PurePosixPath(names[target]).name}" for ref, target in refs[rel]}
            text = _QUOTED.sub(lambda m: m.group(1) + swap.get(m.group(2), m.group(2)) + m.group(1), body.decode("utf-8"))
            if rel.endswith(".css"):
                text = _CSS_URL.sub(lambda m: f"url({m.group(1)}{swap.get(m.group(2), m.group(2))}{m.group(1)})", text)
            body = text.encode("utf-8")
        (site / names[rel]).parent.mkdir(parents=True, exist_ok=True)
        (site / names[rel]).write_bytes(body)
        if not rel.startswith(f"{DATA}/"):
            (site / rel).unlink()
    for folder in sorted({(site / rel).parent for rel in assets}, key=lambda p: -len(p.parts)):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    for page in sorted(p for p in site.rglob("*.html") if p.relative_to(site).parts[0] != ASSETS):
        folder = PurePosixPath(page.relative_to(site).as_posix()).parent
        up = "../" * len(folder.parts)

        def swap(m: re.Match) -> str:
            target = names.get(_resolve(folder, m.group(2)))
            return m.group(1) + (up + target if target else m.group(2)) + m.group(3)

        html = _HTML_REF.sub(swap, page.read_text(encoding="utf-8"))
        if page == site / "index.html" and modules:
            html = hashed_index(html, data_hashes(names), [names[rel] for rel in modules])
        page.write_text(html, encoding="utf-8")
    return names
