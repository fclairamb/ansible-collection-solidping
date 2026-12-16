#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: escalation_policy
short_description: Manage a SolidPing escalation policy
version_added: 0.2.0
description:
  - Create, update or delete an escalation policy, the sequence of steps an incident walks
    through when nobody acknowledges it.
  - The policy is identified by O(uid), or by O(name).
  - Steps are compared by content, ignoring the uids and positions the server regenerates
    on every update, so a policy with the same steps is not changed again.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the policy, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing policy. Takes precedence over O(name) to find the policy.
    type: str
  name:
    description:
      - Name of the policy. Identifies the policy unless O(uid) is set, so it must be unique.
      - Required to create a policy.
    type: str
  description:
    description:
      - What the policy is for. An empty string clears it.
    type: str
  repeat_max:
    description:
      - How many times the steps repeat after the first pass (V(0), the default, means no repeat).
    type: int
  repeat_after_seconds:
    description:
      - Delay between two repeats, in seconds. Required by the server when O(repeat_max) is greater
        than V(0).
      - Once set, the server keeps it forever (it cannot be cleared, only changed). When omitted,
        the current value is left as it is.
    type: int
  steps:
    description:
      - The escalation steps, in order. Every target of a step is notified at once, after
        O(steps[].delay_seconds).
      - Replaces the list. An empty list makes the policy silent (no step). When omitted,
        the steps of the policy are left as they are.
    type: list
    elements: dict
    suboptions:
      delay_seconds:
        description:
          - Delay before the targets of this step are notified, in seconds (V(0) to V(86400)).
        type: int
        required: true
      targets:
        description:
          - Everything notified by this step, all at once.
        type: list
        elements: dict
        required: true
        suboptions:
          type:
            description:
              - Kind of target. V(all_admins) notifies every administrator of the organization.
            type: str
            choices: [user, schedule, connection, all_admins]
            required: true
          target_uid:
            description:
              - UID of the target. Required for V(user), V(schedule) and V(connection), omitted for
                V(all_admins).
              - A V(user) target also accepts the email or the name of an organization member.
            type: str
'''

EXAMPLES = r'''
- name: Page the on-call immediately, then every administrator after five minutes
  fclairamb.solidping.escalation_policy:
    name: Default escalation
    description: Two passes, five minutes apart
    repeat_max: 1
    repeat_after_seconds: 300
    steps:
      - delay_seconds: 0
        targets:
          - type: user
            target_uid: alice@acme.com
      - delay_seconds: 300
        targets:
          - type: all_admins

- name: Make it silent
  fclairamb.solidping.escalation_policy:
    name: Default escalation
    steps: []

- name: Delete it
  fclairamb.solidping.escalation_policy:
    name: Default escalation
    state: absent
'''

RETURN = r'''
escalation_policy:
  description:
    - The policy as the server returns it, with its C(steps). In check mode, the predicted policy.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 5e842232-ee3e-49c1-8ce0-4d476d6427e1
    name: Default escalation
    repeatMax: 1
    repeatAfterSeconds: 300
    stepCount: 2
    steps:
      - delaySeconds: 0
        targets:
          - type: user
            targetUid: 0b6f7c1e-2d4a-4c8e-9a51-7f3f2c1d9e00
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    compact,
    diff_of,
    fail_api,
    find_one,
    resolve_user_uid,
    same_value,
    solidping_argument_spec,
)

MAX_DELAY_SECONDS = 86400


def normalize_steps(steps):
    """The content of the steps, without the uids and positions the server regenerates.

    Returns an ordered list of `(delaySeconds, frozenset((type, targetUid)))`: the steps are
    ordered, the targets of a step are not (they are notified all at once).
    """
    out = []
    for step in steps or []:
        targets = frozenset(
            (t.get('type'), t.get('targetUid')) for t in (step.get('targets') or [])
        )
        out.append((step.get('delaySeconds'), targets))
    return out


def desired_steps(api, module, steps):
    """The steps of the task, as the API takes them (users resolved to uids)."""
    out = []
    for step in steps or []:
        delay = step.get('delay_seconds')
        if delay is None:
            module.fail_json(msg='every step needs delay_seconds')
        if delay < 0 or delay > MAX_DELAY_SECONDS:
            module.fail_json(msg='steps.delay_seconds must be between 0 and {0}'.format(MAX_DELAY_SECONDS))
        if not step.get('targets'):
            module.fail_json(msg='every step needs at least one target')
        targets = []
        for target in step['targets']:
            ttype = target.get('type')
            ref = target.get('target_uid')
            if ttype == 'all_admins':
                if ref:
                    module.fail_json(msg='steps.targets.target_uid is not taken for type all_admins')
                targets.append({'type': 'all_admins'})
                continue
            if not ref:
                module.fail_json(msg='steps.targets.target_uid is required for type {0}'.format(ttype))
            if ttype == 'user':
                ref = resolve_user_uid(api, ref)
            targets.append({'type': ttype, 'targetUid': ref})
        out.append({'delaySeconds': delay, 'targets': targets})
    return out


def find_policy(api, params):
    if params['uid']:
        return api.get_or_none(api.org_path('escalation-policies', params['uid']))
    if params['name']:
        # The list is light (it has no steps): read the full detail of the match.
        found = find_one(api.list(api.org_path('escalation-policies')), 'name', params['name'],
                         'escalation policies')
        if found is None:
            return None
        return api.get_or_none(api.org_path('escalation-policies', found['uid']))
    return None


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        name=dict(type='str'),
        description=dict(type='str'),
        repeat_max=dict(type='int'),
        repeat_after_seconds=dict(type='int'),
        steps=dict(type='list', elements='dict', options=dict(
            delay_seconds=dict(type='int', required=True),
            targets=dict(type='list', elements='dict', required=True, options=dict(
                type=dict(type='str', required=True, choices=['user', 'schedule', 'connection', 'all_admins']),
                target_uid=dict(type='str'),
            )),
        )),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('name', 'uid')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        current = find_policy(api, params)
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no escalation policy with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, escalation_policy={})
            if not module.check_mode:
                try:
                    api.delete(api.org_path('escalation-policies', current['uid']))
                except SolidPingError as e:
                    if e.status == 409:
                        module.fail_json(msg='the escalation policy `{0}` is still used by an open incident: '
                                             'resolve it before deleting the policy'.format(current['name']),
                                         status=409)
                    raise
            module.exit_json(changed=True, escalation_policy={},
                             diff=dict(before=dict(name=current.get('name')), after={}))

        steps = None
        if params['steps'] is not None:
            steps = desired_steps(api, module, params['steps'])

        repeat_after = params['repeat_after_seconds']
        if params['repeat_max'] is not None and params['repeat_max'] > 0 and repeat_after is None \
                and current is None:
            module.fail_json(msg='repeat_after_seconds is required when repeat_max is greater than 0')
        if repeat_after is not None and repeat_after < 0:
            module.fail_json(msg='repeat_after_seconds must be 0 or more')
        if params['repeat_max'] is not None and params['repeat_max'] < 0:
            module.fail_json(msg='repeat_max must be 0 or more')

        if current is None:
            body = compact({
                'name': params['name'],
                'description': params['description'],
                'repeatMax': params['repeat_max'],
                'repeatAfterSeconds': repeat_after,
                'steps': steps,
            })
            if not body.get('name'):
                module.fail_json(msg='creating an escalation policy needs name')
            # An empty description is refused on create: drop it.
            if body.get('description') == '':
                body.pop('description')
            after = dict(body, uid=None, repeatMax=body.get('repeatMax', 0), stepCount=len(steps or []))
            diff = dict(before={}, after=after)
            if module.check_mode:
                module.exit_json(changed=True, escalation_policy=after, diff=diff)
            policy = api.request('POST', api.org_path('escalation-policies'), body)
            module.exit_json(changed=True, escalation_policy=policy, diff=diff)

        changes = changed_fields(current, {
            'name': params['name'],
            'repeatMax': params['repeat_max'],
            'repeatAfterSeconds': repeat_after,
        })
        # An empty string clears the description (the server ignores a null on PATCH); an
        # omitted option leaves it as it is.
        if params['description'] is not None and \
                not same_value(params['description'], current.get('description')):
            changes['description'] = params['description']

        if steps is not None and \
                not same_value(normalize_steps(steps), normalize_steps(current.get('steps'))):
            changes['steps'] = steps

        if not changes:
            module.exit_json(changed=False, escalation_policy=current)

        diff = diff_of(current, changes)
        predicted = dict(current, **changes)
        predicted['stepCount'] = len(predicted.get('steps') or [])
        if module.check_mode:
            module.exit_json(changed=True, escalation_policy=predicted, diff=diff)

        policy = api.request('PATCH', api.org_path('escalation-policies', current['uid']), changes)
        module.exit_json(changed=True, escalation_policy=policy, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
