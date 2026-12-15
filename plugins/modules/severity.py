#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: severity
short_description: Manage a SolidPing severity
version_added: 0.2.0
description:
  - Create, update or delete a severity of the incident lifecycle (V(critical), V(major), V(minor), ...).
  - Incidents are filed with one of the severities of the organization, and the channels listed
    on a severity receive its escalations.
  - The severity is identified by O(uid), O(slug) or O(name). Use O(uid) to rename its slug.
  - Setting O(is_default=true) on one severity demotes the previous default on the server.
    A severity that is the default cannot be deleted - promote another one first.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the severity, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing severity. Takes precedence over O(slug) and O(name) to find it;
        use it together with O(slug) or O(name) to rename.
    type: str
  slug:
    description:
      - URL-friendly identifier, unique in the organization - 3 to 100 lowercase letters,
        digits and hyphens, starting with a letter.
      - Unlike most resources, the server does not derive it from O(name), so it is
        required to create a severity. It can be changed in place.
    type: str
  name:
    description:
      - Display name. Identifies the severity when neither O(uid) nor O(slug) is given,
        so it must be unique. Required to create a severity.
    type: str
  description:
    description:
      - Text describing when to use this severity. An empty string clears it.
    type: str
  channels:
    description:
      - Channel types (V(email), V(webhook), V(slack), ...) notified for this severity,
        validated by the server against the existing org channels.
      - Replaces the list, an empty list clears it. When omitted, the channels of the
        severity are left as they are.
    type: list
    elements: str
  is_default:
    description:
      - Whether incidents default to this severity. Setting it on one severity demotes
        the previous default. When omitted, the current default is left as it is.
    type: bool
'''

EXAMPLES = r'''
- name: A critical severity notifying email and webhook
  fclairamb.solidping.severity:
    slug: critical
    name: Critical
    description: Service down, act now
    channels: [email, webhook]

- name: Make it the default severity
  fclairamb.solidping.severity:
    slug: critical
    name: Critical
    is_default: true

- name: Rename the slug in place
  fclairamb.solidping.severity:
    uid: "{{ severity.uid }}"
    slug: sev-critical

- name: Remove it
  fclairamb.solidping.severity:
    slug: sev-critical
    state: absent
'''

RETURN = r'''
severity:
  description:
    - The severity as the server returns it. In check mode, the predicted severity.
      Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 5e842232-ee3e-49c1-8ce0-4d476d6427e1
    slug: critical
    name: Critical
    description: Service down, act now
    channels: [email, webhook]
    isDefault: true
    createdAt: "2026-12-01T01:00:00Z"
    updatedAt: "2026-12-01T01:00:00Z"
'''

import re

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    diff_of,
    fail_api,
    find_one,
    same_set,
    solidping_argument_spec,
)

SLUG_RE = re.compile(r'^[a-z][a-z0-9-]{2,99}$')


def check_slug(module, slug):
    if slug is not None and not SLUG_RE.match(slug):
        module.fail_json(msg='slug must be 3-100 lowercase letters, digits and hyphens, starting with a letter')


def find_severity(api, params):
    if params['uid']:
        return api.get_or_none(api.org_path('severities', params['uid']))
    if params['slug']:
        return api.get_or_none(api.org_path('severities', params['slug']))
    return find_one(api.list(api.org_path('severities')), 'name', params['name'], 'severities')


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        slug=dict(type='str'),
        name=dict(type='str'),
        description=dict(type='str'),
        channels=dict(type='list', elements='str'),
        is_default=dict(type='bool'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('uid', 'slug', 'name')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    check_slug(module, params['slug'])

    try:
        current = find_severity(api, params)
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no severity with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, severity={})
            if not module.check_mode:
                try:
                    api.delete(api.org_path('severities', current['uid']))
                except SolidPingError as e:
                    if e.status == 409:
                        fail_api(module, SolidPingError(
                            '{0} (promote another severity with is_default=true first)'.format(e),
                            status=e.status, code=e.code))
                    raise
            module.exit_json(changed=True, severity={},
                             diff=dict(before=dict(slug=current.get('slug')), after={}))

        desired = {
            'slug': params['slug'],
            'name': params['name'],
            'description': params['description'],
            'isDefault': params['is_default'],
        }

        if current is None:
            missing = [opt for opt in ('slug', 'name') if params[opt] is None]
            if missing:
                module.fail_json(msg='creating a severity needs: {0}'.format(', '.join(missing)))
            body = dict((k, v) for k, v in desired.items() if v not in (None, ''))
            if params['channels'] is not None:
                body['channels'] = params['channels']
            diff = dict(before={}, after=dict(body, isDefault=body.get('isDefault', False)))
            if module.check_mode:
                module.exit_json(changed=True, severity=body, diff=diff)
            severity = api.request('POST', api.org_path('severities'), body)
            module.exit_json(changed=True, severity=severity, diff=diff)

        changes = changed_fields(current, desired)
        channels = None
        if params['channels'] is not None and not same_set(params['channels'], current.get('channels')):
            channels = params['channels']

        if not changes and channels is None:
            module.exit_json(changed=False, severity=current)

        diff = diff_of(current, dict(changes, channels=channels) if channels is not None else changes)
        if module.check_mode:
            predicted = dict(current, **changes)
            if channels is not None:
                predicted['channels'] = channels
            module.exit_json(changed=True, severity=predicted, diff=diff)

        body = dict(changes)
        if channels is not None:
            body['channels'] = channels
        severity = api.request('PATCH', api.org_path('severities', current['uid']), body)
        module.exit_json(changed=True, severity=severity, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
