#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: status_update_info
short_description: Read SolidPing status updates
version_added: 0.2.0
description:
  - Read one status update (by O(uid)), or the status updates of the organization, filtered by
    status page, section, check or incident.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the status update to read.
    type: str
  status_page:
    description:
      - Only the updates posted on this status page (UID or slug). A missing page yields an
        empty list.
    type: str
  section:
    description:
      - Only the updates scoped to this section UID.
    type: str
  check:
    description:
      - Only the updates scoped to this check UID.
    type: str
  incident:
    description:
      - Only the updates threaded under this incident UID.
    type: str
  limit:
    description:
      - Maximum number of results (1 to 200).
    type: int
  offset:
    description:
      - Result offset, for pagination.
    type: int
'''

EXAMPLES = r'''
- name: Read every update of a page
  fclairamb.solidping.status_update_info:
    status_page: acme
  register: updates

- name: Print their titles
  ansible.builtin.debug:
    msg: "{{ item.title }} ({{ item.kind }})"
  loop: "{{ updates.status_updates }}"
'''

RETURN = r'''
status_updates:
  description:
    - The matching status updates. A single update read by O(uid) gives a one-item list, a
      missing one an empty list.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: efd6e2aa-9715-4088-927c-994f16c9dcaf
      statusPageUid: 411fafe5-b3c6-4ab7-a1a7-06b9d3cc1dfa
      title: Database incident
      kind: investigating
      publishedAt: "2026-12-15T23:52:59.235218Z"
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
        status_page=dict(type='str'),
        section=dict(type='str'),
        check=dict(type='str'),
        incident=dict(type='str'),
        limit=dict(type='int'),
        offset=dict(type='int'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('uid', 'status_page')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['uid']:
            update = api.get_or_none(api.org_path('status-updates', params['uid']))
            updates = [update] if update is not None else []
        else:
            query = {}
            if params['status_page'] is not None:
                page = api.get_or_none(api.org_path('status-pages', params['status_page']))
                if page is None:
                    module.exit_json(changed=False, status_updates=[])
                query['statusPage'] = page['uid']
            for opt, key in (('section', 'section'), ('check', 'check'), ('incident', 'incident')):
                if params[opt] is not None:
                    query[key] = params[opt]
            if params['limit'] is not None:
                query['limit'] = params['limit']
            if params['offset'] is not None:
                query['offset'] = params['offset']
            updates = api.list(api.org_path('status-updates'), query=query or None)
        module.exit_json(changed=False, status_updates=updates)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
