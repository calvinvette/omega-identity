# Omega Identity code atlas

Identity gives one person a stable subject across local and federated logins. Keycloak owns profiles, linked provider identities, authenticator enrollment, sessions and realm roles. A dedicated PostgreSQL database persists them. Each project owns its resources and decides what the authenticated user may do. The durable ownership key is the issuer plus the Omega subject UUID.

## Runtime

The host runs PostgreSQL 17, Keycloak 26.8.4 and Caddy 2.11.9 in native rootless Podman. Development adds Mailpit and three isolated test realms within Keycloak. Caddy terminates the host's externally managed certificate and also routes Factory Access. The integrated Stack edge serves HostUI on port 3000.

![Client and server traffic through the Identity edge](diagrams/architecture.png)

[Architecture source](diagrams/architecture.mmd)

## Source map

| Entry point | Owns |
| --- | --- |
| [Makefile](../Makefile), [local.py](../deploy/local.py), [native.conf](../deploy/native.conf) | Native engine selection, temporary Compose socket and readiness |
| [compose.yml](../compose.yml) | Private data network, PostgreSQL storage, Keycloak health and development mail |
| [config.py](../deploy/config.py) | Private settings, external chain validation, modes and canonical origins |
| [edge.py](../deploy/edge.py), [Caddyfile](../deploy/Caddyfile) | Mount validation, hostname routing, browser gateways and local administration |
| [admin.py](../deploy/admin.py) | Replace bootstrap access with a scoped operator service account |
| [realm.py](../deploy/realm.py) | Reconcile authentication flows, four roles, clients, audience mappings and brokers |
| [accounts.py](../deploy/accounts.py) | Development fixtures, grants, revocation and operator-assisted OTP recovery |
| [connect.py](../deploy/connect.py) | Install one private client configuration at each destination |
| [tests](../tests/) | Offline policy checks and the opt-in Chromium suite |

![Deployment, provisioning and installation modules](diagrams/modules.png)

[Module source](diagrams/modules.mmd)

## Journeys to preserve

**Enroll.** A new local or federated registration must prove email ownership and enroll an authenticator. New registrations have no application grants. The operator-created demo is an explicit exception.

![Local and federated registration with verification and enrollment](diagrams/enrollment.png)

[Enrollment source](diagrams/enrollment.mmd)

**Link.** Start in an authenticated account. A second provider can map to that UUID only through explicit linking. Matching addresses do not authorize a merge. After the provider authenticates, the `Omega broker OTP` flow checks the primary Omega profile's authenticator. Its username can differ from the provider login. See [account linking and recovery](DEPLOYMENT.md#account-linking-and-recovery).

![Profile linking and later provider sign-in](diagrams/linking.png)

[Linking source](diagrams/linking.mmd)

**Use both projects.** The browser obtains a separate token for each application. Each API introspects its token, validates audience, issuer, client, subject, email and expiry, then checks current grants. Changing a grant ends the user's sessions.

![Two browser clients and two independent API checks](diagrams/sso.png)

[SSO source](diagrams/sso.mmd)

**Recover.** A password reset requires a fresh login with the original second factor. Replacing a lost authenticator is a separate operator decision.

![Password recovery and lost-device recovery paths](diagrams/recovery.png)

[Recovery source](diagrams/recovery.mmd)

For a new deployment, follow the [installation runbook](INSTALLATION.md) and [backup and restore drill](BACKUP-RESTORE.md). For development, start with `make test` and the [quickstart](QUICKSTART-DEVELOPER.md). See [commands](MAKEFILE.md), [operations](DEPLOYMENT.md), [endpoints](ENDPOINTS.md) and [verification](TESTING_PLAN.md) before changing realm settings.
