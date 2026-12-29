# Identity verification

## Offline gate

Run `make test`. Cover private settings, certificate attribution and replacement, separation of broker profiles, verified email, forced login after recovery, confidential clients and issuer-safe installation. The [workflow](../.github/workflows/verify.yml) also validates Compose for both profiles with disposable configuration. Production must omit Mailpit and the local test providers.

## Connected development gate

Use a development installation with trusted certificates, running Stack, a registered Stack solution, Factory Access and the three isolated test providers. Synchronize the host clock for TOTP. The browser runner requires access to the local administration and mail endpoints. Keep its output and browser state private.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-browser.txt
.venv/bin/python -m playwright install chromium
make acceptance PYTHON=.venv/bin/python
```

Enable the optional real verification job with `OMEGA_FACTORY_VERIFY=1 make acceptance PYTHON=.venv/bin/python`. This queues a Jenkins verification build on the connected development project. Check the build result in Factory. Never run these tests against a production realm.

| Case | Required observation |
| --- | --- |
| Registration and verification | A new local account must prove mailbox access, enroll an authenticator and sign in with the current code. |
| Collision and linking | A matching email alone cannot take over an account. Linking from the profile and signing in again via each provider preserves the same realm subject, roles and saved view. |
| Authorization | Missing or wrong-audience credentials cannot grant access. A viewer can read evidence and cannot queue verification. Granting the operator role permits the intended action. |
| Recovery | Follow the password reset email in the requesting browser. Check that no application session has been issued and that the original authenticator is still required with the new password. |
| Logout and revocation | End the realm session. Retry with the previous token and expect refusal. |

## Operational regression checks

1. Reconcile twice and verify that client secrets, links, role assignments and existing user IDs are preserved.
2. Save a uniquely named view in Stack, stop and start the projects without removing volumes, and sign in using a different linked provider. Verify the view and notifications. Verify a second user has no access to the view.
3. Renew the external certificate and run `make tls-reload`. Verify trust, hostname and discovery. Confirm public administration paths are denied and Mailpit stays on loopback.
4. Remove only the disposable users, views, subscriptions and mail created for the test. Keep the operator and demo accounts intact.

## Production verification

Follow the [new installation runbook](INSTALLATION.md). Rehearse in a separate staging environment when available. Use the approved live issuer for final callback checks. Keep the development acceptance suite off production. Use a controlled disposable local account for mail and role tests. The account holder completes real provider consent and MFA in their own browser.

| Check | Passing result |
| --- | --- |
| Deployment boundary | Discovery advertises the exact issuer over trusted HTTPS. Management listens only on loopback. Public `/admin/` and development realms are unavailable. Production has no Mailpit. |
| Registration and reset | Verification and recovery mail reach the intended mailbox through Keycloak. Reset creates no session. The new password requires the original OTP. |
| Federation | Link each provider from the signed-in profile. After logout, a new login with each provider completes a token exchange for the same issuer and UUID. A redirect or link event alone is insufficient. |
| Single sign-on | Sign in to HostUI, then open Factory Access in the same browser. Both clients share one Omega session. Repeat starting at Factory. |
| Authorization | Each API accepts its own audience and rejects the other. A role change ends existing sessions. After sign-in only the new permissions apply. |
| Backup | Compare checksums, restore into an isolated database and check counts against the source. See [backup and restore](BACKUP-RESTORE.md). |

### Role checks

Use [UUID grants](DEPLOYMENT.md#delegate-by-uuid) on the temporary subject. Try seven combinations, starting with no grants, then each of the four roles alone, both viewer roles, and both operator roles. Sign in again after each change. Use the [endpoint directory](ENDPOINTS.md) to identify the clients.

| Effective access in this application | Stack registry | Stack readiness | Factory evidence | Factory verification request with `{}` |
| --- | --- | --- | --- | --- |
| No corresponding role | 403 | 403 | 403 | 403 |
| Viewer | 200 | 404 | 200 | 403 |
| Operator | 200 | 200 | 200 | 400 |

Read the Stack and Factory columns independently. For example, a Stack operator with no Factory grant should see the first row for Factory. Use an authenticated client, a running registered Stack solution, and the registered Factory origin. Send the empty JSON object to `POST /api/verify` as `application/json`. A 400 means the operator reached input validation without submitting a build. Never supply a real revision for this check. The 404 on Stack readiness hides an operator-only action from viewers.

Revoke temporary grants and verify previous sessions fail. Remove the disposable account after confirming the UUID and ownership. Keep the private test record to dates, service versions and outcomes. Omit private profile data, tokens, passwords, mail links and authenticator seeds.
