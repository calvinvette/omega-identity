# Bring up a development issuer

Use Linux with Python 3.11 or later, GNU Make, OpenSSL, rootless Podman with crun and a Docker Compose v2 provider. The operator looks for `docker-compose` or `/usr/local/lib/docker/cli-plugins/docker-compose`. Use a DNS name reachable by the browser, the Stack VM and the native containers. Choose the exact certificate hostname and supply a trusted full chain.

## Start here

For real OAuth clients and SMTP, follow the [new installation runbook](INSTALLATION.md). This quickstart creates development accounts. Use a separate development host and shell. The two profiles bind the same ports. Check any inherited TLS overrides before starting.

```sh
export HOST=identity.example.org
export OMEGA_IDENTITY_CONFIG="$HOME/.config/omega-identity/settings.json"
make test && make init HOST="$HOST"
```

Proceed only when `make init` reports `development` and the expected hostname.

The default files are `/etc/ssl/certs/<host>.crt` and `/etc/ssl/certs/<host>.key`. If they live elsewhere, export `TLS_CERT_FILE` and `TLS_KEY_FILE` before initialization and keep those overrides for subsequent operations. Keep the key at `0600` or `0640` with access limited to the operator or restricted group.

`make init` creates `~/.config/omega-identity/settings.json` with mode `0600`. For a Platform deployment serving Stack through its TLS edge, set `stack_tls_port` to the JSON number `3000` with a private editor before `make up`. Without that setting, port 8444 proxies to `stack_upstream`, which must be reachable from the Identity container. Select one canonical HostUI origin before connecting clients.

```sh
make up
make ps
make demo
curl --fail --silent --show-error "https://$HOST:8443/realms/omega/.well-known/openid-configuration" >/dev/null
```

## First sign-in

1. Visit `https://<host>:8443/realms/omega/account/`. Use `omega-dev` and the contents of `omega-dev.password` beside the private settings. Alternatively, register a fictional user and ask the operator for the appropriate grants.
2. On the deployment host use `http://127.0.0.1:8025/`. The owner-only `mailpit.auth` contains the `omega` mailbox login in `user:password` format. For a remote workstation use a private SSH tunnel such as `ssh -N -L 8025:127.0.0.1:8025 user@identity.example.org`.
3. Follow the verification message. Enroll an authenticator and supply its six-digit code. Complete the remaining prompts. A new password must be at least 12 characters and differ from the username and email.
4. While signed in as the account you intend to keep, open **Account security → Linked accounts**. Choose a local test provider, confirm and authenticate with its matching login. The usernames are `test-google`, `test-github` and `test-linkedin`. Each password is in `<username>.password` beside the settings. Signing in through a provider first can create a separate unassigned user.
5. Log out, sign in through a linked provider and compare the UUID. Use a fresh TOTP value for each login. The same user retains the same roles and saved views.

## Troubleshooting

- A TLS failure usually means the wrong public hostname, missing intermediates, an expired pair or unreadable key. Correct the installation and use `make tls-reload`.
- An empty role set is expected after self-registration. Use `make users` and the [UUID grant procedure](DEPLOYMENT.md) on the host.
- A gateway error at 8444 or 8445 can mean that its separate backend has yet to start. Verify the issuer independently, then [connect both applications](DEPLOYMENT.md#connect-the-applications).
- Keep browser testing opt-in. See the [test plan](TESTING_PLAN.md) for prerequisites and cleanup.
