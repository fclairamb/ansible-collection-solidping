# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from ansible_collections.fclairamb.solidping.plugins.modules import escalation_policy as esc


def test_normalize_steps_drops_uids_and_positions():
    server = [{
        'uid': 's1', 'position': 0, 'delaySeconds': 60,
        'targets': [
            {'uid': 't1', 'type': 'user', 'targetUid': 'u1', 'position': 0},
            {'uid': 't2', 'type': 'all_admins', 'position': 1},
        ],
    }]
    desired = [{'delaySeconds': 60, 'targets': [{'type': 'all_admins'}, {'type': 'user', 'targetUid': 'u1'}]}]
    assert esc.normalize_steps(server) == esc.normalize_steps(desired)
    assert esc.normalize_steps(server) == [(60, frozenset([('user', 'u1'), ('all_admins', None)]))]


def test_normalize_steps_targets_are_unordered_steps_are_not():
    a = [{'delaySeconds': 0, 'targets': [{'type': 'user', 'targetUid': 'u1'}]},
         {'delaySeconds': 300, 'targets': [{'type': 'all_admins'}]}]
    swapped = [{'delaySeconds': 300, 'targets': [{'type': 'all_admins'}]},
               {'delaySeconds': 0, 'targets': [{'type': 'user', 'targetUid': 'u1'}]}]
    assert esc.normalize_steps(a) != esc.normalize_steps(swapped)
    a[0]['targets'].reverse()
    assert esc.normalize_steps(a) == esc.normalize_steps([
        {'delaySeconds': 0, 'targets': [{'type': 'user', 'targetUid': 'u1'}]},
        {'delaySeconds': 300, 'targets': [{'type': 'all_admins'}]},
    ])


def test_normalize_steps_empty_and_missing():
    assert esc.normalize_steps(None) == []
    assert esc.normalize_steps([]) == []
    assert esc.normalize_steps([{'delaySeconds': 0, 'targets': []}]) == [(0, frozenset())]
