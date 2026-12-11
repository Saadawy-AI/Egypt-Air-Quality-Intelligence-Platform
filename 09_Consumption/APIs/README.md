# APIs

Internal allowlisted platform operations API; its implementation and Docker build context now live in control_api/.

## Current implementation

- [control_api/](control_api/)
- [docker-compose.yml](../../docker-compose.yml)

## Compatibility boundary

The package is physically located beside this README. Compose builds from this directory and developer containers mount it into /workspace/control_api; tests load the application from this canonical path.
