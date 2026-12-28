# Identity progress

## 2026-12-28

### Completed

- Deployed Keycloak, PostgreSQL, the HTTPS edge and the development mailbox in containers. External certificates stay on the host.
- Connected HostUI, the Stack gateway and Factory Access with separate clients. Confirmed shared sign-in, role checks, revocation and a private saved view under one linked account.
- Exercised verified registration, TOTP, local Google, GitHub and LinkedIn stand-ins, explicit linking and same-browser password recovery. The recovery flow requires fresh authentication.
- Added the [code atlas](docs/CODE_ATLAS.md), [operator guide](docs/DEPLOYMENT.md) and [test plan](docs/TESTING_PLAN.md).

### In progress

The Platform checkpoint pins the matching application revisions. Production configuration remains separate from the running development realm.

### Blockers

Live provider enrollment needs the production OAuth applications and SMTP credentials. The developer installation runs independently of them.

### Next

Validate each real callback and mail delivery in staging. Rehearse database restoration, certificate renewal and recovery of a lost authenticator with a designated operator before production use.
