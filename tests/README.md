# Tests

Repository-level test navigation entry point. Executable suites remain at their current paths because pytest.ini, Docker test overlays, editor tasks, scripts and historical evidence refer to them.

- Unit/integration/acceptance/end-to-end/performance: [testing/](../testing/)
- PostgreSQL schema tests: [postgres/tests/](../postgres/tests/)
- Pytest configuration: [pytest.ini](../pytest.ini)
- Spark Docker test overlay: [docker-compose.spark-test.yml](../docker-compose.spark-test.yml)

Do not relocate test packages until all path references and CI/test configuration are migrated together.
