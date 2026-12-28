"""Opt-in development exercise against the real HTTPS origins and local test brokers."""
import os
import re
import secrets
import time
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
import pyotp
import requests

from deploy.accounts import change_roles, development_user
from deploy.admin import Admin
from deploy.config import load


BROKERS = ('test-github', 'test-google', 'test-linkedin')
MAIL = 'http://127.0.0.1:8025/api/v1/'


class BrowserJourney(unittest.TestCase):
    def setUp(self):
        self.cfg = load()
        if self.cfg.mode != 'development':
            self.fail('Use an isolated development installation with test brokers and Mailpit')
        self.api = Admin()
        self.name = 'accept-' + secrets.token_hex(9)
        self.email = self.name + '@omega.test'
        self.password = secrets.token_urlsafe(28) + 'a9!B'
        self.http = requests.Session()
        self.http.trust_env = False
        self.addCleanup(self.http.close)
        runtime = sync_playwright().start()
        self.addCleanup(runtime.stop)
        self.browser = runtime.chromium.launch(args=['--no-proxy-server'])
        self.addCleanup(self.browser.close)
        self.addCleanup(self.cleanup_account, 'omega', self.name, self.email)
        self.used_mail = set()
        self.codes_after = 0
        self.fresh_browser()

    def cleanup_account(self, realm, name, email):
        row = self.api.user(realm, name)
        if row:
            self.assertEqual(row['email'], email)
            self.assertIn(self.name, row['username'])
            self.api.call('DELETE', realm, 'users/' + row['id'])

    def fresh_browser(self):
        if hasattr(self, 'page'):
            self.page.context.close()
        self.auth = {}
        self.page = self.browser.new_page(service_workers='block')
        self.page.set_default_timeout(12000)
        origins = (self.cfg.hostui, self.cfg.factory, self.cfg.url)

        def allow_local(route):
            request = route.request
            if not request.url.startswith(tuple(origin + '/' for origin in origins)):
                return route.abort()
            parsed = urlsplit(request.url)
            if parsed.path in ('/v1/workspaces/stack/solutions', '/api/me', '/api/evidence'):
                credential = request.headers.get('authorization', '')
                if credential.startswith('Bearer '):
                    self.auth[parsed.netloc] = credential
            return route.continue_()

        self.page.route('**/*', allow_local)

    def mail(self, path, method='GET', **options):
        r = self.http.request(method, MAIL + path, auth=('omega', self.cfg.secrets['mail']),
                              allow_redirects=False, timeout=5, **options)
        self.assertIn(r.status_code, (200, 204))
        return r.json() if method == 'GET' else None

    def verify_email(self):
        for _ in range(25):
            rows = self.mail('search', params={'query': 'to:' + self.email})['messages']
            for row in rows:
                if [to['Address'] for to in row['To']] != [self.email]:
                    continue
                mid = row['ID']
                if mid in self.used_mail:
                    continue
                self.assertRegex(mid, r'^[a-zA-Z0-9_-]+$')
                body = self.mail('message/' + mid)['Text']
                for link in re.findall(r'https://[^\s<>]+', body):
                    if link.startswith(self.cfg.issuer + '/login-actions/action-token?'):
                        self.used_mail.add(mid)
                        self.addCleanup(self.mail, 'messages', 'DELETE', json={'IDs': [mid]})
                        self.page.goto(link)
                        return
            time.sleep(.4)
        self.fail('No development verification mail arrived')

    def next_code(self):
        # Never reuse a one-time code across two logins, even on fast hardware.
        delay = self.codes_after - time.time()
        if delay > 0:
            time.sleep(delay)
        if time.time() % 30 > 27:
            time.sleep(31 - time.time() % 30)
        self.codes_after = (int(time.time()) // 30 + 1) * 30 + .5
        return self.totp.now()

    def enroll(self):
        self.assertFalse(self.api.user('omega', self.name)['emailVerified'])
        self.verify_email()
        self.page.locator('#mode-manual').click()
        secret = ''.join(self.page.locator('#kc-totp-secret-key').inner_text().split())
        self.totp = pyotp.TOTP(secret)
        self.page.locator('#totp').fill(self.next_code())
        self.page.locator('#userLabel').fill('Temporary acceptance device')
        self.page.locator('#saveTOTPBtn').click()

    def credentials(self, name):
        self.page.locator('#username').fill(name)
        self.page.locator('#password').fill(self.password)
        self.page.locator('#kc-login').click()

    def start(self, broker=None):
        self.page.goto(self.cfg.hostui)
        self.page.get_by_role('button', name='Sign in with Omega').click()
        if broker:
            self.page.locator('#social-' + broker).click()

    def provider(self, broker, name, email):
        self.assertIsNone(self.api.user(broker, name))
        self.addCleanup(self.cleanup_account, broker, name, email)
        development_user(self.api, self.cfg, broker, name, email, self.password)

    def request(self, origin, path, expected, *, client=None, data=None):
        headers = {'Authorization': self.auth[urlsplit(client or origin).netloc], 'Origin': origin}
        response = self.http.request('GET' if data is None else 'POST', origin + path,
                                     headers=headers, json=data, allow_redirects=False, timeout=15)
        self.assertIn(response.status_code, expected, path)
        if response.status_code == 200:
            return response.json()

    def unassigned(self):
        self.page.wait_for_url(self.cfg.hostui + '/**')
        self.page.get_by_text('Stack access unavailable.', exact=False).first.wait_for()
        self.page.get_by_role('button', name='Omega account').wait_for()
        self.request(self.cfg.hostui, '/api/registry', (403,))
        user = self.api.user('omega', self.name)
        self.assertTrue(user['emailVerified'])
        self.assertTrue(user['totp'])
        return user['id']

    def linked(self, uid):
        rows = self.api.get('omega', 'users/' + uid + '/federated-identity')
        return {row['identityProvider'] for row in rows}

    def test_first_broker_registration(self):
        broker = BROKERS[-1]
        self.provider(broker, self.name, self.email)
        self.start(broker)
        self.credentials(self.name)
        self.enroll()
        self.assertEqual(self.linked(self.unassigned()), {broker})

    def register_local(self):
        page = self.page
        self.start()
        page.get_by_role('link', name='Register').click()
        for field, value in {'username': self.name, 'email': self.email,
                             'firstName': 'Omega', 'lastName': 'Acceptance'}.items():
            page.locator('#' + field).fill(value)
        page.locator('input[type=submit]').click()
        self.enroll()
        page.locator('#password-new').fill(self.password)
        page.locator('#password-confirm').fill(self.password)
        page.locator('input[type=submit],button[type=submit]').first.click()
        return self.unassigned()

    def test_password_reset_preserves_second_factor(self):
        uid = self.register_local()
        self.api.call('POST', 'omega', 'users/' + uid + '/logout')
        self.fresh_browser()
        self.start()
        page = self.page
        page.get_by_role('link', name='Forgot Password?').click()
        page.locator('#username').fill(self.name)
        page.locator('input[type=submit],button[type=submit]').first.click()
        self.verify_email()
        self.password = secrets.token_urlsafe(26) + 'B19!'
        page.locator('#password-new').fill(self.password)
        page.locator('#password-confirm').fill(self.password)
        page.locator('#kc-submit').click()
        self.assertEqual(len(self.api.get('omega', 'users/' + uid + '/sessions')), 0)
        self.assertFalse(self.auth)
        self.start()
        self.credentials(self.name)
        page.locator('#otp').fill(self.next_code())
        page.locator('#kc-login').click()
        self.assertEqual(self.unassigned(), uid)

    def link_providers(self, uid, external):
        for i, broker in enumerate(BROKERS):
            self.provider(broker, external, self.email if not i else broker + '-' + self.email)
        self.fresh_browser()
        self.start(BROKERS[0])
        self.credentials(external)
        self.page.get_by_text('already exists', exact=False).first.wait_for()
        self.assertEqual(self.linked(uid), set())

        change_roles(self.api, uid, ['stack-operator', 'factory-viewer'])
        self.fresh_browser()
        self.start()
        self.credentials(self.name)
        page = self.page
        page.locator('#otp').fill(self.next_code())
        page.locator('#kc-login').click()
        page.get_by_role('button', name='Check pipeline').click()
        page.get_by_text('Pipeline ready', exact=False).first.wait_for()
        page.goto(self.cfg.issuer + '/account/account-security/linked-accounts')
        for broker in BROKERS:
            page.locator('#' + broker + '-idp-link').click()
            page.locator('#kc-continue').click()
            self.credentials(external)
            page.locator('#' + broker + '-idp-unlink').wait_for()
        self.assertEqual(self.linked(uid), set(BROKERS))

    def test_local_link_sso_and_revocation(self):
        stack, factory = self.cfg.hostui, self.cfg.factory
        uid = self.register_local()
        external = 'linked-' + self.name
        self.link_providers(uid, external)
        self.check_linked_views(uid, external)
        self.check_factory_and_revocation(stack, factory, uid)

    def check_linked_views(self, uid, external):
        stack = self.cfg.hostui
        base = '/v1/workspaces/demo/views'
        view = {'name': self.name, 'columns': ['title'], 'kind': '', 'query': '',
                'page': 0, 'size': 5, 'sorts': []}
        saved = None
        try:
            for broker in BROKERS:
                self.fresh_browser()
                self.start(broker)
                self.credentials(external)
                self.page.locator('#otp').fill(self.next_code())
                self.page.locator('#kc-login').click()
                self.page.get_by_role('button', name='Check pipeline').wait_for()
                self.assertEqual(self.request(stack, '/api/registry', (200,))['subject'], uid)
                if saved is None:
                    self.assertEqual(self.request(stack, base, (200,)), [])
                    saved = self.request(stack, base, (200,), data={'view': view})
                    credential = self.auth[urlsplit(stack).netloc]
                self.assertEqual(self.request(stack, base, (200,)), [saved])
        finally:
            if saved:
                current = self.auth.get(urlsplit(stack).netloc, credential)
                result = self.http.delete(stack + base + '/' + saved['id'],
                                          headers={'Authorization': current, 'Origin': stack},
                                          json={'version': saved['version']}, timeout=10, allow_redirects=False)
                self.assertEqual(result.status_code, 200)

    def check_factory_and_revocation(self, stack, factory, uid):
        page = self.page
        page.goto(factory)
        page.get_by_text('6 of 6 verified', exact=False).first.wait_for(timeout=30000)
        self.assertFalse(page.locator('#verify').is_visible())
        self.request(factory, '/api/evidence', (200,))
        self.request(factory, '/api/verify', (403,), data={'revision': '0' * 40})
        self.request(stack, '/api/registry', (401, 403), client=factory)
        self.request(factory, '/api/me', (401, 403), client=stack)
        change_roles(self.api, uid, ['factory-viewer'], revoke=True)
        self.request(stack, '/api/registry', (401, 403))
        self.request(factory, '/api/evidence', (401, 403))
        page.locator('#refresh').click()
        page.locator('#signin').wait_for()
        self.assertEqual(page.locator('#checks').inner_text(), '')

        if os.getenv('OMEGA_FACTORY_VERIFY') == '1':
            change_roles(self.api, uid, ['factory-operator'])
            self.fresh_browser()
            self.start()
            self.credentials(self.name)
            page = self.page
            page.locator('#otp').fill(self.next_code())
            page.locator('#kc-login').click()
            page.get_by_role('button', name='Check pipeline').wait_for()
            page.goto(factory)
            with page.expect_response(lambda r: r.url == factory + '/api/verify') as action:
                page.locator('#verify:visible').click()
            self.assertEqual(action.value.status, 202)
            page.get_by_text('Verification completed', exact=False).first.wait_for(timeout=150000)
            page.locator('#account').click()
            page.locator('#logout').click()
            page.locator('#signin').wait_for()
            self.request(stack, '/api/registry', (401, 403))
