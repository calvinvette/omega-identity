from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from deploy.config import new_settings
from deploy.connect import connection, install


class ProjectConnections(unittest.TestCase):
    def setUp(self):
        self.cfg = new_settings('a.example.test')

    def test_public_https_origin_in_both_projects(self):
        self.assertEqual(self.cfg.hostui, 'https://a.example.test:8444')
        cfg = replace(self.cfg, stack_tls_port=3000)
        self.assertEqual(cfg.hostui, 'https://a.example.test:3000')
        for target, other in [('stack', 'factory'), ('factory', 'stack')]:
            body = connection(cfg, target)
            self.assertEqual(body['secret'], cfg.secrets[target])
            self.assertNotIn(cfg.secrets[other], json.dumps(body))
            self.assertIn(cfg.hostui, body.values())
        for invalid in (443, 8444, 8443, 8445, 65536, '3000', True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                replace(cfg, stack_tls_port=invalid)

    def test_only_factory_needs_the_identity_project(self):
        self.assertNotIn('identityProject', connection(self.cfg, 'stack'))
        self.assertEqual(connection(self.cfg, 'factory')['identityProject'], 'omega-identity')
        providers = {name: {'clientId': 'example', 'clientSecret': 'placeholder'}
                     for name in ('google', 'github', 'linkedin')}
        smtp = {'host': 'smtp.example.test', 'port': '587', 'from': 'omega@example.test',
                'user': 'example', 'password': 'placeholder', 'starttls': 'true', 'auth': 'true'}
        prod = replace(self.cfg, mode='production', providers=providers, smtp=smtp)
        self.assertEqual(connection(prod, 'factory')['identityProject'], 'omega-identity-production')

    def test_safe_update_and_no_cross_issuer_takeover(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'identity.json'
            data = connection(self.cfg, 'stack')
            install(path, data)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            install(path, data)
            with self.assertRaises(ValueError):
                install(path, dict(data, issuer='https://wrong.invalid/realms/omega'))
            link = path.with_suffix('.link')
            link.symlink_to(path)
            with self.assertRaises(ValueError):
                install(link, data)
            self.assertEqual(json.loads(path.read_text()), data)
