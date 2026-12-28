import json
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from deploy.config import Settings, load, new_settings


class ConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_external_tls_defaults_follow_host(self):
        for machine in ('orin1', 'orin2'):
            host = f'{machine}.vpn.example.org'
            cfg = new_settings(host)
            self.assertEqual(cfg.cert, Path('/etc/ssl/certs', host + '.crt'))
            self.assertEqual(cfg.key, Path('/etc/ssl/certs', host + '.key'))
            self.assertEqual(cfg.issuer, f'https://{host}:8443/realms/omega')
            self.assertEqual(cfg.hostui, f'https://{host}:8444')
            self.assertEqual(cfg.factory, f'https://{host}:8445')

    def test_private_idempotent_configuration(self):
        path = self.root / 'settings.json'
        one = load(path, host='id.example.org')
        two = load(path)
        self.assertEqual(one, two)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(set(one.secrets.values())), len(one.secrets))
        self.assertTrue(all(len(v) >= 32 for v in one.secrets.values()))
        self.assertNotIn(one.secrets['db'], repr(one))
        self.assertNotIn(one.secrets['admin'], repr(one))
        with self.assertRaises(ValueError):
            load(path, host='different.example.org')
        path.chmod(0o644)
        with self.assertRaises(PermissionError):
            load(path)

    def test_reject_invalid_settings(self):
        for host in ('localhost', 'identity.example:8443', '*.example.com', 'host.example\n',
                     'https://host.example', 'host.example/..', '127.0.0.1', 'x..test'):
            with self.subTest(host=host), self.assertRaises(ValueError):
                new_settings(host)
        path = self.root / 'settings.json'
        load(path, host='id.example.org')
        values = json.loads(path.read_text())
        values['mode'] = 'production'
        path.write_text(json.dumps(values))
        with self.assertRaises(ValueError):
            load(path)

    def test_certificate_validation_and_rotation(self):
        raw = new_settings('id.example.org').public_config()
        cert, key = self.root / 'site.crt', self.root / 'site.key'
        def renew(domain):
            subprocess.run(['openssl', 'req', '-new', '-newkey', 'ec', '-pkeyopt',
                            'ec_paramgen_curve:P-256', '-x509', '-nodes', '-days', '3',
                            '-subj', f'/CN={domain}', '-addext', 'subjectAltName=DNS:' + domain,
                            '-keyout', key, '-out', cert], check=True, stderr=subprocess.PIPE)
        renew('id.example.org')
        cfg = Settings(**raw, cert=str(cert), key=str(key), secrets=new_settings('id.example.org').secrets)
        with self.assertRaisesRegex(ValueError, 'trust'):
            cfg.validate_tls()
        self.enterContext(patch.dict('os.environ', SSL_CERT_FILE=str(cert)))
        cfg.validate_tls()
        previous = key.read_bytes()
        renew('id.example.org')
        cfg.validate_tls()
        key.write_bytes(previous)
        with self.assertRaises(ssl.SSLError):
            cfg.validate_tls()
        renew('wrong.example.org')
        with self.assertRaises(ValueError):
            cfg.validate_tls()
        renew('id.example.org')
        key.chmod(0o644)
        with self.assertRaises(PermissionError):
            cfg.validate_tls()
