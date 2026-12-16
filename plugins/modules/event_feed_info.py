#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: event_feed_info
short_description: Read the event feeds of a SolidPing organization
version_added: 0.2.0
description:
  - Read one event feed (by O(uid) or O(name)) or all of them, with the scope choices of the
    organization.
  - There is no read-by-uid endpoint, so O(uid) and O(name) are both resolved through the list of
    feeds.
  - The secret and URL of a feed are never returned by the API. They are only shown once, at
    creation or rotation (see M(fclairamb.solidping.event_feed)).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the feed to read. Mutually exclusive with O(name).
    type: str
  name:
    description:
      - Name of the feed to read. Mutually exclusive with O(uid).
    type: str
'''

EXAMPLES = r'''
- name: Read all the event feeds of the organization
  fclairamb.solidping.event_feed_info:
  register: feeds

- name: Read one feed by name
  fclairamb.solidping.event_feed_info:
    name: Acme ops feed
  register: feeds

- name: Read one feed by uid
  fclairamb.solidping.event_feed_info:
    uid: 1fb0b047-a993-46d6-a334-96493c121915
  register: feeds
'''

RETURN = r'''
event_feeds:
  description:
    - The feeds matching the lookup. Without O(uid) or O(name), all of them.
    - Each feed carries the C(maxFeeds), C(scopeChoices) and C(defaultScope) of the organization
      on its first item, and never carries a secret.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 1fb0b047-a993-46d6-a334-96493c121915
      name: Acme ops feed
      eventTypes:
        - incident.*
        - status_update.*
      createdAt: "2026-12-15T23:53:14.168613Z"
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
        answer = api.request('GET', api.org_path('event-feeds')) or {}
        feeds = answer.get('data') or []
        ref = params['uid'] or params['name']
        if ref:
            feed = find_one(feeds, 'uid', params['uid'], 'event feeds') if params['uid'] \
                else find_one(feeds, 'name', params['name'], 'event feeds')
            feeds = [feed] if feed is not None else []
        for feed in feeds:
            feed['maxFeeds'] = answer.get('maxFeeds')
            feed['scopeChoices'] = answer.get('scopeChoices')
            feed['defaultScope'] = answer.get('defaultScope')
        module.exit_json(changed=False, event_feeds=feeds)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
