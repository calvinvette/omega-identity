# Identity progress

## 2026-12-29

### Production activation

- Deployed the dedicated production Keycloak and PostgreSQL project. Preserved the development database separately. Verified trusted HTTPS, private administration and the absence of development mail and brokers.
- Confirmed real Google, GitHub and LinkedIn sign-ins and token exchanges on one linked Omega UUID. Verified the original authenticator remains in use after linking. Added the explicit LinkedIn signing-key URL required by Keycloak and regression coverage.
- Delivered verification and recovery email through Gmail SMTP. Confirmed password reset leaves the authenticator in place and requires a fresh login.
- Verified shared sessions, distinct API audiences, seven application role combinations, logout and revocation. Checked backups by restoring into isolated PostgreSQL containers.
- Added the [new installation runbook](docs/INSTALLATION.md), [restore drill](docs/BACKUP-RESTORE.md) and [production checklist](docs/TESTING_PLAN.md#production-verification).

### Follow-up

Rehearse lost-authenticator recovery and certificate renewal on a controlled installation. Repeat the restore drill before upgrades and after material configuration changes.

## 2026-12-28

### Completed

- Deployed Keycloak, PostgreSQL, the HTTPS edge and the development mailbox in containers. External certificates stay on the host.
- Connected HostUI, the Stack gateway and Factory Access with separate clients. Confirmed shared sign-in, role checks, revocation and a private saved view under one linked account.
- Exercised verified registration, TOTP, local Google, GitHub and LinkedIn stand-ins, explicit linking and same-browser password recovery. The recovery flow requires fresh authentication.
- Added the [code atlas](docs/CODE_ATLAS.md), [operator guide](docs/DEPLOYMENT.md) and [test plan](docs/TESTING_PLAN.md).

At this checkpoint the Platform pinned the matching application revisions. Live provider applications and SMTP were still pending. The development installation worked independently of them.
