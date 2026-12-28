"""Typed, host-local settings. Secrets never enter the worktree or a command argument."""
from dataclasses import asdict, dataclass, field
from pathlib import Path
import json
import os
import re
import secrets as random
import ssl
import subprocess

PROVIDERS = ('google', 'github', 'linkedin')
SECRET_NAMES = ('db', 'admin', 'stack', 'factory', 'mail', *PROVIDERS)
DEFAULT = Path.home() / '.config' / 'omega-identity' / 'settings.json'
LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'


@dataclass(frozen=True)
class Settings:
    host: str
    secrets: dict = field(repr=False)
    mode: str = 'development'
    cert: Path = None
    key: Path = None
    providers: dict = field(default_factory=dict, repr=False)
    smtp: dict = field(default_factory=dict, repr=False)
    stack_upstream: str = 'host.containers.internal:3000'

    stack_tls_port: int | None = None

    def __post_init__(self):
        if self.stack_tls_port is not None and (
                type(self.stack_tls_port) is not int or not 1024 <= self.stack_tls_port <= 65535
                or self.stack_tls_port in (8443, 8444, 8445)):
            raise ValueError('Choose a distinct unprivileged HTTPS port for HostUI')
        if (len(self.host) > 253 or not re.fullmatch(rf'(?:{LABEL}\.)+[a-z]{{2,63}}', self.host)
                or not re.fullmatch(rf'{LABEL}(?:\.{LABEL})*:[0-9]{{2,5}}', self.stack_upstream)
                or not 1 <= int(self.stack_upstream.rsplit(':', 1)[1]) <= 65535):
            raise ValueError('Use a fully qualified public hostname and a fixed Stack host:port')
        if set(self.secrets) != set(SECRET_NAMES) or len(set(self.secrets.values())) != len(SECRET_NAMES) or any(
                not re.fullmatch(r'[A-Za-z0-9_-]{32,}', value) for value in self.secrets.values()):
            raise ValueError('Invalid or duplicate generated secret')
        for name, extension in [('cert', 'crt'), ('key', 'key')]:
            path = Path(getattr(self, name) or f'/etc/ssl/certs/{self.host}.{extension}')
            if not path.is_absolute() or any(c in str(path) for c in ':\n\r'):
                raise ValueError(f'Invalid absolute TLS {name} path')
            object.__setattr__(self, name, path)
        if self.mode == 'production':
            required = ('host', 'port', 'from', 'user', 'password')
            if (not all(self.smtp.get(k) for k in required)
                    or str(self.smtp.get('starttls', '')).lower() != 'true'
                    or str(self.smtp.get('auth', '')).lower() != 'true'
                    or self.smtp.get('host') == 'mailpit'):
                raise ValueError('Production requires authenticated SMTP with STARTTLS')
            if set(self.providers) != set(PROVIDERS) or not all(
                    p.get('clientId') and p.get('clientSecret') for p in self.providers.values()):
                raise ValueError('Configure all three production OAuth clients')
        elif self.mode != 'development' or self.providers or self.smtp:
            raise ValueError('Keep development brokers and mail separate from production')

    @property
    def url(self):
        return f'https://{self.host}:8443'

    @property
    def issuer(self):
        return self.url + '/realms/omega'

    @property
    def hostui(self):
        return f'https://{self.host}:{self.stack_tls_port or 8444}'

    @property
    def factory(self):
        return f'https://{self.host}:8445'

    def public_config(self):
        return {'host': self.host, 'mode': self.mode, 'stack_upstream': self.stack_upstream}

    def validate_tls(self):
        if self.key.stat().st_mode & 0o027:
            raise PermissionError('TLS key must have mode 0600 or 0640 or stricter')
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.cert, self.key, password='')
        # The provided chain supplies intermediates. Only the host trust store can authorize it.
        result = subprocess.run(['openssl', 'verify', '-purpose', 'sslserver', '-untrusted', self.cert,
                                 '-verify_hostname', self.host, self.cert], capture_output=True)
        if result.returncode:
            raise ValueError('Check TLS trust chain, expiration, server use and hostname')


def new_settings(host):
    return Settings(host=host, secrets={k: random.token_urlsafe(36) for k in SECRET_NAMES})


def load(path=None, host=None):
    path = Path(path or os.environ.get('OMEGA_IDENTITY_CONFIG', DEFAULT)).expanduser()
    if not path.exists():
        if not host:
            raise ValueError('Initialize with make init HOST=your.fully.qualified.name')
        settings = new_settings(host)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as out:
            json.dump(asdict(settings), out, indent=2, default=str)
            out.write('\n')
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise PermissionError('Settings must be a private file owned by the current user (chmod 600)')
    values = json.loads(path.read_text())
    if host and host != values['host']:
        raise ValueError('Settings already initialized for a different hostname')
    for name in ('cert', 'key'):
        values[name] = os.environ.get('TLS_' + name.upper() + '_FILE', values.get(name))
    return Settings(**values)
