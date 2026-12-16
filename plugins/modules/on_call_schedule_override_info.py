#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: on_call_schedule_override_info
short_description: List the overrides of a SolidPing on-call schedule
version_added: 0.2.0
description:
  - List the overrides of an on-call schedule, or fetch one by uid.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  schedule:
    description:
      - The on-call schedule to read, by uid or name. Required.
    type: str
    required: true
  uid:
    description:
      - UID of a single override. When given, C(on_call_schedule_overrides) holds at most one item;
        it is empty when there is no override with this uid.
    type: str
'''

EXAMPLES = r'''
- name: List the overrides of a schedule
  fclairamb.solidping.on_call_schedule_override_info:
    schedule: weekend
  register: overrides

- name: One override by uid
  fclairamb.solidping.on_call_schedule_override_info:
    schedule: weekend
    uid: 33ea5577-d938-4834-8efe-30626ff24d74
  register: one
'''

RETURN = r'''
on_call_schedule_overrides:
  description:
    - The overrides of the schedule, as the server returns them (PascalCase keys, e.g. C(UID), C(StartAt)).
      A single item when O(uid) is set and matches, an empty list when O(uid) matches nothing.
  returned: always
  type: list
  elements: dict
  sample:
    - UID: 33ea5577-d938-4834-8efe-30626ff24d74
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
    fail_api,
    find_one,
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


def main():
    argument_spec = dict(
        schedule=dict(type='str', required=True),
        uid=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )
    api = SolidPingAPI(module)

    try:
        schedule_uid = resolve_schedule_uid(api, module.params['schedule'])
        overrides = api.list(api.org_path('on-call-schedules', schedule_uid, 'overrides'))
        if module.params['uid']:
            uid = module.params['uid'].lower()
            overrides = [o for o in overrides if (o.get('UID') or '').lower() == uid]
        module.exit_json(changed=False, on_call_schedule_overrides=overrides)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
