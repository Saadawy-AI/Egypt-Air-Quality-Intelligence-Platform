# Legacy Combined-Database Migrations

SQL files in this folder were written for the former combined `airquality` database. Some alter analytical dimensions/facts and some drop legacy tables as part of a same-database cutover.

They are intentionally excluded from the active migration runner. Do not move them back into the active migration directory or run them against `egypt_air_operations`.

The current OLTP bootstrap is `postgres/oltp/schema.sql`; OLAP bootstrap/migrations are maintained separately under `postgres/olap`.
