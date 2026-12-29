# Backup and restore

Use this procedure after initial provisioning, before a change to account bindings or grants, and before upgrades. It covers the **production** Identity database and its matching private configuration. It leaves the running service in place. The restore test uses a disposable database with no network and no connection to Keycloak.

The archive contains signing keys, account data, authenticator credentials and provider configuration. Protect it as carefully as the live database. Keep the snapshots outside all checkouts, limit access to the operator, and store an encrypted off-host copy according to the site's retention policy. Keep the external TLS private key under the certificate manager's control.

## Prepare the shell

Use Bash from `omega-identity` as the installation owner. Replace the example hostname, select the correct settings path and restore any `TLS_CERT_FILE` and `TLS_KEY_FILE` overrides. The native engine can differ from the Podman connection used by Stack. The function below keeps Podman failures visible to the shell.

```sh
native_identity_podman() {
  env -u CONTAINER_HOST -u CONTAINER_CONNECTION \
    CONTAINERS_CONF_OVERRIDE="$PWD/deploy/native.conf" podman "$@"
}
export OMEGA_IDENTITY_CONFIG="$HOME/.config/omega-identity-production/settings.json"
export IDENTITY_HOST=identity.example.org
export SNAPSHOT_ROOT="$HOME/.local/state/omega-identity/backups"
```

Check that `native_identity_podman ps` lists `omega-identity-production-db-1`, `omega-identity-production-keycloak-1` and `omega-identity-production-edge-1`. Check `git status --short` and preserve any local release fixes separately. The recorded revision identifies the committed source. Ensure there is enough free space for a temporary dump, the archive and an isolated copy of the database.

## Take a snapshot

Coordinate a quiet window. Pause changes to users, roles, client secrets and settings. For a cutover, also stop new writes and retain the previous database until the replacement passes verification. [pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) takes a consistent database snapshot. The settings and operator credential must correspond to that database.

```sh
(
  set -euo pipefail
  umask 077
  test -s "$OMEGA_IDENTITY_CONFIG"
  make init HOST="$IDENTITY_HOST"
  python3 -B -c 'from deploy.config import load
if load().mode != "production":
    raise SystemExit("Production profile required")'
  profile=$(dirname "$OMEGA_IDENTITY_CONFIG")
  test -s "$profile/operator.secret"
  make users >/dev/null
  db=omega-identity-production-db-1
  mkdir -p "$SNAPSHOT_ROOT"
  snapshot=$(mktemp -d "$SNAPSHOT_ROOT/$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
  printf 'Snapshot directory %s\n' "$snapshot"
  install -m 600 "$OMEGA_IDENTITY_CONFIG" "$snapshot/settings.json"
  install -m 600 "$profile/operator.secret" "$snapshot/operator.secret"
  git rev-parse HEAD > "$snapshot/identity-revision"
  native_identity_podman inspect "$db" --format '{{.Image}}' > "$snapshot/postgres-image"
  native_identity_podman inspect "$db" omega-identity-production-keycloak-1 \
    omega-identity-production-edge-1 --format '{{.Name}} {{.ImageName}} {{.ImageDigest}}' > "$snapshot/images"

  work=$(native_identity_podman exec "$db" mktemp -d /tmp/omega-export.XXXXXXXX)
  [[ "$work" =~ ^/tmp/omega-export\.[A-Za-z0-9]{8}$ ]]
  clear_identity_export() {
    native_identity_podman exec "$db" sh -ec '
      if test -f "$1/data"; then unlink "$1/data"; fi
      rmdir "$1"
    ' sh "$work"
  }
  trap clear_identity_export EXIT
  native_identity_podman exec "$db" sh -ec '
    umask 077
    pg_dump -Fc --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$1/data"
    pg_restore --list "$1/data" >/dev/null
  ' sh "$work"
  expected=$(native_identity_podman exec "$db" sha256sum "$work/data" | cut -d' ' -f1)
  native_identity_podman cp "$db:$work/data" "$snapshot/keycloak.dump"
  chmod 600 "$snapshot/keycloak.dump"
  printf '%s  %s\n' "$expected" "$snapshot/keycloak.dump" | sha256sum --check --quiet -
  (
    cd "$snapshot"
    sha256sum settings.json operator.secret identity-revision postgres-image images keycloak.dump > SHA256SUMS
    sha256sum --check --quiet SHA256SUMS
  )
  echo 'Copy verified. Restore test pending.'
)
```

Retain the printed directory path. This procedure checks an archive **inside** the source container and compares it with the copied file. A binary dump streamed through `podman exec` was truncated during an earlier restore rehearsal. A failed command, missing manifest or checksum mismatch means the snapshot is incomplete. Keep the last verified backup and retry into a new directory.

## Test restoration in isolation

Use a trusted snapshot. Set `SNAPSHOT` to the absolute directory printed above. On a different machine, first obtain the same database image using the recorded image digest and check its image ID. This example uses the local image with `--pull=never`.

```sh
export SNAPSHOT="$SNAPSHOT_ROOT/<directory-from-the-previous-step>"
```

The temporary server accepts only local socket connections inside the disposable container. Never use its trust setting in a deployed service. Keep `--network=none`, `listen_addresses=` and automatic removal together. No host port or existing volume is attached.

```sh
(
  set -euo pipefail
  umask 077
  : "${SNAPSHOT:?Set SNAPSHOT to the absolute path printed above}"
  (cd "$SNAPSHOT" && sha256sum --check --quiet SHA256SUMS)
  image=$(<"$SNAPSHOT/postgres-image")
  test_db=$(native_identity_podman run -d --rm --pull=never --network=none \
    -e POSTGRES_DB=restore -e POSTGRES_HOST_AUTH_METHOD=trust \
    "$image" -c listen_addresses=)
  trap 'native_identity_podman stop --time 10 "$test_db" >/dev/null' EXIT
  for attempt in {1..60}; do
    if native_identity_podman exec "$test_db" sh -ec \
      'test "$(cat /proc/1/comm)" = postgres && pg_isready -q -U postgres -d restore'; then
      break
    fi
    sleep 1
  done
  native_identity_podman exec "$test_db" sh -ec \
    'test "$(cat /proc/1/comm)" = postgres && pg_isready -q -U postgres -d restore'
  native_identity_podman cp "$SNAPSHOT/keycloak.dump" "$test_db:/tmp/keycloak.dump"
  native_identity_podman exec "$test_db" pg_restore --exit-on-error --single-transaction \
    --no-owner --no-acl -U postgres -d restore /tmp/keycloak.dump
  native_identity_podman exec "$test_db" psql -X -v ON_ERROR_STOP=1 -U postgres -d restore -c \
    'SELECT (SELECT count(*) FROM realm) AS realms,
            (SELECT count(*) FROM user_entity) AS users,
            (SELECT count(*) FROM credential) AS credentials,
            (SELECT count(*) FROM federated_identity) AS links,
            (SELECT count(*) FROM user_role_mapping) AS grants,
            (SELECT count(*) FROM identity_provider) AS providers;'
)
```

Expect [pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html) to exit successfully and the counts to agree with the snapshot's source. They include all realms, service accounts, default grants and disabled users. A new production realm normally has three identity providers. Save the exit result and counts in the private operations record. Check that the temporary container has exited.

## Recover service after an incident

1. Identify the last verified snapshot. Save any recoverable current state separately. Freeze incoming writes and preserve the previous volume. Never overwrite the only copy or run two public instances with the same issuer.
2. Verify the checksums, source revision, image digests and isolated restore. Prepare a **new** persistent PostgreSQL volume with the matching database owner and an empty application database. Keep Keycloak stopped while restoring. Use the same `pg_restore` flags as above, targeting that empty database as its owner. Use normal production database authentication.
3. Restore the matching `settings.json` and `operator.secret` together, with file mode `0600` in a `0700` directory. Select that profile. Verify its host, issuer, external certificate and key. Confirm the intended Compose project is attached to the restored volume before starting Keycloak. Never start an older Keycloak against a database migrated by a newer version.
4. Run `make up` on the designated host and follow the [installation checks](INSTALLATION.md#6-start-and-verify-identity). Verify an expected UUID, provider links, authenticator and effective roles. Reinstall the [Stack and Factory connections](DEPLOYMENT.md#connect-the-applications) if needed. Check logout, denial and authenticated access before restoring traffic.
5. If verification fails, stop the replacement. Recover the previous **matched** database, settings, operator credential and images. Investigate unexpected differences before switching traffic again.

For development use the `omega-identity` project and its matching private directory, including `mailpit.auth` and demo password files. Keep all development data separate from the production recovery set.
