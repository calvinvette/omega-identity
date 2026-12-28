# Deploy and operate Omega Identity

Start with the [development quickstart](QUICKSTART-DEVELOPER.md). This project runs on native Linux Podman. The `omega-identity` Compose project owns a dedicated PostgreSQL volume and private networks. The production project name is `omega-identity-production`. The HTTPS edge runs separately under the same rootless user to retain access to the operator's certificate group. This repository has no Kubernetes installer.

## Preflight and secrets

- Reserve external TCP ports 8443–8445 on the intended network. Restrict their reach with the host firewall and VPN policy. Ports 18080 and 8025 belong on loopback. Never forward the administration endpoint to a public address.
- Keep `OMEGA_IDENTITY_CONFIG` outside all worktrees. It defaults to `~/.config/omega-identity/settings.json`. Use a distinct, private directory for each deployment. Preserve the settings and `operator.secret` with the matching database backup. Credential files must belong to the operator and have mode `0600`.
- Use a host-specific full chain and key. `TLS_CERT_FILE` and `TLS_KEY_FILE` override the paths in the settings. OpenSSL checks hostname, purpose and trust. The launcher checks the key pair and runs Caddy validation before replacing the listener. Never copy a private key into an image, a repository or another host.
- Review pinned images in [Compose](../compose.yml) and [edge.py](../deploy/edge.py). The launcher starts Keycloak in `start` mode, provisions the scoped operator and removes the temporary bootstrap client. Do not delete the operator credential to rotate it.

## Connect the applications

Run from this directory after starting Identity and the matching Stack and Factory development revisions. Select `stack_tls_port` before provisioning. The Stack command uses the configured Podman connection, which may point at a VM. The Factory command writes a local file for the native launcher.

```sh
make reconcile
python3 -B -m deploy.connect stack
podman restart omega-stack-web-1
python3 -B -m deploy.connect factory
make -C ../omega-factory access-up
```

The first command pair for Stack installs the `omega-stack` secret through stdin in the web container's `/var/lib/omega-hostui/identity.json`. The file persists on its state volume. The Factory installation creates `~/.config/omega-factory/identity.json` for `omega-factory`. The installer rejects a changed issuer and refuses symlink replacements. Review ownership migration before changing a public name. Each browser receives only its public configuration.

Run `python3 -B -m deploy.connect factory` for the selected profile before starting Factory Access. Its installer selects `omega-identity_apps` in development or `omega-identity-production_apps` in production and rejects unrecognized projects. Regenerate older connection files when switching profiles. Confirm the application origin and issuer before enabling access. The other tools retain native maintenance logins. The shared session applies to the HostUI Stack gateway and Factory Access.

## Delegate by UUID

Identify the intended account before changing grants. `make users` and `show` are operator commands. Do not distribute their output.

```sh
make users
python3 -B -m deploy.accounts show "$USER_ID"
python3 -B -m deploy.accounts grant "$USER_ID" stack-operator factory-viewer
python3 -B -m deploy.accounts revoke "$USER_ID" factory-viewer
```

| Role | Effective application access |
| --- | --- |
| `stack-viewer` | Read authorized views and limited trial records |
| `stack-operator` | Run readiness, manage saved views and inbox, inspect trial locations and errors |
| `factory-viewer` | Read verification evidence for the configured demonstration project |
| `factory-operator` | Read evidence and request verification for the current trusted revision |

Grant and revoke end active sessions. Check inherited group or composite grants if a role remains. A user can remove a linked provider through the account console. Ensure another sign-in method works first.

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

## Maintenance and rollback

Use `make stop` to preserve state. `make up` starts services and reconciles the realm. `make restart` stops and starts the deployment. After an atomic certificate replacement use `make tls-reload` and validate discovery plus both application origins with verifying clients. Restart the separate Platform TLS edges using the parent runbook as well.

Before upgrades, stop writes, take a consistent PostgreSQL backup, record the exact image digests and save the matching credentials securely. Test restoration in isolation. If a migration is incompatible, restore a matched database, settings and image set. Avoid starting an old Keycloak against a newly migrated database. Verify the issuer, account UUID, links and effective roles before returning traffic. See the [Keycloak administration guide](https://www.keycloak.org/docs/latest/server_admin/) and [upgrade guide](https://www.keycloak.org/docs/latest/upgrading/) when changing provider settings or server versions.
