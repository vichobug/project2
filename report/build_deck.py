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


# ------------------------------------------------------------ shared pieces
import csv

HEAD_FILL, NAVY, RED, GRID = "E3E7ED", "2E4A6B", "B85042", "D5D9DF"


def read_csv(name):
    with open(OUT / "athena" / name) as f:
        return list(csv.DictReader(f))


def quad(s, pairs, items_by_box, gap=3, grid=None):
    """grid=(top_h, bottom_y, bottom_h) re-spaces a 2x2 template grid (inches)."""
    heads = {"Shape 3": "Text 4", "Shape 6": "Text 7", "Shape 9": "Text 10", "Shape 12": "Text 13"}
    for (box, txt), items in zip(pairs, items_by_box):
        b, t = shp(s, box), shp(s, txt)
        if grid:
            lower = b.top > Inches(3)
            b.top, b.height = (Inches(grid[1]), Inches(grid[2])) if lower else (Inches(1.68), Inches(grid[0]))
            shp(s, heads[box]).top = b.top + Inches(0.2)
            t.top = b.top + Inches(0.52)
        fill(t, items, gap=gap)
        grow_to(t, b)
        done_box(b)


def add_table(slide, x, y, w, rows, widths, size=11, row_h=0.28, name="Table"):
    """rows[0] is the header. Plain style: grey header, white body, thin grid."""
    from pptx.oxml.ns import qn as _qn
    gf = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w),
                                Inches(row_h * len(rows)))
    gf.name = name
    tbl = gf.table
    tbl.first_row = True
    tbl.horz_banding = False
    tblPr = tbl._tbl.tblPr
    sid = tblPr.find(_qn("a:tableStyleId"))
    if sid is not None:
        sid.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # "No Style, Table Grid"
    for c, wd in zip(tbl.columns, widths):
        c.width = Inches(wd)
    for r in tbl.rows:
        r.height = Inches(row_h)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = tbl.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(HEAD_FILL if i == 0 else "FFFFFF")
            tf = cell.text_frame
            tf.text = str(val)
            for p in tf.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(size)
                    r.font.name = "Arial"
                    r.font.bold = i == 0
                    r.font.color.rgb = RGBColor.from_string(DARK)
    return gf


def pct(v):
    v = float(v)
    return f"{v:+.0f}%"


# ------------------------------------------------------------------ slides
def exec_summary_slide(s):
    quad(s, [("Shape 3", "Text 5"), ("Shape 6", "Text 8")], [[
        ("kv", "Question:", "Which subregions grew GDP per capita from 2010 to 2023 while CO\u2082 per capita fell?"),
        ("kv", "Answer:", "11 of 24 did: Northern, Western, Southern, Central and Southeast Europe, North America, "
                          "Australia/NZ, Central Asia, the Caribbean, South America and Northern Africa."),
        ("p", "The rest of Asia and most of Africa grew GDP and CO\u2082 together. Middle and Southern Africa cut "
              "CO\u2082 only because GDP per capita fell."),
    ], [
        ("kv", "Question:", "Within each income group, which countries emit the most CO\u2082 per US$ of GDP? "
                            "Are landlocked countries more carbon-intensive than coastal ones?"),
        ("kv", "Answer:", "The top emitters per $ are mostly fossil-fuel producers: Venezuela (2.61 kg/$), Mongolia "
                          "(2.56), Trinidad & Tobago (1.47); in low income, Afghanistan (0.66)."),
        ("p", "Landlocked vs coastal depends on income: clearly more carbon-intensive in upper-middle income "
              "(1.02 vs 0.64 kg/$), less in high income (0.14 vs 0.24), about equal in the two lower groups."),
    ]])
    t = shp(s, "Text 11")
    fill(t, [("p", "Postgres and MongoDB sources are extracted unchanged to S3 (bronze), cleaned by Spark into "
                   "Iceberg tables (silver), joined into two curated Iceberg tables (gold), validated, registered in "
                   "Glue and queried with Athena, all from one docker compose up on the Floci AWS emulator.")])
    t.height = Inches(0.5)
    shp(s, "Shape 9").height = Inches(1.15)
    done_box(shp(s, "Shape 9"))


def setup_slide(s):
    quad(s, [("Shape 3", "Text 5"), ("Shape 6", "Text 8")], [[
        ("h", "Not used"),
        ("p", "Nothing has to be downloaded by hand. On the first run, bootstrap fetches the public files and "
              "caches them in data/ (gitignored):"),
        "WDI_CSV.zip, about 280 MB, from databank.worldbank.org \u2192 data/wdi/wdi_data.csv and wdi_country.csv",
        "owid-co2-data.csv, about 34 MB, from owid-public.owid.io \u2192 data/owid/",
        "REST Countries snapshot, 2 MB, committed in the repo at snapshots/rest_countries.json "
        "(so no API key is needed)",
    ], [
        ("h", "Before you start"),
        "Docker Desktop with 8 GB of memory and about 5 GB of free disk",
        "No API keys or environment variables needed",
        ("h", "Command"),
        ("p", "docker compose up --build --exit-code-from serve_athena"),
        ("h", "Run time"),
        "About 5 minutes with cached data; the first run adds the image build and a ~300 MB download",
        ("h", "Fully automated"),
        "One command runs bootstrap \u2192 extract_load \u2192 spark_clean \u2192 spark_curate \u2192 validate "
        "\u2192 serve_athena. No steps are done by hand.",
    ]])
    shp(s, "Text 9")._element.getparent().remove(shp(s, "Text 9")._element)


def cleaning_slide(s):
    c = load("clean_counts.json")
    ch = c["countries"]["child_rows"]
    quad(s, [("Shape 3", "Text 5"), ("Shape 6", "Text 8"), ("Shape 9", "Text 11"), ("Shape 12", "Text 14")], [[
        "Every column cast explicitly: year int; GDP, CO\u2082, values double; population bigint; "
        "landlocked, EU and UN membership boolean",
        "WDI: 66 year columns unpivoted with stack() into (iso3, indicator, year, value)",
        "REST JSON flattened: names.common, codes.alpha_3, area.kilometers become columns",
        "Arrays exploded into child tables: borders, languages, currencies; the memberships object becomes rows",
    ], [
        "Every ISO code is trimmed and upper-cased, and empty strings become null",
        "Accents removed with Spark's native translate() (\u00e9\u2192e, \u00c5\u2192A), e.g. R\u00e9union, \u00c5land",
        "ccn3 is kept as a string, so \u201c004\u201d (Afghanistan) keeps its leading zeros",
        "Crosswalk to WDI's code for Kosovo: REST \u201cUNK\u201d \u2192 XKX; OWID's blank code \u2192 XKX by name",
    ], [
        "Checked on each table's natural key, e.g. (iso3, year) for OWID and (iso3, indicator, year) for WDI",
        "Exact and key duplicates found: 0 in all 4 datasets",
        f"Flagged, not deleted: {c['wdi_country']['aggregates_flagged']} WDI and "
        f"{c['owid_co2']['aggregates_flagged']:,} OWID aggregate rows (regions, income groups, World); "
        "they are excluded in gold",
        f"Removed: {c['countries']['null_keys_dropped']} REST entries with no ISO code "
        "(Abkhazia, N. Cyprus, Somaliland, S. Ossetia)",
    ], [
        ("kv", "lake.clean.wdi_indicators:", f"{c['wdi_indicators']['clean_rows']:,}"),
        ("kv", "lake.clean.wdi_country:", f"{c['wdi_country']['clean_rows']:,}"),
        ("kv", "lake.clean.owid_co2:", f"{c['owid_co2']['clean_rows']:,}"),
        ("kv", "lake.clean.countries:", f"{c['countries']['clean_rows']:,}"),
        ("kv", "child tables:", f"borders {ch['countries_borders']:,}, languages {ch['countries_languages']:,}, "
                                f"currencies {ch['countries_currencies']:,}, memberships {ch['countries_memberships']:,}"),
    ]], gap=2, grid=(2.55, 4.38, 2.3))


def integration_slide(s):
    j = load("join_failures.json")
    pairs = {p["pair"]: p for p in j["country_level"]}
    wo, wr, orr = pairs["wdi vs owid"], pairs["wdi vs rest"], pairs["owid vs rest"]
    rl = j["row_level_country_years"]
    cnt = load("curated_counts.json")
    quad(s, [("Shape 3", "Text 5"), ("Shape 6", "Text 8"), ("Shape 9", "Text 11")], [[
        "Key: iso3, plus year between WDI and OWID",
        "WDI is pivoted to one row per country-year, joined to OWID on (iso3, year), then to REST on iso3",
        "Inner joins: both questions need GDP, CO\u2082 and geography together in every row",
        "Aggregates (regions, World) are removed before joining",
    ], [
        ("kv", "WDI\u2013OWID:", f"{wo['matched_countries']} matched; {len(wo['only_in_wdi'])} only in WDI, "
                                 f"{len(wo['only_in_owid'])} only in OWID"),
        ("kv", "WDI\u2013REST:", f"{wr['matched_countries']} matched; {len(wr['only_in_wdi'])} only in WDI, "
                                 f"{len(wr['only_in_rest'])} only in REST"),
        ("kv", "OWID\u2013REST:", f"{orr['matched_countries']} matched; {len(orr['only_in_rest'])} only in REST"),
        ("kv", "Country-years:", f"{rl['wdi_rows_without_owid_match']} WDI and "
                                 f"{rl['owid_rows_without_wdi_match']} OWID rows unmatched"),
        ("h", "Why"),
        "Territories: OWID has no CO\u2082 for Puerto Rico or Guam; the World Bank counts R\u00e9union and "
        "Martinique inside France",
        "Taiwan is not a World Bank member",
        "WDI's \u201cChannel Islands\u201d is Jersey + Guernsey in REST",
    ], [
        ("h", "country_year_profile"),
        ("p", f"{cnt['country_year_profile']:,} rows. One row = one country in one year, 2010\u20132023: "
              "GDP, population, income group, CO\u2082, subregion, landlocked. Serves Q2."),
        ("h", "subregion_decoupling"),
        ("p", f"{cnt['subregion_decoupling']} rows. One row = one subregion, 2010 vs 2023, population-weighted, "
              "only countries with data in both years. Serves Q1."),
    ]], gap=3)


def validation_slide(s):
    c, b, cnt = load("clean_counts.json"), load("baseline_counts.json")["datasets"], load("curated_counts.json")
    t0, t1 = [sh for sh in s.shapes if sh.has_table]
    fill_table(t0.table, [
        ["WDI indicators", f"{b['wdi']['rows']:,}", f"{c['wdi_indicators']['clean_rows']:,}",
         "3 indicators kept (798 rows), years unpivoted (52,668), 12,413 empty cells dropped"],
        ["WDI country", f"{b['wdi_country']['rows']:,}", f"{c['wdi_country']['clean_rows']:,}",
         f"None; {c['wdi_country']['aggregates_flagged']} aggregates flagged"],
        ["REST Countries", f"{b['rest_countries']['rows']:,}", f"{c['countries']['clean_rows']:,}",
         "4 entries with no ISO code dropped"],
        ["OWID CO\u2082", f"{b['owid_co2']['rows']:,}", f"{c['owid_co2']['clean_rows']:,}",
         f"None; {c['owid_co2']['aggregates_flagged']:,} aggregates flagged"],
    ])
    for i, w in enumerate((2.2, 1.3, 1.3, 6.27)):
        t0.table.columns[i].width = Inches(w)
    fill_table(t1.table, [
        ["country_year_profile", "WDI + OWID + REST", f"{cnt['country_year_profile']:,}",
         "207 countries \u00d7 14 years"],
        ["subregion_decoupling", "country_year_profile", f"{cnt['subregion_decoupling']}",
         "One per subregion"],
    ])
    for i, w in enumerate((2.0, 1.75, 0.7, 1.9)):  # noqa
        t1.table.columns[i].width = Inches(w)
    for tb in (t0, t1):
        for cell in (c_ for r in tb.table.rows for c_ in r.cells):
            for p in cell.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(11)
    top, bl, br = shp(s, "Shape 3"), shp(s, "Shape 5"), shp(s, "Shape 7")
    top.height = Inches(2.45)
    for bx, hd in ((bl, "Text 6"), (br, "Text 8")):
        bx.top, bx.height = Inches(4.28), Inches(2.4)
        shp(s, hd).top = Inches(4.46)
    t1.top = Inches(4.8)
    kt = shp(s, "Text 9")
    kt.top = Inches(4.8)
    fill(kt, [
        ("h", "6 of 6 checks passed"),
        "0 null and 0 duplicate keys in curated (iso3, year) and (subregion)",
        "Same for the clean keys: iso3; (iso3, indicator, year); (iso3, year)",
        "Bronze = source for all 4 datasets (manifests)",
    ], gap=2)
    grow_to(kt, br)
    for bx in (top, bl, br):
        done_box(bx)


def trace_slide(s):
    recs = {
        "USA": ("United States", "North America", 65667.28, 336_755_052, 4924.08, 22113.8, 0.223),
        "CHL": ("Chile", "South America", 14294.71, 19_658_835, 75.17, 281.0, 0.267),
        "DEU": ("Germany", "Western Europe", 44368.99, 83_287_273, 591.37, 3695.4, 0.160),
    }
    boxes = [("Shape 3", "Text 4", "Text 5"), ("Shape 6", "Text 7", "Text 8"), ("Shape 9", "Text 10", "Text 11")]
    for (box, head, txt), (iso, (name, sub, gdp, pop, co2, gdp_bn, kg)) in zip(boxes, recs.items()):
        fill(shp(s, head), [("h", f"Record: {name}")])
        t = shp(s, txt)
        fill(t, [
            ("kv", "Key:", f"iso3 = {iso}, year 2023"),
            ("kv", "Source:", f"wdi_data \u201c2023\u201d GDP pc {gdp:,.2f}; owid_co2.co2 {co2:,.2f}; "
                              f"Mongo alpha_3 {iso}"),
            ("kv", "Bronze:", "same values, still text, in the csv.gz and jsonl files"),
            ("kv", "Clean:", f"GDP pc {gdp:,.2f} (double); co2_mt {co2:,.2f}; subregion {sub}"),
            ("kv", "Curated:", f"profile row: GDP pc ${gdp:,.0f}, pop. {pop:,}, CO\u2082 {co2:,.0f} Mt, "
                               f"{kg:.3f} kg/$"),
            ("kv", "Check:", f"{co2:,.2f} Mt \u00d7 10\u2079 \u00f7 ${gdp_bn:,.1f} bn GDP = {kg:.3f} kg/$ \u2713"),
        ], gap=3)
        grow_to(t, shp(s, box))
        done_box(shp(s, box))


def athena_slide(s):
    quad(s, [("Shape 3", "Text 5"), ("Shape 6", "Text 8")], [[
        "Database ds4300_curated in Floci's Glue Data Catalog",
        "country_year_profile and subregion_decoupling registered as Iceberg tables "
        "(table_type=ICEBERG, metadata_location in s3://ds4300-p2/warehouse/curated/)",
        "Registered by serve_athena.py with boto3 glue.create_table; replaced on every run",
        "Athena reads 2,898 and 24 rows, matching Spark",
        ("h", "Floci fixes"),
        "Athena client forced to the classic json protocol (botocore now sends rest-json)",
        "Iceberg paths written as s3:// because Athena's DuckDB engine can't read s3a://",
    ], [
        ("p", "Floci's Athena rejects CREATE VIEW, so these are Athena named (saved) queries. "
              "Full SQL is in sql/athena/."),
        ("h", "q1_subregion_decoupling: which subregions decoupled"),
        ("p", "SELECT subregion, n_countries, gdp_per_capita_change_pct, co2_per_capita_change_pct, decoupled "
              "FROM subregion_decoupling ORDER BY decoupled DESC, co2_per_capita_change_pct"),
        ("h", "q2_top_carbon_intensity_by_income: top 5 CO\u2082 per $ per income group"),
        ("p", "RANK() OVER (PARTITION BY income_group ORDER BY co2_kg_per_usd_gdp DESC) AS rnk ... "
              "WHERE year = 2023 ... AND rnk <= 5"),
        ("h", "q3_landlocked_vs_coastal: carbon intensity by income \u00d7 geography"),
        ("p", "SUM(co2_mt) * 1e9 / SUM(gdp_total_usd) AS pooled_co2_kg_per_usd ... "
              "GROUP BY income_group, landlocked"),
    ]], gap=3)


def findings_slide(s):
    q1 = {r["subregion"]: r for r in read_csv("q1_subregion_decoupling.csv")}
    show = ["Northern Europe", "Western Europe", "North America", "Central Asia",
            "Eastern Asia", "Southern Asia", "Eastern Africa", "Middle Africa"]
    rows = [["Subregion", "GDP pc", "CO\u2082 pc", "Decoupled"]] + [
        [n, pct(q1[n]["gdp_per_capita_change_pct"]), pct(q1[n]["co2_per_capita_change_pct"]),
         "Yes" if q1[n]["decoupled"].lower() == "true" else "No"] for n in show]
    q3 = read_csv("q3_landlocked_vs_coastal.csv")
    by = {(r["income_group"], r["geography"]): r for r in q3}
    groups = ["High income", "Upper middle income", "Lower middle income", "Low income"]
    rows2 = [["Income group", "Coastal kg/$", "Landlocked kg/$"]] + [
        [g, f"{float(by[(g, 'Coastal')]['pooled_co2_kg_per_usd']):.2f} (n={by[(g, 'Coastal')]['n_countries']})",
         f"{float(by[(g, 'Landlocked')]['pooled_co2_kg_per_usd']):.2f} (n={by[(g, 'Landlocked')]['n_countries']})"]
        for g in groups]
    for box, txt, rws, widths, ans in (
        ("Shape 3", "Text 5", rows, (2.2, 0.95, 0.95, 1.1),
         "11 of 24 subregions decoupled (all 24 in Appendix A). Middle Africa cut CO\u2082 only as GDP fell."),
        ("Shape 6", "Text 8", rows2, (2.0, 1.6, 1.6),
         "Landlocked: more CO\u2082 per $ in upper-middle income, less in high income, about equal "
         "otherwise. Top 5 per group: Appendix B."),
    ):
        b, t = shp(s, box), shp(s, txt)
        fill(t, [("p", ans)])
        t.height = Inches(0.5)
        add_table(s, Emu(t.left).inches, Emu(t.top).inches + 0.6, sum(widths), rws, widths,
                  size=10 if len(rws) > 6 else 11, row_h=0.245 if len(rws) > 6 else 0.34)
        done_box(b)
    lt = shp(s, "Text 11")
    fill(lt, [("p", "Inner joins drop small territories (10\u201334 per pair); 111 of 2,898 country-years lack GDP or "
                    "CO\u2082; landlocked groups are small (7\u201312 countries); GDP is constant 2015 US$ at market "
                    "rates, not PPP; WDI has no 2023 renewable share yet.")])
    lt.height = Inches(0.5)
    shp(s, "Shape 9").height = Inches(1.15)
    done_box(shp(s, "Shape 9"))


def new_like(prs, src, label, title):
    """New slide with src's layout, header band and footer; body shapes removed."""
    sl = prs.slides.add_slide(src.slide_layout)
    for ph in list(sl.placeholders):
        ph._element.getparent().remove(ph._element)
    for sh in src.shapes:
        if sh.name in ("Shape 0", "Text 1", "Text 2") or sh.top > Inches(6.5):
            sl.shapes._spTree.append(copy.deepcopy(sh._element))
    for nm, txt in (("Text 1", label), ("Text 2", title)):
        runs = shp(sl, nm).text_frame.paragraphs[0].runs
        runs[0].text = txt
        for r in runs[1:]:
            r._r.getparent().remove(r._r)
    return sl


def appendix(prs, src):
    shp(src, "Text 4").text_frame.paragraphs[0].runs[0].text = "Appendix contents"
    t = shp(src, "Text 5")
    fill(t, [
        ("kv", "Appendix A:", "Q1 results for all 24 subregions (chart). Supports Answers to the Business Questions."),
        ("kv", "Appendix B:", "Q2 top 5 countries by CO\u2082 per US$ in each income group (table)."),
        ("kv", "Repository:", "full SQL in sql/athena/, manifests in output/manifests/, count tables in "
                              "output/validation_report.md, all three record traces in output/trace.md."),
    ], gap=6)
    t.height = Inches(2.0)
    shp(src, "Text 6")._element.getparent().remove(shp(src, "Text 6")._element)
    done_box(shp(src, "Shape 3"))

    # A: chart of all subregions
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    q1 = sorted(read_csv("q1_subregion_decoupling.csv"), key=lambda r: float(r["co2_per_capita_change_pct"]),
                reverse=True)
    a = new_like(prs, src, "APPENDIX A", "Q1: GDP and CO\u2082 per Capita Change by Subregion, 2010\u20132023")
    cd = CategoryChartData()
    cd.categories = [r["subregion"] + (" \u2713" if r["decoupled"].lower() == "true" else "") for r in q1]
    cd.add_series("GDP per capita change %", [float(r["gdp_per_capita_change_pct"]) for r in q1])
    cd.add_series("CO\u2082 per capita change %", [float(r["co2_per_capita_change_pct"]) for r in q1])
    ch = a.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.9), Inches(1.8), Inches(11.5), Inches(4.95),
                            cd).chart
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.TOP
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(10)
    for ser, col in zip(ch.plots[0].series, (NAVY, RED)):
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = RGBColor.from_string(col)
    ch.plots[0].gap_width = 60
    ch.plots[0].overlap = 0
    ca, va = ch.category_axis, ch.value_axis
    ca.tick_labels.font.size = Pt(9)
    va.tick_labels.font.size = Pt(9)
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = RGBColor.from_string(GRID)
    from pptx.enum.chart import XL_TICK_LABEL_POSITION
    ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    ca.format.line.color.rgb = RGBColor.from_string(GRID)
    tb = a.shapes.add_textbox(Inches(0.9), Inches(1.5), Inches(11.5), Inches(0.3))
    tb.text_frame.text = ("\u2713 = decoupled (GDP per capita up, CO\u2082 per capita down). Population-weighted; "
                          "countries with data in both years. Sorted by CO\u2082 change.")
    for r in tb.text_frame.paragraphs[0].runs:
        r.font.size, r.font.name = Pt(10), "Arial"
        r.font.color.rgb = RGBColor.from_string("5B6472")

    # B: top 5 table
    q2 = read_csv("q2_top_carbon_intensity_by_income.csv")
    b = new_like(prs, src, "APPENDIX B", "Q2: Top 5 CO\u2082 per US$ of GDP by Income Group, 2023")
    rows = [["Income group", "Rank", "Country", "Landlocked", "kg CO\u2082 per $", "t CO\u2082 per capita",
             "GDP per capita ($)"]]
    for r in q2:
        rows.append([r["income_group"], r["rnk"], r["country_name"], "Yes" if r["landlocked"] == "true" else "No",
                     f"{float(r['co2_kg_per_usd_gdp']):.2f}", f"{float(r['co2_per_capita_t']):.2f}",
                     f"{float(r['gdp_per_capita_usd']):,.0f}"])
    add_table(b, 0.9, 1.6, 11.5, rows, (2.4, 0.8, 2.6, 1.3, 1.4, 1.5, 1.5), size=10, row_h=0.235)


def main():
    prs = Presentation(HERE / "template.pptx")
    S = prs.slides
    title_slide(S[1])
    exec_summary_slide(S[2])
    plan_slide(S[3])
    architecture_slide(S[4])
    setup_slide(S[5])
    source_systems_slide(S[6])
    bronze_slide(S[7])
    cleaning_slide(S[8])
    integration_slide(S[9])
    validation_slide(S[10])
    trace_slide(S[11])
    athena_slide(S[12])
    findings_slide(S[13])
    appendix(prs, S[14])
    delete_slide(prs, 0)  # the instructions slide
    renumber_footers(prs)
    out = HERE / "DS4300-Project-2-Report.pptx"
    prs.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
