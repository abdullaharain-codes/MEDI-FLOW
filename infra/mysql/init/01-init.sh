#!/bin/sh
set -eu

# Creates MediFlow databases and least-privilege users.
# Runs only on first MySQL initialization (empty data volume).
# Passwords are supplied via environment variables from docker-compose.

validate_name() {
  value="$1"
  label="$2"
  if ! printf '%s' "$value" | grep -Eq '^[A-Za-z0-9_]+$'; then
    echo "Invalid $label: use only letters, digits, and underscore." >&2
    exit 1
  fi
}

validate_password() {
  value="$1"
  label="$2"
  if [ -z "$value" ]; then
    echo "Missing $label." >&2
    exit 1
  fi
  if ! printf '%s' "$value" | grep -Eq '^[A-Za-z0-9_-]+$'; then
    echo "Invalid $label: use only letters, digits, underscore, and hyphen." >&2
    exit 1
  fi
}

validate_name "${MYSQL_DATABASE}" "MYSQL_DATABASE"
validate_name "${MYSQL_TEST_DATABASE}" "MYSQL_TEST_DATABASE"
validate_name "${MYSQL_MIGRATOR_USER}" "MYSQL_MIGRATOR_USER"
validate_name "${MYSQL_APP_USER}" "MYSQL_APP_USER"
validate_password "${MYSQL_MIGRATOR_PASSWORD}" "MYSQL_MIGRATOR_PASSWORD"
validate_password "${MYSQL_APP_PASSWORD}" "MYSQL_APP_PASSWORD"

mysql --user=root --password="${MYSQL_ROOT_PASSWORD}" <<SQL
CREATE DATABASE IF NOT EXISTS \`${MYSQL_DATABASE}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS \`${MYSQL_TEST_DATABASE}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS '${MYSQL_MIGRATOR_USER}'@'%' IDENTIFIED BY '${MYSQL_MIGRATOR_PASSWORD}';
ALTER USER '${MYSQL_MIGRATOR_USER}'@'%' IDENTIFIED BY '${MYSQL_MIGRATOR_PASSWORD}';
GRANT ALL PRIVILEGES ON \`${MYSQL_DATABASE}\`.* TO '${MYSQL_MIGRATOR_USER}'@'%' WITH GRANT OPTION;
GRANT ALL PRIVILEGES ON \`${MYSQL_TEST_DATABASE}\`.* TO '${MYSQL_MIGRATOR_USER}'@'%' WITH GRANT OPTION;

CREATE USER IF NOT EXISTS '${MYSQL_APP_USER}'@'%' IDENTIFIED BY '${MYSQL_APP_PASSWORD}';
ALTER USER '${MYSQL_APP_USER}'@'%' IDENTIFIED BY '${MYSQL_APP_PASSWORD}';
GRANT SELECT ON \`${MYSQL_DATABASE}\`.* TO '${MYSQL_APP_USER}'@'%';
GRANT SELECT ON \`${MYSQL_TEST_DATABASE}\`.* TO '${MYSQL_APP_USER}'@'%';

FLUSH PRIVILEGES;
SQL
