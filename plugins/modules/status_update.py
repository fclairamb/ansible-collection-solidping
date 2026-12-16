#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: status_update
short_description: Manage a SolidPing status update
version_added: 0.2.0
description:
  - Create, update or delete a status update posted on a status page.
  - The update is identified by O(uid), or by its natural key O(status_page) + O(title).
    Renaming an update (changing its title) requires O(uid).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the update, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing update. Takes precedence over the O(status_page) + O(title) natural key.
    type: str
  status_page:
    description:
      - Status page the update is posted on, by UID or slug. Required to create an update;
        with O(title) it identifies the update to manage. The page cannot be changed afterwards.
    type: str
  title:
    description:
      - Title of the update (1 to 200 characters). With O(status_page) it identifies the update;
        required to create one. To rename an existing update, identify it with O(uid).
    type: str
  body_markdown:
    description:
      - Body of the update, in Markdown (1 to 16384 characters). Required to create an update.
        Omitted on an update, it is left unchanged.
    type: str
  kind:
    description:
      - Kind of update. Required to create an update. Omitted on an update, it is left unchanged.
    type: str
    choices: [investigating, identified, monitoring, resolved, maintenance, info]
  section_uid:
    description:
      - UID of the page section the update is scoped to. An empty string clears it (sends a JSON
        C(null) to the server); omitted, it is left unchanged.
    type: str
  check_uid:
    description:
      - UID of the check the update is scoped to (the check must be a resource of the status page).
        An empty string clears it; omitted, it is left unchanged.
      - Ignored when O(incident_uid) is set, or when the update is already threaded under an
        incident on the server (the server then owns the check link from the incident). Prefer
        O(incident_uid).
    type: str
  incident_uid:
    description:
      - UID of the incident the update is threaded under. An empty string clears it; omitted,
        it is left unchanged.
    type: str
  link_url:
    description:
      - External link (an C(http)/C(https) URL). An empty string clears it; omitted, it is left
        unchanged.
    type: str
  published_at:
    description:
      - Publication time, as an RFC 3339 timestamp. Defaults to the creation time when omitted at
        creation; omitted on an update, it is left unchanged.
    type: str
  translations:
    description:
      - Per-language translations, a map of language code (for example V(fr), V(de)) to an object
        with C(title) and C(body) keys. The whole map is replaced on every change, so pass every
        language you want to keep. An empty map clears all translations; omitted, they are left
        unchanged.
    type: dict
'''

EXAMPLES = r'''
- name: Post an incident update
  fclairamb.solidping.status_update:
    status_page: acme
    title: Database incident
    body_markdown: We are investigating a database outage.
    kind: investigating
    link_url: https://www.acme.com/blog

- name: Translate the update
  fclairamb.solidping.status_update:
    status_page: acme
    title: Database incident
    body_markdown: We are investigating a database outage.
    kind: investigating
    translations:
      fr:
        title: Incident base de données
        body: Nous étudions une panne de la base de données.

- name: Resolve the update by uid and clear its link
  fclairamb.solidping.status_update:
    uid: efd6e2aa-9715-4088-927c-994f16c9dcaf
    body_markdown: The database is back to normal.
    kind: resolved
    link_url: ""

- name: Delete the update
  fclairamb.solidping.status_update:
    status_page: acme
    title: Database incident
    state: absent
'''

RETURN = r'''
status_update:
  description:
    - The status update as the server returns it. In check mode, the predicted update.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: efd6e2aa-9715-4088-927c-994f16c9dcaf
    statusPageUid: 411fafe5-b3c6-4ab7-a1a7-06b9d3cc1dfa
    title: Database incident
    bodyMarkdown: We are investigating a database outage.
    kind: investigating
    publishedAt: "2026-12-15T23:52:59.235218Z"
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    MAX_PAGES,
    SolidPingAPI,
    SolidPingError,
    diff_of,
    fail_api,
    find_one,
    same_timestamp,
    same_value,
    solidping_argument_spec,
)

# Page size used when walking the offset-paginated status update list.
UPDATE_PAGE_SIZE = 200

# Clearable fields: `""` on the option means "clear" (a JSON null on the wire),
# an omitted option means "leave the server value untouched".
CLEARABLE = (
    ('section_uid', 'sectionUid'),
    ('check_uid', 'checkUid'),
    ('incident_uid', 'incidentUid'),
    ('link_url', 'linkUrl'),
    ('translations', 'translations'),
)


def find_update(api, params):
    """The current update, by uid or by (status page, title), and the page uid."""
    if params['uid']:
        return api.get_or_none(api.org_path('status-updates', params['uid'])), None
    if params['title'] is None:
        return None, None
    page = api.resolve_status_page(params['status_page'])
    items = list_page_updates(api, page['uid'])
    return find_one(items, 'title', params['title'], 'status updates'), page['uid']


def list_page_updates(api, page_uid):
    """Every update of a status page.

    GET /status-updates uses offset pagination (default limit 50, max 200) and
    returns no cursor, so unlike `api.list` (cursor pagination) the pages must
    be walked by offset.
    """
    path = api.org_path('status-updates')
    items = []
    offset = 0
    for dummy in range(MAX_PAGES):
        page = api.request('GET', path, query={'statusPage': page_uid, 'limit': UPDATE_PAGE_SIZE, 'offset': offset}) or {}
        data = page.get('data') or []
        items.extend(data)
        if len(data) < UPDATE_PAGE_SIZE:
            return items
        offset += len(data)
    raise SolidPingError('GET {0}: more than {1} pages'.format(path, MAX_PAGES))


def clearable_changes(api_params, current, changes):
    """Diff the clearable fields that the task manages (given, even as `""`)."""
    for opt, key in CLEARABLE:
        value = api_params[opt]
        if value is None:
            continue
        if opt == 'check_uid' and (api_params['incident_uid'] is not None or current.get('incidentUid')):
            # The server derives checkUid from the incident; do not fight it.
            continue
        if value == '' or (opt == 'translations' and value == {}):
            value = None
        if not same_value(value, current.get(key)):
            changes[key] = value


def predicted(current, changes):
    """The update as the server would return it after applying `changes`."""
    out = dict(current)
    for key, value in changes.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = value
    return out


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        status_page=dict(type='str'),
        title=dict(type='str'),
        body_markdown=dict(type='str'),
        kind=dict(type='str', choices=['investigating', 'identified', 'monitoring', 'resolved',
                                       'maintenance', 'info']),
        section_uid=dict(type='str'),
        check_uid=dict(type='str'),
        incident_uid=dict(type='str'),
        link_url=dict(type='str'),
        published_at=dict(type='str'),
        translations=dict(type='dict'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('uid', 'status_page')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        current, page_uid = find_update(api, params)
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no status update with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, status_update={})
            if not module.check_mode:
                api.delete(api.org_path('status-updates', current['uid']))
            module.exit_json(changed=True, status_update={},
                             diff=dict(before=dict(title=current.get('title'), kind=current.get('kind')), after={}))

        if current is None:
            missing = [name for name in ('status_page', 'title', 'body_markdown', 'kind') if not params[name]]
            if missing:
                module.fail_json(msg='creating a status update needs: {0}'.format(', '.join(missing)))
            body = {
                'statusPageUid': page_uid,
                'title': params['title'],
                'bodyMarkdown': params['body_markdown'],
                'kind': params['kind'],
            }
            for opt, key in CLEARABLE:
                if params[opt]:
                    body[key] = params[opt]
            if params['published_at']:
                body['publishedAt'] = params['published_at']
            diff = dict(before={}, after=dict(body))
            if module.check_mode:
                module.exit_json(changed=True, status_update=body, diff=diff)
            created = api.request('POST', api.org_path('status-updates'), body)
            module.exit_json(changed=True, status_update=created, diff=diff)

        changes = {}
        for opt, key in (('title', 'title'), ('body_markdown', 'bodyMarkdown'), ('kind', 'kind')):
            if params[opt] is not None and not same_value(params[opt], current.get(key)):
                changes[key] = params[opt]
        if params['published_at'] is not None and \
                not same_timestamp(params['published_at'], current.get('publishedAt')):
            changes['publishedAt'] = params['published_at']
        clearable_changes(params, current, changes)

        if not changes:
            module.exit_json(changed=False, status_update=current)

        diff = diff_of(current, changes)
        if module.check_mode:
            module.exit_json(changed=True, status_update=predicted(current, changes), diff=diff)
        updated = api.request('PATCH', api.org_path('status-updates', current['uid']), changes)
        module.exit_json(changed=True, status_update=updated, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
