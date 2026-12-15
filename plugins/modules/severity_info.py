#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: severity_info
short_description: Read SolidPing severities
version_added: 0.2.0
description:
  - Read one severity (by O(uid), O(slug) or O(name)), or every severity of the organization.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the severity to read.
    type: str
  slug:
    description:
      - Slug of the severity to read.
    type: str
  name:
    description:
      - Name of the severity to read.
    type: str
'''

EXAMPLES = r'''
- name: Every severity
  fclairamb.solidping.severity_info:
  register: severities

- name: One severity by slug
  fclairamb.solidping.severity_info:
    slug: critical
  register: severity

- name: Say whether it is the default
  ansible.builtin.debug:
    msg: "{{ severity.severities[0].isDefault }}"
'''

RETURN = r'''
severities:
  description:
    - The matching severities, as the server returns them. Empty when none matches.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 5e842232-ee3e-49c1-8ce0-4d476d6427e1
      slug: critical
      name: Critical
      description: Service down, act now
      channels: [email, webhook]
      isDefault: true
      createdAt: "2026-12-01T01:00:00Z"
      updatedAt: "2026-12-01T01:00:00Z"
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
        name=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('uid', 'slug', 'name')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        severities = []
        if params['uid'] or params['slug']:
            severity = api.get_or_none(api.org_path('severities', params['uid'] or params['slug']))
            if severity is not None:
                severities = [severity]
        else:
            severities = api.list(api.org_path('severities'))
            if params['name']:
                severities = [s for s in severities if s.get('name') == params['name']]
        module.exit_json(changed=False, severities=severities)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
