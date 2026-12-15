"""Build the report deck by filling the course template with this project's content.

Usage (needs python-pptx):  python report/build_deck.py
Reads report/template.pptx and output/*.json, writes report/DS4300-Project-2-Report.pptx.
Re-run it after each pipeline step; slides for steps not done yet keep the template prompts.
"""
import copy
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "output"
DARK = "1A1F2B"


def load(name):
    p = OUT / name
    return json.loads(p.read_text()) if p.exists() else None


# ------------------------------------------------------------------ helpers
def shp(slide, name):
    return next(s for s in slide.shapes if s.name == name)


def _style_run(r, text, bold=None, size=None, color=DARK):
    r.find(qn("a:t")).text = text
    rpr = r.find(qn("a:rPr"))
    if bold is not None:
        rpr.set("b", "1" if bold else "0")
    if size:
        rpr.set("sz", str(int(size * 100)))
    fill = rpr.find(qn("a:solidFill"))
    if fill is not None and color:
        fill.find(qn("a:srgbClr")).set("val", color)


def _no_bullet(p):
    ppr = p.find(qn("a:pPr"))
    ppr.set("marL", "0")
    ppr.set("indent", "0")
    for tag in ("a:buChar", "a:buSzPct", "a:buNone"):
        for el in ppr.findall(qn(tag)):
            ppr.remove(el)
    ppr.append(ppr.makeelement(qn("a:buNone"), {}))


def _space_before(p, pts):
    ppr = p.find(qn("a:pPr"))
    sb = ppr.makeelement(qn("a:spcBef"), {})
    sb.append(sb.makeelement(qn("a:spcPts"), {"val": str(int(pts * 100))}))
    ln = ppr.find(qn("a:lnSpc"))
    if ln is not None:
        ln.addnext(sb)
    else:
        ppr.insert(0, sb)


def fill(sh, items, size=None, gap=0, italic=None):
    """Replace a text box's paragraphs, keeping the template's run style.

    items: "text"                 -> paragraph in the template's style (bullet if it had one)
           ("h", "text")          -> bold paragraph, no bullet (sub-heading)
           ("kv", "Label", "text") -> bold label then normal text
           ("p", "text")          -> plain paragraph, no bullet
    """
    body = sh.text_frame._txBody
    bpr = body.find(qn("a:bodyPr"))
    for el in bpr.findall(qn("a:normAutofit")):
        bpr.remove(el)
    paras = body.findall(qn("a:p"))
    proto = copy.deepcopy(paras[0])
    for p in paras:
        body.remove(p)
    proto_run = proto.find(qn("a:r"))
    for r in proto.findall(qn("a:r")):
        proto.remove(r)
    for i, it in enumerate(items):
        kind, parts = ("b", [it]) if isinstance(it, str) else (it[0], list(it[1:]))
        p = copy.deepcopy(proto)
        end = p.find(qn("a:endParaRPr"))
        if kind in ("h", "p"):
            _no_bullet(p)
        if i > 0 and (kind == "h" or gap):
            _space_before(p, 6 if kind == "h" else gap)
        if kind == "kv":
            runs = [(parts[0] + " ", True), (parts[1], False)]
        else:
            runs = [(parts[0], kind == "h")]
        for text, bold in runs:
            r = copy.deepcopy(proto_run)
            _style_run(r, text, bold=bold, size=size)
            if italic is not None:
                r.find(qn("a:rPr")).set("i", "1" if italic else "0")
            if end is not None:
                end.addprevious(r)
            else:
                p.append(r)
        body.append(p)


def done_box(box):
    """Template dashed boxes mean 'replace me'; draw finished boxes solid."""
    box.line.dash_style = MSO_LINE_DASH_STYLE.SOLID


def grow_to(text_shape, box, pad=0.15):
    text_shape.height = box.top + box.height - text_shape.top - Inches(pad)


def set_cell(cell, text, bold=None):
    r = cell.text_frame.paragraphs[0].runs[0]._r
    _style_run(r, text, bold=bold)


def fill_table(table, rows):
    """rows exclude the header. Adds or removes body rows to match."""
    tbl = table._tbl
    trs = tbl.findall(qn("a:tr"))
    while len(trs) - 1 < len(rows):
        new = copy.deepcopy(trs[-1])
        rid = new.find(".//" + qn("a:extLst"))
        if rid is not None:
            new.remove(rid)
        tbl.append(new)
        trs = tbl.findall(qn("a:tr"))
    for tr in trs[len(rows) + 1:]:
        tbl.remove(tr)
    for i, row in enumerate(rows, start=1):
        for j, val in enumerate(row):
            set_cell(table.cell(i, j), str(val))


def delete_slide(prs, index):
    sld = prs.slides._sldIdLst[index]
    prs.part.drop_rel(sld.rId)
    prs.slides._sldIdLst.remove(sld)


def renumber_footers(prs):
    for n, slide in enumerate(prs.slides, start=1):
        for sh in slide.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip().isdigit() and sh.top > Inches(6.5):
                sh.text_frame.paragraphs[0].runs[0].text = str(n)


# ------------------------------------------------------------------ slides
def title_slide(s):
    fill(shp(s, "Text 1"), [("p", "Is Growth Decoupling from Carbon?")])
    fill(shp(s, "Text 2"), [("p", "Dataset pair: Option 10, Development economics "
                                  "(World Bank WDI + REST Countries) + OWID CO₂ emissions")])
    fill(shp(s, "Text 3"), [("p", "Team: Vicente Santos")])
    fill(shp(s, "Text 4"), [("p", "Date: December 14, 2026")])
    shp(s, "Shape 5").width, shp(s, "Shape 5").height = Inches(11.54), Inches(1.15)
    t = shp(s, "Text 7")
    t.width, t.height = Inches(11.0), Inches(0.6)
    fill(t, [("p", "Not used. docker compose up downloads WDI and OWID from their public URLs; "
                   "the REST Countries snapshot is committed in the repo.")])


def plan_slide(s):
    left, right = shp(s, "Shape 3"), shp(s, "Shape 6")
    lt, rt = shp(s, "Text 5"), shp(s, "Text 8")
    fill(lt, [
        ("h", "Pair: Option 10, Development economics"),
        "World Bank World Development Indicators (WDI), bulk CSV: WDICSV.csv + WDICountry.csv",
        "REST Countries API v5 (restcountries.com): one nested JSON document per country",
        ("h", "Third dataset: OWID CO₂ and Greenhouse Gas Emissions"),
        "Our World in Data, owid-co2-data.csv",
        "github.com/owid/co2-data",
        "One row per country per year",
        ("h", "Join key: ISO 3166 alpha-3 country code"),
        "OWID iso_code = WDI Country Code = REST codes.alpha_3",
        ("h", "Scope"),
        "Years 2010–2023; WDI indicators NY.GDP.PCAP.KD (GDP per capita, constant 2015 US$), "
        "SP.POP.TOTL, EG.FEC.RNEW.ZS",
    ])
    fill(rt, [
        ("h", "Q1. Decoupling by subregion"),
        ("p", "Which subregions grew GDP per capita from 2010 to 2023 while CO₂ per capita fell?"),
        ("kv", "REST:", "assigns each country to a subregion"),
        ("kv", "WDI:", "GDP per capita, and population for weighting"),
        ("kv", "OWID:", "CO₂ per capita"),
        ("h", "Q2. Carbon intensity vs income"),
        ("p", "Within each income group, which countries emit the most CO₂ per US$ of GDP? "
              "Are landlocked countries more carbon-intensive than coastal ones?"),
        ("kv", "WDI:", "income group, GDP per capita and population"),
        ("kv", "OWID:", "total CO₂ emissions"),
        ("kv", "REST:", "landlocked flag"),
    ])
    for box, t in ((left, lt), (right, rt)):
        grow_to(t, box)
        done_box(box)


def architecture_slide(s):
    stages = {
        "Text 6": ["Source systems", "Postgres: WDI, OWID", "MongoDB: REST", "bootstrap.py"],
        "Text 7": ["S3 raw/ (Bronze)", "Floci S3", "csv.gz, JSONL", "+ manifest.json", "extract_load.py"],
        "Text 8": ["Spark cleaning", "PySpark 3.5", "types, flatten,", "keys, duplicates", "spark_clean.py"],
        "Text 9": ["Iceberg tables", "lake.clean (silver)", "lake.curated (gold)", "spark_curate.py"],
        "Text 10": ["Glue and Athena", "Floci Glue catalog", "Athena views", "+ saved queries", "serve_athena.py"],
    }
    for name, (head, *lines) in stages.items():
        sh = shp(s, name)
        fill(sh, [("h", head)] + [("p", l) for l in lines])
        for k, p in enumerate(sh.text_frame.paragraphs):
            for r in p.runs:
                r.font.size = Pt(12 if k == 0 else 10)
    cap = shp(s, "Text 5")
    fill(cap, [("p", "Each box is a Docker Compose service using one shared image. Services are chained "
                     "with depends_on, so a single docker compose up runs them in order "
                     "(validate.py runs between curate and serve).")])
    cap.height = Inches(0.55)
    notes = copy.deepcopy(cap._element)
    s.shapes._spTree.append(notes)
    n = s.shapes[-1]
    n.top, n.height = Inches(5.0), Inches(1.35)
    fill(n, italic=False, items=[
        ("h", "Configuration decisions"),
        ("kv", "ELT, not ETL:", "sources and bronze hold untouched copies; all typing and cleaning happens in Spark"),
        ("kv", "Floci", "emulates S3, Glue and Athena locally: no AWS account, no cost"),
        ("kv", "config.yaml", "holds every setting (URLs, bucket, years, indicators, key crosswalk)"),
    ])
    done_box(shp(s, "Shape 3"))


def source_systems_slide(s):
    b = load("baseline_counts.json")
    if not b:
        return
    d = b["datasets"]
    tbl = next(sh for sh in s.shapes if sh.has_table).table
    for col, w in zip(tbl.columns, (2.55, 1.45, 5.12, 1.95)):
        col.width = Inches(w)
    fill_table(tbl, [
        ["WDI indicators (WDICSV.csv)", "PostgreSQL 16",
         "Flat, wide CSV with fixed columns: a relational table fits", f"{d['wdi']['rows']:,} rows"],
        ["WDI country metadata (WDICountry.csv)", "PostgreSQL 16",
         "Same flat shape; holds region and income group", f"{d['wdi_country']['rows']:,} rows"],
        ["REST Countries API v5", "MongoDB 7",
         "Nested documents (lists of languages, currencies, borders) kept as-is", f"{d['rest_countries']['rows']:,} documents"],
        ["OWID CO₂ (third dataset)", "PostgreSQL 16",
         "Flat CSV, one row per country-year, same shape as WDI", f"{d['owid_co2']['rows']:,} rows"],
    ])
    top_box, notes_box = shp(s, "Shape 3"), shp(s, "Shape 5")
    top_box.height = Inches(2.75)
    notes_box.top, notes_box.height = Inches(4.6), Inches(2.0)
    shp(s, "Text 6").top = Inches(4.78)
    nt = shp(s, "Text 7")
    nt.top = Inches(5.1)
    fill(nt, gap=5, items=[
        "Every source loaded completely: database count equals file row count (output/baseline_counts.json)",
        "Columns are stored as TEXT on purpose, so the source is an unaltered copy; typing is a Spark step (Step 4)",
        "Fetched once, cached in data/ (gitignored). REST API: 3 paged calls, 1 per second; "
        "snapshot committed as snapshots/rest_countries.json",
        "Spotted early: 48 WDI and 7,963 OWID rows are aggregates; 4 REST entries lack an ISO code; "
        "Kosovo is UNK / XKX / OWID_KOS across the sources",
    ])
    grow_to(nt, notes_box)
    done_box(top_box)
    done_box(notes_box)


def bronze_slide(s):
    man = {n: load(f"manifests/{n}.json") for n in ("wdi", "wdi_country", "owid_co2", "rest_countries")}
    if not all(man.values()):
        return
    date = man["wdi"]["date_loaded"]
    quads = {
        ("Shape 3", "Text 5"): [
            "pipeline/extract_load.py, a Compose service that runs after bootstrap",
            "Postgres: COPY (SELECT * ...) TO STDOUT, written straight to gzip. "
            "Row count taken in the same REPEATABLE READ transaction",
            "MongoDB: find() streamed to JSON Lines, without Mongo's _id",
            "Rerun: docker compose up extract_load",
        ],
        ("Shape 6", "Text 8"): [
            ("p", f"s3://ds4300-p2/raw/<dataset>/{date}/"),
            "wdi/wdi_data.csv.gz, wdi_country/wdi_country.csv.gz, owid_co2/owid_co2.csv.gz",
            "rest_countries/rest_countries.jsonl",
            "CSV keeps the source text unchanged; gzip cuts WDI from 199 MB to 68 MB",
            "JSONL keeps the nesting, one document per line, for Spark",
        ],
        ("Shape 9", "Text 11"): [
            ("p", "manifest.json beside each file: source system and object, extract start/end, "
                  "S3 key, bytes, SHA-256, row count"),
        ] + [
            ("kv", f"{n}:", f"{m['row_count']:,} = baseline {m['baseline_row_count']:,} "
                            f"{'✓' if m['matches_baseline'] else '✗'}")
            for n, m in man.items()
        ],
        ("Shape 12", "Text 14"): [
            "Before uploading, the script deletes everything under that day's raw/<dataset>/<date>/ prefix, "
            "so a rerun replaces files instead of adding copies",
            f"Tested: second run the same day logged “replaced 2 old objects” per dataset; "
            f"each folder still holds exactly 2 objects (data + manifest)",
            "Different days get their own folders, so history is kept",
        ],
    }
    for (box, txt), items in quads.items():
        b, t = shp(s, box), shp(s, txt)
        lower = b.top > Inches(3)
        b.top, b.height = (Inches(4.36), Inches(2.3)) if lower else (Inches(1.68), Inches(2.5))
        shp(s, {"Shape 9": "Text 10", "Shape 12": "Text 13"}.get(box, "Text 4" if box == "Shape 3" else "Text 7")).top = b.top + Inches(0.2)
        t.top = b.top + Inches(0.52)
        fill(t, items, gap=3)
        grow_to(t, b)
        done_box(b)


def main():
    prs = Presentation(HERE / "template.pptx")
    S = prs.slides
    title_slide(S[1])
    plan_slide(S[3])
    architecture_slide(S[4])
    source_systems_slide(S[6])
    bronze_slide(S[7])
    delete_slide(prs, 0)  # the instructions slide
    renumber_footers(prs)
    out = HERE / "DS4300-Project-2-Report.pptx"
    prs.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
