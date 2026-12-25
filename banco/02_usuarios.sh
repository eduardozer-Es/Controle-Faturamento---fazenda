#!/bin/bash
set -e
psql -v ON_ERROR_STOP=1 -U postgres -d fazenda -v mb="$METABASE_DB_PASSWORD" -v lt="$LEITURA_PASSWORD" <<'SQL'
CREATE ROLE metabase LOGIN PASSWORD :'mb';
CREATE DATABASE metabase OWNER metabase;
CREATE ROLE leitura LOGIN PASSWORD :'lt';
GRANT USAGE ON SCHEMA public TO leitura;
SELECT format('GRANT SELECT ON %I TO leitura', viewname)
  FROM pg_views WHERE schemaname = 'public' \gexec
SQL
