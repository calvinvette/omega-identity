"""Declarative Omega realm settings and bounded, non-destructive reconciliation."""
from urllib.parse import quote
from urllib.request import urlopen
import json
import os

from .admin import operator, private_value
from .config import load, PROVIDERS

APPLICATION_ROLES = ('stack-viewer', 'stack-operator', 'factory-viewer', 'factory-operator')
LLM_ROLES = ('llm-local', 'llm-cloud')
ROLES = APPLICATION_ROLES + LLM_ROLES
FIRST = 'Omega first sign-in'
POST = 'Omega broker OTP'
BROWSER = 'Omega browser'
RESET = 'Omega password recovery'


def issuer_policy(cfg):
    smtp = {k: str(v) for k, v in cfg.smtp.items()} if cfg.mode == 'production' else {
        'host': 'mailpit', 'port': '1025', 'from': 'identity@omega.test',
        'fromDisplayName': 'Omega Identity', 'auth': 'false', 'ssl': 'false', 'starttls': 'false',
    }
    return {
        'realm': 'omega', 'displayName': 'Omega', 'enabled': True, 'sslRequired': 'all',
        'registrationAllowed': True, 'registrationEmailAsUsername': False,
        'loginWithEmailAllowed': True, 'duplicateEmailsAllowed': False, 'verifyEmail': True,
        'resetPasswordAllowed': True, 'editUsernameAllowed': False, 'rememberMe': False,
        'passwordPolicy': 'length(12) and notUsername(undefined) and notEmail(undefined)',
        'otpPolicyType': 'totp', 'otpPolicyAlgorithm': 'HmacSHA1', 'otpPolicyPeriod': 30,
        'otpPolicyDigits': 6, 'otpPolicyLookAheadWindow': 1, 'otpPolicyCodeReusable': False,
        'bruteForceProtected': True, 'failureFactor': 6, 'permanentLockout': False,
        'accessTokenLifespan': 180, 'ssoSessionIdleTimeout': 1800, 'ssoSessionMaxLifespan': 28800,
        'revokeRefreshToken': True, 'refreshTokenMaxReuse': 0,
        'smtpServer': smtp, 'browserFlow': BROWSER, 'resetCredentialsFlow': RESET,
        'eventsEnabled': True, 'eventsExpiration': 604800, 'adminEventsEnabled': True,
        'adminEventsDetailsEnabled': False,
    }


def test_realm(alias):
    if alias not in {'test-' + name for name in PROVIDERS}:
        raise ValueError('Expected a dedicated development realm')
    return {'realm': alias, 'displayName': 'Omega sandbox • ' + alias, 'enabled': True,
            'sslRequired': 'all', 'registrationAllowed': False, 'resetPasswordAllowed': False,
            'loginWithEmailAllowed': True, 'duplicateEmailsAllowed': False,
            'bruteForceProtected': True, 'failureFactor': 6, 'ssoSessionIdleTimeout': 600}


def client(name, *, origin=None, secret=None, callback=None):
    uri = origin + '/' if origin else callback
    spec = {
        'clientId': name, 'enabled': True, 'protocol': 'openid-connect',
        'publicClient': not secret, 'standardFlowEnabled': bool(uri), 'fullScopeAllowed': False,
        'implicitFlowEnabled': False, 'directAccessGrantsEnabled': False,
        'serviceAccountsEnabled': False, 'authorizationServicesEnabled': False,
        'redirectUris': [uri] if uri else [], 'webOrigins': [origin] if origin else [],
        'defaultClientScopes': ['basic', 'profile', 'email', 'roles'], 'optionalClientScopes': [],
        'attributes': {'oauth2.device.authorization.grant.enabled': 'false',
                       'oidc.ciba.grant.enabled': 'false', 'standard.token.exchange.enabled': 'false'},
    }
    if origin:
        spec['rootUrl'] = origin
        spec['baseUrl'] = origin + '/'
        spec['attributes']['post.logout.redirect.uris'] = uri
        spec['attributes']['pkce.code.challenge.method'] = 'S256'
    if secret:
        spec['secret'] = secret
        spec['clientAuthenticatorType'] = 'client-secret'
    return spec


def applications(cfg):
    for service, browser, origin in [('stack', 'omega-hostui', cfg.hostui),
                                     ('factory', 'omega-factory-ui', cfg.factory)]:
        yield client('omega-' + service, secret=cfg.secrets[service])
        yield client(browser, origin=origin)


def brokers(cfg):
    for name, label in zip(PROVIDERS, ('Google', 'GitHub', 'LinkedIn')):
        kind = 'linkedin-openid-connect' if name == 'linkedin' else name
        alias = name
        settings = {'syncMode': 'IMPORT', 'defaultScope': 'openid profile email',
                    'useJwksUrl': 'true', 'validateSignature': 'true'}
        if cfg.mode == 'development':
            alias, kind, label = 'test-' + name, 'oidc', label + ' (local test)'
            issuer = cfg.url + '/realms/' + alias
            oidc = issuer + '/protocol/openid-connect/'
            settings.update(clientId='omega-broker', clientSecret=cfg.secrets[name],
                            issuer=issuer, authorizationUrl=oidc + 'auth', tokenUrl=oidc + 'token',
                            userInfoUrl=oidc + 'userinfo', jwksUrl=oidc + 'certs',
                            logoutUrl=oidc + 'logout', prompt='login', pkceEnabled='true',
                            pkceMethod='S256', clientAuthMethod='client_secret_post')
        else:
            credential = cfg.providers[name]
            settings.update(clientId=credential['clientId'], clientSecret=credential['clientSecret'])
            if name == 'github':
                settings['defaultScope'] = 'read:user user:email'
            elif name == 'linkedin':
                settings['jwksUrl'] = 'https://www.linkedin.com/oauth/openid/jwks'
        yield {
            'alias': alias, 'displayName': label, 'providerId': kind, 'enabled': True,
            'trustEmail': False, 'storeToken': False, 'addReadTokenRoleOnCreate': False,
            'linkOnly': False, 'firstBrokerLoginFlowAlias': FIRST,
            'postBrokerLoginFlowAlias': POST, 'config': settings,
        }


def flow(api, alias, steps, *, parent=None):
    """Create managed flows once. Refuse unknown steps rather than trusting a relaxed policy."""
    prefix = 'authentication/flows'
    root = prefix + '/' + quote(alias, safe='') + '/executions'
    exists = (any(r['displayName'] == alias for r in api.get('omega', prefix + '/' + quote(parent, safe='') + '/executions'))
              if parent else any(f['alias'] == alias for f in api.get('omega', prefix)))
    if not exists:
        if parent:
            api.call('POST', 'omega', prefix + '/' + quote(parent, safe='') + '/executions/flow',
                     {'alias': alias, 'type': 'basic-flow', 'provider': 'basic-flow', 'description': alias})
        else:
            api.call('POST', 'omega', prefix, {'alias': alias, 'description': alias,
                                               'providerId': 'basic-flow', 'topLevel': True, 'builtIn': False})
    for provider, requirement in steps:
        rows = api.get('omega', root)
        if not any(r.get('providerId') == provider and r['level'] == 0 for r in rows):
            api.call('POST', 'omega', root + '/execution', {'provider': provider})
            rows = api.get('omega', root)
        row = next(r for r in rows if r.get('providerId') == provider and r['level'] == 0)
        if row['requirement'] != requirement:
            api.call('PUT', 'omega', root, {**row, 'requirement': requirement})
    if parent:
        upper = prefix + '/' + quote(parent, safe='') + '/executions'
        child = next(r for r in api.get('omega', upper) if r['displayName'] == alias)
        if child['requirement'] != 'ALTERNATIVE':
            api.call('PUT', 'omega', upper, {**child, 'requirement': 'ALTERNATIVE'})
    expected = [name for name, _ in steps]
    if alias == BROWSER:
        expected.append('Omega local credentials')
    live = [r.get('providerId') or r['displayName'] for r in api.get('omega', root) if r['level'] == 0]
    if live != expected and not (alias == BROWSER and live == expected[:-1]):
        raise RuntimeError(f'Unexpected authentication steps in {alias}. Review the managed flow.')


def require_fresh_login(api):
    # Keycloak's default permits same-browser local password resets to create a session.
    path = 'authentication/flows/' + quote(RESET, safe='') + '/executions'

    def email_step():
        return next(r for r in api.get('omega', path) if r.get('providerId') == 'reset-credential-email')

    step = email_step()
    key = step.get('authenticationConfig')
    desired = {'force-login': 'true'}
    if not key:
        api.call('POST', 'omega', 'authentication/executions/' + step['id'] + '/config',
                 {'alias': 'Omega force fresh login', 'config': desired})
    else:
        target = 'authentication/config/' + key
        current = api.get('omega', target)
        if current['config'].get('force-login') != 'true':
            api.call('PUT', 'omega', target, {**current, 'config': {**current['config'], **desired}})
    saved = email_step().get('authenticationConfig')
    if not saved or api.get('omega', 'authentication/config/' + saved)['config'].get('force-login') != 'true':
        raise RuntimeError('Password recovery must require a fresh sign-in')


def configure_authentication(api):
    required = 'REQUIRED'
    flow(api, BROWSER, [('auth-cookie', 'ALTERNATIVE'), ('identity-provider-redirector', 'ALTERNATIVE')])
    flow(api, 'Omega local credentials', [('auth-username-password-form', required),
                                           ('auth-otp-form', required)], parent=BROWSER)
    flow(api, FIRST, [('idp-review-profile', required), ('idp-create-user-if-unique', required)])
    flow(api, POST, [('auth-otp-form', required)])
    flow(api, RESET, [('reset-credentials-choose-user', required), ('reset-credential-email', required),
                      ('reset-password', required)])
    require_fresh_login(api)
    path = 'authentication/required-actions/CONFIGURE_TOTP'
    otp = api.get('omega', path)
    if not otp['defaultAction'] or not otp['enabled']:
        api.call('PUT', 'omega', path, {**otp, 'enabled': True, 'defaultAction': True})


def configure_clients(api, cfg):
    clients = list(applications(cfg))
    enabled = os.environ.get('OMEGA_LLM_ROUTER') == '1'
    if enabled:
        secret = private_value('llm-router.secret')
        clients.append(client('omega-llm-router', secret=secret))
        device = client('omega-llm-cli')
        device['attributes']['oauth2.device.authorization.grant.enabled'] = 'true'
        clients.append(device)
    scopes = {'omega-hostui': ('stack', 'omega-stack'),
              'omega-factory-ui': ('factory', 'omega-factory'),
              'omega-llm-cli': ('llm', 'omega-llm-router')}
    roles = {}
    for name in (ROLES if enabled else APPLICATION_ROLES):
        if api.get('omega', 'roles/' + name, optional=True) is None:
            api.call('POST', 'omega', 'roles', {'name': name})
        roles[name] = api.get('omega', 'roles/' + name)
    for spec in clients:
        cid = api.ensure_client('omega', spec)
        if not spec['publicClient']:
            continue
        service, audience = scopes[spec['clientId']]
        prefix = f'clients/{cid}/'
        path = prefix + 'scope-mappings/realm'
        expected = [r for name, r in roles.items() if name.startswith(service + '-')]
        unwanted = [r for r in api.get('omega', path) if r['name'] not in {e['name'] for e in expected}]
        if unwanted:
            api.call('DELETE', 'omega', path, unwanted)
        api.call('POST', 'omega', path, expected)
        path = prefix + 'protocol-mappers/models'
        mapper = {'name': 'omega-api', 'protocol': 'openid-connect', 'protocolMapper': 'oidc-audience-mapper',
                  'config': {'included.client.audience': audience, 'access.token.claim': 'true',
                             'introspection.token.claim': 'true', 'id.token.claim': 'false'}}
        current = next((m for m in api.get('omega', path) if m['name'] == mapper['name']), None)
        if current:
            api.call('PUT', 'omega', path + '/' + current['id'], {**mapper, 'id': current['id']})
        else:
            api.call('POST', 'omega', path, mapper)


def reconcile(cfg):
    providers = list(brokers(cfg))
    names = ['omega']
    if cfg.mode == 'development':
        names.extend(p['alias'] for p in providers)
    api = operator(cfg, names)
    configure_authentication(api)
    configure_clients(api, cfg)
    path = 'identity-provider/instances'
    wanted = {p['alias'] for p in providers}
    if any(p['alias'] not in wanted and p['enabled'] for p in api.get('omega', path)):
        raise RuntimeError('Unexpected enabled identity provider. Check the deployment mode.')
    for provider in providers:
        alias = provider['alias']
        if cfg.mode == 'development':
            api.call('PUT', alias, body=test_realm(alias))
            api.ensure_client(alias, client('omega-broker', secret=provider['config']['clientSecret'],
                                            callback=f'{cfg.issuer}/broker/{alias}/endpoint'))
        target = path + '/' + alias
        if api.get('omega', target, optional=True):
            api.call('PUT', 'omega', target, provider)
        else:
            api.call('POST', 'omega', path, provider)
    api.call('PUT', 'omega', body=issuer_policy(cfg))
    with urlopen(cfg.issuer + '/.well-known/openid-configuration', timeout=10) as response:
        if json.load(response)['issuer'] != cfg.issuer:
            raise RuntimeError('Unexpected issuer')
    print(f'{cfg.issuer} • {cfg.mode} • {len(providers)} brokers • mandatory TOTP')


if __name__ == '__main__':
    reconcile(load())
