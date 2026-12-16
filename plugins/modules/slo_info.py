#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: slo_info
short_description: List or look up SolidPing service level objectives
version_added: 0.2.0
description:
  - Read one service level objective (SLO) by O(uid), O(slug) or O(name), or every SLO of the organization.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
options:
  uid:
    description:
      - UID of the SLO to read. Mutually exclusive with O(slug) and O(name).
    type: str
  slug:
    description:
      - Slug of the SLO to read. Mutually exclusive with O(uid) and O(name).
    type: str
  name:
    description:
      - Name of the SLO to read. Mutually exclusive with O(uid) and O(slug).
    type: str
  check_uid:
    description:
      - Only list the SLOs scoped directly to this check (UID or slug).
    type: str
'''

EXAMPLES = r'''
- name: Every SLO of the organization
  fclairamb.solidping.slo_info:
  register: slos

- name: One SLO by slug
  fclairamb.solidping.slo_info:
    slug: production-slo
  register: slo

- name: The SLOs of one check
  fclairamb.solidping.slo_info:
    check_uid: acme.com
  register: check_slos
'''

RETURN = r'''
slos:
  description:
    - The SLOs as the server returns them (a one-item list for a single lookup, empty when not found).
  returned: always
  type: list
  sample:
    - uid: 67cde8b2-c163-4df6-b913-402c32d1a1cc
      name: Production SLO
      slug: production-slo
      checkUid: e90bd341-1c7a-4f7d-90c2-c6e20b3eedfc
      checkName: acme.com
      targetPct: 99.9
      timezone: UTC
      excludeMaintenance: true
      enabled: true
      burning: false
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
        check_uid=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        mutually_exclusive=[('uid', 'slug'), ('uid', 'name'), ('slug', 'name'), ('check_uid', 'uid'),
                            ('check_uid', 'slug'), ('check_uid', 'name')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['uid'] or params['slug']:
            found = api.get_or_none(api.org_path('slos', params['uid'] or params['slug']))
            slos = [found] if found else []
        elif params['name']:
            found = find_one(api.list(api.org_path('slos')), 'name', params['name'], 'SLOs')
            slos = [found] if found else []
        elif params['check_uid'] and not (params['uid'] or params['slug']):
            uid = api.resolve_check_uid(params['check_uid'])
            slos = api.list(api.org_path('slos'), query={'checkUid': uid})
        else:
            slos = api.list(api.org_path('slos'))
        module.exit_json(changed=False, slos=slos)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
