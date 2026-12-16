#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: org_parameter_info
short_description: Read the organization parameters of SolidPing
version_added: 0.2.0
description:
  - Read one organization parameter (by O(key)) or all of them. The value of a secret parameter
    is never returned by the server.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  key:
    description:
      - Name of the parameter to read. All the parameters are returned when omitted.
    type: str
'''

EXAMPLES = r'''
- name: Read all the parameters
  fclairamb.solidping.org_parameter_info:
  register: params

- name: Read one parameter
  fclairamb.solidping.org_parameter_info:
    key: acme_api_url
  register: param
'''

RETURN = r'''
parameters:
  description:
    - The parameters, as the server returns them. A secret parameter has no C(value) key.
  returned: always
  type: list
  elements: dict
  sample:
    - key: acme_api_url
      value: https://api.acme.com
      secret: false
      updatedAt: "2026-11-05T10:00:00.000000Z"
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
        key=dict(type='str', no_log=True),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['key']:
            parameter = api.get_or_none(api.org_path('parameters', params['key']))
            parameters = [parameter] if parameter is not None else []
        else:
            parameters = api.list(api.org_path('parameters'))
        module.exit_json(changed=False, parameters=parameters)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
