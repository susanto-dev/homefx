"""Compare synthetic GitHub exports without contacting a registry or GitHub."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import check_sbom


def package(kind, name, version):
    locator = f'pkg:{kind}/{name}@{version}'
    return {'name': name, 'versionInfo': version,
            'externalRefs': [{'referenceType': 'purl', 'referenceLocator': locator}]}


class GraphTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'private.json'
        self.lock = ('pypi', 'some-tool', '2.0')
        self.action = ('githubactions', 'actions/example', 'b' * 40)
        root = package('github', 'susanto-dev/homefx', 'main')
        root['name'] = check_sbom.PROJECT
        self.packages = [root, package(*self.lock), package(*self.action)]
        self.graph = {'name': check_sbom.PROJECT, 'spdxVersion': 'SPDX-2.3', 'packages': self.packages}

    def check(self, status):
        output = StringIO()
        with patch.object(check_sbom, 'local_pins', return_value={self.lock, self.action}), redirect_stdout(output):
            self.assertEqual(check_sbom.main([str(self.path)]), status)
        self.assertNotIn('private', output.getvalue())
        return output.getvalue()

    def test_wrapped_export_deduplicates_shared_pins_and_normalizes_names(self):
        self.packages.append(package('pypi', 'Some_Tool', '2.0'))
        self.path.write_text(json.dumps({'sbom': self.graph}))
        self.assertIn('Matched 2 of 2', self.check(0))

    def test_extra_version_with_current_pin_present_is_still_drift(self):
        self.packages.append(package('pypi', 'some-tool', '1.9'))
        self.path.write_text(json.dumps(self.graph))
        output = self.check(1)
        self.assertIn('Matched 2 of 2', output)
        self.assertIn('other version of pypi some-tool', output)
        self.assertIn('packages[3]', output)

    def test_unknown_graph_package_and_missing_action_are_separate(self):
        self.packages[-1] = package('githubactions', 'private/repo', 'private')
        self.path.write_text(json.dumps(self.graph))
        output = self.check(1)
        self.assertIn('Missing from graph: githubactions actions/example@' + self.action[2], output)
        self.assertIn('unlisted package at packages[2]', output)

    def test_reject_incomplete_mismatched_or_ambiguous_exports(self):
        self.check(2)
        for value in (dict(self.graph, name='private'), dict(self.graph, packages=self.packages[1:]),
                      dict(self.graph, packages=[None]), {'sbom': []}, []):
            self.path.write_text(json.dumps(value))
            self.check(2)
        self.packages[1]['versionInfo'] = 'private'
        self.path.write_text(json.dumps(self.graph))
        self.check(2)
        for raw in (b'{"private":1,"private":2}', b'\xff', b' ' * (check_sbom.MAX_BYTES + 1)):
            self.path.write_bytes(raw)
            self.check(2)
