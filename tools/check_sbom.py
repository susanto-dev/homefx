"""Compare a downloaded HomeFX GitHub SPDX package inventory to local pins offline.

Run with the security tools environment. Package agreement does not establish
graph freshness, transitive edges, artifact integrity or absence of advisories.
"""
import argparse
import json
from pathlib import Path
import re

if __package__:
    from . import check_dependencies
else:
    import check_dependencies

MAX_BYTES = 4 * 1024 * 1024
PROJECT = 'com.github.susanto-dev/homefx'


def local_pins():
    import yaml
    if __package__:
        from . import action_audit
    else:
        import action_audit

    pins = {('pypi', p['name'], p['version']) for p in check_dependencies.check()['packages']}
    try:
        report = action_audit.audit(check_dependencies.ROOT)
    except yaml.YAMLError:
        raise ValueError from None
    if report['errors'] or not report['references_checked']:
        raise ValueError
    for ref in report['references_checked']:
        repo, _, sha = action_audit.reference(ref)
        pins.add(('githubactions', repo.lower(), sha))
    return pins


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def graph_packages(path):
    path = path.absolute()
    check_dependencies._no_symlinks(path)
    if not path.is_file():
        raise ValueError
    with path.open('rb') as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError
    graph = data.get('sbom', data)
    if (not isinstance(graph, dict) or graph.get('name') != PROJECT
            or graph.get('spdxVersion') != 'SPDX-2.3' or not isinstance(graph.get('packages'), list)):
        raise ValueError

    found = {}
    root = False
    for index, package in enumerate(graph['packages']):
        if not isinstance(package, dict):
            raise ValueError
        name, version, refs = package.get('name'), package.get('versionInfo'), package.get('externalRefs')
        if (not isinstance(name, str) or not name or not isinstance(version, str) or not version
                or not isinstance(refs, list) or not all(isinstance(ref, dict) for ref in refs)):
            raise ValueError
        purls = [ref.get('referenceLocator') for ref in refs if ref.get('referenceType') == 'purl']
        if name == PROJECT:
            if root or version != 'main' or purls != ['pkg:github/susanto-dev/homefx@main']:
                raise ValueError
            root = True
            continue
        if purls == [f'pkg:pypi/{name}@{version}']:
            key = ('pypi', re.sub(r'[-_.]+', '-', name).lower(), version)
        elif purls == [f'pkg:githubactions/{name}@{version}']:
            key = ('githubactions', name.lower(), version)
        else:
            raise ValueError
        found.setdefault(key, index)
    if not root:
        raise ValueError
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    args = parser.parse_args(argv)
    try:
        graph = graph_packages(args.path)
        pins = local_pins()
    except (ImportError, ValueError, OSError, RecursionError):
        print('Cannot compare inventories. Check the HomeFX SPDX export, local pins and security tools.')
        return 2

    # Only display names and versions from reviewed local pins. Locate
    # unexpected graph entries by index without printing untrusted values.
    missing = pins - graph.keys()
    extra = graph.keys() - pins
    print(f'Matched {len(pins) - len(missing)} of {len(pins)} unique local pins.')
    for kind, name, version in sorted(missing):
        print(f'Missing from graph: {kind} {name}@{version}')
    known = {(kind, name) for kind, name, _ in pins}
    for key in sorted(extra):
        kind, name, _ = key
        label = f'other version of {kind} {name}' if (kind, name) in known else 'unlisted package'
        print(f'Graph only: {label} at packages[{graph[key]}]')
    return 1 if missing or extra else 0


if __name__ == '__main__':
    raise SystemExit(main())
