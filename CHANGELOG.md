# Changelog

## Unreleased

### 2026-12-29

- Configured the LinkedIn OpenID Connect signing-key URL so Keycloak can register the provider with signature validation enabled. Added a regression test for the production configuration.
- Added a [new installation runbook](docs/INSTALLATION.md) covering private settings, provider registration, authenticated SMTP, external TLS, application wiring and the first verified account.
- Added a [backup and isolated restore drill](docs/BACKUP-RESTORE.md) and [production verification checklist](docs/TESTING_PLAN.md#production-verification). Documented shared MFA, duplicate accounts, UUID-based grants and troubleshooting.

### 2026-12-28

- Added a containerized Keycloak realm with verified email, TOTP, self-service account linking, scoped application roles and separate development and production profiles.
- Added local broker realms and private test mail. Production uses external provider applications and SMTP.
- Added host-supplied certificate support, private connection installers, reconciliation, browser acceptance tests and a build workflow.
- Required fresh authentication after password recovery and preserved the account’s enrolled authenticator. Selected the Factory network from the configured Identity profile.
- Documented the [architecture](docs/CODE_ATLAS.md), [endpoints](docs/ENDPOINTS.md), [commands](docs/MAKEFILE.md) and [deployment](docs/DEPLOYMENT.md).
