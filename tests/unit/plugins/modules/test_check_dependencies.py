# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import SolidPingError
from ansible_collections.fclairamb.solidping.plugins.modules import check


def edge(uid, slug, kind='hard', description=''):
    return dict(uid=uid, parentCheck=dict(uid=slug + '-uid', slug=slug), kind=kind, description=description)


def want(slug, kind='hard', description=''):
    return dict(uid=slug, kind=kind, description=description)


def test_no_ops_when_in_sync():
    desired = {'db': want('db')}
    current = [edge('e1', 'db')]
    ops = check.dependency_ops(desired, current)
    assert ops == dict(add=[], patch=[], delete=[])


def test_adds_missing_edges():
    desired = {'db': want('db'), 'dns': want('dns', kind='soft')}
    ops = check.dependency_ops(desired, [])
    assert ops['add'] == ['db', 'dns']
    assert ops['patch'] == []
    assert ops['delete'] == []


def test_patches_changed_edges_only():
    desired = {'db': want('db', kind='soft', description='now soft'), 'dns': want('dns')}
    current = [edge('e1', 'db'), edge('e2', 'dns')]
    ops = check.dependency_ops(desired, current)
    assert ops['add'] == []
    assert ops['patch'] == [dict(uid='e1', slug='db', kind='soft', description='now soft')]
    assert ops['delete'] == []


def test_empty_description_matches_missing_description():
    desired = {'db': want('db', description='')}
    current = [edge('e1', 'db')]  # the server omits the key when there is no note
    ops = check.dependency_ops(desired, current)
    assert ops == dict(add=[], patch=[], delete=[])


def test_deletes_extra_edges():
    desired = {}
    current = [edge('e1', 'db'), edge('e2', 'dns')]
    ops = check.dependency_ops(desired, current)
    assert ops['add'] == []
    assert ops['patch'] == []
    assert [op['slug'] for op in ops['delete']] == ['db', 'dns']
    assert [op['uid'] for op in ops['delete']] == ['e1', 'e2']


def test_comparison_is_by_parent_slug_not_edge_uid():
    desired = {'db': want('db')}
    current = [edge('a-brand-new-uid', 'db')]
    ops = check.dependency_ops(desired, current)
    assert ops == dict(add=[], patch=[], delete=[])


def test_dependencies_of_returns_content_only():
    edges = [edge('e1', 'db', kind='soft', description='careful')]
    assert check.dependencies_of(edges) == [
        dict(parent='db', kind='soft', description='careful')]


def test_dependencies_of_empty_is_empty_list():
    assert check.dependencies_of([]) == []
    assert check.dependencies_of(None) == []


def test_predicted_dependencies_is_sorted_by_slug():
    desired = {'web': want('web'), 'db': want('db', kind='soft', description='note')}
    assert check.predicted_dependencies(desired) == [
        dict(parent='db', kind='soft', description='note'),
        dict(parent='web', kind='hard', description=''),
    ]


class FakeAPI(object):
    """Records the calls on the dependency endpoints of one check."""

    def __init__(self, edges=None):
        self.edges = list(edges or [])
        self.calls = []

    def org_path(self, *segments):
        return '/' + '/'.join(segments)

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == 'GET':
            return dict(data=dict(dependsOn=self.edges, dependedOnBy=[], warnings=[]))
        if method == 'POST':
            edge = dict(uid='new-' + body['parentCheckUid'], parentCheck=dict(
                uid=body['parentCheckUid'], slug=body['parentCheckUid']),
                kind=body['kind'], description=body.get('description') or '')
            self.edges.append(edge)
            return edge
        if method == 'PATCH':
            uid = path.rsplit('/', 1)[-1]
            for e in self.edges:
                if e['uid'] == uid:
                    e['kind'] = body['kind']
                    e['description'] = body.get('description') or ''
            return None
        raise AssertionError('unexpected method ' + method)

    def delete(self, path):
        uid = path.rsplit('/', 1)[-1]
        self.calls.append(('DELETE', path, None))
        self.edges = [e for e in self.edges if e['uid'] != uid]


class FakeModule(object):
    def __init__(self):
        self.warnings = []

    def warn(self, message):
        self.warnings.append(message)

    def fail_json(self, **kwargs):
        raise AssertionError('fail_json: ' + str(kwargs.get('msg')))


def test_apply_dependencies_creates_updates_and_deletes():
    api = FakeAPI([edge('e1', 'db')])
    desired = {'dns': want('dns', kind='soft', description='resolver'), 'db': want('db', kind='soft')}
    ops = check.dependency_ops(desired, api.edges)
    result = check.dependencies_of(check.apply_dependencies(
        FakeModule(), api, 'child', desired, ops))

    assert [call[0] for call in api.calls] == ['POST', 'PATCH', 'GET']
    assert result == [dict(parent='db', kind='soft', description=''),
                      dict(parent='dns', kind='soft', description='resolver')]


def test_apply_dependencies_with_no_ops_only_reads():
    api = FakeAPI([edge('e1', 'db')])
    desired = {'db': want('db')}
    check.apply_dependencies(FakeModule(), api, 'child', desired, check.dependency_ops(desired, api.edges))
    assert [call[0] for call in api.calls] == ['GET']


class FakeAPIWith409(FakeAPI):
    """The first POST answers 409, as when the edge already exists."""

    def request(self, method, path, body=None):
        if method == 'POST' and not any(call[0] == 'POST' for call in self.calls):
            self.calls.append(('POST', path, body))
            raise SolidPingError('POST ' + path + ': conflict', status=409)
        return super(FakeAPIWith409, self).request(method, path, body)


def test_409_adopt_adopts_a_matching_edge():
    api = FakeAPIWith409([edge('e1', 'db')])
    desired = {'db': want('db')}
    result = check.dependencies_of(check.apply_dependencies(
        FakeModule(), api, 'child', desired, check.dependency_ops(desired, [])))
    assert [call[0] for call in api.calls] == ['POST', 'GET', 'GET']
    assert result == [dict(parent='db', kind='hard', description='')]


def test_409_adopt_patches_a_differing_edge():
    api = FakeAPIWith409([edge('e1', 'db', kind='hard', description='old')])
    desired = {'db': want('db', kind='soft', description='now soft')}
    result = check.dependencies_of(check.apply_dependencies(
        FakeModule(), api, 'child', desired, check.dependency_ops(desired, [])))
    assert [call[0] for call in api.calls] == ['POST', 'GET', 'PATCH', 'GET']
    assert result == [dict(parent='db', kind='soft', description='now soft')]
