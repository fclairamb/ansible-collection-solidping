#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: private_region_info
short_description: Read SolidPing private regions
version_added: 0.2.0
description:
  - Read one private region (by O(slug)), or every private region of the organization,
    with the operational fields the server computes (C(region), C(state), C(agentCount),
    C(onlineAgentCount), C(capabilities), C(keyMode)).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  slug:
    description:
      - Slug of the region to read.
    type: str
  name:
    description:
      - Name of the region to read.
    type: str
'''

EXAMPLES = r'''
- name: Every private region
  fclairamb.solidping.private_region_info:
  register: regions

- name: The agents enrolled in each region
  ansible.builtin.debug:
    msg: "{{ regions.private_regions | map(attribute='agentCount') | list }}"

- name: One region
  fclairamb.solidping.private_region_info:
    slug: private-datacenter
  register: region
'''

RETURN = r'''
private_regions:
  description:
    - The matching regions, as the server returns them (raw camelCase).
  returned: always
  type: list
  elements: dict
  sample:
    - slug: private-datacenter
      name: Private datacenter
      emoji: "🏢"
      region: "@private-datacenter"
      state: empty
      agentCount: 0
      onlineAgentCount: 0
      capabilities:
        http: unknown
      keyMode: perAgent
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
        slug=dict(type='str'),
        name=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('slug', 'name')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        # The API has no GET-by-slug: every lookup goes through the list.
        regions = api.list(api.org_path('private-regions'))
        if params['slug']:
            regions = [r for r in regions if r.get('slug') == params['slug']]
        elif params['name']:
            regions = [r for r in regions if r.get('name') == params['name']]
        module.exit_json(changed=False, private_regions=regions)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
