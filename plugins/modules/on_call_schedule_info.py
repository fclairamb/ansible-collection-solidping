#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: on_call_schedule_info
short_description: Read SolidPing on-call schedules
version_added: 0.2.0
description:
  - Read one on-call schedule (by O(uid) or O(name)), or every on-call schedule of the organization.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the schedule to read.
    type: str
  name:
    description:
      - Name of the schedule to read.
    type: str
'''

EXAMPLES = r'''
- name: Read every on-call schedule
  fclairamb.solidping.on_call_schedule_info:
  register: schedules

- name: Print who is currently on call
  ansible.builtin.debug:
    msg: "{{ item.name }}: {{ item.currentlyOnCall.name }}"
  loop: "{{ schedules.on_call_schedules }}"
'''

RETURN = r'''
on_call_schedules:
  description:
    - The matching schedules. A single schedule read by O(uid) or O(name) gives a one-item list,
      a missing one an empty list.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 67cde8b2-c163-4df6-b913-402c32d1a1cc
      name: Support
      timezone: Europe/Paris
      rotationType: daily
      handoffTime: "09:30"
      startAt: "2026-01-05T08:30:00Z"
      userUids:
        - 56efa334-664b-494a-9c4e-09184d00d9e8
      icalEnabled: false
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    find_one,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        uid=dict(type='str'),
        name=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('uid', 'name')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['uid']:
            schedule = api.get_or_none(api.org_path('on-call-schedules', params['uid']))
            schedules = [schedule] if schedule is not None else []
        elif params['name']:
            found = find_one(api.list(api.org_path('on-call-schedules')), 'name', params['name'], 'schedules')
            if found is None:
                schedules = []
            else:
                schedule = api.get_or_none(api.org_path('on-call-schedules', found['uid']))
                schedules = [schedule] if schedule is not None else []
        else:
            schedules = api.list(api.org_path('on-call-schedules'))
        module.exit_json(changed=False, on_call_schedules=schedules)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
