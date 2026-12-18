#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: check
short_description: Manage a SolidPing monitoring check
version_added: 0.1.0
description:
  - Create, update or delete a check (HTTP, TCP, DNS, heartbeat, ...) of a SolidPing organization.
  - The check is identified by O(slug), or by O(uid) to rename its slug.
  - Only the options set in the task are compared with the server, so defaults the server adds never
    show as a change. Inside O(config), only the keys written in the task are compared.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the check, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  slug:
    description:
      - URL-friendly identifier, unique in the organization. Identifies the check unless O(uid) is set.
      - Required to create a check.
    type: str
  uid:
    description:
      - UID of an existing check. Takes precedence over O(slug) to find the check.
    type: str
  name:
    description:
      - Display name. Derived from the target by the server when omitted at creation.
    type: str
  description:
    description:
      - What the check monitors. An empty string clears it.
    type: str
  type:
    description:
      - Check type, for example V(http), V(tcp), V(icmp), V(dns), V(ssl), V(heartbeat) or V(domain).
      - Required to create a check. It cannot change afterwards, delete the check and create it again.
    type: str
  config:
    description:
      - Type-specific configuration, for example the C(url) of an V(http) check.
      - Required to create a check.
    type: dict
  config_sensitive:
    description:
      - Secret configuration keys (passwords, tokens), merged over O(config) when the check is written.
      - The server never returns them, so they cannot be compared. See O(secrets_update).
    type: dict
  secrets_update:
    description:
      - V(on_create) sends O(config_sensitive) only when the check is created (and when O(config) changes
        anyway). V(always) sends it on every run, which then always reports a change.
    type: str
    choices: [on_create, always]
    default: on_create
  enabled:
    description:
      - Whether the check runs. A new check is enabled unless this is V(false).
    type: bool
  period:
    description:
      - Interval between two runs, as C(HH:MM:SS), for example V(00:01:00).
    type: str
  regions:
    description:
      - Region slugs the check runs from. Setting it pins the check to these regions.
    type: list
    elements: str
  placement:
    description:
      - V(pinned) (O(regions) never moves) or V(auto) (the scheduler picks O(region_count) healthy regions).
    type: str
    choices: [pinned, auto]
  region_count:
    description:
      - Automatic placement only, how many regions run the check.
    type: int
  labels:
    description:
      - Key-value labels, used to filter checks and to feed status page section selectors.
      - Replaces every label of the check. An empty dict removes them.
    type: dict
  check_group:
    description:
      - UID or slug of the check group of the check. An empty string removes it from its group.
    type: str
  escalation_policy_uid:
    description:
      - UID of the escalation policy of the check. An empty string goes back to the inherited policy.
    type: str
  degraded_enabled:
    description:
      - Whether the check can be in the degraded state, between up and down.
    type: bool
    version_added: 0.2.0
  degraded_failures:
    description:
      - Failed runs, among the last O(degraded_failures_window), that make the check degraded.
    type: int
    version_added: 0.2.0
  degraded_failures_window:
    description:
      - Number of recent runs O(degraded_failures) counts in.
    type: int
    version_added: 0.2.0
  degraded_slow:
    description:
      - Slow runs, among the last O(degraded_slow_window), that make the check degraded.
    type: int
    version_added: 0.2.0
  degraded_slow_window:
    description:
      - Number of recent runs O(degraded_slow) counts in.
    type: int
    version_added: 0.2.0
  slow_threshold_ms:
    description:
      - Duration in milliseconds above which a run is slow.
    type: int
    version_added: 0.2.0
  fail_quorum:
    description:
      - Regions that must fail before an incident opens. V(default) (the server default), V(all), V(majority),
        or a number of regions from 1 to 100.
    type: str
    version_added: 0.2.0
  flap_backoff_factor:
    description:
      - Factor the recovery delay grows by each time the check flaps.
    type: int
    version_added: 0.2.0
  flapping_window_seconds:
    description:
      - Window, in seconds, in which state changes count as flapping.
    type: int
    version_added: 0.2.0
  max_recovery_multiplier:
    description:
      - Upper bound of the recovery delay growth.
    type: int
    version_added: 0.2.0
  region_pool:
    description:
      - Regions the automatic placement (O(placement=auto)) picks from. An empty list allows every region.
    type: list
    elements: str
    version_added: 0.2.0
  region_spread:
    description:
      - Offset between the runs of the regions, as V(HH:MM:SS). An empty string runs them together.
    type: str
    version_added: 0.2.0
  reminder_interval_seconds:
    description:
      - Notify again every this many seconds while an incident stays open and unacknowledged. V(0) turns
        reminders off, otherwise 900 to 86400. Omitted, the check keeps its value (the organization default
        when never set).
    type: int
    version_added: 0.2.0
  traceroute_on_failure:
    description:
      - Capture a traceroute when a network failure opens an incident. V(inherit) follows the organization
        setting.
    type: str
    choices: [inherit, 'on', 'off']
    version_added: 0.2.0
  dependencies:
    description:
      - Outgoing dependencies of the check, the checks it depends on. Only outgoing edges can be declared
        here; a check that depends on this one declares the edge in its own O(dependencies).
      - Every entry has O(dependencies[].parent), the UID or slug of the parent check, O(dependencies[].kind),
        V(hard) or V(soft), and an optional O(dependencies[].description).
      - Omitting the option leaves the dependencies untouched (unmanaged, never a drift). Setting it - even
        to V([]) - reconciles them exactly, comparing by parent check slug missing edges are created, changed
        edges are updated, extra edges are deleted. V([]) removes every dependency.
      - The server warns when a hard parent cannot detect an outage within the confirmation margin of the
        check; the module surfaces these warnings with a warning message.
    type: list
    elements: dict
    suboptions:
      parent:
        description:
          - UID or slug of the parent check this check depends on.
        type: str
        required: true
      kind:
        description:
          - V(hard) fails this check when the parent fails, V(soft) only delays the confirmation.
        type: str
        choices: [hard, soft]
        required: true
      description:
        description:
          - Note attached to the dependency. An empty string clears it.
        type: str
    version_added: 0.2.0
  channels:
    description:
      - Notification channels that receive the alerts of the check, given by UID or name.
      - Omitting the option leaves the routing untouched (unmanaged, never a drift). Setting it - even to
        V([]) - replaces the routing exactly. V([]) detaches every channel. Only notify-capable channels
        (webhook, email, chat) can be attached, not event-source integrations.
    type: list
    elements: str
    version_added: 0.2.0
'''

EXAMPLES = r'''
- name: Monitor the website every minute
  fclairamb.solidping.check:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    slug: website
    name: Website
    type: http
    config:
      url: https://www.acme.com
    period: "00:01:00"
    labels:
      env: prod

- name: Check an API with a bearer token kept out of the logs
  fclairamb.solidping.check:
    slug: api
    type: http
    config:
      url: https://api.acme.com/health
    config_sensitive:
      headers:
        Authorization: "Bearer {{ api_token }}"
  no_log: true

- name: Make the check depend on its database, and route its alerts
  fclairamb.solidping.check:
    slug: website
    dependencies:
      - parent: database
        kind: hard
        description: Fails with the database
    channels:
      - on-call-webhook

- name: Remove an old check
  fclairamb.solidping.check:
    slug: legacy-website
    state: absent
'''

RETURN = r'''
check:
  description:
    - The check as the server returns it. In check mode, the predicted check.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 0b6f7c1e-2d4a-4c8e-9a51-7f3f2c1d9e00
    slug: website
    name: Website
    type: http
    config:
      url: https://www.acme.com
    enabled: true
    period: "00:01:00"
    labels:
      env: prod
    dependencies:
      - parent: database
        kind: hard
        description: Fails with the database
    channels:
      - 32e0f424-438d-46d0-baaa-1260e023dbba
  contains:
    dependencies:
      description:
        - The outgoing dependencies of the check, compared by parent check slug.
      returned: when O(dependencies) is set
      type: list
      elements: dict
      contains:
        parent:
          description: Slug of the parent check.
          type: str
          sample: database
        kind:
          description: V(hard) or V(soft).
          type: str
          sample: hard
        description:
          description: Note attached to the dependency, empty when there is none.
          type: str
          sample: Fails with the database
    channels:
      description:
        - UIDs of the notification channels of the check, as the server read them back.
      returned: when O(channels) is set
      type: list
      elements: str
      sample:
        - 32e0f424-438d-46d0-baaa-1260e023dbba
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    diff_of,
    fail_api,
    find_one,
    mask_secrets,
    same_set,
    same_value,
    solidping_argument_spec,
    subset_matches,
)


def build_desired(api, params):
    """API keys the task manages (None = not managed)."""
    group = params['check_group']
    if group:
        group = api.resolve_check_group_uid(group)
    return {
        'slug': params['slug'],
        'name': params['name'],
        'description': params['description'],
        'enabled': params['enabled'],
        'period': params['period'],
        'regions': params['regions'],
        'placement': params['placement'],
        'regionCount': params['region_count'],
        'labels': params['labels'],
        'checkGroupUid': group,
        'escalationPolicyUid': params['escalation_policy_uid'],
        'config': params['config'],
        'degradedEnabled': params['degraded_enabled'],
        'degradedFailures': params['degraded_failures'],
        'degradedFailuresWindow': params['degraded_failures_window'],
        'degradedSlow': params['degraded_slow'],
        'degradedSlowWindow': params['degraded_slow_window'],
        'slowThresholdMs': params['slow_threshold_ms'],
        'failQuorum': fail_quorum_value(params['fail_quorum']),
        'flapBackoffFactor': params['flap_backoff_factor'],
        'flappingWindowSeconds': params['flapping_window_seconds'],
        'maxRecoveryMultiplier': params['max_recovery_multiplier'],
        'regionPool': params['region_pool'],
        'regionSpread': params['region_spread'],
        'reminderIntervalSeconds': params['reminder_interval_seconds'],
        'tracerouteOnFailure': params['traceroute_on_failure'],
    }


def fail_quorum_value(value):
    """The O(fail_quorum) to send: a keyword, or a number of regions."""
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    return value


def same_quorum(desired, current):
    """The server omits the quorum when it is the default."""
    if current is None or current == '':
        current = 'default'
    return same_value(desired, current)


COMPARATORS = {
    'config': subset_matches,
    'regions': same_set,
    'regionPool': same_set,
    'failQuorum': same_quorum,
}


def desired_dependencies(api, params, module):
    """The O(dependencies) option resolved to {parent slug: {uid, kind, description}}.

    One GET per parent yields both its uid and its slug. None when the option
    is omitted: the dependencies are unmanaged.
    """
    if params['dependencies'] is None:
        return None
    out = {}
    for dep in params['dependencies']:
        parent = api.get_or_none(api.org_path('checks', dep['parent']))
        if parent is None:
            module.fail_json(msg='no check with the uid or slug `{0}` (dependencies[].parent)'.format(dep['parent']))
        if parent['slug'] in out:
            module.fail_json(msg='`dependencies` contains the parent check `{0}` more than once'.format(dep['parent']))
        out[parent['slug']] = dict(uid=parent['uid'], kind=dep['kind'], description=dep.get('description') or '')
    return out


def dependency_ops(desired, current_edges):
    """The reconciliation of desired edges (slug -> value) to the server edges.

    Returns `{add, patch, delete}`: slugs to create, edges (uid, slug, kind,
    description) to update and edges (uid, slug) to remove. The comparison is
    by parent slug and content, the edge uids never matter.
    """
    by_slug = dict((edge['parentCheck']['slug'], edge) for edge in current_edges or [])
    ops = dict(add=[], patch=[], delete=[])
    for slug in sorted(desired):
        want = desired[slug]
        edge = by_slug.pop(slug, None)
        if edge is None:
            ops['add'].append(slug)
        elif edge.get('kind') != want['kind'] or (edge.get('description') or '') != want['description']:
            ops['patch'].append(dict(uid=edge['uid'], slug=slug, kind=want['kind'], description=want['description']))
    for slug in sorted(by_slug):
        ops['delete'].append(dict(uid=by_slug[slug]['uid'], slug=slug))
    return ops


def dependencies_of(edges):
    """The O(dependencies) RETURN list: content only, the edge uids stay internal."""
    return [dict(parent=edge['parentCheck']['slug'], kind=edge.get('kind'),
                 description=edge.get('description') or '')
            for edge in edges or []]


def predicted_dependencies(desired):
    """The dependencies as they will read once the desired edges are applied."""
    return [dict(parent=slug, kind=desired[slug]['kind'], description=desired[slug]['description'])
            for slug in sorted(desired)]


def fail_dependency(module, error, action, slug):
    """Fail with the hints the dependency endpoints need."""
    msg = str(error)
    if error.code == 'DEPENDENCY_CROSS_ORG':
        msg += ': the parent check `{0}` was not found or belongs to another organization; ' \
               'reference the parent check by its slug'.format(slug)
    elif action == 'add' and error.status == 500:
        msg += ': known server issue - this dependency was previously deleted and the server cannot ' \
               're-create it; omit `dependencies` (unmanage) instead of clearing them'
    module.fail_json(msg=msg, status=getattr(error, 'status', None), code=getattr(error, 'code', None))


def read_dependencies(api, check_uid, module):
    """The outgoing dependency edges of a check, surfacing the server warnings."""
    data = api.request('GET', api.org_path('checks', check_uid, 'dependencies')).get('data') or {}
    for warning in data.get('warnings') or []:
        module.warn(warning.get('message') or warning.get('code') or 'dependency warning')
    return data.get('dependsOn') or []


def apply_dependencies(module, api, check_uid, desired, ops):
    """Create, update and delete the dependency edges. Returns the server state."""
    base = api.org_path('checks', check_uid, 'dependencies')
    for slug in ops['add']:
        want = desired[slug]
        try:
            api.request('POST', base, dict(parentCheckUid=want['uid'], kind=want['kind'],
                                           description=want['description']))
        except SolidPingError as e:
            if e.status == 409:
                # The server says the edge already exists: re-read the edges
                # and adopt the existing one instead of failing. Adopting
                # means patching it when the content differs, leaving it
                # alone when it already matches.
                edges = read_dependencies(api, check_uid, module)
                existing = None
                for edge in edges or []:
                    if edge.get('parentCheck', {}).get('slug') == slug:
                        existing = edge
                        break
                if existing is not None:
                    if existing.get('kind') != want['kind'] or (existing.get('description') or '') != want['description']:
                        api.request('PATCH', base + '/' + existing['uid'],
                                    dict(kind=want['kind'], description=want['description']))
                    continue
            fail_dependency(module, e, 'add', slug)
    for op in ops['patch']:
        try:
            api.request('PATCH', base + '/' + op['uid'], dict(kind=op['kind'], description=op['description']))
        except SolidPingError as e:
            fail_dependency(module, e, 'update', op['slug'])
    for op in ops['delete']:
        try:
            api.delete(base + '/' + op['uid'])
        except SolidPingError as e:
            fail_dependency(module, e, 'remove', op['slug'])
    return read_dependencies(api, check_uid, module)


def resolve_channel_ref(api, ref):
    """Uid of a notification channel given by uid or name."""
    channels = api.list(api.org_path('channels'))
    match = find_one(channels, 'name', ref, 'channels')
    if match is not None:
        return match['uid']
    if find_one(channels, 'uid', ref, 'channels') is None:
        raise SolidPingError('no notification channel with the uid or name `{0}`'.format(ref), status=404)
    return ref


def desired_channels(api, refs):
    """The O(channels) option resolved to uids. None when omitted: unmanaged."""
    if refs is None:
        return None
    out = []
    for ref in refs:
        uid = resolve_channel_ref(api, ref)
        if uid not in out:
            out.append(uid)
    return out


def read_channels(api, check_uid):
    """The uids of the channels the check notifies."""
    data = api.request('GET', api.org_path('checks', check_uid, 'integrations')) or {}
    return [channel.get('uid') for channel in (data.get('data') or []) if channel.get('uid')]


def set_channels(module, api, check_uid, uids):
    """Replace the notification routing of the check. Returns the read-back uids."""
    try:
        api.request('PUT', api.org_path('checks', check_uid, 'integrations'), dict(connectionUids=uids))
    except SolidPingError as e:
        module.fail_json(
            msg=str(e) + ': only notify-capable channels (webhook, email, chat) can be attached; reference '
                         'them as a `notification_channel` uid or name',
            status=getattr(e, 'status', None), code=getattr(e, 'code', None))
    return read_channels(api, check_uid)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        slug=dict(type='str'),
        uid=dict(type='str'),
        name=dict(type='str'),
        description=dict(type='str'),
        type=dict(type='str'),
        config=dict(type='dict'),
        config_sensitive=dict(type='dict', no_log=True),
        secrets_update=dict(type='str', default='on_create', choices=['on_create', 'always'], no_log=False),
        enabled=dict(type='bool'),
        period=dict(type='str'),
        regions=dict(type='list', elements='str'),
        placement=dict(type='str', choices=['pinned', 'auto']),
        region_count=dict(type='int'),
        labels=dict(type='dict'),
        check_group=dict(type='str'),
        escalation_policy_uid=dict(type='str'),
        degraded_enabled=dict(type='bool'),
        degraded_failures=dict(type='int'),
        degraded_failures_window=dict(type='int'),
        degraded_slow=dict(type='int'),
        degraded_slow_window=dict(type='int'),
        slow_threshold_ms=dict(type='int'),
        fail_quorum=dict(type='str'),
        flap_backoff_factor=dict(type='int'),
        flapping_window_seconds=dict(type='int'),
        max_recovery_multiplier=dict(type='int'),
        region_pool=dict(type='list', elements='str'),
        region_spread=dict(type='str'),
        reminder_interval_seconds=dict(type='int'),
        traceroute_on_failure=dict(type='str', choices=['inherit', 'on', 'off']),
        dependencies=dict(type='list', elements='dict', no_log=False),
        channels=dict(type='list', elements='str', no_log=False),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('slug', 'uid')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        ref = params['uid'] or params['slug']
        current = api.get_or_none(api.org_path('checks', ref))
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no check with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, check={})
            if not module.check_mode:
                api.delete(api.org_path('checks', current['uid']))
            module.exit_json(changed=True, check={}, diff=dict(before=current, after={}))

        desired = build_desired(api, params)
        secrets = params['config_sensitive'] or {}
        secret_keys = list(secrets)

        # Tails managed only when the option is set: omitted = unmanaged, no
        # read and no write. Resolving them before any write fails fast.
        dep_desired = desired_dependencies(api, params, module)
        chan_desired = desired_channels(api, params['channels'])

        if current is None:
            missing = [opt for opt in ('type', 'config') if params[opt] is None]
            if missing:
                module.fail_json(msg='creating a check needs: {0}'.format(', '.join(missing)))
            body = dict((k, v) for k, v in desired.items() if v is not None)
            body['type'] = params['type']
            body['config'] = dict(params['config'], **secrets)
            diff = dict(before={}, after=dict(body, config=mask_secrets(body['config'], secret_keys)))
            predicted = dict(body)
            if dep_desired is not None:
                predicted['dependencies'] = predicted_dependencies(dep_desired)
                diff['after']['dependencies'] = predicted_dependencies(dep_desired)
            if chan_desired is not None:
                predicted['channels'] = list(chan_desired)
                diff['after']['channels'] = sorted(chan_desired)
            if module.check_mode:
                module.exit_json(changed=True, check=predicted, diff=diff)
            created = api.request('POST', api.org_path('checks'), body)
            result = dict(created)
            if dep_desired is not None:
                result['dependencies'] = dependencies_of(apply_dependencies(
                    module, api, created['uid'], dep_desired, dependency_ops(dep_desired, [])))
            if chan_desired is not None:
                result['channels'] = set_channels(module, api, created['uid'], chan_desired)
            module.exit_json(changed=True, check=result, diff=diff)

        if params['type'] is not None and params['type'] != current.get('type'):
            module.fail_json(msg='the type of the check `{0}` is `{1}`: a check cannot change type, '
                                 'delete it and create it again'.format(current.get('slug'), current.get('type')))

        changes = changed_fields(current, desired, COMPARATORS)
        if secrets and (params['secrets_update'] == 'always' or 'config' in changes):
            changes['config'] = dict(params['config'] or {}, **secrets)
        if 'config' in changes and params['config'] is None:
            # Only secrets to send: start from the server config so nothing else moves.
            changes['config'] = dict(current.get('config') or {}, **secrets)

        # Tails: read the managed ones and compute their reconciliation (this
        # is also the check-mode prediction), write nothing yet.
        dep_ops = None
        deps_before = None
        tail_changed = False
        if dep_desired is not None:
            deps_before = read_dependencies(api, current['uid'], module)
            dep_ops = dependency_ops(dep_desired, deps_before)
            tail_changed = any(dep_ops.values())
        chan_before = None
        chan_changed = False
        if chan_desired is not None:
            chan_before = read_channels(api, current['uid'])
            chan_changed = not same_set(chan_desired, chan_before)
            tail_changed = tail_changed or chan_changed

        if not changes and not tail_changed:
            result = dict(current)
            if dep_desired is not None:
                result['dependencies'] = dependencies_of(deps_before)
            if chan_desired is not None:
                result['channels'] = chan_before
            module.exit_json(changed=False, check=result)

        diff = diff_of(current, changes)
        if 'config' in changes:
            diff['after']['config'] = mask_secrets(changes['config'], secret_keys)
        if dep_ops is not None and any(dep_ops.values()):
            diff['before']['dependencies'] = dependencies_of(deps_before)
            diff['after']['dependencies'] = predicted_dependencies(dep_desired)
        if chan_changed:
            diff['before']['channels'] = sorted(chan_before)
            diff['after']['channels'] = sorted(chan_desired)

        result = dict(current, **changes)
        if dep_desired is not None:
            result['dependencies'] = (predicted_dependencies(dep_desired) if dep_ops and any(dep_ops.values())
                                      else dependencies_of(deps_before))
        if chan_desired is not None:
            result['channels'] = list(chan_desired) if chan_changed else chan_before
        if module.check_mode:
            module.exit_json(changed=True, check=result, diff=diff)

        if changes:
            result = api.request('PATCH', api.org_path('checks', current['uid']), changes)
        else:
            result = dict(current)
        if dep_desired is not None:
            if dep_ops and any(dep_ops.values()):
                result['dependencies'] = dependencies_of(
                    apply_dependencies(module, api, current['uid'], dep_desired, dep_ops))
            else:
                result['dependencies'] = dependencies_of(deps_before)
        if chan_desired is not None:
            result['channels'] = set_channels(module, api, current['uid'], chan_desired) if chan_changed \
                else chan_before
        module.exit_json(changed=True, check=result, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
