"""All transformation logic for Steps 4 and 5, as plain functions:
DataFrame(s) in, DataFrame(s) + counts out. No S3 or catalog code here, which
keeps the logic easy to read and to test on small sample data.
"""
import unicodedata

from pyspark.sql import functions as F
from pyspark.sql import types as T

# ============================================================ key normalizing


def _accent_table():
    """Build a character map once: 'é'->'e', 'Ô'->'O', 'ñ'->'n', ... for the
    Latin letters with accents (U+00C0-U+024F)."""
    src, dst = [], []
    for code in range(0x00C0, 0x0250):
        ch = chr(code)
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
        if len(base) == 1 and base.isascii() and base != ch:
            src.append(ch)
            dst.append(base)
    return "".join(src), "".join(dst)


_ACCENTED, _PLAIN = _accent_table()


def remove_diacritics(col):
    """Native Spark translate() (no Python UDF): replaces each accented letter."""
    return F.translate(col, _ACCENTED, _PLAIN)


def normalize_key(col, crosswalk=None):
    """Join-key cleanup: strip accents, trim spaces, upper-case, '' -> null,
    then map known alternate codes (e.g. OWID_KOS -> XKX) via the crosswalk."""
    key = F.upper(F.trim(remove_diacritics(col)))
    key = F.when(key == "", None).otherwise(key)
    if crosswalk:
        mapping = F.create_map(*[F.lit(x) for pair in crosswalk.items() for x in pair])
        key = F.coalesce(mapping[key], key)
    return key


def strip_bom_columns(df):
    """CSV exports sometimes start with an invisible byte-order mark (\\ufeff)
    that ends up glued to the first column name."""
    return df.toDF(*[c.replace("﻿", "").strip() for c in df.columns])


def _col(df, name, dtype="string"):
    """Column if it exists, else a typed null (sources add/drop columns over time)."""
    return F.col(f"`{name}`").cast(dtype) if name in df.columns else F.lit(None).cast(dtype)


def _clean_str(c):
    c = F.trim(c)
    return F.when(c == "", None).otherwise(c)


def _dup_count(df, keys):
    return df.count() - df.dropDuplicates(keys).count()


# ================================================================ Step 4: WDI


def clean_wdi_indicators(raw, indicator_codes, crosswalk):
    """Wide WDI file (one column per year) -> long table:
    one row per country x indicator x year, keeping only the indicators we use."""
    df = strip_bom_columns(raw)
    stats = {"raw_rows": df.count()}
    year_cols = [c for c in df.columns if c.isdigit()]

    df = df.filter(F.trim(F.col("Indicator Code")).isin(list(indicator_codes)))
    stats["rows_for_selected_indicators"] = df.count()

    # stack() turns the year columns into (year, value) rows: an unpivot.
    stack = f"stack({len(year_cols)}, " + ", ".join(f"'{y}', `{y}`" for y in year_cols) + ") as (year_str, value_str)"
    long = df.select(
        _clean_str(F.col("Country Name")).alias("country_name"),
        F.col("Country Code").alias("country_code_raw"),
        F.trim(F.col("Indicator Code")).alias("indicator_code"),
        _clean_str(F.col("Indicator Name")).alias("indicator_name"),
        F.expr(stack),
    )
    stats["unpivoted_rows"] = long.count()

    long = long.select(
        normalize_key(F.col("country_code_raw"), crosswalk).alias("iso3"),
        "country_name", "indicator_code", "indicator_name",
        F.col("year_str").cast(T.IntegerType()).alias("year"),
        F.trim(F.col("value_str")).cast(T.DoubleType()).alias("value"),
    )
    with_value = long.filter(F.col("value").isNotNull())
    stats["empty_cells_dropped"] = stats["unpivoted_rows"] - with_value.count()

    keys = ["iso3", "indicator_code", "year"]
    stats["duplicates_removed"] = _dup_count(with_value, keys)
    clean = with_value.dropDuplicates(keys)
    stats["clean_rows"] = clean.count()
    return clean, stats


def clean_wdi_country(raw, crosswalk):
    """WDI country metadata. Rows without a region are aggregates
    (World, Euro area, High income, ...), so they are flagged, not deleted."""
    df = strip_bom_columns(raw)
    stats = {"raw_rows": df.count()}
    out = df.select(
        normalize_key(_col(df, "Country Code"), crosswalk).alias("iso3"),
        _clean_str(_col(df, "Table Name")).alias("country_name"),
        _clean_str(_col(df, "Long Name")).alias("long_name"),
        F.upper(_clean_str(_col(df, "2-alpha code"))).alias("iso2"),
        _clean_str(_col(df, "Region")).alias("wb_region"),
        _clean_str(_col(df, "Income Group")).alias("income_group"),
        _clean_str(_col(df, "Currency Unit")).alias("currency_unit"),
    ).withColumn("is_aggregate", F.col("wb_region").isNull())
    stats["null_keys_dropped"] = out.filter(F.col("iso3").isNull()).count()
    out = out.filter(F.col("iso3").isNotNull())
    stats["duplicates_removed"] = _dup_count(out, ["iso3"])
    out = out.dropDuplicates(["iso3"])
    stats["aggregates_flagged"] = out.filter("is_aggregate").count()
    stats["clean_rows"] = out.count()
    return out, stats


# =============================================================== Step 4: OWID


def _owid_iso3(code, name, crosswalk, name_crosswalk):
    """Normalized code; if OWID left it empty, fall back to a known country name."""
    key = normalize_key(code, crosswalk)
    if name_crosswalk:
        by_name = F.create_map(*[F.lit(x) for pair in name_crosswalk.items() for x in pair])
        key = F.coalesce(key, by_name[_clean_str(name)])
    return key


def clean_owid(raw, keep_columns, crosswalk, name_crosswalk=None):
    df = strip_bom_columns(raw)
    stats = {"raw_rows": df.count()}
    numeric = [c for c in keep_columns if c not in ("country", "year", "iso_code")]
    out = df.select(
        _clean_str(F.col("country")).alias("country_name"),
        remove_diacritics(_clean_str(F.col("country"))).alias("country_name_ascii"),
        F.col("iso_code").alias("iso_code_raw"),
        _owid_iso3(F.col("iso_code"), F.col("country"), crosswalk, name_crosswalk).alias("iso3"),
        F.col("year").cast(T.IntegerType()).alias("year"),
        *[_col(df, c, "double").alias(c) for c in numeric],
    )
    # OWID mixes countries with regions/groups (World, Africa, High-income...):
    # those have no ISO code or an OWID_ code. Flag them; curate excludes them.
    out = out.withColumn("is_aggregate", F.col("iso3").isNull() | F.col("iso3").startswith("OWID_"))
    out = out.withColumnRenamed("co2", "co2_mt").withColumnRenamed("co2_per_capita", "co2_per_capita_t")

    stats["exact_duplicates_removed"] = _dup_count(out, out.columns)
    out = out.dropDuplicates()
    # a country should appear once per year; aggregates are keyed by name instead
    out = out.withColumn("_key", F.coalesce(F.when(~F.col("is_aggregate"), F.col("iso3")),
                                            F.concat(F.lit("AGG:"), F.col("country_name"))))
    stats["key_duplicates_removed"] = _dup_count(out, ["_key", "year"])
    out = out.dropDuplicates(["_key", "year"]).drop("_key")
    stats["aggregates_flagged"] = out.filter("is_aggregate").count()
    stats["clean_rows"] = out.count()
    return out, stats


# ===================================================== Step 4: REST Countries

# Explicit schema for the fields we use. Objects whose inner shape we don't
# rely on are read as raw JSON strings (StringType) and parsed below.
REST_SCHEMA = T.StructType([
    T.StructField("names", T.StructType([T.StructField("common", T.StringType()),
                                         T.StructField("official", T.StringType())])),
    T.StructField("codes", T.StructType([T.StructField(c, T.StringType())
                                         for c in ("alpha_2", "alpha_3", "ccn3", "cioc")])),
    T.StructField("region", T.StringType()),
    T.StructField("subregion", T.StringType()),
    T.StructField("landlocked", T.BooleanType()),
    T.StructField("borders", T.ArrayType(T.StringType())),
    T.StructField("languages", T.ArrayType(T.StringType())),
    T.StructField("currencies", T.ArrayType(T.StringType())),  # v5: [{code, name, symbol}]
    T.StructField("capitals", T.ArrayType(T.StringType())),
    T.StructField("area", T.StructType([T.StructField("kilometers", T.DoubleType())])),
    T.StructField("population", T.DoubleType()),
    T.StructField("memberships", T.MapType(T.StringType(), T.BooleanType())),
])


def _json_field(raw_col, *paths):
    """First non-null of several JSON paths; plain strings are returned as-is."""
    found = F.coalesce(*[F.get_json_object(raw_col, p) for p in paths])
    return F.when(F.trim(raw_col).startswith("{"), found).otherwise(raw_col)


def clean_countries(raw, crosswalk):
    """Nested country documents -> one flat `countries` table plus child tables
    for each array/map (borders, languages, currencies, memberships)."""
    stats = {"raw_rows": raw.count()}
    base = raw.select(
        normalize_key(F.col("codes.alpha_3"), crosswalk).alias("iso3"),
        F.upper(_clean_str(F.col("codes.alpha_2"))).alias("iso2"),
        # numeric codes must be 3 digits; restore leading zeros ("4" -> "004")
        F.lpad(F.regexp_replace(_clean_str(F.col("codes.ccn3")), r"\.0+$", ""), 3, "0").alias("ccn3"),
        F.upper(_clean_str(F.col("codes.cioc"))).alias("cioc"),
        _clean_str(F.col("names.common")).alias("common_name"),
        remove_diacritics(_clean_str(F.col("names.common"))).alias("common_name_ascii"),
        _clean_str(F.col("names.official")).alias("official_name"),
        _clean_str(F.col("region")).alias("region"),
        _clean_str(F.col("subregion")).alias("subregion"),
        F.col("landlocked").cast(T.BooleanType()).alias("landlocked"),
        F.col("area.kilometers").cast(T.DoubleType()).alias("area_km2"),
        F.col("population").cast(T.LongType()).alias("population"),
        F.col("memberships")["eu"].alias("is_eu_member"),
        F.col("memberships")["un"].alias("is_un_member"),
        "borders", "languages", "currencies", "capitals", "memberships",
    )
    stats["null_keys_dropped"] = base.filter(F.col("iso3").isNull()).count()
    base = base.filter(F.col("iso3").isNotNull())
    stats["duplicates_removed"] = _dup_count(base, ["iso3"])
    base = base.dropDuplicates(["iso3"])

    countries = base.select(
        "iso3", "iso2", "ccn3", "cioc", "common_name", "common_name_ascii", "official_name",
        "region", "subregion", "landlocked", "area_km2", "population", "is_eu_member", "is_un_member",
        _json_field(F.col("capitals")[0], "$.name", "$.name.common").alias("capital"),
        F.size(F.coalesce("borders", F.array())).alias("n_borders"),
    )
    borders = base.select("iso3", F.explode("borders").alias("b")) \
        .select("iso3", normalize_key(F.col("b"), crosswalk).alias("border_iso3"))
    languages = base.select("iso3", F.explode("languages").alias("lang_raw")).select(
        "iso3",
        _json_field(F.col("lang_raw"), "$.name", "$.english_name", "$.name_en", "$.english").alias("language_name"),
        F.get_json_object("lang_raw", "$.iso639_3").alias("iso639_3"),
        F.col("lang_raw").alias("language_raw_json"),
    )
    currencies = base.select("iso3", F.explode("currencies").alias("cur_raw")).select(
        "iso3", F.upper(F.trim(F.get_json_object("cur_raw", "$.code"))).alias("currency_code"),
        _json_field(F.col("cur_raw"), "$.name").alias("currency_name"),
        F.get_json_object("cur_raw", "$.symbol").alias("currency_symbol"),
    )
    memberships = base.select("iso3", F.explode("memberships").alias("membership", "is_member"))

    stats["clean_rows"] = countries.count()
    stats["child_rows"] = {"countries_borders": borders.count(), "countries_languages": languages.count(),
                           "countries_currencies": currencies.count(),
                           "countries_memberships": memberships.count()}
    return {"countries": countries, "countries_borders": borders, "countries_languages": languages,
            "countries_currencies": currencies, "countries_memberships": memberships}, stats


# ====================================================== Step 5: integration


def wdi_wide(wdi_indicators, indicator_map, start, end):
    """Long WDI rows -> one row per country-year with one column per indicator."""
    codes = list(indicator_map)
    wide = (wdi_indicators.filter(F.col("year").between(start, end))
            .filter(F.col("indicator_code").isin(codes))
            .groupBy("iso3", "year").pivot("indicator_code", codes).agg(F.first("value")))
    for code, name in indicator_map.items():
        wide = wide.withColumnRenamed(code, name)
    return wide


def join_failures(left, right, left_name, right_name, names):
    """Country codes present on one side but not the other (anti-joins)."""
    lk, rk = left.select("iso3").distinct(), right.select("iso3").distinct()
    only_l = lk.join(rk, "iso3", "left_anti").join(names, "iso3", "left").orderBy("iso3")
    only_r = rk.join(lk, "iso3", "left_anti").join(names, "iso3", "left").orderBy("iso3")
    return {
        "pair": f"{left_name} vs {right_name}",
        "matched_countries": lk.join(rk, "iso3").count(),
        f"only_in_{left_name}": [r.asDict() for r in only_l.collect()],
        f"only_in_{right_name}": [r.asDict() for r in only_r.collect()],
    }


def build_country_year_profile(wide, wdi_country, owid, countries):
    """One row per country per year where all three sources have the country."""
    wdi = (wide.join(wdi_country.select("iso3", "income_group", "is_aggregate"), "iso3", "left")
           .filter(~F.coalesce(F.col("is_aggregate"), F.lit(False))).drop("is_aggregate"))
    em = owid.filter(~F.col("is_aggregate")).select("iso3", "year", "co2_mt", "co2_per_capita_t")
    geo = countries.select("iso3", F.col("common_name").alias("country_name"), "region", "subregion",
                           "landlocked", "is_eu_member")
    p = wdi.join(em, ["iso3", "year"], "inner").join(geo, "iso3", "inner")
    p = p.withColumn("gdp_total_usd", F.col("gdp_per_capita_usd") * F.col("population"))
    # kg of CO2 per US$ of GDP: OWID tonnes (million t -> kg) / WDI GDP
    p = p.withColumn("co2_kg_per_usd_gdp",
                     F.when(F.col("gdp_total_usd") > 0, F.col("co2_mt") * 1e9 / F.col("gdp_total_usd")))
    return p.select(
        "iso3", "country_name", F.col("year").cast("int").alias("year"), "region", "subregion",
        "landlocked", "is_eu_member", "income_group",
        "gdp_per_capita_usd", F.col("population").cast("double").alias("population"),
        "gdp_total_usd", "renewable_share_pct", "co2_mt", "co2_per_capita_t", "co2_kg_per_usd_gdp",
    )


def build_subregion_decoupling(profile, start, end):
    """One row per subregion: did GDP per person rise while CO2 per person fell?
    Uses only countries with complete data in both years, so each subregion
    compares the same set of countries at the start and the end."""
    need = ["gdp_total_usd", "population", "co2_mt"]
    p = profile.filter(F.col("year").isin(start, end) & F.col("subregion").isNotNull())
    for c in need:
        p = p.filter(F.col(c).isNotNull())
    complete = p.groupBy("iso3").agg(F.countDistinct("year").alias("n")).filter("n = 2").select("iso3")
    p = p.join(complete, "iso3")
    agg = p.groupBy("subregion", "year").agg(
        F.countDistinct("iso3").alias("n_countries"), F.sum("gdp_total_usd").alias("gdp"),
        F.sum("population").alias("pop"), F.sum("co2_mt").alias("co2"))
    s = agg.filter(F.col("year") == start).select("subregion", "n_countries",
                                                   F.col("gdp").alias("gdp_s"), F.col("pop").alias("pop_s"),
                                                   F.col("co2").alias("co2_s"))
    e = agg.filter(F.col("year") == end).select("subregion", F.col("gdp").alias("gdp_e"),
                                                 F.col("pop").alias("pop_e"), F.col("co2").alias("co2_e"))
    d = s.join(e, "subregion")
    d = (d.withColumn("gdp_per_capita_start", F.col("gdp_s") / F.col("pop_s"))
          .withColumn("gdp_per_capita_end", F.col("gdp_e") / F.col("pop_e"))
          .withColumn("co2_per_capita_t_start", F.col("co2_s") * 1e6 / F.col("pop_s"))
          .withColumn("co2_per_capita_t_end", F.col("co2_e") * 1e6 / F.col("pop_e")))
    pct = lambda a, b: (F.col(b) / F.col(a) - 1) * 100  # noqa: E731
    d = (d.withColumn("gdp_per_capita_change_pct", pct("gdp_per_capita_start", "gdp_per_capita_end"))
          .withColumn("co2_per_capita_change_pct", pct("co2_per_capita_t_start", "co2_per_capita_t_end"))
          .withColumn("decoupled", (F.col("gdp_per_capita_change_pct") > 0) &
                      (F.col("co2_per_capita_change_pct") < 0))
          .withColumn("start_year", F.lit(start)).withColumn("end_year", F.lit(end)))
    return d.select("subregion", "start_year", "end_year", "n_countries",
                    "gdp_per_capita_start", "gdp_per_capita_end", "gdp_per_capita_change_pct",
                    "co2_per_capita_t_start", "co2_per_capita_t_end", "co2_per_capita_change_pct",
                    "decoupled")
