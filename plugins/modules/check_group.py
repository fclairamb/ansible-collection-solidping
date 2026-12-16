#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: check_group
short_description: Manage a SolidPing check group
version_added: 0.2.0
description:
  - Create, update or delete a check group, to organize checks and assign them a shared escalation policy.
  - The group is identified by O(slug), or by O(uid) to rename it. When both are omitted, it is found
    by O(name), and created if absent.
  - The group's derived status (V(up), V(down), ...) is computed by the server from its member checks;
    read it with M(fclairamb.solidping.check_group_info).
  - Deleting a group does not detach its members. The API keeps the group UID in the member checks'
    C(check_group) option of the M(fclairamb.solidping.check) module, and in status-page sections and
    maintenance windows that reference the group, leaving dangling references. Remove the references
    before deleting.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the group, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  slug:
    description:
      - URL-friendly identifier, unique in the organization (3-100 characters). Identifies the group
        unless O(uid) is set. Derived from O(name) when omitted at creation. Left untouched when
        omitted on an existing group.
    type: str
  uid:
    description:
      - UID of an existing group. Takes precedence over O(slug) to find the group.
    type: str
  name:
    description:
      - Display name. Required to create a group. When O(uid) and O(slug) are omitted, identifies the
        group by name (creating it if absent), so an O(name)-only task is idempotent.
    type: str
  description:
    description:
      - Text describing the group's purpose. An empty string clears it.
    type: str
  sort_order:
    description:
      - Position of the group in the UI. Only used when the group is created (on update the SolidPing
        API ignores it and re-normalizes the groups' sort order to gaps of 2), so changing it on an
        existing group is an error. To change it, delete the group and create it again with the
        desired position.
    type: int
  escalation_policy_uid:
    description:
      - UID of the escalation policy member checks inherit when they have no policy of their own.
        An empty string removes the group policy.
    type: str
  parent:
    description:
      - UID or slug of the group this group is nested in. An empty string moves it to the top level.
    type: str
    version_added: 0.2.0
'''

EXAMPLES = r'''
- name: Group the API checks under a shared escalation policy
  fclairamb.solidping.check_group:
    slug: acme-api
    name: Acme API
    description: Checks backing the Acme public API
    sort_order: 1
    escalation_policy_uid: "{{ policy.uid }}"

- name: Rename a group by uid
  fclairamb.solidping.check_group:
    uid: "{{ group.uid }}"
    name: Acme public API

- name: Create or update a group identified only by its name
  fclairamb.solidping.check_group:
    name: Acme internal
    description: Checks of the Acme internal services

- name: Remove an old group
  fclairamb.solidping.check_group:
    slug: acme-api
    state: absent
'''

RETURN = r'''
check_group:
  description:
    - The check group as the server returns it. In check mode, the predicted group.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 0b6f7c1e-2d4a-4c8e-9a51-7f3f2c1d9e00
    slug: acme-api
    name: Acme API
    description: Checks backing the Acme public API
    sortOrder: 1
    checkCount: 3
    status: up
    escalationPolicyUid: e90bd341-1c7a-4f7d-90c2-c6e20b3eedfc
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    diff_of,
    fail_api,
    find_one,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        slug=dict(type='str'),
        uid=dict(type='str'),
        name=dict(type='str'),
        description=dict(type='str'),
        sort_order=dict(type='int'),
        escalation_policy_uid=dict(type='str'),
        parent=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('slug', 'uid', 'name')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['uid'] or params['slug']:
            ref = params['uid'] or params['slug']
            current = api.get_or_none(api.org_path('check-groups', ref))
            if params['uid'] and current is None and params['state'] == 'present':
                module.fail_json(msg='no check group with the uid `{0}`'.format(params['uid']))
        else:
            # Name-only: find the group by name, so the task is idempotent.
            current = find_one(api.list(api.org_path('check-groups')),
                               'name', params['name'], 'check groups')

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, check_group={})
            if not module.check_mode:
                api.delete(api.org_path('check-groups', current['uid']))
            module.exit_json(changed=True, check_group={}, diff=dict(before=current, after={}))

        # On update the server ignores sortOrder and re-normalizes the groups' sort order
        # to gaps of 2, so it is create-only.
        if params['sort_order'] is not None and current is not None \
                and params['sort_order'] != current.get('sortOrder'):
            module.fail_json(
                msg='the sort_order of the check group `{0}` is {1}: the SolidPing API cannot update it, '
                    'delete the group and create it again with sort_order={2}'.format(
                        current.get('slug'), current.get('sortOrder'), params['sort_order']))

        # The parent group, by uid or slug; an empty string is the top level.
        parent = params['parent']
        if parent:
            parent = api.resolve_check_group_uid(parent)

        if current is None:
            if params['name'] is None:
                module.fail_json(msg='creating a check group needs: name')
            if parent == '':
                parent = None
            body = {'name': params['name']}
            for key, value in (
                ('slug', params['slug']),
                ('description', params['description']),
                ('sortOrder', params['sort_order']),
                ('escalationPolicyUid', params['escalation_policy_uid']),
                ('parentUid', parent),
            ):
                if value is not None:
                    body[key] = value
            diff = dict(before={}, after=body)
            if module.check_mode:
                module.exit_json(changed=True, check_group=body, diff=diff)
            created = api.request('POST', api.org_path('check-groups'), body)
            module.exit_json(changed=True, check_group=created, diff=diff)

        desired = {
            'name': params['name'],
            'description': params['description'],
            'escalationPolicyUid': params['escalation_policy_uid'],
            'parentUid': parent,
        }
        if params['slug'] is not None:
            desired['slug'] = params['slug']
        changes = changed_fields(current, desired)
        if not changes:
            module.exit_json(changed=False, check_group=current)

        diff = diff_of(current, changes)
        if module.check_mode:
            module.exit_json(changed=True, check_group=dict(current, **changes), diff=diff)
        updated = api.request('PATCH', api.org_path('check-groups', current['uid']), changes)
        module.exit_json(changed=True, check_group=updated, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
