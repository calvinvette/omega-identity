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

Open `https://<host>:8443/realms/omega/account/` directly. The bare `:8443/` path can return 404 even when the issuer is healthy. Check discovery and compare the returned `issuer` to the configured URL. Development also exposes the three test broker realms.

## Provider callbacks

Register exactly one matching callback in each provider application. Replace `<host>` with the certificate DNS name. Keep the port and omit a trailing slash.

| Provider | Redirect URI |
| --- | --- |
| Google | `https://<host>:8443/realms/omega/broker/google/endpoint` |
| GitHub | `https://<host>:8443/realms/omega/broker/github/endpoint` |
| LinkedIn | `https://<host>:8443/realms/omega/broker/linkedin/endpoint` |

See the [installation runbook](INSTALLATION.md#4-register-the-provider-applications) for app types, scopes and consent. These routes receive authorization responses. Use the account console to begin a login or link.

## Application checks

| Application | HTTPS origin | Public configuration | Browser client | API audience |
| --- | --- | --- | --- | --- |
| Stack HostUI | `https://<host>:3000` with the integrated edge, otherwise `https://<host>:8444` | `/api/identity` | `omega-hostui` | `omega-stack` |
| Factory Access | `https://<host>:8445` | `/api/config` | `omega-factory-ui` | `omega-factory` |

Use `GET /health` on each connected application. Its public configuration should advertise the same Omega issuer and its own origin and client ID. When `stack_tls_port` is set, 8444 redirects to that HTTPS port. The value `3000` is the integrated Platform example. See [deployment](DEPLOYMENT.md#connect-the-applications) for the connection commands.

## Operator boundary

Use the local `127.0.0.1:18080` administration path for the master realm and `/admin/realms/omega` management operations. Use authenticated Mailpit at `http://127.0.0.1:8025` in development only. An external request must never reach either administration or the mailbox. Avoid logging authorization headers, authorization codes, action links, cookies and introspection bodies.
