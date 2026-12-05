"""The «Agentes» page of the site (agentes.html in Spanish, agents.html in English): how an AI agent connects to the
spainciv MCP server (mcp/), what it can do with it, and a real session with it. As pipeline/site.py serves and
packages it, from:

* pipeline/templates/agentes.<lang>.html, a string.Template per language, like the Unciv page's (pipeline/play.py);
* mcp/src/tools.js, the tools' names and titles, read here so the page lists the tools the server has, no other;
* mcp/demo/transcript.json, the session `node mcp/scripts/demo.js` records through MCP on the published data.

Only a country with the MCP server's data (Spain) has the page. WORKER_URL is the Worker's address once it is
deployed (mcp/wrangler.jsonc); until then the page says the remote server is not published yet.
"""

from __future__ import annotations

import json
import re
from html import escape
from string import Template
from typing import Callable

from . import play
from .core.paths import ROOT
from .countries import Country

TEMPLATES = ROOT / "pipeline" / "templates"
MCP = ROOT / "mcp"
PAGES = {"es": "agentes.html", "en": "agents.html"}
LANG_LINK = {"es": "En español", "en": "In English"}
PACKAGE = "@djinnfoundry/spainciv-mcp"
WORKER_URL = "https://spainciv-mcp.dgilperez-1b0.workers.dev/mcp"  # the deployed Worker (D18)
# The tools' sections on the page, by the first part of their names.
SECTIONS = {"es": (("Datos", ("list_", "describe_", "find_", "get_", "query_", "cross_", "timeseries")),
                   ("Juegos de la web", ("hex_", "tres_", "game_")), ("Unciv, solo en local", ("unciv_",))),
            "en": (("Data", ("list_", "describe_", "find_", "get_", "query_", "cross_", "timeseries")),
                   ("The website's games", ("hex_", "tres_", "game_")), ("Unciv, local only", ("unciv_",)))}
TOOL = re.compile(r'name: "([a-z_]+)", title: "([^"]+)"(, local: true)?')


def tools() -> list[tuple[str, str, bool]]:
    """(name, title, local) of every tool of mcp/src/tools.js, in its order."""
    return [(m[1], m[2], bool(m[3])) for m in TOOL.finditer((MCP / "src" / "tools.js").read_text(encoding="utf-8"))]


def transcript() -> dict:
    return json.loads((MCP / "demo" / "transcript.json").read_text(encoding="utf-8"))


def has_page(country: Country) -> bool:
    return country.id == "es" and (MCP / "src" / "tools.js").is_file()


def files(country: Country) -> dict[str, Callable[[], bytes]]:
    """The page in each language, by path in the site; none for a country without the MCP server."""
    if not has_page(country):
        return {}
    return {PAGES[lang]: (lambda lang=lang: page_html(country, lang).encode("utf-8")) for lang in country.langs}


def tool_list(lang: str) -> str:
    all_tools = tools()
    out = []
    for title, prefixes in SECTIONS[lang]:
        items = "".join(f"<li><code>{escape(n)}</code> · {escape(t)}</li>" for n, t, _ in all_tools if n.startswith(prefixes))
        out.append(f"<h3>{escape(title)}</h3><ul>{items}</ul>")
    return "".join(out)


def session_html(lang: str) -> str:
    """Each call of the recorded session: what it asks, the tool and its arguments, and the answer as it came."""
    out = []
    for c in transcript()["calls"]:
        answer = c.get("error") if "error" in c else json.dumps(c["result"], ensure_ascii=False, indent=1)
        args = json.dumps(c["arguments"], ensure_ascii=False)
        out.append(f'<details><summary>{escape(c["note"][lang])}</summary>'
                   f'<p><code>{escape(c["tool"])}</code> <code>{escape(args)}</code></p>'
                   f'<pre>{escape(answer)}</pre></details>')
    return "".join(out)


def page_html(country: Country, lang: str | None = None) -> str:
    lang = lang or country.lang
    t = transcript()
    remote = WORKER_URL or {"es": "https://…/mcp (aún sin publicar)", "en": "https://…/mcp (not published yet)"}[lang]
    fields = {
        "product": escape(country.product), "url": f"https://{country.site_url}", "page": PAGES[lang],
        "home": f"./#lang={lang}" if len(country.langs) > 1 else "./",
        "other_langs": "".join(f' · <a href="{PAGES[o]}" lang="{o}" hreflang="{o}">{LANG_LINK[o]}</a>'
                               for o in country.langs if o != lang),
        "package": PACKAGE, "worker_url": escape(remote), "tools": tool_list(lang), "n_tools": len(tools()),
        "n_remote": sum(1 for *_, local in tools() if not local), "session": session_html(lang),
        "session_date": escape(t["made"]), "n_calls": len(t["calls"]),
    }
    html = Template((TEMPLATES / f"agentes.{lang}.html").read_text(encoding="utf-8")).substitute(fields)
    return play.social_head(html, country, lang, PAGES)
