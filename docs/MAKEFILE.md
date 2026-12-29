# Identity commands

Run from the repository root. `PYTHON` selects the interpreter and defaults to `python3`. Use the same operating system account for all Podman operations.

For a [new installation](INSTALLATION.md), initialize once with the certificate hostname. In every subsequent shell, set `OMEGA_IDENTITY_CONFIG` to the intended private settings file and restore any TLS path overrides. The default path is `~/.config/omega-identity/settings.json`. The JSON `mode` selects the project. Omit `HOST` when checking an existing profile to avoid generating a missing file.

```sh
# Existing production installation
export OMEGA_IDENTITY_CONFIG="$HOME/.config/omega-identity-production/settings.json"
test -s "$OMEGA_IDENTITY_CONFIG" && make init HOST=
```

Check the displayed mode, hostname and certificate before any lifecycle command. `python3 -B -m deploy.local engine ps` lists native containers, which can differ from the Stack Podman connection.

| Target | When to use it | Effect |
| --- | --- | --- |
| `make init HOST=identity.example.org` | Before first startup | Create development defaults and eight generated secrets if absent, then validate the host and TLS. Edit the private file before production startup. |
| `make init HOST=` | Check a previously initialized profile | Validate existing settings and TLS. Never starts containers. |
| `make up` | Start the chosen profile | Bring up containers, then reconcile the realm and clients. |
| `make ps` | Check services | Report project status. |
| `make stop` | Maintenance | Stop services while retaining persistent data. |
| `make restart` | Apply deployment changes | Restart and reconcile the selected profile. |
| `make tls-reload` | After external renewal | Refresh the certificate used by the HTTPS edge. |
| `make reconcile` | After changing provider or client configuration | Apply the managed realm policy without recreating the database. |
| `make demo` | Development only | Prepare local demo identities. Keep the generated password files private. |
| `make users` | Inspect identities | Review the current users before granting roles. Treat results as private. |
| `make test` | Every change | Run the offline unit tests. |
| `make acceptance PYTHON=.venv/bin/python` | Connected development installation | Exercise the browser and real applications. See the [test plan](TESTING_PLAN.md). |

Application wiring is separate. From the Identity checkout run `python3 -B -m deploy.connect stack` or `python3 -B -m deploy.connect factory`, then recreate the affected service as described in [deployment](DEPLOYMENT.md). Rotating certificates on the other Platform gateways requires their own reload.
