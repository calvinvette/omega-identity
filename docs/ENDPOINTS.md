# Identity endpoints

Use the certificate DNS name and the configured realm issuer, normally `https://identity.example.org:8443/realms/omega`. Discover endpoint URLs from the issuer. The table shows paths relative to it. For protocol details see [Keycloak OIDC endpoints](https://www.keycloak.org/securing-apps/oidc-layers) and the [administration guide](https://www.keycloak.org/docs/latest/server_admin/).

| Method | Path | Caller and behavior |
| --- | --- | --- |
| GET | `/.well-known/openid-configuration` | Public discovery. Check that `issuer` matches exactly, including port. |
| GET | `/protocol/openid-connect/auth` | Browser authorization code redirect with state, nonce and PKCE S256. |
| POST | `/protocol/openid-connect/token` | Exchange a code or refresh a session. Keep tokens in memory. |
| GET | `/protocol/openid-connect/certs` | Realm signing keys. |
| GET or POST | `/protocol/openid-connect/userinfo` | Bearer token subject and permitted claims. |
| POST | `/protocol/openid-connect/token/introspect` | Confidential service client only. Stack and Factory validate the active access token and enforce their respective roles. |
| GET or POST | `/protocol/openid-connect/logout` | End the realm session using the client’s registered return destination. |
| GET | `/account/` | Sign in to manage the profile, password and authenticator. |
| GET | `/account/account-security/linked-accounts` | Link a provider from the authenticated account. Prove ownership at the provider. |
| GET | `/broker/{alias}/endpoint` | Provider callback. Use the exact redirect shown for the provider in Keycloak. |

The HTTPS root redirects to the account console. Development also exposes the three test broker realms. Stack and Factory use separate application origins and audiences. See [deployment](DEPLOYMENT.md) for their connection commands and certificate handling.

## Operator boundary

Use the local `127.0.0.1:18080` administration path for the master realm and `/admin/realms/omega` management operations. Use authenticated Mailpit at `http://127.0.0.1:8025` in development only. An external request must never reach either administration or the mailbox. Avoid logging authorization headers, authorization codes, action links, cookies and introspection bodies.
