#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: private_region
short_description: Manage a SolidPing private region
version_added: 0.2.0
description:
  - Create, update or delete a private region, where SolidPing agents of the organization run its checks.
  - The region is identified by O(slug), which the server never derives and agents reference through
    the computed C(region) field (V(@slug)).
  - The slug of a region is immutable. Running this module with a new O(slug) creates a new region;
    the region previously created under the old slug remains until you remove it with O(state=absent).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the region, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  slug:
    description:
      - Slug of the region, 2 to 30 characters, lowercase, starting with a letter
        (V(private-datacenter)). Required, and never derived from the name.
      - Immutable - see the module description.
    type: str
    required: true
  name:
    description:
      - Display name of the region. Defaults to the O(slug).
      - Not clearable - once set, it can only be changed to another name.
      - Leading and trailing whitespace is stripped before the name is sent
        and compared; the server trims it too.
    type: str
  emoji:
    description:
      - Emoji of the region, at most 16 characters. Defaults to V(🏠).
      - An empty string resets it to the default V(🏠).
    type: str
notes:
  - Operational fields the server computes (C(region), C(state), C(agentCount), C(onlineAgentCount),
    C(capabilities), C(keyMode)) are never compared or written.
  - Deleting a region the agents are still enrolled in fails with HTTP 409; revoke the agents first.
'''

EXAMPLES = r'''
- name: A private region in a datacenter
  fclairamb.solidping.private_region:
    slug: private-datacenter
    name: Private datacenter
    emoji: "🏢"

- name: Rename it
  fclairamb.solidping.private_region:
    slug: private-datacenter
    name: DC-1

- name: Remove it
  fclairamb.solidping.private_region:
    slug: private-datacenter
    state: absent
'''

RETURN = r'''
private_region:
  description:
    - The region as the server returns it, with its operational fields
      (C(region), C(state), C(agentCount), C(onlineAgentCount), C(capabilities), C(keyMode)).
      In check mode, the predicted region.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    slug: private-datacenter
    name: Private datacenter
    emoji: "🏢"
    region: "@private-datacenter"
    state: empty
    agentCount: 0
    onlineAgentCount: 0
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    diff_of,
    fail_api,
    find_one,
    solidping_argument_spec,
)

import re

SLUG_RE = re.compile(r'^[a-z][a-z0-9-]{1,29}$')
DEFAULT_EMOJI = '🏠'


def find_region(api, slug):
    """The region with this slug, None when there is none (the API has no GET-by-slug)."""
    return find_one(api.list(api.org_path('private-regions')), 'slug', slug, 'private regions')


def validate(module, params):
    if not SLUG_RE.match(params['slug']):
        module.fail_json(msg='slug must be 2 to 30 lowercase letters, digits or hyphens, starting with a letter')
    if params['name'] is not None:
        if not params['name'].strip():
            module.fail_json(msg='name cannot be empty or blank')
        if len(params['name'].strip()) > 100:
            module.fail_json(msg='name cannot be longer than 100 characters')
    if params['emoji'] is not None and len(params['emoji']) > 16:
        module.fail_json(msg='emoji cannot be longer than 16 characters')


def delete_region(api, module, current):
    diff = dict(before={k: current.get(k) for k in ('slug', 'name', 'emoji')}, after={})
    if not module.check_mode:
        try:
            api.delete(api.org_path('private-regions', current['slug']))
        except SolidPingError as e:
            if e.status == 409:
                raise SolidPingError('{0}: revoke the agents enrolled in this region first'.format(e), status=409)
            raise
    module.exit_json(changed=True, private_region={}, diff=diff)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        slug=dict(type='str', required=True),
        name=dict(type='str'),
        emoji=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        validate(module, params)
        current = find_region(api, params['slug'])

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, private_region={})
            delete_region(api, module, current)

        # The server trims the name on update, so compare and send the stripped
        # value, or a padded name would report changed forever.
        name = params['name'].strip() if params['name'] is not None else None
        emoji = params['emoji']

        if current is None:
            after = dict(
                slug=params['slug'],
                name=name or params['slug'],
                emoji=emoji or DEFAULT_EMOJI,
                region='@{0}'.format(params['slug']),
            )
            body = dict(slug=params['slug'])
            if name:
                body['name'] = name
            if emoji:
                body['emoji'] = emoji
            diff = dict(before={}, after=dict(after))
            if module.check_mode:
                module.exit_json(changed=True, private_region=after, diff=diff)
            api.request('POST', api.org_path('private-regions'), body)
            # The create response omits operational fields: re-list to store the full row.
            module.exit_json(changed=True, private_region=find_region(api, params['slug']), diff=diff)

        changes = {}
        if name is not None and name != (current.get('name') or '').strip():
            changes['name'] = name
        if emoji is not None:
            # The API cannot clear the emoji: an empty string resets it to the
            # default, which the server then returns.
            effective = DEFAULT_EMOJI if emoji == '' else emoji
            if effective != current.get('emoji'):
                changes['emoji'] = emoji

        if not changes:
            module.exit_json(changed=False, private_region=current)

        diff = diff_of(current, changes)
        if module.check_mode:
            module.exit_json(changed=True, private_region=dict(current, **changes), diff=diff)
        region = api.request('PATCH', api.org_path('private-regions', params['slug']), changes)
        module.exit_json(changed=True, private_region=region, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
