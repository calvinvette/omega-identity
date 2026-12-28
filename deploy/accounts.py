"""Local-only UUID grants, recovery and explicit development fixtures."""
import argparse
from uuid import UUID

from .admin import Admin, private_value
from .config import load, PROVIDERS
from .realm import ROLES


def subject_id(value):
    if str(UUID(value)) != value:
        raise ValueError('Expected a canonical Keycloak UUID')
    return value


def roles_for(api, uid):
    rows = api.get('omega', f'users/{subject_id(uid)}/role-mappings/realm/composite')
    return sorted({r['name'] for r in rows}.intersection(ROLES))


def change_roles(api, uid, names, *, revoke=False):
    if not names or not set(names).issubset(ROLES):
        raise ValueError('Unknown or empty role list')
    user = 'users/' + subject_id(uid)
    roles = [api.get('omega', 'roles/' + name) for name in sorted(set(names))]
    api.call('DELETE' if revoke else 'POST', 'omega', user + '/role-mappings/realm', roles)
    # Invalidate existing browser and refresh sessions before reporting success.
    api.call('POST', 'omega', user + '/logout')
    current = roles_for(api, uid)
    if revoke and set(names).intersection(current):
        raise RuntimeError('Role still inherited. Check group or composite membership.')
    return current


def recover_otp(api, uid):
    user = 'users/' + subject_id(uid)
    current = api.get('omega', user)
    actions = sorted(set(current.get('requiredActions', []) + ['CONFIGURE_TOTP']))
    api.call('PUT', 'omega', user, {'requiredActions': actions})
    api.call('POST', 'omega', user + '/logout')
    for item in api.get('omega', user + '/credentials'):
        if item['type'] == 'otp':
            api.call('DELETE', 'omega', user + '/credentials/' + item['id'])


def development_user(api, cfg, realm, name, email, password):
    if cfg.mode != 'development' or realm not in ['omega', *('test-' + p for p in PROVIDERS)]:
        raise ValueError('Development fixtures are disabled')
    api.call('POST', realm, 'users', {
        'enabled': True, 'username': name, 'firstName': 'Omega', 'lastName': 'Developer',
        'email': email, 'emailVerified': realm != 'omega',
        'requiredActions': ['VERIFY_EMAIL', 'CONFIGURE_TOTP'] if realm == 'omega' else [],
        'credentials': [{'type': 'password', 'value': password, 'temporary': False}],
    })
    return subject_id(api.user(realm, name)['id'])


def demo(api, cfg):
    if cfg.mode != 'development':
        raise ValueError('Demo accounts are disabled in production')
    for realm, name in [('omega', 'omega-dev'), *(('test-' + p, 'test-' + p) for p in PROVIDERS)]:
        if api.user(realm, name):
            print(f'{realm} • existing {name} unchanged')
            continue
        uid = development_user(api, cfg, realm, name, name + '@omega.test', private_value(name + '.password'))
        if realm == 'omega':
            change_roles(api, uid, ('stack-operator', 'factory-viewer'))
        print(f'{realm} • {name} • {uid} • private file {name}.password')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('demo')
    users = commands.add_parser('users')
    users.add_argument('--first', type=int, default=0)
    for action in ('grant', 'revoke', 'show', 'recover-otp'):
        cmd = commands.add_parser(action)
        cmd.add_argument('uuid', type=subject_id)
        if action in ('grant', 'revoke'):
            cmd.add_argument('roles', choices=ROLES, nargs='+')
    args = parser.parse_args()
    cfg = load()
    api = Admin()
    if args.action == 'demo':
        demo(api, cfg)
    elif args.action == 'users':
        for u in api.get('omega', f'users?max=100&first={args.first}'):
            print(u['id'], u['username'], 'verified' if u['emailVerified'] else 'pending')
    else:
        if args.action in ('grant', 'revoke'):
            change_roles(api, args.uuid, args.roles, revoke=args.action == 'revoke')
        elif args.action == 'recover-otp':
            recover_otp(api, args.uuid)
        links = api.get('omega', f'users/{args.uuid}/federated-identity')
        print(args.uuid, 'roles', roles_for(api, args.uuid), 'linked', sorted(p['identityProvider'] for p in links))


if __name__ == '__main__':
    main()
