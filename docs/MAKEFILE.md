# Identity commands

Run from the repository root. `PYTHON` selects the interpreter and defaults to `python3`. Use the same operating system account for all Podman operations.

| Target | When to use it | Effect |
| --- | --- | --- |
| `make init HOST=identity.example.org` | Before first startup | Prepare private settings and credentials for the certificate hostname. |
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
