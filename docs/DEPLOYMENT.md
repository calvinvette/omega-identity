# Deploy and operate Omega Identity

For a new host, follow the [production installation runbook](INSTALLATION.md) or [development quickstart](QUICKSTART-DEVELOPER.md). Use this guide for routine operations. The [backup and restore procedure](BACKUP-RESTORE.md) covers database protection and recovery drills.

This project runs on native Linux Podman. The `omega-identity` Compose project owns a dedicated PostgreSQL volume and private networks. The production project name is `omega-identity-production`. The HTTPS edge runs separately under the same rootless user to retain access to the operator's certificate group. This repository has no Kubernetes installer.

## Preflight and secrets

- Reserve external TCP ports 8443–8445 on the intended network. Restrict their reach with the host firewall and VPN policy. Ports 18080 and 8025 belong on loopback. Never forward the administration endpoint to a public address.
- Keep `OMEGA_IDENTITY_CONFIG` outside all worktrees. It defaults to `~/.config/omega-identity/settings.json`. Use a distinct, private directory for each deployment. Preserve the settings and `operator.secret` with the matching database backup. Credential files must belong to the operator and have mode `0600`.
- Use a host-specific full chain and key. `TLS_CERT_FILE` and `TLS_KEY_FILE` override the paths in the settings. OpenSSL checks hostname, purpose and trust. The launcher checks the key pair and runs Caddy validation before replacing the listener. Never copy a private key into an image, a repository or another host.
- Review pinned images in [Compose](../compose.yml) and [edge.py](../deploy/edge.py). The launcher starts Keycloak in `start` mode, provisions the scoped operator and removes the temporary bootstrap client. Do not delete the operator credential to rotate it.

## Select an existing profile

Run from the `omega-identity` repository root as the deployment owner. In a new shell, restore any custom TLS path overrides. Select the production settings explicitly before using the CLI.

```sh
export OMEGA_IDENTITY_CONFIG="$HOME/.config/omega-identity-production/settings.json"
test -s "$OMEGA_IDENTITY_CONFIG" && make init HOST=
```

Check for `production`, the expected URL and the correct certificate. If the file is missing, locate the matching settings and operator backup. An empty `HOST` prevents accidental initialization. Use `make ps` to check the selected project. Use [the command reference](MAKEFILE.md) for lifecycle commands.

## Connect the applications

Run from the Identity repository root after starting Identity and the matching Stack and Factory revisions. Select `stack_tls_port` before provisioning. The Stack command uses the configured Podman connection, which may point at a VM. The Factory command writes a local file for the native launcher.

```sh
make reconcile
python3 -B -m deploy.connect stack
podman restart omega-stack-web-1
python3 -B -m deploy.connect factory
make -C ../omega-factory access-up
```

The first command pair for Stack installs the `omega-stack` secret through stdin in the web container's `/var/lib/omega-hostui/identity.json`. The file persists on its state volume. The Factory installation creates `~/.config/omega-factory/identity.json` for `omega-factory`. The installer rejects a changed issuer and refuses symlink replacements. Review ownership migration before changing a public name. Each browser receives only its public configuration.

Run `python3 -B -m deploy.connect factory` for the selected profile before starting Factory Access. Its installer selects `omega-identity_apps` in development or `omega-identity-production_apps` in production and rejects unrecognized projects. Regenerate older connection files when switching profiles. Confirm the application origin and issuer before enabling access. The other tools retain native maintenance logins. The shared session applies to the HostUI Stack gateway and Factory Access.

## Optional model access

After selecting the intended profile and taking a backup, enable the [Omega LLM Router](https://github.com/calvinvette/omega-llm-router) clients explicitly. Keep this flag in the deployment environment for future reconciliations.

```sh
OMEGA_LLM_ROUTER=1 make reconcile
```

The public `omega-llm-cli` client supports browser-approved device sign-in. The separate confidential `omega-llm-router` client introspects access tokens. The device client receives the router audience and only the scoped model grants. Reconciliation creates `llm-router.secret` beside the selected settings with mode `0600`. Back it up with the matching realm. Copy it through a private channel to the router's owner-only configuration directory. Never put it in an editor, repository or developer container.

Configure the router with the exact HTTPS issuer ending in `/realms/omega` and `secret_file` set to `llm-router.secret`. After verifying the intended UUID as described below, grant only the approved role. For local inference, use `python3 -B -m deploy.accounts grant "$USER_ID" llm-local`. Run `omega-ai login` in the DevContainer, complete consent, run `omega-ai models` and check an authorized inference request. Confirm denial with a separate test user without the role. Cloud access requires separate approval, a router policy opt-in and the cloud role.

Omitting the flag skips provisioning. It leaves already-created clients in place. To decommission, revoke grants by UUID, end sessions, disable both clients, remove the router's Identity configuration and separately revoke any router-issued service keys.

## Delegate by UUID

Identify the intended account before changing grants. `make users` and `show` are operator commands. Do not distribute their output.

```sh
make users
# For additional pages use python3 -B -m deploy.accounts users --first 100
read -r -p 'Verified Omega UUID: ' USER_ID
python3 -B -m deploy.accounts show "$USER_ID"
```

Check the links and current roles with the account holder. The UUID must identify the intended active profile. New users have no application grants. The following example requires approval for **both** operator roles. Replace them with the smallest approved set.

```sh
python3 -B -m deploy.accounts grant "$USER_ID" stack-operator factory-operator
python3 -B -m deploy.accounts show "$USER_ID"
```

| Role | Effective application access |
| --- | --- |
| `stack-viewer` | Read authorized views and limited trial records |
| `stack-operator` | Run readiness, manage saved views and inbox, inspect trial locations and errors |
| `factory-viewer` | Read verification evidence for the configured demonstration project |
| `factory-operator` | Read evidence and request verification for the current trusted revision |
| `llm-local` | Request authorized local models through the optional router |
| `llm-cloud` | Request explicitly enabled cloud models through the optional router |

To withdraw an approved grant, use `python3 -B -m deploy.accounts revoke "$USER_ID" factory-operator` with the actual role. Grant and revoke end active sessions. Sign in again and verify permissions. Check inherited group or composite grants if a role remains. The Identity provisioning operator and the two application operator roles have different responsibilities. Application roles do not grant native administrator access to Factory tools.

## Account linking and recovery

- **Adding a provider.** Sign in to the primary profile first. In `/realms/omega/account/account-security/linked-accounts`, choose **Link** beside the provider. Complete that provider's consent, sign out of Omega, and test a fresh sign-in. Compare `deploy.accounts show` on the same UUID. Before unlinking, test another sign-in method.
- **Two MFA prompts.** GitHub, Google or LinkedIn may perform its own MFA. The next Omega page shows the fixed username of the shared profile. Enter a new six-digit code from that profile's Omega authenticator. A Gmail address on this page does not require another Google sign-in.
- **Provider already linked.** `federated_identity_account_exists` means the provider belongs to another UUID. Pause and verify control of both profiles. Compare links, grants, sessions and application data ownership. Obtain approval for the primary UUID and [test a backup](BACKUP-RESTORE.md). Have the owner unlink from the secondary account if another login is available. Otherwise an authorized administrator can end the secondary sessions, disable that profile, and detach just the approved provider using the private Keycloak administration interface. Keep its credentials for rollback. The owner must then initiate **Link** from the primary account. Never merge on email alone. Grants and saved records on a secondary UUID do not move automatically.

For a forgotten password, use the sign-in recovery link. Keycloak requires a fresh login with the enrolled OTP after reset. For a lost authenticator, first verify the user's identity independently and confirm the UUID. An authorized operator can run `python3 -B -m deploy.accounts recover-otp "$USER_ID"` to end sessions, remove the old OTP and require enrollment at the next login. Protect that enrollment window. A password reset alone cannot remove the authenticator.

## Prepare production separately

Use a different host, DNS name, private configuration directory and empty Identity database. Never reuse the development database or seed users. Point `OMEGA_IDENTITY_CONFIG` at a new private path and run `make init HOST=<fqdn>` with the real name substituted. Before the first `make up`, edit the generated settings in a secure editor. Preserve the newly generated per-installation secrets.

| Private field | Required value |
| --- | --- |
| `mode` | `production` |
| `providers.google`, `providers.github`, `providers.linkedin` | Each is an object containing its own `clientId` and `clientSecret` |
| `smtp` | Object with `host`, `port`, `from`, `user`, `password`, `auth` and `starttls`. Use the strings `"true"` for the last two. |
| `stack_tls_port` | Public HTTPS port number for an integrated Stack edge, otherwise leave null and configure `stack_upstream` |

Register each callback as `https://<fqdn>:8443/realms/omega/broker/<alias>/endpoint`. Use `google`, `github` and `linkedin` for the aliases. Configure email access for each application. GitHub uses `read:user user:email`. The Google and LinkedIn flows request `openid profile email`. Verify provider policy, SMTP delivery, OTP, linking and denial with test subjects before granting operational roles. The local OIDC brokers exercise the interaction flow only. They cannot certify third-party app approval, SMTP delivery or provider-specific claims.

### Activate and verify the production profile

Use the production settings path for **every** Identity command, including `make reconcile` and `deploy.connect`. In a dedicated shell in `omega-identity`, select the prepared profile and validate it before starting services.

```sh
export OMEGA_IDENTITY_CONFIG="$HOME/.config/omega-identity-production/settings.json"
test -s "$OMEGA_IDENTITY_CONFIG" && make init
```

In the [LinkedIn Developer Portal](https://www.linkedin.com/developers/apps), check **Products** for [Sign In with LinkedIn using OpenID Connect](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2). Check **Auth** for `openid`, `profile`, `email` and the exact callback. An `invalid_scope_error` before login calls for checking the app's permissions. The broker uses the signing keys from [LinkedIn's discovery document](https://www.linkedin.com/oauth/.well-known/openid-configuration). Keep signature validation enabled.

For Gmail SMTP use `smtp.gmail.com`, port `587`, `auth` and `starttls` set to `"true"`, and `ssl` set to `"false"`. Put the full mailbox address in `user` and `from`, the display name in `fromDisplayName`, and a dedicated [app password](https://support.google.com/accounts/answer/185833) in `password`. Keep mail access separate from Google sign-in scopes.

After the backup and isolated restore check, run `make up` and follow **Connect the applications**. Validate before granting access to permanent users.

1. Register a temporary user at `/realms/omega/account/` with a mailbox you control. Verify the email, enroll an authenticator and sign out. Reset the password. Confirm that recovery creates no session and that the new password still requires the original authenticator.
2. In a separate browser profile, sign in to the primary Omega profile. While signed in, open **Account security → Linked accounts** and select **Link** beside each additional provider. Starting with a new provider on the signed-out page can create a separate UUID, especially when email addresses differ. If the identity is already linked elsewhere, pause and verify ownership of both profiles before making any changes.

   After each link appears, sign out of Omega and sign back in with that provider. The Omega prompt shows the primary username and uses the primary profile's authenticator regardless of which provider was selected. Enter provider credentials only on the provider's own site. Confirm a fresh login and token exchange on the same UUID after logout. A link event alone leaves the original session active. Never collect the account holder's codes, passwords or action links.

3. Use only the temporary UUID to test denial, viewer and operator roles. Confirm one SSO session across HostUI and Factory Access, separate API audiences, and denial after revocation. For a safe Factory authorization check, an empty JSON object at `POST /api/verify` from the registered origin returns 403 for a viewer and 400 for an operator without queuing a build.
4. Revoke the temporary grants, end its sessions and remove the test account. Save a new private database backup with its matching settings and operator credential.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| First `make init` printed `development` under a production path | Initialization writes development defaults. Edit `mode`, `providers` and `smtp` together as in the [installation runbook](INSTALLATION.md). Keep generated secrets unchanged. |
| TLS validation fails | Check the FQDN, full chain, expiry, matching key, operator group access and TLS overrides. `make init` can leave an initialized file after a TLS error. Fix the certificate and revalidate. |
| Callback rejected | Compare the exact registered URL, scheme, hostname, port, provider alias and path. Confirm the client belongs to this deployment and the account is eligible for consent. |
| LinkedIn rejects a scope | Request the OpenID Connect product and confirm all three scopes in the app. Retry from **Linked accounts** after approval. |
| Reconciliation rejects the LinkedIn JWKS URL | Use the Identity revision with `jwksUrl` from LinkedIn discovery. Keep `validateSignature` and `useJwksUrl` enabled. Rerun `make reconcile`. |
| Verification or reset fails | Confirm SMTP authentication and STARTTLS, mailbox policy, sender address and outbound connectivity. Use the newest link in the requesting browser. A direct SMTP login alone cannot prove Keycloak delivery. |
| No roles or stale access | Confirm issuer, UUID, approved grants and a fresh session. Check client audience and the installed private connections. A Stack viewer can receive 404 on operator-only readiness. |
| Identity healthy but application gateway unavailable | Check the selected HostUI origin, Stack service and Factory network. Reinstall the selected profile's connector and restart only the affected gateway. |

## Maintenance and rollback

Use `make stop` to preserve state. `make up` starts services and reconciles the realm. `make restart` stops and starts the deployment. After an atomic certificate replacement use `make tls-reload` and validate discovery plus both application origins with verifying clients. Restart the separate Platform TLS edges using the parent runbook as well.

Before upgrades, stop writes, take a consistent PostgreSQL backup, record the exact image digests and save the matching credentials securely. Test restoration in isolation. If a migration is incompatible, restore a matched database, settings and image set. Avoid starting an old Keycloak against a newly migrated database. Verify the issuer, account UUID, links and effective roles before returning traffic. See the [Keycloak administration guide](https://www.keycloak.org/docs/latest/server_admin/) and [upgrade guide](https://www.keycloak.org/docs/latest/upgrading/) when changing provider settings or server versions.
