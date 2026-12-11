# Local Runtime Remediation — 2026-12-06

## Scope
Local Docker/Airflow/Kafka/Python development environment only. No Azure operations, volume deletion, database schema changes, or Git history operations were performed.

## Gold loader / Airflow reconciliation
- Root cause observed: three OLAP source-batch registry rows had been committed with zero source rows while their committed Gold Parquet batches later contained non-zero rows. The Airflow reconciliation task correctly rejected the mismatch.
- Backed up the original loader to `backups/gold_loader.py.pre_zero_row_registry_recovery_20261206`.
- Updated `postgres/loaders/gold_loader.py` to:
  - Ignore committed Gold batch directories that contain only zero-row Parquet parts.
  - Compare current source row counts against the OLTP ledger before treating a batch as fully reconciled.
  - Recover only a provably empty OLAP registry row (row_count and all route counters zero); non-empty or partially loaded registry rows remain protected by a hard mismatch.
  - Use a conditional conflict update restricted to the zero-row registry case.
- Granted `UPDATE` on `core.source_batch_registry` to `warehouse_app`, the minimum table-level privilege required by that guarded recovery path.
- Reconciled affected batches:
  - `2000000235`: 5 source rows; 4 routed to facts; 1 unmapped.
  - `2000000239`: 10 source rows; 8 routed to facts; 2 unmapped.
  - `2000000248`: 5 source rows; 4 routed to facts; 1 unmapped.
- For all three, OLTP ledger and OLAP registry now agree on source row count and reconciliation status. Loader logs show zero failed batches and no pending backlog after recovery.
- Restarted only `postgres-loader` so it loaded the patched source. No database volumes or source Parquet files were removed or rewritten.

## Kafka security validation
- Ran a separate temporary Kafka 4.1.0 client using the project's TLS truststore and SASL/PLAIN credentials over SASL_SSL.
- Topic listing authenticated successfully.
- `silver-batch-notifications` retention was confirmed as `2592000000` ms (30 days).
- A temporary audit topic passed producer-to-consumer message round-trip.
- A later diagnostic attempt using the broker's localhost listener without SASL_SSL settings failed in the ad-hoc CLI client with Java heap exhaustion; this was an intentionally incorrect client configuration, not a broker health failure. The broker remained Healthy. Use the SASL_SSL client configuration for all future CLI diagnostics.

## Development environment
- Installed the pinned development linter from `requirements-dev.txt` into the active Conda `project` environment: Ruff 0.17.6. Pytest 9.2.0 was already installed.
- `pip check`: PASS.
- Ruff across project source/test directories: PASS.
- Python compileall across core modules: PASS.
- Non-Spark unit suite: 168 passed, 4 warnings, 3 subtests passed.
- `docker compose config -q`: PASS.
- `git diff --check`: PASS (only existing LF/CRLF warnings).

## Runtime status at report time
- Kafka: Healthy.
- Spark: one worker alive; Bronze, Silver, and Gold streaming applications all RUNNING.
- Airflow: no DAG import errors; current scheduled run `2026-12-06T21:15:00+00:00` passed preflight, ingestion, and Bronze freshness; it was still waiting for the next Silver streaming output at report time. It has not yet completed the full DAG.
- The earlier scheduled run `2026-12-06T20:15:00+00:00` remains historically failed; its ledger mismatch was repaired, but Airflow's clear command found no task instance to clear. Do not rewrite historical run state to make it appear successful.
- Spark-specific pytest module remains unverified on the Windows host; the current Spark runtime image does not include the local pytest/PySpark Python package setup required to run that suite directly.

## Not performed
- No old/staged containers were deleted.
- No volumes, checkpoints, Gold/Bronze/Silver source files, or database data were deleted.
- No database schema was changed.
- No Git commit, push, reset, checkout, or clean was run.
- No Azure CLI or cloud deployment was used.
