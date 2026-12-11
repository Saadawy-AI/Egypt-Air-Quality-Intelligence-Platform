# Local Spark on Docker — Setup and Verification

**Date:** 2026-12-07  
**Status:** Local Spark Standalone cluster operational; Spark test runner validated.

## 1. Purpose and boundary

Local Spark is retained for development, debugging, and automated Spark tests. It is not the production transformation or ML-training platform. The approved target assigns production Bronze/Silver/Gold processing and ML workloads to Azure Databricks, with local Airflow limited to orchestration.

Local Spark must not be treated as a second production pipeline or as a replacement for Databricks.

## 2. Docker runtime

The existing `docker-compose.yml` defines the local Spark Standalone cluster:

| Component | Configuration |
|---|---|
| Spark version | Apache Spark 3.5.7 |
| Master service | `spark-master` |
| Master RPC | `spark://spark-master:7077` |
| Master UI | `http://localhost:8083` |
| Worker service | `spark-worker` |
| Worker UI | `http://localhost:8081` |
| Worker default capacity | 3 cores, 2048 MiB Spark worker memory |
| Worker container limit | 3 GiB |
| Shared data mount | Docker named volume `project_data` at `/opt/project-data` |
| Image | `egypt-air-quality-spark:local` |

The Spark image is built from `apache/spark:3.5.7` and copies the repository Spark applications into `/opt/spark-apps`. The master and worker use the same image and shared project-data volume.

## 3. Health-check correction

The old worker health check incorrectly required the Bronze, Silver, Gold, and checkpoint directories to exist before considering the worker healthy. That made an intentionally empty Silver/Gold lake appear as a failed Spark worker after the approved data reset.

The Compose health check now tests the worker RPC/web endpoint only. Spark applications are responsible for creating their output directories. The shared Docker volume was given empty `silver` and `gold` roots owned by the Spark UID (185); no existing files, checkpoints, or Docker volumes were removed.

The currently running worker was not recreated during this change, to avoid interrupting the active local Bronze streaming application. Its existing health check became healthy after the empty roots were restored. The updated Compose health-check definition will be used on the next controlled worker recreation.

## 4. Spark test runner

`docker-compose.spark-test.yml` provides an isolated test container:

- Spark 3.5.7 with PySpark and pytest.
- Source and tests mounted read-only.
- `network_mode: none`.
- Container filesystem read-only, with a bounded temporary filesystem.
- Non-root UID 185.
- Repository `pytest.ini` mounted so the `spark` marker is registered.
- Pytest cache provider disabled because the workspace is read-only.

Run the Spark unit suite with:

```bash
docker compose -f docker-compose.spark-test.yml run --rm spark-tests
```

Latest result: **6 passed**, exit code 0, no warnings.

## 5. Runtime verification performed

1. `docker compose config --quiet` — passed.
2. Spark master HTTP status endpoint — `ALIVE`.
3. Master registered **1 live worker**, advertising **3 cores**.
4. Worker health — `healthy`.
5. Submitted a real PySpark job to `spark://spark-master:7077`; the master assigned an executor to the worker.
6. Distributed smoke job processed 1,000 rows over 4 partitions and verified `sum(id) = 499500`.
7. Spark application exited successfully and released its executor.
8. Temporary smoke-test files were removed from the repository and container.
9. Spark test runner — **6 passed**.

The cluster smoke test proves that the master can schedule work on the Docker worker; it is not an end-to-end Bronze-to-Gold pipeline acceptance test.

## 6. Useful commands

Start only the local Spark cluster (without starting the full platform):

```bash
docker compose up -d spark-master spark-worker
```

Check cluster containers:

```bash
docker compose ps spark-master spark-worker
```

Check the master status:

```bash
curl http://localhost:8083/json/
```

Run Spark unit tests:

```bash
docker compose -f docker-compose.spark-test.yml run --rm spark-tests
```

Submit an application from the worker container:

```bash
docker exec -it egypt-air-quality-spark-worker-1 \
  /opt/spark/bin/spark-submit \
  --master spark://spark-master:7077 \
  /opt/spark-apps/<application-path>.py
```

## 7. Current operational notes

- `spark-master` and `spark-worker` are running and healthy at the time of verification.
- The legacy `spark-bronze` streaming service remains running and has an active application on the local cluster.
- `spark-silver` and `spark-gold` remain stopped after the approved Silver/Gold reset; they were not restarted by this work.
- Existing checkpoints were preserved.
- No database volumes, Docker volumes, Azure resources, or Azure data were modified.
- No backup was created.
- No Git commit, push, reset, checkout, or clean was performed.

## 8. Operational boundary

Use this cluster for local Spark development and test submissions. Do not enable local Silver/Gold streaming services as production substitutes for Databricks. Keep production transformations and ML training on the approved Azure Databricks path, orchestrated by local Airflow Jobs.
