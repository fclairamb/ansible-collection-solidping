#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: on_call_schedule_override
short_description: Manage a SolidPing on-call schedule override
version_added: 0.2.0
description:
  - Create or delete an override of an on-call schedule, so one user takes the page for a fixed window,
    whatever the rotation says.
  - The API has no update endpoint. Changing any attribute replaces the override (it gets a new uid).
  - The override is identified by O(schedule), O(user_uid), O(start_at) and O(end_at), or by O(uid).
  - Timestamps are compared as instants, so V(2030-02-01T09:00:00+01:00) matches the V(2030-02-01T08:00:00Z)
    the server returns.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates the override (or replaces it when O(reason) differs), V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  schedule:
    description:
      - The on-call schedule to override, by uid or name. Required.
    type: str
    required: true
  uid:
    description:
      - UID of an existing override. Takes precedence over the composite key
        (O(user_uid), O(start_at), O(end_at)) to find the override.
    type: str
  user_uid:
    description:
      - The user who takes over, by uid, email or name. Must be an active member of the organization.
        Required unless O(state=absent) with O(uid).
    type: str
  start_at:
    description:
      - Start of the override, as an RFC 3339 timestamp (V(2030-02-01T09:00:00+01:00)).
        Required unless O(state=absent) with O(uid).
    type: str
  end_at:
    description:
      - End of the override, as an RFC 3339 timestamp. Must be strictly after O(start_at).
        Required unless O(state=absent) with O(uid).
    type: str
  reason:
    description:
      - Why the rotation is overridden. Changing it replaces the override (a new uid is minted).
        Omitted, it stays as it is on an existing override.
    type: str
'''

EXAMPLES = r'''
- name: Alice covers the Saturday night rotation
  fclairamb.solidping.on_call_schedule_override:
    schedule: weekend
    user_uid: alice@acme.com
    start_at: "2030-02-01T22:00:00+01:00"
    end_at: "2030-02-02T08:00:00+01:00"
    reason: "Bob is away"

- name: Cancel it
  fclairamb.solidping.on_call_schedule_override:
    schedule: weekend
    user_uid: alice@acme.com
    start_at: "2030-02-01T22:00:00+01:00"
    end_at: "2030-02-02T08:00:00+01:00"
    state: absent
'''

RETURN = r'''
on_call_schedule_override:
  description:
    - The override as the server returns it (PascalCase keys, e.g. C(UID), C(StartAt)).
      In check mode, the predicted override. Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    UID: 33ea5577-d938-4834-8efe-30626ff24d74
    ScheduleUID: 78a50204-8a65-4e01-a6c4-97e8684e41fb
    UserUID: 00000000-0000-0000-0000-000000000002
    StartAt: "2030-02-01T08:00:00Z"
    EndAt: "2030-02-01T17:00:00Z"
    Reason: deploy
    CreatedByUID: 00000000-0000-0000-0000-000000000002
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    empty_to_none,
    fail_api,
    find_one,
    parse_timestamp,
    resolve_user_uid,
    same_timestamp,
    same_value,
    solidping_argument_spec,
)


def resolve_schedule_uid(api, ref):
    """Uid of an on-call schedule given by uid or name."""
    schedule = api.get_or_none(api.org_path('on-call-schedules', ref))
    if schedule is not None and schedule.get('uid'):
        return schedule['uid']
    schedule = find_one(api.list(api.org_path('on-call-schedules')), 'name', ref, 'on-call schedules')
    if schedule is None:
        raise SolidPingError('no on-call schedule with the uid or name `{0}`'.format(ref), status=404)
    return schedule['uid']


def find_override(api, schedule_uid, params, user_uid):
    """The matching override of a schedule (None when there is none)."""
    overrides = api.list(api.org_path('on-call-schedules', schedule_uid, 'overrides'))
    if params['uid']:
        for override in overrides:
            if (override.get('UID') or '').lower() == params['uid'].lower():
                return override
        return None
    for override in overrides:
        if ((override.get('UserUID') or '').lower() == (user_uid or '').lower()
                and same_timestamp(params['start_at'], override.get('StartAt'))
                and same_timestamp(params['end_at'], override.get('EndAt'))):
            return override
    return None


def check_window(module):
    """Fail early when the window is missing a bound or is not strictly increasing."""
    start = parse_timestamp(module.params['start_at'])
    end = parse_timestamp(module.params['end_at'])
    if module.params['state'] == 'present':
        missing = [opt for opt in ('user_uid', 'start_at', 'end_at') if module.params[opt] is None]
        if missing:
            module.fail_json(msg='managing an override needs: {0}'.format(', '.join(missing)))
    if module.params['start_at'] is not None and start is None:
        module.fail_json(msg='start_at is not an RFC 3339 timestamp')
    if module.params['end_at'] is not None and end is None:
        module.fail_json(msg='end_at is not an RFC 3339 timestamp')
    if start is not None and end is not None and not end > start:
        module.fail_json(msg='end_at must be strictly after start_at')


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        schedule=dict(type='str', required=True),
        uid=dict(type='str'),
        user_uid=dict(type='str'),
        start_at=dict(type='str'),
        end_at=dict(type='str'),
        reason=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    check_window(module)

    try:
        schedule_uid = resolve_schedule_uid(api, params['schedule'])
        user_uid = None
        if params['user_uid'] is not None:
            user_uid = resolve_user_uid(api, params['user_uid'])

        if params['state'] == 'absent':
            current = find_override(api, schedule_uid, params, user_uid)
            if current is None:
                module.exit_json(changed=False, on_call_schedule_override={})
            if not module.check_mode:
                api.delete(api.org_path('on-call-schedules', schedule_uid, 'overrides', current['UID']))
            module.exit_json(changed=True, on_call_schedule_override={},
                             diff=dict(before=dict(UID=current.get('UID')), after={}))

        current = find_override(api, schedule_uid, params, user_uid)
        body = {
            'userUid': user_uid,
            'startAt': params['start_at'],
            'endAt': params['end_at'],
            'reason': empty_to_none(params['reason']),
        }
        # keep body as the API payload; diff uses PascalCase keys to match `before`
        predicted = {
            'UID': None,
            'ScheduleUID': schedule_uid,
            'UserUID': user_uid,
            'StartAt': params['start_at'],
            'EndAt': params['end_at'],
            'Reason': empty_to_none(params['reason']),
        }

        reason_managed = params['reason'] is not None
        if current is not None and (not reason_managed or same_value(params['reason'], current.get('Reason'))):
            module.exit_json(changed=False, on_call_schedule_override=current)

        if current is None:
            diff = dict(before={}, after={'Reason': body['reason']})
            if module.check_mode:
                module.exit_json(changed=True, on_call_schedule_override=predicted, diff=diff)
            override = api.request(
                'POST', api.org_path('on-call-schedules', schedule_uid, 'overrides'), body)
            module.exit_json(changed=True, on_call_schedule_override=override, diff=diff)

        # No PATCH: any change (here, the reason) replaces the override.
        diff = dict(before={k: current.get(k) for k in ('Reason',)}, after={'Reason': body['reason']})
        if module.check_mode:
            predicted['UID'] = None
            module.exit_json(changed=True, on_call_schedule_override=predicted, diff=diff)
        api.delete(api.org_path('on-call-schedules', schedule_uid, 'overrides', current['UID']))
        override = api.request(
            'POST', api.org_path('on-call-schedules', schedule_uid, 'overrides'), body)
        module.exit_json(changed=True, on_call_schedule_override=override, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
