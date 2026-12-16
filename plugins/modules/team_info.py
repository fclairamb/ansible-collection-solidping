#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: team_info
short_description: Read SolidPing teams
version_added: 0.2.0
description:
  - Read one team (by O(uid) or O(slug), including its members and links), or every team of the organization.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the team to read.
    type: str
  slug:
    description:
      - Slug of the team to read.
    type: str
  name:
    description:
      - Name of the team to read. Finds it in the team list, so it also works when the
        slug differs from the name.
    type: str
'''

EXAMPLES = r'''
- name: Read every team
  fclairamb.solidping.team_info:
  register: teams

- name: Print their members
  ansible.builtin.debug:
    msg: "{{ item.name }}: {{ item.members | length }} members"
  loop: "{{ teams.teams }}"
'''

RETURN = r'''
teams:
  description:
    - The matching teams. A single team read by O(uid) or O(slug) gives a one-item list,
      a missing one an empty list.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 8c40f6cb-cf05-4ff2-96b2-4a5c6571ec0c
      slug: on-call
      name: On-call
      members: []
      links: []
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
        slug=dict(type='str'),
        name=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('uid', 'slug', 'name')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        ref = params['uid'] or params['slug']
        if ref:
            team = api.get_or_none(api.org_path('teams', ref))
            teams = [team] if team is not None else []
        elif params['name']:
            team = find_one(api.list(api.org_path('teams')), 'name', params['name'], 'teams')
            teams = [team] if team is not None else []
        else:
            teams = api.list(api.org_path('teams'))
        module.exit_json(changed=False, teams=teams)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
