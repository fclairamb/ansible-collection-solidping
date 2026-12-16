#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: report_schedule_info
short_description: Read SolidPing report schedules
version_added: 0.2.0
description:
  - Read one report schedule (by O(uid) or O(name)), or every report schedule of the organization.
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
- name: Read every report schedule
  fclairamb.solidping.report_schedule_info:
  register: schedules

- name: Print their frequency
  ansible.builtin.debug:
    msg: "{{ item.name }}: {{ item.frequency }}"
  loop: "{{ schedules.report_schedules }}"
'''

RETURN = r'''
report_schedules:
  description:
    - The matching schedules, exactly as the server returns them. A single schedule read
      by O(uid) or O(name) gives a one-item list, a missing one an empty list.
      The C(recipients) addresses are personal data.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 3ac5f364-6f1f-4c85-9dd7-1d0fbc8f5f5b
      name: Acme monthly report
      frequency: monthly
      timezone: UTC
      recipients: [alice@acme.com]
      checkUids: []
      checkGroupUids: []
      includeSlos: true
      enabled: true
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
            schedule = api.get_or_none(api.org_path('report-schedules', params['uid']))
            schedules = [schedule] if schedule is not None else []
        else:
            schedules = api.list(api.org_path('report-schedules'))
            if params['name']:
                schedule = find_one(schedules, 'name', params['name'], 'report schedules')
                schedules = [schedule] if schedule is not None else []
        module.exit_json(changed=False, report_schedules=schedules)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
