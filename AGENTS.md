# Identity operations

Use the external full chain and key for the local host. `TLS_CERT_FILE` and `TLS_KEY_FILE` override the per-host paths under `/etc/ssl/certs`. Mount them read-only in the public proxy. Keep the private key owner-only or readable by the designated group. Native rootless Podman with crun uses `--group-add keep-groups`. Do not widen key permissions or bundle a key. Validate with `make tls-reload` and a client that verifies the complete chain. For Kubernetes reference a mounted TLS Secret.

Keep management and development mail on loopback. Keep SMTP, data and application backends private. Use separate production and development databases. Never enable a test broker in production or put real mail credentials in a development installation.

Use canonical UUIDs for grants and revoke sessions when changing roles. Email equality cannot authorize linking. Test local and federated OTP, collisions, linked subject continuity, client audience isolation, logout and idempotent provisioning before changing authentication flows. Never print passwords, bearer tokens, verification links or authenticator seeds.

## Lessons learned

- Set `force-login=true` on Keycloak's reset email step and preserve the registered OTP. A password reset in the same browser must create zero sessions. Rerun `make acceptance` after a flow change.
- Validate the supplied intermediates against the system trust store before replacing a listener. An otherwise valid self-signed leaf must fail unless the operator has explicitly trusted it.
- Use a separate private settings directory and deployment hostname for each environment. Keep native tool administrator accounts outside browser roles.
