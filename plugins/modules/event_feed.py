#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: event_feed
short_description: Manage a SolidPing event feed
version_added: 0.2.0
description:
  - Create, update or delete a private event feed (an Atom feed of the events of a SolidPing
    organization, consumed by an external system).
  - The feed is identified by O(name), or by O(uid) (there is no read-by-uid endpoint, so the uid
    is resolved through the list of feeds).
  - The feed URL embeds a secret shown **once**, at creation or rotation. It is never read back
    from the server (which only stores its SHA-256), so the C(secret) and C(url) keys of
    RV(event_feed) are empty on every other run; capture the create/rotate output into a
    secret store, and run the task with C(no_log=true) so the secret does not land in the logs.
  - Rotating revokes the previous URL (it answers HTTP 410 from then on) and issues a new one.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the feed, V(absent) revokes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing feed. Takes precedence over O(name) to find the feed.
    type: str
  name:
    description:
      - Display name of the feed, 1 to 100 characters. Required to create a feed.
      - The name and the event types are immutable (the API has no update endpoint), so changing
        either one revokes the feed and creates a new one, with a new secret and URL.
    type: str
  event_types:
    description:
      - Event types the feed carries, among V(incident.*), V(check.created), V(check.updated),
        V(check.deleted), V(status_update.*) and V(maintenance_window.*). Any other value is
        refused by the server.
      - Omitted at creation, the server uses its default scope (V(incident.*) and the three
        check events). On an existing feed, omitted leaves the current types untouched.
      - Only the types set in the task are compared with the server.
    type: list
    elements: str
  rotate_secret:
    description:
      - Set to V(true) to revoke the current secret and mint a new one on that run.
      - This is non-idempotent by design, like a credentials-rotation task; every run with
        with V(true) rotates and reports a change. Set it back to V(false) after the rotation.
      - The task should run with C(no_log=true) and capture the new C(url) of RV(event_feed).
    type: bool
    default: false
'''

EXAMPLES = r'''
- name: Create a feed carrying incidents and status updates
  fclairamb.solidping.event_feed:
    name: Acme ops feed
    event_types: [incident.*, status_update.*]
  register: feed
  no_log: true

- name: Store the URL shown once at creation
  ansible.builtin.set_fact:
    feed_url: "{{ feed.event_feed.url }}"

- name: Rotate the secret of a feed (non-idempotent, runs once)
  fclairamb.solidping.event_feed:
    uid: "{{ feed.event_feed.uid }}"
    name: Acme ops feed
    rotate_secret: true
  no_log: true

- name: Revoke a feed (its URL answers 410 from then on)
  fclairamb.solidping.event_feed:
    name: Acme ops feed
    state: absent
'''

RETURN = r'''
event_feed:
  description:
    - The feed as the server returns it, without its computed fields.
    - The C(secret), C(url) and C(path) keys are only set when the server returns them, that is
      at creation and on rotation; they are C(null) otherwise. In check mode they are C(null) too,
      since nothing is rotated.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 1fb0b047-a993-46d6-a334-96493c121915
    name: Acme ops feed
    eventTypes:
      - incident.*
      - status_update.*
    createdAt: "2026-12-15T23:53:14.168613Z"
    secret: spf_NvNa2gAkuwX2gW4jlFJ9wpml_YsSv-BkyWN8vlOKvhY
    path: /api/v1/org-feeds/spf_NvNa2gAkuwX2gW4jlFJ9wpml_YsSv-BkyWN8vlOKvhY/feed.xml
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    diff_of,
    fail_api,
    find_one,
    same_set,
    same_value,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        name=dict(type='str'),
        event_types=dict(type='list', elements='str'),
        rotate_secret=dict(type='bool', default=False),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('uid', 'name')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        feeds = api.list(api.org_path('event-feeds'))
        current = find_one(feeds, 'uid', params['uid'], 'event feeds') if params['uid'] \
            else find_one(feeds, 'name', params['name'], 'event feeds')

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, event_feed={})
            if not module.check_mode:
                api.delete(api.org_path('event-feeds', current['uid']))
            module.exit_json(changed=True, event_feed={}, diff=dict(before=current, after={}))

        if params['name'] is None:
            module.fail_json(msg='a name is required to manage an existing feed: pass `name` '
                                 '(and `uid` to pick the feed)')

        # Secrets are shown once and never read back: they are never compared.
        if current is None:
            body = {'name': params['name']}
            if params['event_types'] is not None:
                body['eventTypes'] = params['event_types']
            diff = dict(before={}, after=dict(body))
            if module.check_mode:
                module.exit_json(changed=True, event_feed=dict(body, secret=None, url=None, path=None),
                                 diff=diff)
            created = api.request('POST', api.org_path('event-feeds'), body)
            module.exit_json(changed=True, event_feed=created, diff=diff)

        changed = False
        replaces = False
        changes = {}
        if not same_value(params['name'], current.get('name')):
            changes['name'] = params['name']
            replaces = True
        if params['event_types'] is not None and not same_set(params['event_types'],
                                                              current.get('eventTypes')):
            changes['eventTypes'] = params['event_types']
            replaces = True
        if changes:
            changed = True
        if params['rotate_secret']:
            changed = True

        if not changed:
            module.exit_json(changed=False,
                             event_feed=dict(current, secret=None, url=None, path=None))

        if module.check_mode:
            predicted = dict(current, secret=None, url=None, path=None)
            predicted.update(changes)
            module.exit_json(changed=True, event_feed=predicted,
                             diff=diff_of(current, changes))

        if replaces:
            api.delete(api.org_path('event-feeds', current['uid']))
            body = {'name': params['name']}
            if params['event_types'] is not None:
                body['eventTypes'] = params['event_types']
            try:
                created = api.request('POST', api.org_path('event-feeds'), body)
            except SolidPingError as e:
                fail_api(module, e, hint='deleting the old feed succeeded but creating the new one '
                                         'failed: an organization holds at most 10 live event feeds, '
                                         'delete unused ones first' if e.status == 409 else None)
            module.exit_json(changed=True, event_feed=created, diff=diff_of(current, changes))

        if params['rotate_secret']:
            try:
                rotated = api.request('POST', api.org_path('event-feeds', current['uid'], 'rotate'))
            except SolidPingError as e:
                fail_api(module, e, hint='the feed may have been revoked: list the feeds to find '
                                         'its new uid' if e.status == 404 else None)
            module.exit_json(changed=True, event_feed=rotated,
                             diff=diff_of(current, {'secret': rotated.get('secret')},
                                          secret_keys=['secret']))

        # Unreachable: `changed` is true only through `changes` or `rotate_secret`.
        module.exit_json(changed=False, event_feed=current)
    except SolidPingError as e:
        hint = 'an organization holds at most 10 live event feeds: delete unused ones first' \
            if e.status == 409 else None
        fail_api(module, e, hint=hint)


if __name__ == '__main__':
    main()
