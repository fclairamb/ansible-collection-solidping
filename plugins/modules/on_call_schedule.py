#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: on_call_schedule
short_description: Manage a SolidPing on-call schedule
version_added: 0.2.0
description:
  - "Create, update or delete an on-call schedule: a rotation over an ordered list of users,
    handing off every day or every week."
  - The schedule is identified by O(uid) or O(name).
  - The users come in rotation order and are referenced by uid, email or name.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the schedule, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing schedule. Takes precedence over O(name) to find the schedule.
    type: str
  name:
    description:
      - Name of the schedule. Required to create a schedule (when the schedule is not found by
        O(uid)); finds the schedule when O(uid) is not set.
    type: str
  description:
    description:
      - What the schedule rotates for. An empty string clears it.
    type: str
  timezone:
    description:
      - IANA name of the time zone the handoffs happen in, for example V(Europe/Paris).
      - Required to create a schedule.
    type: str
  rotation_type:
    description:
      - V(daily) or V(weekly) rotation. Required to create a schedule.
      - "It cannot change afterwards (the API cannot switch it in place): changing it deletes the
        schedule and creates it again, with a new O(uid)."
    type: str
    choices: [daily, weekly]
  handoff_time:
    description:
      - "Local time of the handoff, as C(HH:MM) (24h), for example V(09:30). Required to create a schedule."
    type: str
  handoff_weekday:
    description:
      - "Day of the weekly handoff, V(0) is Monday to V(6) is Sunday. Only for O(rotation_type=weekly)."
      - "Once set it cannot be cleared by the API: omitting it keeps the server value."
    type: int
  start_at:
    description:
      - When the rotation starts, as an RFC 3339 timestamp, for example V(2026-01-01T00:00:00Z).
      - Required to create a schedule.
    type: str
  user_uids:
    description:
      - Users on call, in rotation order, referenced by uid, email or name. Every user must be an
        active member of the organization.
      - When omitted, the roster is left as it is; an empty list clears it.
    type: list
    elements: str
  ical_enabled:
    description:
      - Publish the schedule as an iCal feed calendars can subscribe to. Turning it off makes the feed
        URL answer C(410).
      - The URL embeds a secret the server shows once, when the feed is turned on or rotated. The
        module returns it in C(on_call_schedule.icalFeedUrl) on that run only.
      - When omitted, the feed is left as it is.
    type: bool
    version_added: 0.2.0
  ical_rotate:
    description:
      - Give the feed a new URL, which revokes the old one. Rotates on every run where it is V(true),
        so the task then always reports a change. Needs the feed on.
    type: bool
    default: false
    version_added: 0.2.0
'''

EXAMPLES = r'''
- name: A daily on-call rotation
  fclairamb.solidping.on_call_schedule:
    name: Support
    description: First-line support of acme.com
    timezone: Europe/Paris
    rotation_type: daily
    handoff_time: "09:30"
    start_at: "2026-01-05T09:30:00+01:00"
    user_uids:
      - alice@acme.com
      - bob@acme.com

- name: A weekly rotation, handing off on Monday
  fclairamb.solidping.on_call_schedule:
    name: Escalation
    timezone: Europe/Paris
    rotation_type: weekly
    handoff_time: "09:00"
    handoff_weekday: 0
    start_at: "2026-01-05T09:00:00+01:00"
    user_uids:
      - carol@acme.com

- name: Empty the roster
  fclairamb.solidping.on_call_schedule:
    name: Support
    timezone: Europe/Paris
    rotation_type: daily
    handoff_time: "09:30"
    start_at: "2026-01-05T09:30:00+01:00"
    user_uids: []
'''

RETURN = r'''
on_call_schedule:
  description:
    - "The schedule as the server returns it, with its roster (C(userUids)) and who is currently
      on call (C(currentlyOnCall)). In check mode, the predicted schedule."
    - C(icalFeedUrl) is the URL of the iCal feed, only on the run that turns the feed on or rotates it.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 67cde8b2-c163-4df6-b913-402c32d1a1cc
    name: Support
    timezone: Europe/Paris
    rotationType: daily
    handoffTime: "09:30"
    startAt: "2026-01-05T08:30:00Z"
    userUids:
      - 56efa334-664b-494a-9c4e-09184d00d9e8
    icalEnabled: false
    currentlyOnCall:
      uid: 56efa334-664b-494a-9c4e-09184d00d9e8
      name: Alice
'''

import re

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    diff_of,
    fail_api,
    find_one,
    resolve_user_uid,
    same_timestamp,
    same_value,
    solidping_argument_spec,
)

HANDOFF_TIME_RE = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')


def find_schedule(api, params):
    """The schedule given by uid, or by name through the list (the list has no roster)."""
    if params['uid']:
        return api.get_or_none(api.org_path('on-call-schedules', params['uid']))
    found = find_one(api.list(api.org_path('on-call-schedules')), 'name', params['name'], 'schedules')
    if found is None:
        return None
    return api.get_or_none(api.org_path('on-call-schedules', found['uid']))


def desired_roster(api, user_uids):
    """Resolved roster of the task: None (unmanaged) or the ordered uids ([] clears)."""
    if user_uids is None:
        return None
    return [resolve_user_uid(api, ref) for ref in user_uids]


def validate(params, rotation_type):
    """Client-side validations the server also enforces, checked before any write."""
    if params['handoff_time'] and not HANDOFF_TIME_RE.match(params['handoff_time']):
        raise SolidPingError('handoff_time must be a 24h HH:MM time, e.g. 09:30, got `{0}`'.format(
            params['handoff_time']))
    if params['handoff_weekday'] is not None and rotation_type != 'weekly':
        raise SolidPingError('handoff_weekday is only allowed for a weekly rotation')


def create_body(params, roster):
    """The payload of a create (or of a replacement): everything the API needs."""
    body = {
        'name': params['name'],
        'timezone': params['timezone'],
        'rotationType': params['rotation_type'],
        'handoffTime': params['handoff_time'],
        'startAt': params['start_at'],
    }
    if params['description'] is not None:
        body['description'] = params['description']
    if params['handoff_weekday'] is not None:
        body['handoffWeekday'] = params['handoff_weekday']
    if roster is not None:
        body['userUids'] = roster
    return body


def update_body(params, roster):
    """The desired fields of an update: O(handoff_weekday) only when the task sets it."""
    body = {
        'name': params['name'],
        'description': params['description'],
        'timezone': params['timezone'],
        'handoffTime': params['handoff_time'],
        'startAt': params['start_at'],
    }
    if params['handoff_weekday'] is not None:
        body['handoffWeekday'] = params['handoff_weekday']
    return body


def ical_action(params, enabled):
    """What to do with the iCal feed: None, 'enable', 'rotate' or 'disable'."""
    want = params['ical_enabled']
    if want is None:
        want = enabled
    if want and not enabled:
        return 'enable'
    if not want and enabled:
        return 'disable'
    if want and params['ical_rotate']:
        return 'rotate'
    return None


def finish(module, api, schedule, changed, diff, enabled):
    """Bring the iCal feed of the schedule in line with the task, then exit."""
    params = module.params
    if params['ical_rotate'] and params['ical_enabled'] is False:
        module.fail_json(msg='ical_rotate needs the iCal feed on, but ical_enabled is false')
    action = ical_action(params, enabled)
    if action is None and params['ical_rotate']:
        module.fail_json(msg='ical_rotate needs the iCal feed on: set ical_enabled')
    result = dict(schedule)
    if action is not None:
        changed = True
        diff['before']['icalEnabled'] = enabled
        diff['after']['icalEnabled'] = action != 'disable'
        result['icalEnabled'] = action != 'disable'
        if not module.check_mode:
            path = api.org_path('on-call-schedules', schedule['uid'], 'ical-feed', action)
            feed = api.request('POST', path)
            if feed and feed.get('url'):
                result['icalFeedUrl'] = api.base_url + feed['url']
    if changed:
        module.exit_json(changed=True, on_call_schedule=result, diff=diff)
    module.exit_json(changed=False, on_call_schedule=result)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        name=dict(type='str'),
        description=dict(type='str'),
        timezone=dict(type='str'),
        rotation_type=dict(type='str', choices=['daily', 'weekly']),
        handoff_time=dict(type='str'),
        handoff_weekday=dict(type='int'),
        start_at=dict(type='str'),
        user_uids=dict(type='list', elements='str'),
        ical_enabled=dict(type='bool'),
        ical_rotate=dict(type='bool', default=False),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('uid', 'name')],
        required_if=[('state', 'present', ('timezone', 'rotation_type', 'handoff_time', 'start_at'))],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        current = find_schedule(api, params)

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, on_call_schedule={})
            if not module.check_mode:
                api.delete(api.org_path('on-call-schedules', current['uid']))
            module.exit_json(changed=True, on_call_schedule={},
                             diff=dict(before=dict(uid=current.get('uid'), name=current.get('name')), after={}))

        roster = desired_roster(api, params['user_uids'])

        # Validations run before any write, on create, replacement and update alike. When the
        # task targets the schedule by uid, the rotation type may be omitted: the current one
        # then rules whether handoff_weekday is allowed.
        rotation_type = params['rotation_type'] or (current.get('rotationType') if current else None)
        validate(params, rotation_type)

        if current is None:
            if params['name'] is None:
                module.fail_json(msg='creating a schedule needs: name')
            body = create_body(params, roster)
            diff = dict(before={}, after=dict(body))
            if module.check_mode:
                finish(module, api, body, True, diff, False)
            schedule = api.request('POST', api.org_path('on-call-schedules'), body)
            finish(module, api, schedule, True, diff, False)

        if params['rotation_type'] != current.get('rotationType'):
            # The API cannot switch the rotation type in place (a weekly schedule keeps its
            # handoff weekday): replace the schedule.
            module.warn('rotation_type is immutable; the schedule was replaced')
            body = create_body(params, roster)
            diff = dict(before=dict(uid=current.get('uid')), after=dict(body))
            if module.check_mode:
                predicted = dict(current, **body)
                predicted.pop('createdAt', None)
                predicted.pop('updatedAt', None)
                finish(module, api, predicted, True, diff, False)
            api.delete(api.org_path('on-call-schedules', current['uid']))
            schedule = api.request('POST', api.org_path('on-call-schedules'), body)
            finish(module, api, schedule, True, diff, False)

        body = update_body(params, roster)
        changes = changed_fields(current, body, {'startAt': same_timestamp})
        if roster is not None and not same_value(roster, current.get('userUids')):
            changes['userUids'] = roster

        enabled = bool(current.get('icalEnabled'))
        if not changes:
            finish(module, api, current, False, dict(before={}, after={}), enabled)

        diff = diff_of(current, changes)
        if module.check_mode:
            finish(module, api, dict(current, **changes), True, diff, enabled)
        schedule = api.request('PATCH', api.org_path('on-call-schedules', current['uid']), changes)
        finish(module, api, schedule, True, diff, enabled)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
