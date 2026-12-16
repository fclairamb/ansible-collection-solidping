#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: team
short_description: Manage a SolidPing team
version_added: 0.2.0
description:
  - Create, update or delete a team of the organization, and its members and links to resources.
  - The team is identified by O(uid), O(slug) or O(name).
  - Only members of the organization can be added to a team; invite them first.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the team, V(absent) deletes it.
      - Deleting a team also removes its memberships and links.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing team. Takes precedence over O(slug) and O(name) to find the team.
    type: str
  slug:
    description:
      - Identifier of the team. Derived from O(name) by the server when omitted on creation.
      - Can be changed afterwards.
    type: str
  name:
    description:
      - Name of the team. Required to create a team. Finds the team when neither O(uid) nor O(slug) is set.
    type: str
  description:
    description:
      - What the team is about. An empty string clears it.
    type: str
  members:
    description:
      - Members of the team, as organization member references (email, name or uid).
      - Reconciled per member, the rest of the roster is left as it is.
      - When omitted, the members are left as they are; an empty list removes them all.
    type: list
    elements: str
  links:
    description:
      - Access this team has to resources, at most 100.
      - Reconciled per link, the rest of the access list is left as it is.
      - When omitted, the links are left as they are; an empty list removes them all.
    type: list
    elements: dict
    suboptions:
      entity_type:
        description:
          - Kind of resource the team gets access to.
        type: str
        choices: [check_group]
        required: true
      entity_uid:
        description:
          - UID or slug of the resource.
        type: str
        required: true
      access:
        description:
          - What the team can do with the resource.
        type: str
        choices: [view, edit]
        required: true
'''

EXAMPLES = r'''
- name: A team of on-call engineers
  fclairamb.solidping.team:
    name: On-call
    description: Wakes up when the checks fail
    members:
      - alice@acme.com
      - bob@acme.com

- name: Give it read access to a check group
  fclairamb.solidping.team:
    name: On-call
    links:
      - entity_type: check_group
        entity_uid: production
        access: view

- name: Remove every link of the team
  fclairamb.solidping.team:
    name: On-call
    links: []

- name: Delete the team
  fclairamb.solidping.team:
    name: On-call
    state: absent
'''

RETURN = r'''
team:
  description:
    - The team as the server returns it, with its reconciled O(members) and O(links).
      In check mode, the predicted team.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 8c40f6cb-cf05-4ff2-96b2-4a5c6571ec0c
    slug: on-call
    name: On-call
    description: Wakes up when the checks fail
    members:
      - userUid: 00000000-0000-0000-0000-000000000002
        email: alice@acme.com
    links:
      - entityType: check_group
        entityUid: 74b1d3d6-c8e2-4521-8f7c-07b41b79f7a7
        entityName: production
        entitySlug: production
        access: view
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
    same_set,
    same_value,
    solidping_argument_spec,
)


def find_team(api, params):
    if params['uid'] or params['slug']:
        return api.get_or_none(api.org_path('teams', params['uid'] or params['slug']))
    return find_one(api.list(api.org_path('teams')), 'name', params['name'], 'teams')


def desired_members(api, refs):
    """UIDs of the members, deduplicated."""
    uids = [resolve_user_uid(api, ref) for ref in refs]
    return list(dict.fromkeys(uids))


def desired_links(api, links):
    """API form of the link option: `{entityType, entityUid, access}` items."""
    return [dict(
        entityType=link['entity_type'],
        entityUid=api.resolve_check_group_uid(link['entity_uid']),
        access=link['access'],
    ) for link in links]


def link_key(link):
    return '{0}:{1}'.format(link.get('entityType'), link.get('entityUid'))


def summarize_links(links):
    keep = ('entityType', 'entityUid', 'access')
    return [dict((k, l.get(k)) for k in keep) for l in links]


def links_differ(current, desired):
    by_key = dict((link_key(l), l) for l in current)
    if len(by_key) != len(desired):
        return True
    for want in desired:
        have = by_key.get(link_key(want))
        if have is None or not same_value(want['access'], have.get('access')):
            return True
    return False


def apply_members(api, team_uid, desired_uids):
    team = api.get_or_none(api.org_path('teams', team_uid))
    current = [m.get('userUid') for m in (team.get('members') or []) if m.get('userUid')]
    for uid in desired_uids:
        if uid not in current:
            api.request('PUT', api.org_path('teams', team_uid, 'members', uid))
    for uid in current:
        if uid not in desired_uids:
            api.delete(api.org_path('teams', team_uid, 'members', uid))


def apply_links(api, team_uid, desired):
    team = api.get_or_none(api.org_path('teams', team_uid))
    by_key = dict((link_key(l), l) for l in (team.get('links') or []))
    for want in desired:
        have = by_key.pop(link_key(want), None)
        if have is None or not same_value(want['access'], have.get('access')):
            api.request('PUT', api.org_path('teams', team_uid, 'links'), want)
    for stale in by_key.values():
        api.delete(api.org_path('teams', team_uid, 'links', stale['entityType'], stale['entityUid']))


def predicted_members(current, desired_uids):
    keep = [m for m in (current or []) if m.get('userUid') in desired_uids]
    present = set(m.get('userUid') for m in keep)
    return keep + [dict(userUid=uid) for uid in desired_uids if uid not in present]


def predicted_links(current, desired):
    by_key = dict((link_key(l), l) for l in (current or []))
    out = []
    for want in desired:
        have = by_key.get(link_key(want))
        if have is not None and same_value(want['access'], have.get('access')):
            out.append(have)
        else:
            out.append(dict(want))
    return out


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        slug=dict(type='str'),
        name=dict(type='str'),
        description=dict(type='str'),
        members=dict(type='list', elements='str'),
        links=dict(type='list', elements='dict', options=dict(
            entity_type=dict(type='str', choices=['check_group'], required=True),
            entity_uid=dict(type='str', required=True),
            access=dict(type='str', choices=['view', 'edit'], required=True),
        )),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('uid', 'slug', 'name')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        current = find_team(api, params)
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no team with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, team={})
            if not module.check_mode:
                api.delete(api.org_path('teams', current['uid']))
            module.exit_json(changed=True, team={},
                             diff=dict(before=dict(name=current.get('name'), slug=current.get('slug')), after={}))

        if len(params['links'] or []) > 100:
            module.fail_json(msg='at most 100 links per team')

        if current is None:
            if params['name'] is None:
                module.fail_json(msg='creating a team needs: name')
            body = compact({'name': params['name'], 'slug': params['slug'], 'description': params['description']})
            members = None if params['members'] is None else desired_members(api, params['members'])
            links = None if params['links'] is None else desired_links(api, params['links'])
            after = dict(body)
            if members is not None:
                after['members'] = [dict(userUid=uid) for uid in members]
            if links is not None:
                after['links'] = links
            diff = dict(before={}, after=after)
            if module.check_mode:
                module.exit_json(changed=True, team=after, diff=diff)
            team = api.request('POST', api.org_path('teams'), body)
            if members is not None:
                apply_members(api, team['uid'], members)
            if links is not None:
                apply_links(api, team['uid'], links)
            team = api.get_or_none(api.org_path('teams', team['uid'])) or team
            module.exit_json(changed=True, team=team, diff=diff)

        changes = changed_fields(current, {
            'name': params['name'],
            'slug': params['slug'],
            'description': params['description'],
        })
        current_members = [m.get('userUid') for m in (current.get('members') or []) if m.get('userUid')]
        members = None if params['members'] is None else desired_members(api, params['members'])
        members_change = members is not None and not same_set(members, current_members)
        links = None if params['links'] is None else desired_links(api, params['links'])
        links_change = links is not None and links_differ(current.get('links') or [], links)

        if not changes and not members_change and not links_change:
            module.exit_json(changed=False, team=current)

        diff = diff_of(current, changes) if changes else dict(before={}, after={})
        if members_change:
            diff['before']['members'] = sorted(current_members)
            diff['after']['members'] = sorted(members)
        if links_change:
            diff['before']['links'] = summarize_links(current.get('links') or [])
            diff['after']['links'] = summarize_links(links)
        if module.check_mode:
            predicted = dict(current, **changes)
            if members is not None:
                predicted['members'] = predicted_members(current.get('members'), members)
            if links is not None:
                predicted['links'] = predicted_links(current.get('links'), links)
            module.exit_json(changed=True, team=predicted, diff=diff)

        team = current
        if changes:
            team = api.request('PATCH', api.org_path('teams', current['uid']), changes)
        if members_change:
            apply_members(api, current['uid'], members)
        if links_change:
            apply_links(api, current['uid'], links)
        team = api.get_or_none(api.org_path('teams', current['uid'])) or team
        module.exit_json(changed=True, team=team, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
