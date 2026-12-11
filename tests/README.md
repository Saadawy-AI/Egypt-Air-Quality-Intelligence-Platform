# Test Suites

Canonical executable test location.

- unit/: deterministic unit and integration-contract tests.
- integration/: service and connector integration tests.
- acceptance/, end_to_end/, performance/: higher-level suites.
- postgres/: PostgreSQL schema and operational contract tests under tests/postgres and tests/unit/postgres.
- pytest.ini: repository test discovery and markers.
- docker-compose.spark-test.yml: isolated Spark test overlay.
