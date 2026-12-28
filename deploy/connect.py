"""Provision a project-specific introspection client without passing secrets in arguments."""
import argparse
import inspect
import json
from pathlib import Path
import subprocess

from .config import load
from .edge import project


def connection(cfg, target):
    if target == 'stack':
        links = {'origin': cfg.hostui, 'factory': cfg.factory}
    elif target == 'factory':
        links = {'origin': cfg.factory, 'hostui': cfg.hostui, 'identityProject': project(cfg)}
    else:
        raise ValueError('Unknown project')
    return dict(links, issuer=cfg.issuer, secret=cfg.secrets[target])


def install(path, data):
    """Runs as the destination volume owner, including inside the Stack VM."""
    import json
    import os
    import tempfile
    from pathlib import Path

    path = Path(path)
    if path.is_symlink() or (path.exists() and (
            not path.is_file() or path.stat().st_uid != os.getuid()
            or json.loads(path.read_text()).get('issuer') != data['issuer'])):
        raise ValueError('Refusing to replace a link, foreign file or a different issuer')
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as out:
        try:
            json.dump(data, out)
            out.flush()
            os.fsync(out.fileno())
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', choices=('stack', 'factory'))
    parser.add_argument('--engine', default='podman', choices=('podman', 'docker'))
    target = parser.parse_args()
    cfg = load()
    cfg.validate_tls()
    data = connection(cfg, target.project)
    if target.project == 'stack':
        name = 'omega-stack-web-1'
        labels = json.loads(subprocess.check_output([
            target.engine, 'inspect', '--format', '{{json .Config.Labels}}', name]))
        if (labels.get('com.docker.compose.project') != 'omega-stack'
                or labels.get('com.docker.compose.service') != 'web'):
            raise ValueError('Expected the running Stack web container')
        script = inspect.getsource(install) + (
            "\nimport sys, json\ninstall('/var/lib/omega-hostui/identity.json', json.load(sys.stdin))\n")
        subprocess.run([target.engine, 'exec', '-i', name, 'python3', '-B', '-c', script],
                       input=json.dumps(data).encode(), check=True)
    else:
        directory = Path.home() / '.config' / 'omega-factory'
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if directory.is_symlink() or directory.stat().st_mode & 0o077:
            raise PermissionError('Use a private ~/.config/omega-factory directory (mode 0700)')
        install(directory / 'identity.json', data)
    print(f"Provisioned {target.project} at {data['origin']} for {data['issuer']}. Restart its gateway.")


if __name__ == '__main__':
    main()
