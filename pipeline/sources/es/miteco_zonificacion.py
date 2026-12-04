"""MITECO's environmental zoning for renewable energy, model 2024: the class of environmental sensitivity of every
25 m of Spain's land for a wind farm and for a solar plant (Ministerio para la Transición Ecológica y el Reto
Demográfico, DG de Calidad y Evaluación Ambiental).

Each of the two zips (FILES) holds the classified rasters `Clas_ISA_{eol|ftv}_pb.tiff` (the peninsula, the Balearic
Islands, Ceuta and Melilla, in ETRS89 / UTM 30N, EPSG 25830) and `Clas_ISA_{eol|ftv}_c.tiff` (the Canary Islands, in
WGS84 / UTM 28N, EPSG 32628): classic TIFF, uint16, 128 × 128 tiles, LZW, 25 m pixels, 65535 off Spain's land. The
summary note in the zip gives the classes: 0 Máxima (no recomendado), 1 Muy alta, 2 Alta, 3 Moderada, 4 Baja; the
model's executive summary, that they are Jenks natural breaks of the continuous index (0-10,000), meant for analysis at
the scale of the State or a region, which is the map's.

`process` reads them pixel by pixel (core/tiff.py pixel_reader, core/lzw.py) at the centre of each cell of a STEP°
grid over the two windows of rasters.py, projected to the file's UTM zone (core/utm.py; the Canary file's WGS84 and
ETRS89 differ by under a metre), and keeps one character per cell: the class, or "." where the file has no value.
A file in another CRS, or a sampled pixel outside the five classes, raises ValueError. Rules: DECISIONS.md F218, F219.
"""

from __future__ import annotations

import tempfile
import time
import zipfile
from pathlib import Path

from ...core import tiff, utm
from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .rasters import WINDOWS

PAGE = ("https://www.miteco.gob.es/es/calidad-y-evaluacion-ambiental/temas/evaluacion-ambiental/"
        "zonificacion_ambiental_energias_renovables.html")
BASE = ("https://www.miteco.gob.es/content/dam/miteco/es/calidad-y-evaluacion-ambiental/temas/"
        "evaluacion-ambiental-de-planes-programas-y-proyectos/")
SUMMARY = ("https://www.miteco.gob.es/content/dam/miteco/es/calidad-y-evaluacion-ambiental/temas/evaluacion-ambiental/"
           "documento0resumenejecutivo_tcm30-518037.pdf")
LEGAL = "https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html"
TECH = {"eolica": "EOL", "solar": "FTV"}  # the map's id → the file's
FILES = {tech: f"Zonificacion_{code}_clasificada_2024.zip" for tech, code in TECH.items()}
SHA256 = {"eolica": "d4702030af8dcb30efa82a00311aad93d89902478cec0c50a1fcc25400e5d91a",
          "solar": "2521b7344809655fd2c702b3771bacef5da1b331c104f3ed9543f54de55d73a0"}
# window of rasters.py → (the zip member's suffix, its EPSG code, the UTM zone the points are projected to)
PARTS = {"peninsula": ("pb", 25830, 30), "canarias": ("c", 32628, 28)}
CLASSES = ["maxima", "muy_alta", "alta", "moderada", "baja"]  # codes 0 to 4
MISSING = "."
STEP = 0.005  # degrees
# The classified rasters of the 2024 model, files dated 12 March 2025; texts_es.vintage gives its English.
VINTAGE = "MITECO, modelo 2024 (ficheros del 12 de marzo de 2025)"


def member(tech: str, part: str) -> str:
    return f"Clas_ISA_{TECH[tech].lower()}_{part}.tiff"


def grid(box: tuple[float, float, float, float], step: float = STEP) -> dict:
    """The window's grid: {lon0 (west edge), lat0 (north edge), dlon, dlat, width, height}."""
    west, south, east, north = box
    return {"lon0": west, "lat0": north, "dlon": step, "dlat": step, "width": round((east - west) / step),
            "height": round((north - south) / step)}


def sample(readers: list, zone: int, g: dict) -> list[str]:
    """For each reader (core.tiff.PixelReader, all on the same pixel grid), the class of the pixel under the centre of
    each cell of grid `g`, row by row from the north, as a string: '0'-'4', or MISSING where the file has no value."""
    west, north, sx, sy = readers[0].transform
    out: list[list[str]] = [[] for _ in readers]
    for r in range(g["height"]):
        lat = g["lat0"] - (r + 0.5) * g["dlat"]
        for c in range(g["width"]):
            x, y = utm.lonlat_to_utm(g["lon0"] + (c + 0.5) * g["dlon"], lat, zone)
            col, row = int((x - west) // sx), int((north - y) // sy)
            for k, px in enumerate(readers):
                v = px(col, row)
                if v is None:
                    out[k].append(MISSING)
                elif v in (0, 1, 2, 3, 4):
                    out[k].append(str(v))
                else:
                    raise ValueError(f"MITECO zoning: class {v} at column {col}, row {row} (0-4 or nodata expected)")
    return ["".join(o) for o in out]


def read(paths: dict[str, dict[str, Path]], step: float = STEP, boxes: dict = WINDOWS) -> dict[str, list[dict]]:
    """{tech: [window, …]} from the extracted rasters, paths[tech][part]; each window is grid()'s plus its name and
    values. Every file must be in its part's CRS, and both technologies on the same pixel grid."""
    out: dict[str, list[dict]] = {tech: [] for tech in paths}
    for name, box in boxes.items():
        part, code, zone = PARTS[name]
        files = {tech: paths[tech][part] for tech in paths}
        for tech, p in files.items():
            if (got := tiff.epsg(p)) != code:
                raise ValueError(f"MITECO zoning: {p.name} is in EPSG {got}, not {code}")
        readers = [tiff.pixel_reader(p) for p in files.values()]
        try:
            shapes = {(px.transform, px.image.width, px.image.height) for px in readers}
            if len(shapes) != 1 or None in {px.transform for px in readers}:
                raise ValueError(f"MITECO zoning: the {name} rasters do not share one georeferenced grid")
            g = grid(box, step)
            started = time.monotonic()
            values = sample(readers, zone, g)
            print(f"    {name}: {g['width']}×{g['height']} cells in {time.monotonic() - started:.0f} s, "
                  + ", ".join(f"{tech} {px.decoded} tiles" for tech, px in zip(files, readers)))
        finally:
            for px in readers:
                px.close()
        for tech, v in zip(files, values):
            out[tech].append({"name": name, **g, "values": v})
    return out


class MitecoZonificacion(Source):
    info = SourceInfo(
        id="miteco_zonificacion_renovables",
        title="Environmental zoning for siting renewable energy: wind and solar photovoltaic, model 2024 (classified "
        "maps; «Zonificación ambiental para la implantación de energías renovables»)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico, DG de Calidad y Evaluación Ambiental",
        homepage=PAGE,
        license="Reuse allowed with attribution under the miteco.gob.es legal notice (Ley 37/2007, RD 1495/2011): "
        + LEGAL,
        description="The Ministry's index of environmental sensitivity for a large wind farm and for a large solar "
        "plant, grouped into five classes by Jenks natural breaks: highest (not recommended), very high, high, moderate "
        "and low (the Ministry's Máxima, Muy alta, Alta, Moderada and Baja), at 25 m over Spain's land (the sea is outside the model). The map counts the classes under a "
        "lattice of points every 500 m in each hex. In the Ministry's words the model is indicative: it does not "
        "replace the environmental assessment each project must go through, it must be read together with the "
        "planning the autonomous communities approve, and the classified map is meant for analysis at the scale of "
        "the State or a region (executive summary, " + SUMMARY + ").",
        used_for=["«Pon tu parque» lens and panel"],
    )

    def fetch(self, force=False):
        for file in FILES.values():
            self.download(BASE + file, file, force=force, expect_binary=True)

    def process(self):
        manifest = read_manifest(self.id)
        for tech, file in FILES.items():
            entry = manifest.get(file, {})
            pinned = "" if entry.get("sha256") == SHA256[tech] else f" (pinned {SHA256[tech]})"
            print(f"    {file}: sha256 {entry.get('sha256')}{pinned}, Last-Modified {entry.get('last_modified')}")
        with tempfile.TemporaryDirectory() as tmp:
            paths: dict[str, dict[str, Path]] = {}
            for tech, file in FILES.items():
                with zipfile.ZipFile(self.raw_dir / file) as z:
                    paths[tech] = {part: Path(z.extract(member(tech, part), tmp)) for part, _, _ in PARTS.values()}
            tech_windows = read(paths, STEP, WINDOWS)
        return {"vintage": VINTAGE, "_files": sorted(FILES.values()), "step": STEP,
                "crs": {part: code for part, code, _ in PARTS.values()}, "classes": CLASSES, "tech": tech_windows}
