# Changelog

## Unreleased

### 2026-12-28

- Added a containerized Keycloak realm with verified email, TOTP, self-service account linking, scoped application roles and separate development and production profiles.
- Added local broker realms and private test mail. Production uses external provider applications and SMTP.
- Added host-supplied certificate support, private connection installers, reconciliation, browser acceptance tests and a build workflow.
- Required fresh authentication after password recovery and preserved the account’s enrolled authenticator. Selected the Factory network from the configured Identity profile.
- Documented the [architecture](docs/CODE_ATLAS.md), [endpoints](docs/ENDPOINTS.md), [commands](docs/MAKEFILE.md) and [deployment](docs/DEPLOYMENT.md).
