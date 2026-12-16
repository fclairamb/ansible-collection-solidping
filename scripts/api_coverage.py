# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Check that the collection keeps up with the SolidPing API.

api/openapi.yaml is the spec of SOLIDPING_VERSION (Makefile, bumped by Renovate; `make api`
downloads it). api/coverage.yaml classifies each of its operations: managed by a module, skipped
with a reason, or a known gap. Each request field of an operation a non-info module manages must
be one of its options (the snake_case form of the field, suboptions included), renamed, or
skipped with a reason.

Fails (exit 1) on what nobody has decided about yet: an operation or a request field the spec
gained, an entry that names something the spec or the collection no longer has. Known gaps are
printed and do not fail it.

Usage: python3 scripts/api_coverage.py [--gaps]
"""

from __future__ import absolute_import, division, print_function

import ast
import os
import re
import sys

import yaml

__metaclass__ = type

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
METHODS = ('get', 'post', 'put', 'patch', 'delete')


def load_yaml(path):
    with open(os.path.join(ROOT, path)) as f:
        return yaml.safe_load(f)


def snake_case(name):
    return re.sub(r'(?<!^)([A-Z])', r'_\1', name).lower()


def collect_properties(schemas, schema, into, depth=0):
    if not isinstance(schema, dict) or depth > 10:
        return
    ref = schema.get('$ref')
    if ref:
        collect_properties(schemas, schemas.get(ref.rsplit('/', 1)[-1]), into, depth + 1)
    for sub in schema.get('allOf') or []:
        collect_properties(schemas, sub, into, depth + 1)
    into.update((schema.get('properties') or {}).keys())


def load_operations(spec):
    schemas = (spec.get('components') or {}).get('schemas') or {}
    ops = {}
    for path, item in spec['paths'].items():
        for method, op in item.items():
            if method not in METHODS:
                continue
            body = ((op.get('requestBody') or {}).get('content') or {}).get('application/json') or {}
            fields = set()
            collect_properties(schemas, body.get('schema'), fields)
            ops[op['operationId']] = (method.upper(), path, sorted(fields))
    return ops


def collect_options(options, into):
    for name, option in (options or {}).items():
        into.add(name)
        into.update((option or {}).get('aliases') or [])
        collect_options((option or {}).get('suboptions'), into)


def module_options():
    """Map each module name to the set of its option names, suboptions included."""
    modules = {}
    directory = os.path.join(ROOT, 'plugins', 'modules')
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith('.py') or filename.startswith('_'):
            continue
        with open(os.path.join(directory, filename)) as f:
            tree = ast.parse(f.read())
        doc = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == 'DOCUMENTATION' for t in node.targets):
                doc = yaml.safe_load(ast.literal_eval(node.value))
        options = set()
        collect_options((doc or {}).get('options'), options)
        modules[filename[:-3]] = options
    return modules


def check(spec_ops, coverage, modules):
    problems = []
    gaps = []
    where = {}

    def classify(op, place):
        prev = where.get(op)
        if prev and (not prev.startswith('covered:') or not place.startswith('covered:')):
            problems.append('%s is classified twice in api/coverage.yaml: %s and %s' % (op, prev, place))
        where[op] = place
        if op not in spec_ops:
            problems.append('%s (%s) is not an operation of api/openapi.yaml: remove it from api/coverage.yaml' % (op, place))

    covered = coverage.get('covered') or {}
    for module, ops in covered.items():
        if module not in modules:
            problems.append('api/coverage.yaml: covered module %s is not a module of the collection' % module)
        for op in ops:
            classify(op, 'covered:' + module)

    for group in coverage.get('skipped') or []:
        if not (group.get('reason') or '').strip():
            problems.append('api/coverage.yaml: a skipped group has no reason')
        for op in group.get('operations') or []:
            classify(op, 'skipped')

    for group in coverage.get('gaps') or []:
        for op in group.get('operations') or []:
            classify(op, 'gap')
            gaps.append('%s (%s)' % (op, group.get('note')))

    for op in sorted(spec_ops):
        if op not in where:
            method, path, dummy = spec_ops[op]
            problems.append('%s (%s %s) is not classified in api/coverage.yaml: manage it with a module, '
                            'or list it under skipped (with a reason) or gaps' % (op, method, path))

    fields = coverage.get('fields') or {}
    for module, ops in covered.items():
        if module.endswith('_info') or module not in modules:
            continue
        options = modules[module]
        rules = fields.get(module) or {}
        rename, skip, field_gaps = rules.get('rename') or {}, rules.get('skip') or {}, rules.get('gaps') or {}
        seen = set()
        for op in ops:
            for field in spec_ops.get(op, (None, None, []))[2]:
                if field in seen or field in skip:
                    continue
                seen.add(field)
                if field in field_gaps:
                    gaps.append('%s.%s (%s)' % (module, field, field_gaps[field]))
                    continue
                option = rename.get(field, snake_case(field))
                if option not in options:
                    problems.append('%s: request field %r of %s has no option %r: add it, or rename, skip or list it '
                                    'as a gap under fields.%s in api/coverage.yaml' % (module, field, op, option, module))
        for field, option in rename.items():
            if option not in options:
                problems.append('api/coverage.yaml: %s renames %s to %r, which is not one of its options' % (module, field, option))

    for module in fields:
        if module not in covered:
            problems.append('api/coverage.yaml: fields.%s names a module that covers no operation' % module)

    return sorted(problems), sorted(gaps)


def main():
    spec_ops = load_operations(load_yaml('api/openapi.yaml'))
    problems, gaps = check(spec_ops, load_yaml('api/coverage.yaml'), module_options())
    if '--gaps' in sys.argv[1:]:
        for gap in gaps:
            print('known gap: ' + gap)
    for problem in problems:
        print('ERROR: ' + problem)
    print('%d operations, %d known gaps, %d problems' % (len(spec_ops), len(gaps), len(problems)))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
