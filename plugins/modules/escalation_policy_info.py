#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: escalation_policy_info
short_description: Read SolidPing escalation policies
version_added: 0.2.0
description:
  - Read one escalation policy (by O(uid) or O(name)), or every policy of the organization.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the policy to read. Returns its full detail, with the C(steps).
    type: str
  name:
    description:
      - Name of the policy to read.
    type: str
'''

EXAMPLES = r'''
- name: Read every escalation policy
  fclairamb.solidping.escalation_policy_info:
  register: policies

- name: Print their step counts
  ansible.builtin.debug:
    msg: "{{ item.name }}: {{ item.stepCount }} steps"
  loop: "{{ policies.escalation_policies }}"
'''

RETURN = r'''
escalation_policies:
  description:
    - The matching policies, each with its C(name), C(description), C(repeatMax),
      C(repeatAfterSeconds) and C(stepCount). A single policy read by O(uid) also carries
      its C(steps); a missing one an empty list.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 5e842232-ee3e-49c1-8ce0-4d476d6427e1
      name: Default escalation
      repeatMax: 1
      repeatAfterSeconds: 300
      stepCount: 2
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
            policy = api.get_or_none(api.org_path('escalation-policies', params['uid']))
            policies = [policy] if policy is not None else []
        elif params['name']:
            policy = find_one(api.list(api.org_path('escalation-policies')), 'name', params['name'],
                              'escalation policies')
            policies = [policy] if policy is not None else []
        else:
            policies = api.list(api.org_path('escalation-policies'))
        module.exit_json(changed=False, escalation_policies=policies)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
