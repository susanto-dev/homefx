"""Exercise scheduled graph checks with fabricated command results only."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

try:
    import yaml
except ImportError:
    yaml = None


@unittest.skipIf(yaml is None, 'Workflow structure checks require PyYAML; security job installs it')
class GraphWorkflowTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / '.github/workflows/security.yml'
        self.workflow = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        self.job = self.workflow['jobs']['actions']
        self.step, = (step for step in self.job['steps'] if 'tools.check_sbom' in step.get('run', ''))

    def test_only_scheduled_main_can_export_with_read_permissions(self):
        self.assertEqual(self.workflow['permissions'], {'contents': 'read'})
        self.assertNotIn('permissions', self.job)
        self.assertEqual(self.step['if'], "github.event_name == 'schedule' && "
                         "github.repository == 'susanto-dev/homefx' && github.ref == 'refs/heads/main'")
        self.assertEqual(self.step['env'], {'GH_TOKEN': '${{ github.token }}'})
        self.assertNotIn('continue-on-error', self.step)
        uploads = [step['with']['path'] for step in self.job['steps']
                   if step.get('uses', '').startswith('actions/upload-artifact@')]
        self.assertEqual(uploads, ['dist/action-audit/'])

    @unittest.skipUnless(shutil.which('bash'), 'The hosted security job uses bash')
    def test_only_inventory_drift_is_a_warning_and_snapshot_is_always_removed(self):
        self.assertEqual(self.step['shell'], 'bash')
        stubs = """
        gh() {
            [[ "$*" == "api repos/susanto-dev/homefx/dependency-graph/sbom" && "$GH_TOKEN" == fixture ]] || exit 91
            echo synthetic-private-data
            echo synthetic-private-data >&2
            return "$FETCH"
        }
        python() { "$INTERPRETER" -B "$@"; }
        """
        fake_check = """
import os
import sys
from pathlib import Path

def main():
    assert 'GH_TOKEN' not in os.environ
    assert Path(sys.argv[1]).read_text().strip() == 'synthetic-private-data'
    print('compared')
    return int(os.environ['CHECK'])
"""
        for fetch, check, expected in ((0, 0, 0), (0, 1, 0), (0, 2, 2), (1, 0, 1), (0, 'crash', 1)):
            with self.subTest(fetch=fetch, check=check), tempfile.TemporaryDirectory() as temp:
                tools = Path(temp) / 'tools'
                tools.mkdir()
                (tools / '__init__.py').touch()
                (tools / 'check_sbom.py').write_text(fake_check)
                work = Path(temp) / 'runner'
                work.mkdir()
                result = subprocess.run(['bash', '-eo', 'pipefail', '-c', stubs + self.step['run']],
                                        cwd=temp, env={'RUNNER_TEMP': str(work), 'GH_TOKEN': 'fixture',
                                                       'INTERPRETER': sys.executable,
                                                       'FETCH': str(fetch), 'CHECK': str(check)},
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, expected)
                self.assertEqual('compared' in result.stdout, not fetch)
                self.assertEqual('::warning::' in result.stdout, check == 1)
                self.assertNotIn('synthetic-private-data', result.stdout + result.stderr)
                self.assertEqual(list(work.iterdir()), [])
