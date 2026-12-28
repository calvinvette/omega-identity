"""The Docker-compatible API drops crun's keep-groups option. Use native Podman here."""
from pathlib import Path
import subprocess

IMAGE = 'docker.io/library/caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0'
CONFIG = Path(__file__).with_name('Caddyfile').resolve()


def project(cfg):
    return 'omega-identity' + ('-production' if cfg.mode == 'production' else '')


def run(cfg, action, env):
    prefix = project(cfg)
    name = prefix + '-edge-1'
    if action == 'stop':
        subprocess.run(['podman', 'stop', '--ignore', name], env=env, check=True)
        return
    if action == 'ps':
        subprocess.run(['podman', 'ps', '-a', '--filter', 'name=^' + name + '$'], env=env, check=True)
        return
    cfg.validate_tls()
    apps = prefix + '_apps'
    subprocess.run(['podman', 'network', 'create', '--ignore', apps], env=env, check=True,
                   stdout=subprocess.DEVNULL)
    args = ['--group-add', 'keep-groups', '--read-only', '--cap-drop', 'all',
            '--security-opt', 'no-new-privileges', '--tmpfs', '/data:rw,nosuid,noexec,size=8m',
            '-e', 'IDENTITY_HOST=' + cfg.host, '-e', 'STACK_UPSTREAM=' + cfg.stack_upstream,
            '-e', 'STACK_HANDLER=' + ('external_stack' if cfg.stack_tls_port else 'private_stack'),
            '-e', 'STACK_ORIGIN=' + cfg.hostui,
            '-v', f'{CONFIG}:/etc/caddy/Caddyfile:ro', '-v', f'{cfg.cert}:/run/tls/public.crt:ro',
            '-v', f'{cfg.key}:/run/tls/private.key:ro']
    # Check the mounted key as the real container user before taking the old listener down.
    subprocess.run(['podman', 'run', '--rm', '--network', 'none', *args, IMAGE,
                    'caddy', 'validate', '--config', '/etc/caddy/Caddyfile'], env=env, check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run(['podman', 'run', '-d', '--replace', '--name', name, '--restart', 'unless-stopped',
                    '--network', prefix + '_identity:alias=' + cfg.host, '--network', apps,
                    '-p', '0.0.0.0:8443-8445:8443-8445', '-p', '127.0.0.1:18080:18080',
                    *args, IMAGE], env=env, check=True, stdout=subprocess.DEVNULL)
