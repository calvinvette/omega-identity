"""Operate Identity through a private, short-lived rootless Podman API socket."""
from contextlib import contextmanager
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

from . import edge
from .config import DEFAULT, load

ROOT = Path(__file__).resolve().parents[1]
MANAGEMENT = 'http://127.0.0.1:18080'


def engine_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith(('DOCKER_', 'CONTAINER_', 'COMPOSE_'))}
    env['CONTAINERS_CONF_OVERRIDE'] = str(ROOT / 'deploy/native.conf')
    return env


@contextmanager
def socket_env():
    env = engine_env()
    with tempfile.TemporaryDirectory(prefix='omega-id-') as tmp:
        # Native Podman timers must select the same engine as the API on VM hosts.
        runner = shutil.which('systemd-run')
        if runner and Path('/run/systemd/system').is_dir():
            wrapper = Path(tmp, 'systemd-run')
            wrapper.write_text('#!/bin/sh\nexec ' + shlex.quote(runner) +
                               ' "--setenv=CONTAINERS_CONF_OVERRIDE=$CONTAINERS_CONF_OVERRIDE" "$@"\n')
            wrapper.chmod(0o700)
            env['PATH'] = tmp + os.pathsep + env['PATH']
        path = Path(tmp, 'podman.sock')
        uri = f'unix://{path}'
        proc = subprocess.Popen(['podman', 'system', 'service', '--time=0', uri], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(150):
                if path.exists():
                    break
                if proc.poll() is not None:
                    raise RuntimeError('Cannot start the local Podman socket')
                time.sleep(.1)
            else:
                raise TimeoutError('Podman socket timeout')
            yield {**env, 'DOCKER_HOST': uri}
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=20)


def compose(cfg, *args):
    binary = shutil.which('docker-compose') or '/usr/local/lib/docker/cli-plugins/docker-compose'
    project = edge.project(cfg)
    mail = Path(os.environ.get('OMEGA_IDENTITY_CONFIG', DEFAULT)).expanduser().with_name('mailpit.auth')
    if cfg.mode == 'development':
        data = 'omega:' + cfg.secrets['mail'] + '\n'
        if not mail.exists() or mail.read_text() != data:
            with tempfile.NamedTemporaryFile(dir=mail.parent, mode='w', delete=False) as out:
                out.write(data)
            os.replace(out.name, mail)
    with socket_env() as env:
        env.update(IDENTITY_HOST=cfg.host, STACK_UPSTREAM=cfg.stack_upstream,
                   IDENTITY_DB_PASSWORD=cfg.secrets['db'], IDENTITY_BOOTSTRAP_SECRET=cfg.secrets['admin'],
                   TLS_CERT_FILE=str(cfg.cert), TLS_KEY_FILE=str(cfg.key), IDENTITY_MAIL_AUTH=str(mail))
        subprocess.run([binary, '--env-file', '/dev/null', '-p', project, '-f', 'compose.yml',
                        '--profile', cfg.mode, *args], cwd=ROOT, env=env, check=True)


def wait_for_issuer(cfg):
    endpoint = MANAGEMENT + '/realms/master/.well-known/openid-configuration'
    for _ in range(150):
        try:
            with urlopen(endpoint, timeout=3) as response:
                if json.load(response)['issuer'] == cfg.url + '/realms/master':
                    return
        except (URLError, OSError, ValueError):
            pass
        time.sleep(2)
    raise TimeoutError('Keycloak is not ready on the private management endpoint')


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('command', choices=('init', 'up', 'stop', 'ps', 'tls-reload', 'restart', 'engine'))
    cli.add_argument('args', nargs=argparse.REMAINDER)
    args = cli.parse_args()
    if args.command == 'engine':
        return subprocess.call(['podman', *args.args], env=engine_env())
    cfg = load(host=os.environ.get('HOST') if args.command == 'init' else None)
    if args.command in ('init', 'up', 'restart', 'tls-reload'):
        cfg.validate_tls()
    if args.command == 'init':
        print(f'{cfg.mode} • {cfg.url} • {cfg.cert}')
    elif args.command == 'tls-reload':
        edge.run(cfg, args.command, engine_env())
        wait_for_issuer(cfg)
    elif args.command in ('up', 'restart'):
        if args.command == 'restart':
            edge.run(cfg, 'stop', engine_env())
            compose(cfg, 'stop')
        compose(cfg, 'up', '-d')
        edge.run(cfg, args.command, engine_env())
        wait_for_issuer(cfg)
        print(f'Keycloak ready at {cfg.url}')
    else:
        edge.run(cfg, args.command, engine_env())
        compose(cfg, args.command)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from None
