#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: slo
short_description: Manage a SolidPing service level objective
version_added: 0.2.0
description:
  - Create, update or delete a service level objective (SLO) measuring the error budget of one check
    or one check group, and tune its two built-in burn-rate alert policies.
  - The SLO is identified by O(uid), O(slug) or O(name).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the SLO, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing SLO. Takes precedence over O(slug) and O(name).
    type: str
  slug:
    description:
      - URL-friendly identifier of the SLO, unique in the organization.
        Derived from O(name) by the server when omitted on creation.
    type: str
  name:
    description:
      - Display name of the SLO. Required to create an SLO (O(state=absent) accepts the name alone).
        Finds the SLO when neither O(uid) nor O(slug) is set.
    type: str
  check_uid:
    description:
      - UID or slug of the check the SLO measures. Exactly one of O(check_uid) and O(check_group_uid) is required;
        writing the other one switches the scope of the SLO (the server clears the previous side).
      - The scope cannot be cleared, only switched (an SLO always watches exactly one check or one check group).
    type: str
  check_group_uid:
    description:
      - UID or slug of the check group the SLO measures. Exactly one of O(check_uid) and O(check_group_uid) is required;
        writing the other one switches the scope of the SLO (the server clears the previous side).
    type: str
  target_pct:
    description:
      - Availability target in percent, above 0 and at most 100. The server defaults to 99.9.
    type: float
  timezone:
    description:
      - IANA timezone the error budget resets in. The server defaults to V(UTC).
    type: str
  exclude_maintenance:
    description:
      - Exclude maintenance windows from the measurement. The server defaults to V(true).
    type: bool
  enabled:
    description:
      - Whether the SLO is measured. The server defaults to V(true).
    type: bool
  alert_policy:
    description:
      - Tuning of the built-in burn-rate alert policies, at most two entries, one per O(alert_policy[].kind)
        (V(fast) and V(slow)). The two policies are created by the server with the SLO and can be tuned
        but never created or deleted.
      - When omitted, the policies are left unmanaged (out-of-band tuning never shows as drift).
        When set, every listed policy is reconciled field by field on each run, and removing the option
        later does not reset the policies.
      - Fields of an entry follow the server value once written. Each run only patches the fields
        whose value differs, so an unchanged policy is never sent again.
    type: list
    elements: dict
    suboptions:
      kind:
        description:
          - Which built-in policy to tune, V(fast) or V(slow).
        type: str
        choices: [fast, slow]
        required: true
      enabled:
        description:
          - Whether the policy opens incidents. The server defaults to V(false).
        type: bool
      long_window_seconds:
        description:
          - Long window in seconds, from 1 to 604800, and at least O(alert_policy[].short_window_seconds).
            Server defaults are 3600 (fast) and 21600 (slow).
        type: int
      short_window_seconds:
        description:
          - Short window in seconds, at least 1 and at most O(alert_policy[].long_window_seconds).
            Server defaults are 300 (fast) and 1800 (slow).
        type: int
      threshold:
        description:
          - Burn rate over the two windows that opens an incident, above 0.
            Server defaults are 14.4 (fast) and 6 (slow).
        type: float
      severity:
        description:
          - Severity of the incidents the policy opens. Server defaults are V(critical) (fast) and V(warning) (slow).
        type: str
        choices: [critical, warning]
      min_samples:
        description:
          - Minimum number of samples in each window before the policy evaluates. The server defaults to 3.
        type: int
'''

EXAMPLES = r'''
- name: SLO on one check
  fclairamb.solidping.slo:
    name: acme.com availability
    check_uid: acme.com
    target_pct: 99.9

- name: SLO on a check group with tuned burn-rate alerts
  fclairamb.solidping.slo:
    name: Production SLO
    check_group_uid: production
    timezone: Europe/Paris
    alert_policy:
      - kind: fast
        enabled: true
        threshold: 10
        severity: critical
      - kind: slow
        enabled: true
        threshold: 3

- name: Move the SLO to another check
  fclairamb.solidping.slo:
    uid: 67cde8b2-c163-4df6-b913-402c32d1a1cc
    name: Production SLO
    check_uid: acme.com

- name: Delete the SLO
  fclairamb.solidping.slo:
    slug: production-slo
    state: absent
'''

RETURN = r'''
slo:
  description:
    - The SLO as the server returns it. In check mode, the predicted SLO.
    - When O(alert_policy) is set, C(alert_policies) holds the state of the two burn-rate policies.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 67cde8b2-c163-4df6-b913-402c32d1a1cc
    name: Production SLO
    slug: production-slo
    checkGroupUid: 56efa334-664b-494a-9c4e-09184d00d9e8
    checkGroupName: Production
    targetPct: 99.9
    timezone: UTC
    excludeMaintenance: true
    enabled: true
    burning: false
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    diff_of,
    fail_api,
    find_one,
    same_value,
    solidping_argument_spec,
)

POLICY_FIELDS = (
    ('enabled', 'enabled', 'bool'),
    ('long_window_seconds', 'longWindowSeconds', 'int'),
    ('short_window_seconds', 'shortWindowSeconds', 'int'),
    ('threshold', 'threshold', 'float'),
    ('severity', 'severity', 'str'),
    ('min_samples', 'minSamples', 'int'),
)


# Server defaults for the two burn-rate policies of a new SLO (SRE workbook).
POLICY_DEFAULTS = {
    'fast': dict(enabled=False, longWindowSeconds=3600, shortWindowSeconds=300,
                 threshold=14.4, severity='critical', minSamples=3),
    'slow': dict(enabled=False, longWindowSeconds=21600, shortWindowSeconds=1800,
                 threshold=6, severity='warning', minSamples=3),
}


def desired_alert_policies(entries):
    """Desired policy tuning keyed by kind: None (unmanaged) or {kind: {api key: value}}."""
    if entries is None:
        return None
    out = {}
    for entry in entries:
        want = {}
        for option, api, dummy in POLICY_FIELDS:
            if entry.get(option) is not None:
                want[api] = entry[option]
        out[entry['kind']] = want
    return out


def policy_diff(current, want):
    """The API-key/value changes of one policy, sending only what differs."""
    out = {}
    for api, value in want.items():
        if not same_value(value, current.get(api)):
            out[api] = value
    return out


def summarize_policy(policy):
    keep = ('uid', 'kind', 'enabled', 'longWindowSeconds', 'shortWindowSeconds', 'threshold', 'severity', 'minSamples')
    return dict((k, policy.get(k)) for k in keep)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        slug=dict(type='str'),
        name=dict(type='str'),
        check_uid=dict(type='str'),
        check_group_uid=dict(type='str'),
        target_pct=dict(type='float'),
        timezone=dict(type='str'),
        exclude_maintenance=dict(type='bool'),
        enabled=dict(type='bool'),
        alert_policy=dict(type='list', elements='dict', options=dict(
            kind=dict(type='str', choices=['fast', 'slow'], required=True),
            enabled=dict(type='bool'),
            long_window_seconds=dict(type='int'),
            short_window_seconds=dict(type='int'),
            threshold=dict(type='float'),
            severity=dict(type='str', choices=['critical', 'warning']),
            min_samples=dict(type='int'),
        )),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('uid', 'slug', 'name')],
        mutually_exclusive=[('check_uid', 'check_group_uid')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    target_pct = params['target_pct']
    if target_pct is not None and not (0 < target_pct <= 100):
        module.fail_json(msg='target_pct must be greater than 0 and at most 100')
    kinds = [entry['kind'] for entry in params['alert_policy'] or []]
    if len(kinds) != len(set(kinds)):
        module.fail_json(msg='alert_policy accepts one entry per kind (fast, slow)')
    for entry in params['alert_policy'] or []:
        long_w = entry.get('long_window_seconds')
        short_w = entry.get('short_window_seconds')
        if long_w is not None and not (1 <= long_w <= 604800):
            module.fail_json(msg='alert_policy.long_window_seconds must be between 1 and 604800')
        if short_w is not None and short_w < 1:
            module.fail_json(msg='alert_policy.short_window_seconds must be at least 1')
        if long_w is not None and short_w is not None and short_w > long_w:
            module.fail_json(msg='alert_policy.short_window_seconds must be at most alert_policy.long_window_seconds')
        if entry.get('threshold') is not None and entry['threshold'] < 0.0001:
            module.fail_json(msg='alert_policy.threshold must be at least 0.0001')
        if entry.get('min_samples') is not None and entry['min_samples'] < 1:
            module.fail_json(msg='alert_policy.min_samples must be at least 1')

    try:
        current = None
        if params['uid'] or params['slug']:
            current = api.get_or_none(api.org_path('slos', params['uid'] or params['slug']))
        else:
            current = find_one(api.list(api.org_path('slos')), 'name', params['name'], 'SLOs')
        if current is None and params['uid']:
            module.fail_json(msg='no SLO with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, slo={})
            if not module.check_mode:
                api.delete(api.org_path('slos', current['uid']))
            module.exit_json(changed=True, slo={},
                             diff=dict(before=dict(name=current.get('name'), slug=current.get('slug')), after={}))

        desired = {
            'name': params['name'],
            'slug': params['slug'],
            'targetPct': target_pct,
            'timezone': params['timezone'],
            'excludeMaintenance': params['exclude_maintenance'],
            'enabled': params['enabled'],
        }
        policies = desired_alert_policies(params['alert_policy'])

        if current is None:
            if params['name'] is None:
                module.fail_json(msg='creating an SLO needs: name')
            if not params['check_uid'] and not params['check_group_uid']:
                module.fail_json(msg='creating an SLO needs exactly one of: check_uid, check_group_uid')
            body = dict((k, v) for k, v in desired.items() if v is not None)
            if params['check_uid']:
                body['checkUid'] = api.resolve_check_uid(params['check_uid'])
            else:
                body['checkGroupUid'] = api.resolve_check_group_uid(params['check_group_uid'])
            after = dict(body)
            after.setdefault('targetPct', 99.9)
            after.setdefault('timezone', 'UTC')
            after.setdefault('excludeMaintenance', True)
            after.setdefault('enabled', True)
            diff = dict(before={}, after=after)
            if policies is not None:
                predicted = predicted_policies(policies)
                after['alert_policies'] = [predicted[k] for k in sorted(predicted)]
            if module.check_mode:
                module.exit_json(changed=True, slo=after, diff=diff)
            try:
                slo = api.request('POST', api.org_path('slos'), body)
            except SolidPingError as e:
                if e.status == 402 or e.code == 'QUOTA_EXCEEDED':
                    module.fail_json(msg='the organization reached its SLO quota (delete an unused SLO or raise '
                                         'maxSlos), the server answered: {0}'.format(e))
                raise
            policy_changes = {}
            if policies is not None:
                policy_changes = predict_policy_changes(api, slo['uid'], policies)
                for kind, change in sorted(policy_changes.items()):
                    diff['before']['alert_policy.{0}'.format(kind)] = change['before']
                    diff['after']['alert_policy.{0}'.format(kind)] = change['after']
                if policy_changes:
                    apply_policy_changes(api, slo['uid'], policy_changes)
            module.exit_json(changed=True, slo=after_policies(api, slo, policies), diff=diff)

        scope_changes = {}
        if params['check_uid']:
            check_uid = api.resolve_check_uid(params['check_uid'])
            if not same_value(check_uid, current.get('checkUid')):
                scope_changes['checkUid'] = check_uid
        if params['check_group_uid']:
            check_group_uid = api.resolve_check_group_uid(params['check_group_uid'])
            if not same_value(check_group_uid, current.get('checkGroupUid')):
                scope_changes['checkGroupUid'] = check_group_uid
        changes = changed_fields(current, desired)
        changes.update(scope_changes)

        policy_changes = {}
        if policies is not None:
            policy_changes = predict_policy_changes(api, current['uid'], policies)

        if not changes and not policy_changes:
            module.exit_json(changed=False, slo=after_policies(api, current, policies))

        diff = diff_of(current, changes)
        for kind, change in sorted(policy_changes.items()):
            diff['before']['alert_policy.{0}'.format(kind)] = change['before']
            diff['after']['alert_policy.{0}'.format(kind)] = change['after']
        if module.check_mode:
            predicted = dict(current)
            predicted.update(changes)
            for kind, change in policy_changes.items():
                predicted.setdefault('alert_policies', []).append(dict(change['after'], kind=kind))
            module.exit_json(changed=True, slo=predicted, diff=diff)

        slo = current
        if changes:
            slo = api.request('PATCH', api.org_path('slos', current['uid']), changes)
        if policy_changes:
            apply_policy_changes(api, current['uid'], policy_changes)
        module.exit_json(changed=True, slo=after_policies(api, slo, policies), diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


def predicted_policies(policies):
    """Check-mode prediction of the policies of a new SLO: server defaults + desired."""
    out = {}
    for kind, want in policies.items():
        merged = dict(POLICY_DEFAULTS[kind])
        merged.update(want)
        merged['kind'] = kind
        out[kind] = dict((k, merged.get(k)) for k in ('kind', 'enabled', 'longWindowSeconds',
                                                      'shortWindowSeconds', 'threshold', 'severity',
                                                      'minSamples'))
    return out


def predict_policy_changes(api, slo_uid, policies):
    """For each desired kind, the fields that differ from the server policy."""
    current = policy_by_kind(api, slo_uid)
    out = {}
    for kind, want in policies.items():
        policy = current.get(kind)
        if policy is None:
            raise SolidPingError('the server returned no `{0}` alert policy for this SLO'.format(kind))
        change = policy_diff(policy, want)
        if not change:
            continue
        after = dict(policy)
        after.update(change)
        out[kind] = dict(uid=policy['uid'], change=change, before=summarize_policy(policy),
                         after=dict(summarize_policy(policy), **change))
    return out


def apply_policy_changes(api, slo_uid, policy_changes):
    for kind, change in policy_changes.items():
        api.request('PATCH', api.org_path('slos', slo_uid, 'alert-policies', change['uid']), change['change'])


def policy_by_kind(api, slo_uid):
    """The two policies of the SLO keyed by kind (a GET materializes missing ones server-side)."""
    return dict((p['kind'], p) for p in api.list(api.org_path('slos', slo_uid, 'alert-policies')))


def after_policies(api, slo, policies):
    """The SLO to return, with the state of the policies when they are managed."""
    if policies is None:
        return slo
    slo = dict(slo)
    slo['alert_policies'] = [summarize_policy(p)
                             for p in api.list(api.org_path('slos', slo['uid'], 'alert-policies'))]
    return slo


if __name__ == '__main__':
    main()
