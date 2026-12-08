#!/bin/bash
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
SELECT 'CREATE DATABASE studyflow_alpha'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'studyflow_alpha')\gexec
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'studyflow_alpha_app') THEN
    CREATE ROLE studyflow_alpha_app LOGIN PASSWORD 'studyflow';
  END IF;
END
\$\$;
GRANT CONNECT ON DATABASE studyflow_alpha TO studyflow_alpha_app;
GRANT ALL PRIVILEGES ON DATABASE studyflow_alpha TO studyflow;
EOSQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "studyflow_alpha" <<-EOSQL
GRANT USAGE ON SCHEMA public TO studyflow_alpha_app;
GRANT CREATE ON SCHEMA public TO studyflow;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO studyflow_alpha_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO studyflow_alpha_app;
EOSQL
