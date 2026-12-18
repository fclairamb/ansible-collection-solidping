#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: org_default_regions
short_description: Manage the default regions of a SolidPing organization
version_added: 0.2.0
description:
  - Set the regions a check created without regions runs from, in the organization O(org).
    Existing checks keep their regions.
  - Org admins only.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) sets O(regions), V(absent) puts the organization back on the inherited default
        (the server default regions, else every cloud region).
    type: str
    choices: [present, absent]
    default: present
  regions:
    description:
      - Cloud regions, and private locations as V(@slug). An empty list is the same as O(state=absent).
      - Required when O(state=present).
    type: list
    elements: str
'''

EXAMPLES = r'''
- name: Run new checks from Paris and from the office
  fclairamb.solidping.org_default_regions:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    regions:
      - eu-west
      - "@office-paris"

- name: Go back to the server default
  fclairamb.solidping.org_default_regions:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    state: absent
'''

RETURN = r'''
default_regions:
  description:
    - The default regions as the server returns them. In check mode, the predicted ones.
    - C(inherited) is what applies when C(regions) is empty.
  returned: always
  type: dict
  sample:
    regions: [eu-west, "@office-paris"]
    inherited: [eu-west, us-east]
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    same_set,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        regions=dict(type='list', elements='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_if=[('state', 'present', ('regions',))],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        path = api.org_path('regions', 'defaults')
        current = api.request('GET', path)
        regions = [] if params['state'] == 'absent' else params['regions']
        before = current.get('regions') or []
        if same_set(regions, before):
            module.exit_json(changed=False, default_regions=current)

        diff = dict(before=dict(regions=before), after=dict(regions=regions))
        if module.check_mode:
            module.exit_json(changed=True, default_regions=dict(current, regions=regions), diff=diff)
        updated = api.request('PUT', path, dict(regions=regions))
        module.exit_json(changed=True, default_regions=updated, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
