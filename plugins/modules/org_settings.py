#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: org_settings
short_description: Manage the settings of a SolidPing organization
version_added: 0.2.0
description:
  - Update the settings of the organization O(org). An organization always has settings, so there is
    no C(state) option.
  - Only the options set in the task are compared and changed.
  - Org admins only.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  registration_email_pattern:
    description:
      - Regular expression. A user who signs up with a matching email joins the organization.
        An empty string turns it off.
    type: str
  session_max_duration_seconds:
    description:
      - Longest a session of a member lasts, in seconds. V(0) goes back to the server default.
    type: int
  default_escalation_policy_uid:
    description:
      - Escalation policy of the checks that have none of their own, through their group or themselves.
        An empty string removes it.
    type: str
  traceroute_on_failure:
    description:
      - Capture a traceroute when a network failure opens an incident, for the checks whose
        C(traceroute_on_failure) is C(inherit).
    type: bool
  availability_exclude_maintenance:
    description:
      - Leave the results recorded during a maintenance window out of the availability of the dashboard,
        the API, the badges and the uptime report. Status pages and SLOs have their own setting.
    type: bool
  reminder_interval_seconds:
    description:
      - Reminder interval of the checks that set none. V(0) turns reminders off, otherwise 900 to 86400 seconds.
    type: int
  status_page_allowed_embed_origins:
    description:
      - Origins allowed to embed the public status pages in a frame, such as V(https://intranet.acme.com)
        or V(https://*.acme.com). At most 20. An empty list allows only SolidPing itself.
    type: list
    elements: str
  require_two_factor:
    description:
      - Require a second factor (an authenticator app or a passkey) from every member.
      - Turning it on fails when the user of O(token) has none, and emails the members who have none.
        It cannot be turned off while the server enforces it.
    type: bool
'''

EXAMPLES = r'''
- name: Require two-factor authentication and cap the sessions to a week
  fclairamb.solidping.org_settings:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    require_two_factor: true
    session_max_duration_seconds: 604800

- name: Let the intranet embed the status pages, and remind every hour
  fclairamb.solidping.org_settings:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    status_page_allowed_embed_origins:
      - https://intranet.acme.com
    reminder_interval_seconds: 3600
'''

RETURN = r'''
settings:
  description:
    - The settings as the server returns them. In check mode, the predicted settings.
  returned: always
  type: dict
  sample:
    registrationEmailPattern: ".*@acme\\.com$"
    sessionMaxDurationSeconds: 604800
    tracerouteOnFailure: true
    availabilityExcludeMaintenance: true
    reminderIntervalSeconds: 3600
    statusPageAllowedEmbedOrigins: [https://intranet.acme.com]
    requireTwoFactor: true
    requireTwoFactorEnforcedByServer: false
    membersWithoutTwoFactor: 0
    inheritingCheckCount: 4
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    diff_of,
    fail_api,
    same_set,
    same_value,
    solidping_argument_spec,
)

FIELDS = (
    ('registration_email_pattern', 'registrationEmailPattern'),
    ('session_max_duration_seconds', 'sessionMaxDurationSeconds'),
    ('default_escalation_policy_uid', 'defaultEscalationPolicyUid'),
    ('traceroute_on_failure', 'tracerouteOnFailure'),
    ('availability_exclude_maintenance', 'availabilityExcludeMaintenance'),
    ('reminder_interval_seconds', 'reminderIntervalSeconds'),
    ('status_page_allowed_embed_origins', 'statusPageAllowedEmbedOrigins'),
    ('require_two_factor', 'requireTwoFactor'),
)


def same_session(desired, current):
    """A duration of 0 or less is the server default, which the server omits."""
    if desired <= 0:
        return current is None
    return same_value(desired, current)


def main():
    argument_spec = dict(
        registration_email_pattern=dict(type='str'),
        session_max_duration_seconds=dict(type='int'),
        default_escalation_policy_uid=dict(type='str'),
        traceroute_on_failure=dict(type='bool'),
        availability_exclude_maintenance=dict(type='bool'),
        reminder_interval_seconds=dict(type='int'),
        status_page_allowed_embed_origins=dict(type='list', elements='str'),
        require_two_factor=dict(type='bool'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        reminder = params['reminder_interval_seconds']
        if reminder is not None and reminder != 0 and not 900 <= reminder <= 86400:
            module.fail_json(msg='reminder_interval_seconds must be 0 or between 900 and 86400, got {0}'.format(reminder))
        origins = params['status_page_allowed_embed_origins']
        if origins is not None and len(origins) > 20:
            module.fail_json(msg='status_page_allowed_embed_origins holds at most 20 origins')

        path = api.org_path('settings')
        current = api.request('GET', path)
        desired = dict((api_key, params[opt]) for opt, api_key in FIELDS)
        changes = changed_fields(current, desired, {
            'sessionMaxDurationSeconds': same_session,
            'statusPageAllowedEmbedOrigins': same_set,
        })
        if not changes:
            module.exit_json(changed=False, settings=current)

        diff = diff_of(current, changes)
        if module.check_mode:
            module.exit_json(changed=True, settings=dict(current, **changes), diff=diff)
        updated = api.request('PATCH', path, changes)
        module.exit_json(changed=True, settings=updated, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
