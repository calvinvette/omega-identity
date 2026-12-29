from dataclasses import replace
from unittest import TestCase
from uuid import uuid4

from deploy.config import new_settings, PROVIDERS
from deploy.realm import issuer_policy, applications, brokers, test_realm, ROLES
from deploy.accounts import subject_id


class RealmTests(TestCase):
    def setUp(self):
        self.cfg = new_settings('id.example.org')

    def test_email_and_second_factor(self):
        policy = issuer_policy(self.cfg)
        self.assertTrue(policy['verifyEmail'] and policy['registrationAllowed'])
        self.assertFalse(policy['duplicateEmailsAllowed'])
        self.assertTrue(policy['bruteForceProtected'])
        self.assertEqual((policy['otpPolicyType'], policy['otpPolicyDigits'], policy['otpPolicyPeriod']),
                         ('totp', 6, 30))
        self.assertEqual(policy['otpPolicyAlgorithm'], 'HmacSHA1')
        self.assertFalse(policy['otpPolicyCodeReusable'])
        self.assertEqual(policy['smtpServer']['host'], 'mailpit')
        self.assertEqual(policy['sslRequired'], 'all')

    def test_recovery_forces_login_without_resetting_the_otp(self):
        from unittest.mock import Mock
        from deploy.realm import require_fresh_login
        api = Mock()
        step = {'providerId': 'reset-credential-email', 'id': 'email-step'}
        configured = {**step, 'authenticationConfig': 'config-id'}
        policy = {'alias': 'Omega force fresh login', 'config': {'force-login': 'true'}}
        api.get.side_effect = [[step], [configured], policy]
        require_fresh_login(api)
        api.call.assert_called_once_with('POST', 'omega', 'authentication/executions/email-step/config', policy)
        api.reset_mock()
        api.get.side_effect = [[configured], policy, [configured], policy]
        require_fresh_login(api)
        api.call.assert_not_called()

    def test_clients_are_separate_and_exact(self):
        clients = {c['clientId']: c for c in applications(self.cfg)}
        for ui, api, origin in [('omega-hostui', 'omega-stack', self.cfg.hostui),
                                ('omega-factory-ui', 'omega-factory', self.cfg.factory)]:
            browser, service = clients[ui], clients[api]
            self.assertTrue(browser['publicClient'])
            self.assertFalse(browser['fullScopeAllowed'])
            self.assertNotIn('secret', browser)
            self.assertEqual(browser['redirectUris'], [origin + '/'])
            self.assertEqual(browser['webOrigins'], [origin])
            self.assertEqual(browser['attributes']['pkce.code.challenge.method'], 'S256')
            self.assertFalse(service['publicClient'] or service['standardFlowEnabled'])
            self.assertFalse(service['serviceAccountsEnabled'])
            self.assertEqual(service['secret'], self.cfg.secrets[api.split('-')[1]])
        for c in clients.values():
            self.assertFalse(c['directAccessGrantsEnabled'] or c['implicitFlowEnabled'])

    def test_local_brokers_cannot_trust_email_or_overwrite_existing_user(self):
        for provider in brokers(self.cfg):
            self.assertTrue(provider['alias'].startswith('test-'))
            self.assertFalse(provider['trustEmail'] or provider['storeToken'])
            self.assertEqual(provider['providerId'], 'oidc')
            self.assertEqual(provider['firstBrokerLoginFlowAlias'], 'Omega first sign-in')
            self.assertEqual(provider['postBrokerLoginFlowAlias'], 'Omega broker OTP')
            self.assertTrue(provider['config']['issuer'].startswith(self.cfg.url + '/realms/test-'))
            self.assertFalse(test_realm(provider['alias'])['registrationAllowed'])

    def test_production_uses_native_providers_and_no_test_brokers(self):
        prod = replace(self.cfg, mode='production', smtp={'host': 'smtp.example.org', 'port': '587',
                       'from': 'noreply@example.org', 'auth': 'true', 'starttls': 'true',
                       'user': 'sender', 'password': 'test'}, providers={
                           name: {'clientId': name, 'clientSecret': 'test'} for name in PROVIDERS})
        providers = list(brokers(prod))
        self.assertEqual({p['providerId'] for p in providers}, {'google', 'github', 'linkedin-openid-connect'})
        self.assertTrue(all(not p['alias'].startswith('test-') and not p['trustEmail'] for p in providers))
        linkedin = next(p['config'] for p in providers if p['alias'] == 'linkedin')
        self.assertEqual(linkedin['validateSignature'], 'true')
        self.assertEqual(linkedin['useJwksUrl'], 'true')
        self.assertEqual(linkedin.get('jwksUrl'), 'https://www.linkedin.com/oauth/openid/jwks')
        self.assertEqual(issuer_policy(prod)['smtpServer']['host'], 'smtp.example.org')

    def test_grants_use_canonical_uuid(self):
        value = str(uuid4())
        self.assertEqual(subject_id(value), value)
        for bad in ('', 'ops', 'someone@example.com', '../users', value.upper(), '{' + value + '}'):
            with self.assertRaises(ValueError):
                subject_id(bad)
        self.assertEqual(set(ROLES), {'stack-viewer', 'stack-operator', 'factory-viewer', 'factory-operator'})
