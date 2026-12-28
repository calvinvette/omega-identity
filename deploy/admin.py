"""Keycloak operator API. Only the loopback listener can reach the master realm."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import time
from urllib.parse import quote, urlencode

from .config import DEFAULT


class ApiError(RuntimeError):
    def __init__(self, method, path, status, reason):
        self.status = status
        super().__init__(f'Keycloak {method} {path.split("?")[0]} returned {status} ({reason})')


def private_value(name):
    """Local generated credentials stay outside Compose and outside the checkout."""
    file = Path(os.environ.get('OMEGA_IDENTITY_CONFIG', DEFAULT)).expanduser().with_name(name)
    if not file.exists():
        with os.fdopen(os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as out:
            out.write(secrets.token_urlsafe(36) + '\n')
    if file.is_symlink() or file.stat().st_uid != os.getuid() or file.stat().st_mode & 0o077:
        raise PermissionError(f'Expected an owner-only credential at {file}')
    value = file.read_text().strip()
    if len(value) < 32:
        raise ValueError(f'Incomplete credential at {file}')
    return value


def request(method, path, payload=None, token=None, form=False):
    conn = HTTPConnection('127.0.0.1', 18080, timeout=25)
    headers = {'Content-Type': 'application/x-www-form-urlencoded' if form else 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    body = None if payload is None else (urlencode(payload) if form else json.dumps(payload).encode())
    try:
        conn.request(method, path, body, headers)
        result = conn.getresponse()
        content = result.read()
        if not 200 <= result.status < 300:
            # Error pages and attributes can contain identity details. Do not echo them.
            raise ApiError(method, path, result.status, result.reason)
        return json.loads(content) if content else None
    finally:
        conn.close()


class Admin:
    def __init__(self, client='omega-operator', secret=None):
        self.client = client
        self._secret = secret or private_value('operator.secret')
        self.refresh()

    def refresh(self):
        data = request('POST', '/realms/master/protocol/openid-connect/token', {
            'grant_type': 'client_credentials', 'client_id': self.client, 'client_secret': self._secret,
        }, form=True)
        self._token = data['access_token']
        self._expires = time.monotonic() + data['expires_in'] - 10

    def call(self, method, realm, resource='', body=None, *, optional=False):
        if time.monotonic() >= self._expires:
            self.refresh()
        path = '/admin/realms/' + quote(realm, safe='')
        if resource:
            path += '/' + resource
        try:
            return request(method, path, body, self._token)
        except ApiError as err:
            if optional and err.status == 404:
                return None
            raise

    def get(self, realm, resource='', *, optional=False):
        return self.call('GET', realm, resource, optional=optional)

    def ensure_client(self, realm, spec):
        query = 'clients?' + urlencode({'clientId': spec['clientId']})
        matches = self.get(realm, query)
        if not matches:
            self.call('POST', realm, 'clients', spec)
            matches = self.get(realm, query)
        else:
            self.call('PUT', realm, 'clients/' + matches[0]['id'], spec)
        return matches[0]['id']

    def user(self, realm, username):
        rows = self.get(realm, 'users?' + urlencode({'username': username, 'exact': 'true'}))
        return rows[0] if rows else None

    def create_realm(self, realm):
        if self.get(realm, optional=True) is None:
            request('POST', '/admin/realms', {'realm': realm, 'enabled': False}, self._token)


def operator(cfg, realms):
    """Replace the temporary realm creator with a service account limited to our realms."""
    secret = private_value('operator.secret')
    try:
        root = Admin('omega-bootstrap', cfg.secrets['admin'])
    except ApiError as exc:
        if exc.status not in (400, 401):
            raise
        return Admin()
    admin_id = root.ensure_client('master', {
        'clientId': 'omega-operator', 'protocol': 'openid-connect', 'enabled': True,
        'publicClient': False, 'secret': secret, 'serviceAccountsEnabled': True,
        'standardFlowEnabled': False, 'directAccessGrantsEnabled': False,
        'implicitFlowEnabled': False, 'fullScopeAllowed': True,
    })
    # Keycloak 26.8 requires the explicit admin API audience even for a service account.
    scope = next(c['id'] for c in root.get('master', 'client-scopes') if c['name'] == 'kc-admin-api')
    root.call('PUT', 'master', f'clients/{admin_id}/default-client-scopes/{scope}')
    user = root.get('master', f'clients/{admin_id}/service-account-user')['id']
    for realm in realms:
        root.create_realm(realm)
        target = root.get('master', f'clients?clientId={realm}-realm')[0]['id']
        allowed = {'manage-users', 'manage-clients', 'manage-identity-providers', 'manage-realm',
                   'view-realm', 'view-users', 'view-clients', 'view-identity-providers',
                   'query-clients', 'query-users', 'query-groups'}
        roles = [r for r in root.get('master', f'clients/{target}/roles') if r['name'] in allowed]
        root.call('POST', 'master', f'users/{user}/role-mappings/clients/{target}', roles)
    scoped = Admin()
    for realm in realms:
        scoped.get(realm, 'clients')
        scoped.get(realm, 'authentication/flows')
        scoped.get(realm, 'identity-provider/instances')
    bootstrap_id = root.get('master', 'clients?clientId=omega-bootstrap')[0]['id']
    root.call('DELETE', 'master', 'clients/' + bootstrap_id)
    return scoped
