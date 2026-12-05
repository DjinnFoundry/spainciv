"""Tooltip lines as rows (DECISIONS A470): a places_from file that carries each line's numbers and lets the map write the
sentence in the page's language.

The file is {lines, vars?, rows, labels} (docs/DATA_CONTRACTS.md, «Named lenses»). Each row is [form, *args]: the map
fills the template `lines.<lines>.<form>` of its language (web/js/i18n/<lang>/lines.js) with the args, as
web/js/app/placeLines.js says. An arg is a number, a name the same in every language (a string), a municipality by its
index in world.json's counties (`Places`), or a part of the line with a form of its own ([form, *args]). A number goes
in already rounded to the decimals its template shows, so both languages write the same figure.

The builder keeps every decision (which form, how many decimals, which class); the template keeps every word. Nothing
in the rows is a text, so the file has no English layer (A20).
"""

from __future__ import annotations

from ..core.store import load_web

WORLD = "world.json"  # the map's counties, which a row names by index; a builder that writes rows REQUIRES it


class Places:
    """A municipality as a row names it: its index in world.json's counties when its name there is the one the line
    uses (the Padrón's display name), else that name itself ("Campello, el", where the map writes "el Campello")."""

    def __init__(self, names: dict[str, str], counties: list[dict] | None = None):
        counties = load_web(WORLD)["counties"] if counties is None else counties
        self.names = names
        self.index = {c["geoid"]: k for k, c in enumerate(counties) if names.get(c["geoid"]) == c["name"]}

    def __call__(self, code: str) -> int | str:
        return self.index.get(code, self.names.get(code, code))


def row(form: str, *args) -> list:
    """[form, *args] without the trailing args that are None: a template writes nothing for an argument a row lacks,
    so an optional tail («y un consultorio») is a None in the middle and nothing at the end."""
    out = [form, *args]
    while out[-1] is None:
        out.pop()
    return out


def lines_file(lines: str, rows: list, labels: list, **values) -> dict:
    """A places_from file whose tooltip lines the map writes from `rows` with the templates `lines.<lines>.*`; `values`
    are the figures every line shares (a year, a month), which the templates name."""
    return {"lines": lines, **({"vars": values} if values else {}), "rows": rows, "labels": labels}
