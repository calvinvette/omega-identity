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

Before a production cutover, repeat callback, verification email, linking and account recovery checks against each real provider in a separate staging realm. See [deployment](DEPLOYMENT.md).
