#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: check_group_info
short_description: Read SolidPing check groups
version_added: 0.2.0
description:
  - Read one check group (by O(uid) or O(slug)), or every check group of the organization,
    with their derived status.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the check group to read.
    type: str
  slug:
    description:
      - Slug of the check group to read.
    type: str
'''

EXAMPLES = r'''
- name: Read every check group
  fclairamb.solidping.check_group_info:
  register: groups

- name: Print the ones that are down
  ansible.builtin.debug:
    msg: "{{ item.name }}"
  loop: "{{ groups.check_groups }}"
  when: item.status == 'down'
'''

RETURN = r'''
check_groups:
  description:
    - The matching check groups. A single group read by O(uid) or O(slug) gives a one-item list,
      a missing one an empty list.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 0b6f7c1e-2d4a-4c8e-9a51-7f3f2c1d9e00
      slug: acme-api
      name: Acme API
      sortOrder: 1
      checkCount: 3
      status: up
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        uid=dict(type='str'),
        slug=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('uid', 'slug')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        ref = params['uid'] or params['slug']
        if ref:
            group = api.get_or_none(api.org_path('check-groups', ref))
            groups = [group] if group is not None else []
        else:
            groups = api.list(api.org_path('check-groups'))
        module.exit_json(changed=False, check_groups=groups)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
