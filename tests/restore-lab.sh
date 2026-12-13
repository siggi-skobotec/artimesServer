#!/bin/bash
# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.

# Run only on an isolated Docker lab host with a synthetic dump. Do not bind
# host directories, reuse a container or connect to a production database.
set -euo pipefail
umask 077
if [[ $# != 3 || $1 != --isolated-lab ]]; then
    echo "Usage: bash tests/restore-lab.sh --isolated-lab DUMP.sql.zst docker.io/library/mariadb@sha256:DIGEST" >&2
    exit 2
fi
dump=$2
image=$3
[[ -f $dump && ! -L $dump ]]
[[ $image =~ ^docker.io/library/mariadb@sha256:[0-9a-f]{64}$ ]]
zstd -t -- "$dump"
docker image inspect "$image" >/dev/null

# The throwaway instance has no network interface except loopback. Its
# database lives exclusively in tmpfs. Scope cleanup to the returned ID.
id=$(docker run --pull=never --detach --network none --tmpfs /var/lib/mysql \
    --env MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=1 "$image")
[[ $id =~ ^[0-9a-f]{64}$ ]]
cleanup_lab_database() {
    docker rm --force --volumes "$id" >/dev/null
}
trap cleanup_lab_database EXIT

for attempt in {1..90}; do
    if docker exec "$id" healthcheck.sh --connect --innodb_initialized; then
        break
    fi
    sleep 2
done
docker exec "$id" healthcheck.sh --connect --innodb_initialized
zstd -dc -- "$dump" | docker exec -i "$id" mariadb --user=root
docker exec "$id" mariadb-check --user=root --check nextcloud
tables=$(docker exec "$id" mariadb --user=root -N -e \
    "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='nextcloud' AND table_name IN ('oc_users','oc_filecache','oc_appconfig')")
[[ $tables == 3 ]] || { echo "Expected Nextcloud tables missing" >&2; exit 1; }
echo "Isolated import and table checks passed"
