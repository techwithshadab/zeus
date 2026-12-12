# Postgres 16 + PostGIS 3 + pgvector — multi-arch (amd64 + arm64).
# The official postgres image already ships the PGDG apt repository.
FROM postgres:16-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      postgresql-16-postgis-3 \
      postgresql-16-postgis-3-scripts \
      postgresql-16-pgvector \
 && rm -rf /var/lib/apt/lists/*
COPY init/ /docker-entrypoint-initdb.d/
# .inc suffix: the postgres entrypoint only auto-runs *.sh/*.sql; the init script calls it
COPY bootstrap.sql /docker-entrypoint-initdb.d/bootstrap.sql.inc
