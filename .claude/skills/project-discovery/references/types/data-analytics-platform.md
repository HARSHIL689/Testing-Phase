# Data engineering, pipelines and analytics

Matches the architecture skill: sysdesign-type-data-analytics-platform. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- Wrong numbers that look right
- A rerun doubles the rows
- Late or missing source data goes unnoticed
- A changed source column breaks everything after it

## What to look at, by suite

| Suite | Look at |
|---|---|
| static | SQL and pipeline files are valid; the job graph loads without a cycle |
| unit | each transformation with a small input and an expected output: nulls, duplicates, wrong types, time zones, end of month |
| database | schema of each layer, keys unique and present, allowed values, links between tables, partitions |
| integration | whole pipeline on a small sample: totals match the source; run twice gives the same result; backfill of an old day; late rows; failure halfway and restart; bad rows go to quarantine |
| api | export or query API with the caller's rights |
| ui-e2e | a dashboard shows the number that was calculated by hand |
| regression | saved small input and approved output compared row by row |
| performance | expected daily volume within the time window |
| non-functional | freshness, alerts when data is missing, personal data masked, retention |

## Ask if the documents do not say

- The exact definition of each metric: what counts, which time zone, which day?
- Which source wins if two disagree?
- How late may data arrive, and what happens then?
- What share of bad rows stops the run?

## Tools that fit

Suggestion: pytest, dbt tests, Great Expectations or Soda, DuckDB or a container of the real engine, Airflow or Dagster test helpers, chispa for Spark.

## Easy to get wrong

- Row counts alone do not prove that values are right: compare sums and samples.
- DuckDB or SQLite is not the same as BigQuery or Snowflake: mark engine-specific cases as not run.
- Never copy production data for tests; make synthetic rows.
