"""The first load's budgets (DECISIONS A309, A438): what the map downloads before its first paint.

The data files main.js waits for before it paints the map (pipeline/site.py FIRST_DATA, preloaded by the page) must
stay, gzipped and summed, within the country's `first_load_gzip`: the size measured when the budget was set plus a
tenth, the rule of every budget of the map (A160). A page in another of the country's languages also waits for each
file's overlay in that language (`<name>.<lang>.json`, core/lang.py), whose sum has a budget of its own,
`first_load_overlay_gzip`, per language. The same files unpacked, the bytes the browser parses before it paints, have
`first_load_raw`: gzip hides how big lenses.json is to JSON.parse. A country without the fields (the United States)
is not checked. The scripts have `first_load_js_gzip`: main.js and every module it imports statically, directly or not
(pipeline/assets.py first_load_modules, what the packaged page preloads), each gzipped on its own as it is served, and
summed. check() prints each file's share so the line says which file to look at when it fails. No build(): a helper whose check reads
what other builders wrote.
"""

from __future__ import annotations

from pathlib import Path

from ..core.lang import overlay_name
from ..core.paths import WEB
from ..countries import active
from .lens_files import gzip_size


def _line(what: str, folder: Path, names: list[str], budget: int, raw: bool = False) -> tuple[str, str]:
    sizes = {name: (folder / name).stat().st_size if raw else gzip_size((folder / name).read_bytes()) for name in names}
    total = sum(sizes.values())
    shares = ", ".join(f"{name.removesuffix('.json')} {size / 1e3:.0f} kB"
                       for name, size in sorted(sizes.items(), key=lambda x: -x[1]))
    return ("PASS" if total <= budget else "FAIL",
            f"{what}: {total / 1e3:.0f} kB {'unpacked' if raw else 'gzipped'}, budget {budget / 1e3:.0f} kB ({shares})")


def js_line(web: Path, budget: int) -> tuple[str, str]:
    """The scripts of the first load against `budget`, with the largest five."""
    from ..assets import first_load_modules

    sizes = {rel: gzip_size((web / rel).read_bytes()) for rel in first_load_modules(web)}
    total = sum(sizes.values())
    top = ", ".join(f"{rel.removeprefix('js/')} {size / 1e3:.0f} kB" for rel, size in sorted(sizes.items(), key=lambda x: -x[1])[:5])
    return ("PASS" if total <= budget else "FAIL",
            f"scripts of the first load: {len(sizes)} modules, {total / 1e3:.0f} kB gzipped, budget {budget / 1e3:.0f} kB "
            f"(largest: {top})")


def check(web_dir) -> list[tuple[str, str]]:
    from ..site import FIRST_DATA  # site imports the build package through play and card

    c = active()
    js = [js_line(WEB, c.first_load_js_gzip)] if c.first_load_js_gzip is not None else []
    if c.first_load_gzip is None:
        return js
    folder = Path(web_dir)
    missing = [name for name in FIRST_DATA if not (folder / f"{name}.json").exists()]
    if missing:
        return js + [("NOTE", f"data of the first paint: {', '.join(missing)} not built; the budget is not checked")]
    files = [f"{name}.json" for name in FIRST_DATA]
    out = js + [_line("data of the first paint", folder, files, c.first_load_gzip)]
    if c.first_load_raw is not None:
        out.append(_line("data of the first paint", folder, files, c.first_load_raw, raw=True))
    for code in c.langs[1:] if c.first_load_overlay_gzip is not None else ():
        names = [n for n in (overlay_name(f"{name}.json", code) for name in FIRST_DATA) if (folder / n).exists()]
        out.append(_line(f"data of the first paint, {code} overlays", folder, names, c.first_load_overlay_gzip))
    return out
