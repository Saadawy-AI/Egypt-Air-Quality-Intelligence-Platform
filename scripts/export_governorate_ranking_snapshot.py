# Databricks notebook source
# Export a small consumer snapshot from the published Delta Gold ranking.
import json

GOLD_ROOT = "abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/analytics/governorate_pollution_monthly/v1"
RANKING_PATH = f"{GOLD_ROOT}/views/vw_governorate_pollution_ranking_12m"
MANIFEST_PATH = f"{GOLD_ROOT}/_metadata/manifest.json"

ranking_df = (
    spark.read.format("delta").load(RANKING_PATH).orderBy("pollution_rank", "name_en")
)
ranking_rows = [row.asDict(recursive=True) for row in ranking_df.collect()]
manifest = json.loads(dbutils.fs.head(MANIFEST_PATH, 1_000_000))

if len(ranking_rows) != 27:
    raise RuntimeError(
        f"Expected 27 governorate ranking rows, found {len(ranking_rows)}"
    )
if manifest.get("validation_status") != "passed":
    raise RuntimeError("Gold manifest is not marked as validated.")

snapshot = {
    "dataset": manifest.get("dataset"),
    "period_start": manifest.get("period_start"),
    "period_end": manifest.get("period_end"),
    "generated_at_utc": manifest.get("generated_at_utc"),
    "generated_at_cairo": manifest.get("generated_at_cairo"),
    "reporting_timezone": manifest.get("reporting_timezone", "Africa/Cairo"),
    "source": manifest.get("source"),
    "counts": manifest.get("counts"),
    "validation_status": manifest.get("validation_status"),
    "ranking": ranking_rows,
}
dbutils.notebook.exit(json.dumps(snapshot, ensure_ascii=False, default=str))
