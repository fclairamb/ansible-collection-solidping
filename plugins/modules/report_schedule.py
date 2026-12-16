#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: report_schedule
short_description: Manage a SolidPing report schedule
version_added: 0.2.0
description:
  - Create, update or delete a recurring availability report, sent by email to a list of
    recipients and covering the checks, check groups (and optionally SLOs) you list.
  - The schedule is identified by O(name), or by O(uid) to rename it.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the schedule, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  name:
    description:
      - Display name. Identifies the schedule unless O(uid) is set, so it must be unique.
      - Required to create a schedule.
    type: str
  uid:
    description:
      - UID of an existing schedule. Takes precedence over O(name) to find the schedule.
    type: str
  frequency:
    description:
      - How often the report is sent. Defaults to V(monthly).
    type: str
    choices: [weekly, monthly]
  timezone:
    description:
      - IANA timezone the schedule runs in, for example V(Europe/Paris). Defaults to V(UTC).
    type: str
  recipients:
    description:
      - Email addresses the report is sent to (at most 50).
      - Setting it — even to an empty list — reconciles the list exactly; an empty list
        removes every recipient. When omitted, the recipients of the schedule are left as they are.
      - The addresses are personal data, so they are never shown in the diff nor in the result.
    type: list
    elements: str
  check_uids:
    description:
      - UIDs or slugs of the checks covered by the report.
      - Setting it — even to an empty list — reconciles the list exactly; an empty list
        removes them all. When omitted, the checks of the schedule are left as they are.
    type: list
    elements: str
  check_group_uids:
    description:
      - UIDs or slugs of the check groups covered by the report.
      - Setting it — even to an empty list — reconciles the list exactly; an empty list
        removes them all. When omitted, the check groups of the schedule are left as they are.
      - When both O(check_uids) and O(check_group_uids) are empty, the report covers the whole organization.
    type: list
    elements: str
  include_slos:
    description:
      - Include the SLOs of the covered checks and groups in the report. Defaults to V(true).
    type: bool
  enabled:
    description:
      - Whether the report is sent. Defaults to V(true).
    type: bool
'''

EXAMPLES = r'''
- name: A monthly report for the checks of a group
  fclairamb.solidping.report_schedule:
    name: Acme monthly report
    frequency: monthly
    timezone: Europe/Paris
    recipients:
      - alice@acme.com
      - bob@acme.com
    check_group_uids:
      - production

- name: An organization-wide weekly report
  fclairamb.solidping.report_schedule:
    name: Acme weekly digest
    frequency: weekly
    recipients:
      - alice@acme.com
  no_log: true

- name: Remove an old report
  fclairamb.solidping.report_schedule:
    name: Acme weekly digest
    state: absent
'''

RETURN = r'''
report_schedule:
  description:
    - The schedule as the server returns it. In check mode, the predicted schedule.
      The C(recipients) addresses are masked.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 3ac5f364-6f1f-4c85-9dd7-1d0fbc8f5f5b
    name: Acme monthly report
    frequency: monthly
    timezone: Europe/Paris
    recipients: "********"
    checkUids: []
    checkGroupUids: [e90bd341-1c7a-4f7d-90c2-c6e20b3eedfc]
    includeSlos: true
    enabled: true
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
    mask_secrets,
    same_set,
    solidping_argument_spec,
)

EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+$')
MAX_RECIPIENTS = 50

SCALARS = (
    ('name', 'name'),
    ('frequency', 'frequency'),
    ('timezone', 'timezone'),
    ('include_slos', 'includeSlos'),
    ('enabled', 'enabled'),
)

SECRET_KEYS = ['recipients']


def find_schedule(api, params):
    if params['uid']:
        return api.get_or_none(api.org_path('report-schedules', params['uid']))
    return find_one(api.list(api.org_path('report-schedules')), 'name', params['name'], 'report schedules')


def validate_recipients(module):
    recipients = module.params['recipients']
    if recipients is None:
        return
    if len(recipients) > MAX_RECIPIENTS:
        module.fail_json(msg='at most {0} recipients are allowed, got {1}'.format(MAX_RECIPIENTS, len(recipients)))
    bad = [r for r in recipients if not EMAIL_RE.match(r)]
    if bad:
        module.fail_json(msg='not valid email addresses: {0}'.format(', '.join(bad)))


def resolve_scope(api, params):
    """Resolved desired scope lists, or None when the option is omitted (unmanaged)."""
    checks = groups = None
    if params['check_uids'] is not None:
        checks = [api.resolve_check_uid(ref) for ref in params['check_uids']]
    if params['check_group_uids'] is not None:
        groups = [api.resolve_check_group_uid(ref) for ref in params['check_group_uids']]
    return checks, groups


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        name=dict(type='str'),
        uid=dict(type='str'),
        frequency=dict(type='str', choices=['weekly', 'monthly']),
        timezone=dict(type='str'),
        recipients=dict(type='list', elements='str', no_log=True),
        check_uids=dict(type='list', elements='str'),
        check_group_uids=dict(type='list', elements='str'),
        include_slos=dict(type='bool'),
        enabled=dict(type='bool'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('name', 'uid')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        current = find_schedule(api, params)
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no report schedule with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, report_schedule={})
            if not module.check_mode:
                api.delete(api.org_path('report-schedules', current['uid']))
            module.exit_json(changed=True, report_schedule={},
                             diff=dict(before=dict(name=current.get('name')), after={}))

        validate_recipients(module)
        checks, groups = resolve_scope(api, params)
        desired = dict((api_key, params[opt]) for opt, api_key in SCALARS)
        scope = [('recipients', params['recipients']), ('checkUids', checks), ('checkGroupUids', groups)]

        if current is None:
            if params['name'] is None:
                module.fail_json(msg='creating a report schedule needs: name')
            body = dict((k, v) for k, v in desired.items() if v is not None)
            for api_key, value in scope:
                if value is not None:
                    body[api_key] = value
            after = dict(body)
            diff = dict(before={}, after=mask_secrets(after, SECRET_KEYS))
            if module.check_mode:
                module.exit_json(changed=True, report_schedule=mask_secrets(after, SECRET_KEYS), diff=diff)
            schedule = api.request('POST', api.org_path('report-schedules'), body)
            module.exit_json(changed=True, report_schedule=mask_secrets(schedule, SECRET_KEYS), diff=diff)

        changes = changed_fields(current, desired)
        for api_key, value in scope:
            if value is not None and not same_set(value, current.get(api_key)):
                changes[api_key] = value

        if not changes:
            module.exit_json(changed=False, report_schedule=mask_secrets(current, SECRET_KEYS))

        diff = diff_of(current, changes, secret_keys=SECRET_KEYS)
        if module.check_mode:
            module.exit_json(changed=True,
                             report_schedule=mask_secrets(dict(current, **changes), SECRET_KEYS), diff=diff)
        schedule = api.request('PATCH', api.org_path('report-schedules', current['uid']), changes)
        module.exit_json(changed=True, report_schedule=mask_secrets(schedule, SECRET_KEYS), diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
