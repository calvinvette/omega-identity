# New installation runbook

Use this guide to bring up a **new production** Omega Identity installation on a Linux host. It takes you from an empty database to a verified account with one UUID, a working recovery path, and an optional first application grant. Identity can run before Stack and Factory.

For local test providers and Mailpit, use the [development quickstart](QUICKSTART-DEVELOPER.md). For an existing installation, start with [operations](DEPLOYMENT.md) and [backup and restore](BACKUP-RESTORE.md). A new database generates new identities and signing keys. Never use a fresh installation as an upgrade procedure.

## 1. Choose the host and application origins

Use a dedicated DNS name that resolves from the browsers, the host, native containers and any Stack VM. Reserve the hostname for this issuer. Changing it later changes the OAuth callbacks and the owner identity used by applications. The connection installers refuse an issuer change.

| Listener | Purpose | Access |
| --- | --- | --- |
| `8443` | Keycloak, realm `omega` | HTTPS from intended clients |
| `8444` | HostUI redirect or private Stack proxy | HTTPS from intended clients |
| `8445` | Factory Access | HTTPS from intended clients |
| `18080` | Administration used by the local CLI | HTTP on loopback only |
| `8025` | Mailpit in development | Absent in production |

The edge binds the three HTTPS ports on `0.0.0.0`. Restrict reachability with the firewall and VPN policy before startup. Keep the database private. Both deployment modes use the same host ports. Run a concurrent development instance on a separate host with its own name, keys, settings and database.

Select the canonical HostUI address **before** provisioning clients.

- With the Platform TLS edge on port 3000, use the JSON number `3000` for `stack_tls_port`. Port 8444 redirects to `https://<host>:3000/`.
- With the Identity proxy, use `null` and set `stack_upstream` to the private HTTP backend's `host:port` reachable from the edge. The default is `host.containers.internal:3000`. HostUI then uses `https://<host>:8444/`. Keep the backend private.

## 2. Prepare the host and checkout

Use the same unprivileged operator account throughout. Install Git, Python 3.11 or later, GNU Make, OpenSSL, curl, rootless Podman with crun, and Docker Compose v2. The launcher starts a temporary private Podman API socket. It uses `docker-compose` on `PATH` or `/usr/local/lib/docker/cli-plugins/docker-compose`. Keep the clock synchronized for TOTP. Allow outbound connections for image pulls, provider HTTPS endpoints and the chosen SMTP relay.

From a Platform checkout, use the pinned Identity submodule. For a standalone installation, clone [Omega Identity](https://github.com/calvinvette/omega-identity) at the approved revision. Run the rest of the commands from the `omega-identity` directory in Bash. Record the revision for recovery.

```sh
# From the Platform root, for a new checkout only
git submodule update --init --recursive omega-identity
cd omega-identity
```

```sh
git rev-parse HEAD
python3 --version
make test
python3 -B -m deploy.local engine info --format '{{.Host.Security.Rootless}} {{.Host.OCIRuntime.Name}}'
if command -v docker-compose >/dev/null; then
  docker-compose version
else
  /usr/local/lib/docker/cli-plugins/docker-compose version
fi
ss -ltn '( sport = :8443 or sport = :8444 or sport = :8445 or sport = :18080 )'
python3 -B -m deploy.local engine volume ls --filter name=omega-identity-production
```

Expect passing tests, `true crun`, Compose v2, free listener ports and no existing production volume. `deploy.local engine` selects native Podman even when plain `podman` targets a VM. If a listener, production volume, settings file or operator credential already exists, identify its owner and preserve its state before proceeding. Never remove a volume to make preflight pass.

## 3. Initialize a private profile

Replace `identity.example.org` with the actual lowercase FQDN. Supply a trusted full chain and matching key from the certificate manager. Make the key readable only by the operator or a designated group, typically `0600` or `0640`. Keep the key on this host. The edge mounts both files read-only.

```sh
export IDENTITY_HOST=identity.example.org
export OMEGA_IDENTITY_CONFIG="$HOME/.config/omega-identity-production/settings.json"
export TLS_CERT_FILE="/etc/ssl/certs/$IDENTITY_HOST.crt"
export TLS_KEY_FILE="/etc/ssl/certs/$IDENTITY_HOST.key"
export ISSUER="https://$IDENTITY_HOST:8443/realms/omega"
getent hosts "$IDENTITY_HOST"
openssl verify -purpose sslserver -verify_hostname "$IDENTITY_HOST" \
  -untrusted "$TLS_CERT_FILE" "$TLS_CERT_FILE"
```

Keep the exports in this shell. Repeat them in every new deployment shell. External paths override the JSON `cert` and `key` fields for the current process. For permanent custom paths, set both absolute paths in the file as well. Keep all secret values out of shell history and Git.

```sh
( set -eu
  umask 077
  profile_dir=$(dirname "$OMEGA_IDENTITY_CONFIG")
  test ! -e "$OMEGA_IDENTITY_CONFIG"
  test ! -e "$profile_dir/operator.secret"
  make init HOST="$IDENTITY_HOST"
  stat -c '%a %n' "$profile_dir" "$OMEGA_IDENTITY_CONFIG"
)
```

Expect `development` on the first initialization, a `700` directory and a `600` file. **Stop here before `make up`.** The directory name does not choose production. The generated file contains unique installation secrets. Preserve the entire `secrets` object, including the entries unused in production. If certificate validation fails, the settings may already exist. Correct the certificate and repeat `make init HOST="$IDENTITY_HOST"` against that file.

## 4. Register the provider applications

Generate the exact callback URLs, including port 8443, lowercase aliases and no trailing slash. Register each URL with its matching web application.

```sh
for alias in google github linkedin; do
  printf '%s/broker/%s/endpoint\n' "$ISSUER" "$alias"
done
```

| Provider | Provisioning | Requested scopes |
| --- | --- | --- |
| [Google](https://developers.google.com/identity/protocols/oauth2/web-server) | Create a Web application OAuth client. Configure the consent audience and any test users. Add the callback under authorized redirect URIs. | `openid profile email` |
| [GitHub](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app) | Create an OAuth App. Set the homepage to the deployment URL and the authorization callback to the GitHub URL above. Generate a client secret. | `read:user user:email` |
| [LinkedIn](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2) | In the [developer portal](https://www.linkedin.com/developers/apps), request **Products → Sign In with LinkedIn using OpenID Connect**. Confirm the scopes under **Auth** and register the redirect. | `openid profile email` |

Use dedicated credentials for each environment. Store exports outside the checkout with owner-only permissions. Keycloak handles the provider callbacks. The HostUI and Factory browser origins are separate clients.

## 5. Configure production mail and providers

Open the generated file in a private editor. Merge the following fields **into** that file, preserving `host`, `secrets`, `cert`, `key` and `stack_upstream`. Replace every example value. This fragment assumes the integrated Stack edge. Choose `null` instead for the Identity proxy.

```json
{
  "mode": "production",
  "stack_tls_port": 3000,
  "providers": {
    "google": {"clientId": "<google-id>", "clientSecret": "<google-secret>"},
    "github": {"clientId": "<github-id>", "clientSecret": "<github-secret>"},
    "linkedin": {"clientId": "<linkedin-id>", "clientSecret": "<linkedin-secret>"}
  },
  "smtp": {
    "host": "smtp.gmail.com",
    "port": "587",
    "auth": "true",
    "starttls": "true",
    "ssl": "false",
    "from": "<mailbox-address>",
    "fromDisplayName": "Omega Identity",
    "user": "<mailbox-address>",
    "password": "<smtp-app-password>"
  }
}
```

For [Gmail SMTP](https://developers.google.com/workspace/gmail/imap/imap-smtp), enable 2-Step Verification on the sending account and create an [app password](https://myaccount.google.com/apppasswords) in that Google Account. Use the full mailbox address in `user` and `from`. Keep the display name separate. The app password belongs only in `smtp.password`. Google sign-in needs no mail scope or Gmail API access. If the account policy [restricts app passwords](https://support.google.com/accounts/answer/185833), use an approved authenticated STARTTLS relay and its own host, port and credentials.

Check the exact host, mode and provider configuration before opening any ports. The check below prints no credentials.

```sh
( set -eu
  test -s "$OMEGA_IDENTITY_CONFIG"
  make init HOST="$IDENTITY_HOST"
  python3 -B - <<'PY'
import os
from deploy.config import load
from deploy.realm import brokers
cfg = load()
if cfg.mode != 'production' or cfg.issuer != os.environ['ISSUER']:
    raise SystemExit('Stop and check the selected mode and issuer')
values = [v for p in cfg.providers.values() for v in p.values()]
values += [cfg.smtp[k] for k in ('from', 'user', 'password')]
if any(str(v).strip().startswith('<') for v in values):
    raise SystemExit('Replace the sample credentials before startup')
providers = {p['alias']: p for p in brokers(cfg)}
if providers['linkedin']['config'].get('jwksUrl') != 'https://www.linkedin.com/oauth/openid/jwks':
    raise SystemExit('Use an Identity revision with LinkedIn signature validation configured')
print(cfg.mode, cfg.issuer, cfg.hostui, cfg.factory, sorted(providers))
PY
)
```

Confirm `production`, the intended issuer and origins, and the three real provider names. This validates local configuration. Provider consent and mail delivery still need live tests.

## 6. Start and verify Identity

```sh
make up && make ps
```

Wait for reconciliation to finish. Expect the `omega-identity-production` database, Keycloak and edge. The installer replaces its temporary bootstrap client with the scoped operator. Preserve `operator.secret` beside the settings. Never run `make demo` or `make acceptance` here.

```sh
( set -eu
  test -s "$(dirname "$OMEGA_IDENTITY_CONFIG")/operator.secret"
  make reconcile
  curl -fsS "$ISSUER/.well-known/openid-configuration" | python3 -c '
import json, os, sys
if json.load(sys.stdin)["issuer"] != os.environ["ISSUER"]:
    raise SystemExit("Wrong issuer")
print("Issuer verified")'
  curl -fsS -o /dev/null "$ISSUER/account/"
  curl -sS -o /dev/null -w 'Public admin HTTP %{http_code}\n' "https://$IDENTITY_HOST:8443/admin/"
)
```

Expect a second successful reconciliation, a matching issuer, a reachable account console, and a denied public admin route (404). Check HTTPS from another intended client as well. Administration stays on `127.0.0.1:18080`. The application routes can remain unavailable until the corresponding backends are connected.

## 7. Verify recovery and establish the first account

1. Visit `https://<host>:8443/realms/omega/account/` in a private browser. Register a disposable local user with a controlled mailbox. Open the newest verification link in the requesting browser. Complete password setup and enroll a TOTP authenticator.
2. Sign out. Use **Forgot Password?** and the new email to reset the disposable password. Confirm the account requires a fresh sign-in with the new password and the original authenticator. Remove only the disposable identity after testing.
3. In a clean browser session, have the account holder sign in with their preferred primary provider. Verify the email and enroll the primary Omega authenticator. Record the UUID privately using `make users` and `deploy.accounts show` as described in [UUID administration](DEPLOYMENT.md#delegate-by-uuid).
4. **While signed in**, open **Account security → Linked accounts**. Choose **Link** next to one additional provider, complete consent and confirm it appears as linked. Sign out of Omega and sign back in with that provider. Confirm the original UUID. Repeat for the last provider.

The fixed username on the Omega one-time code screen can be the primary email address even after a GitHub or LinkedIn login. Use a fresh code from the **original Omega authenticator**. Each provider can require its own MFA before returning to Omega. A new provider chosen from the signed-out page may register a separate account. Follow the [collision guidance](DEPLOYMENT.md#account-linking-and-recovery) if this happens.

## 8. Connect applications and delegate access

Skip the unavailable application until its backend is running. Keep the production exports from step 3. Confirm the configured Podman connection targets the intended Stack web container and that Factory runs under the same native Podman account as Identity.

```sh
# Stack and its HostUI gateway
podman ps --filter name=omega-stack-web-1
python3 -B -m deploy.connect stack && podman restart omega-stack-web-1
```

```sh
# Factory Access in a sibling Platform checkout
python3 -B -m deploy.connect factory && make -C ../omega-factory access-up
```

For each connected application, verify health, issuer, canonical origin and browser client. The following check expects both applications to be running. For a partial installation, use the corresponding row in [application checks](ENDPOINTS.md#application-checks).

```sh
python3 -B - <<'PY'
import json
from urllib.request import urlopen
from deploy.config import load
cfg = load()
for origin, path, client in [(cfg.hostui, '/api/identity', 'omega-hostui'),
                              (cfg.factory, '/api/config', 'omega-factory-ui')]:
    with urlopen(origin + '/health', timeout=10) as response:
        if response.status != 200:
            raise SystemExit(f'{client} health failed')
    with urlopen(origin + path, timeout=10) as response:
        public = json.load(response)
    if (public.get('issuer'), public.get('origin'), public.get('clientId')) != (cfg.issuer, origin, client):
        raise SystemExit(f'Check the {client} connection')
    print(client, 'ready at', origin)
PY
```

The Factory connection must select `omega-identity-production_apps`. See [application wiring](DEPLOYMENT.md#connect-the-applications) for storage and issuer checks.

Start with the [role matrix](DEPLOYMENT.md#delegate-by-uuid). Confirm an unassigned user cannot read Stack solutions or Factory evidence. Grant only approved roles to a verified UUID. Grants and revocations end sessions. Sign in again and check access to both applications without a second Omega sign-in. The native administrative consoles retain separate credentials.

## 9. Accept the installation

- Complete the [production verification checklist](TESTING_PLAN.md#production-verification). Record the revision, issuer, origins and results without storing credentials or action links.
- Take a [backup and test restoration](BACKUP-RESTORE.md) after linking and initial grants. Keep an encrypted copy in the approved backup location.
- Record who owns certificate renewal, OAuth applications, SMTP credentials and recovery. Use the [operator guide](DEPLOYMENT.md) for later changes.

If startup or verification fails, withhold application grants. Correct provider or SMTP fields in the private file and run `make reconcile` when the issuer is running. For listener or TLS problems see [troubleshooting](DEPLOYMENT.md#troubleshooting). `make stop` preserves the database for investigation.
