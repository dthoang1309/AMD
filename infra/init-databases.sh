#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v document_password="$DOCUMENT_DB_PASSWORD" \
  -v job_password="$JOB_DB_PASSWORD" \
  -v processing_password="$PROCESSING_DB_PASSWORD" \
  -v preview_password="$PREVIEW_DB_PASSWORD" <<'SQL'
CREATE USER document_user WITH PASSWORD :'document_password';
CREATE USER job_user WITH PASSWORD :'job_password';
CREATE USER processing_user WITH PASSWORD :'processing_password';
CREATE USER preview_user WITH PASSWORD :'preview_password';
CREATE DATABASE document_db OWNER document_user;
CREATE DATABASE job_db OWNER job_user;
CREATE DATABASE processing_db OWNER processing_user;
CREATE DATABASE preview_db OWNER preview_user;
REVOKE CONNECT ON DATABASE document_db FROM PUBLIC;
REVOKE CONNECT ON DATABASE job_db FROM PUBLIC;
REVOKE CONNECT ON DATABASE processing_db FROM PUBLIC;
REVOKE CONNECT ON DATABASE preview_db FROM PUBLIC;
SQL
