# Omega Identity

One [Omega Platform](https://github.com/calvinvette/omega-platform) user can sign in locally or through Google, GitHub and LinkedIn. Keycloak stores the linked accounts, authenticators and grants in a dedicated PostgreSQL database. HostUI, the Stack gateway and Factory Access share sign-in. Each API checks its own audience and permissions.

## Run a development issuer

Prepare a Linux host with rootless Podman, a resolvable DNS name and its externally managed TLS chain and key. See the [quickstart](docs/QUICKSTART-DEVELOPER.md) before starting. Use example identities only.

```sh
make test
make init HOST=identity.example.org
# Set stack_tls_port to 3000 in the private settings for an integrated Stack edge.
make up
make demo
```

Open `https://identity.example.org:8443/realms/omega/account/`. Use the `omega-dev` account or register a new one. The operator can read the local verification message at `http://127.0.0.1:8025/`. Enroll Google Authenticator or another compatible TOTP app. Use **Account security → Linked accounts** to add providers to this same profile. An email collision never grants access to an existing account.

The development brokers are local test realms. Production requires distinct OAuth applications, SMTP and its own deployment. See [deployment and recovery](docs/DEPLOYMENT.md) for private file locations, setup and rollback.

## Operate and contribute

[Code atlas](docs/CODE_ATLAS.md) · [Endpoints](docs/ENDPOINTS.md) · [Make commands](docs/MAKEFILE.md) · [Testing](docs/TESTING_PLAN.md) · [Progress](PROGRESS.md) · [Changelog](CHANGELOG.md)

[MIT license](LICENSE)
