#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: org_parameter
short_description: Manage an organization parameter of SolidPing
version_added: 0.2.0
description:
  - Create, update or delete an organization parameter, the C(${param:KEY}) values a configuration
    as code can reference in its checks.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the parameter, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  key:
    description:
      - Name of the parameter, 64 characters maximum, lowercase, starting with a letter
        (letters, digits, underscores, dots and hyphens after it).
      - The C(sp.) prefix is reserved for the platform and refused.
      - Renaming a parameter is not possible, a task that changes O(key) creates a new parameter;
        remove the old one with an explicit C(state=absent) task.
    type: str
    required: true
  value:
    description:
      - Content of the parameter (8192 bytes maximum).
      - Required to create a parameter. On an update, it is sent only when O(value_update=always)
        or when O(secret=false) and the value differs from the server one.
    type: str
  secret:
    description:
      - Whether the value is a secret. Secrets are write-only, the server never returns them.
      - When creating, an omitted O(secret) defaults to V(true). When updating, an omitted O(secret)
        keeps the current flag of the parameter (the module always sends the effective flag, as the
        server itself would turn the parameter into a secret one).
    type: bool
  value_update:
    description:
      - V(on_create) sends O(value) only when the parameter is created (mirrors the C(password_update)
        option of M(fclairamb.solidping.status_page)). V(always) sends it on every run, which then always
        reports a change (rotation) and warns that C(${param:KEY}) consumers re-read it.
    type: str
    choices: [on_create, always]
    default: on_create
notes:
  - Deleting (or rotating) a parameter referenced as C(${param:KEY}) makes every referencing check
    fail with C(unresolved secret reference) on its next run, hence the module warning.
  - The server answers C(404) with an empty value when O(secret) turns from V(true) to V(false)
    without O(value), so changing O(secret) always requires O(value).
'''

EXAMPLES = r'''
- name: A secret parameter
  fclairamb.solidping.org_parameter:
    key: acme_api_token
    value: "{{ acme_api_token }}"
  no_log: true

- name: Rotate it on every run
  fclairamb.solidping.org_parameter:
    key: acme_api_token
    value: "{{ acme_api_token }}"
    value_update: always
  no_log: true

- name: A plain parameter
  fclairamb.solidping.org_parameter:
    key: acme_api_url
    value: https://api.acme.com
    secret: false

- name: Remove it
  fclairamb.solidping.org_parameter:
    key: acme_api_url
    state: absent
'''

RETURN = r'''
parameter:
  description:
    - The parameter as the server returns it. In check mode, the predicted parameter.
    - The C(value) key is absent for a secret parameter, the server never returns it.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    key: acme_api_url
    value: https://api.acme.com
    secret: false
    updatedAt: "2026-11-05T10:00:00.000000Z"
'''

import re

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    diff_of,
    fail_api,
    mask_secrets,
    same_value,
    solidping_argument_spec,
)

KEY_RE = re.compile(r'^[a-z][a-z0-9_.-]{0,63}$')
MAX_VALUE_BYTES = 8192


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        key=dict(type='str', required=True, no_log=True),
        value=dict(type='str', no_log=True),
        secret=dict(type='bool'),
        value_update=dict(type='str', default='on_create', choices=['on_create', 'always'], no_log=False),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)
    key = params['key']

    try:
        if not KEY_RE.match(key):
            module.fail_json(msg='the parameter key must match ^[a-z][a-z0-9_.-]{{0,63}}$ (lowercase, '
                                 'starting with a letter, 64 characters maximum), got `{0}`'.format(key))
        if key.startswith('sp.'):
            module.fail_json(msg='the `sp.` prefix is reserved for the SolidPing platform configuration, '
                                 'pick another key for `{0}`'.format(key))
        if params['value'] is not None and len(params['value'].encode('utf-8')) > MAX_VALUE_BYTES:
            module.fail_json(msg='the value of `{0}` is larger than {1} bytes'.format(key, MAX_VALUE_BYTES))

        path = api.org_path('parameters', key)
        current = api.get_or_none(path)

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, parameter={})
            if not module.check_mode:
                api.delete(path)
            module.warn('the parameter `{0}` was deleted: the checks referencing ${{param:{key0}}} will fail '
                        'with `unresolved secret reference` on their next run'.format(key, key0=key))
            module.exit_json(changed=True, parameter={},
                             diff=dict(before=mask_secrets(current, ['value']), after={}))

        # Build the changes (API keys) from the task. An omitted `secret` keeps the current
        # flag on an update and defaults to `true` on a create (the server would otherwise
        # turn a plain parameter into a secret one when the flag is absent from the PUT).
        changes = {}
        rotate = False
        if current is None:
            if params['value'] is None:
                module.fail_json(msg='creating the parameter `{0}` needs: value'.format(key))
            effective_secret = params['secret'] if params['secret'] is not None else True
            changes = {'value': params['value'], 'secret': effective_secret}
        else:
            effective_secret = params['secret'] if params['secret'] is not None else current.get('secret')
            if effective_secret != current.get('secret'):
                changes['secret'] = effective_secret
            if current.get('secret'):
                # The value is write-only: sent again only on an explicit rotation.
                if params['value'] is not None and params['value_update'] == 'always':
                    changes['value'] = params['value']
                    rotate = True
            elif params['value'] is not None and not same_value(params['value'], current.get('value')):
                changes['value'] = params['value']
            if 'secret' in changes and 'value' not in changes:
                if params['value'] is None:
                    module.fail_json(msg='changing the `secret` flag of `{0}` needs `value`: the server '
                                         'cannot keep the current one'.format(key))
                changes['value'] = params['value']

        if not changes:
            module.exit_json(changed=False, parameter=current)

        body = dict(changes)
        if current is not None:
            # Always send the effective secret: an absent flag would make the server
            # turn the parameter into a secret one.
            body['secret'] = effective_secret
        diff = diff_of(current or {}, changes, ['value'])
        if module.check_mode:
            predicted = dict(current or {})
            predicted['key'] = key
            predicted.update(changes)
            module.exit_json(changed=True, parameter=mask_secrets(predicted, ['value']), diff=diff)
        updated = api.request('PUT', path, body)
        if rotate:
            module.warn('the secret of `{0}` was rotated: the checks referencing ${{param:{key0}}} re-read it '
                        'on their next run'.format(key, key0=key))
        module.exit_json(changed=True, parameter=updated, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
