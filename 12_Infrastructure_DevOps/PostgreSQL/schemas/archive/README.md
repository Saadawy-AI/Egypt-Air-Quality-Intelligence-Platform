# Archived Combined PostgreSQL Schemas

These files are historical pre-separation snapshots of the former combined `airquality` database. They contain a mixture of operational tables and analytical facts/dimensions.

They are retained for rollback, historical inspection, and data migration evidence only. They are not mounted by Docker Compose, not used by the Gold loader, and must not be treated as the current bootstrap schema.

Current schemas:
- OLTP: `postgres/oltp/schema.sql`
- OLAP: `postgres/olap/schema.sql`
