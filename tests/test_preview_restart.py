"""Reopen historical synthetic rows in fresh processes using the current Preview ZIP."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import package

# Static inspection of retained Preview 0.17.1 (704224f2) and 0.17.4 (a8019eab).
# 0.17.1 state.save wrote this JSON shape before SQLite locking. Both releases
# share the catalogue IDs, list filter commands and widget URL format below.
# Do not import old code or generate these inputs using the current add-on.
PROFILE = (b'{"watched": {"m1": true, "m4": false, "e2": true}, '
           b'"selected": ["saved", "weekend"], "saved_movies": ["m3", "m1"]}')
BASE = 'plugin://plugin.video.homefx/?route='
SAVED = BASE + 'list&id=saved'
RELEASED = BASE + 'list&id=weekend&filter=released_unwatched'
UPCOMING = BASE + 'upcoming_movies'
WIDGETS = BASE + 'widgets'


class PreviewRestartTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.profile = root / 'profile' / 'plugin.video.homefx' / 'demo.json'
        self.profile.parent.mkdir(parents=True)
        self.profile.write_bytes(PROFILE)
        self.lock = self.profile.with_name('demo.json.lock.sqlite3')
        with ZipFile(package.build(output=root / 'build')) as archive:
            archive.extractall(root)
        self.install = root / 'plugin.video.homefx'

    def invoke(self, target, **options):
        child = subprocess.run(
            [sys.executable, '-I', str(ROOT / 'tests/preview_restart_invocation.py'),
             str(self.install), str(self.profile.parent)],
            input=json.dumps(dict(target=target, **options)), capture_output=True, text=True, timeout=20)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stderr, '')
        result = json.loads(child.stdout)
        self.assertEqual(result['messages'], [])
        return result

    def directory(self, target):
        before = self.profile.read_bytes()
        result = self.invoke(target)
        self.assertEqual(result['ends'], [[True, False]])
        self.assertEqual(result['refreshes'], 0)
        self.assertEqual(self.profile.read_bytes(), before)
        return result['rows']

    def selected_lists(self):
        return [row for row in self.directory(WIDGETS) if row['url'].startswith(BASE + 'list&')]

    def action(self, row, name, *, confirm=False):
        command = row['actions'][name]
        self.assertTrue(command.startswith('RunPlugin(' + BASE) and command.endswith(')'))
        return self.invoke(command[len('RunPlugin('):-1], confirm=confirm)

    def test_saved_filters_and_cancelled_edits_preserve_original_profile(self):
        folders = self.selected_lists()
        self.assertEqual([row['url'] for row in folders], [SAVED, BASE + 'list&id=weekend'])
        self.assertEqual(folders[1]['actions']['Released unwatched titles (demo)'],
                         'Container.Update(' + RELEASED + ')')
        self.assertCountEqual([row['title'] for row in self.directory(RELEASED)],
                              ['A Map of Quiet Stars', 'The Last Paper Boat'])
        self.assertEqual(self.directory(BASE + 'continue'), [])
        self.assertEqual([row['title'] for row in self.directory(BASE + 'next')], ['An Unopened Letter'])
        self.assertCountEqual([(row['title'], row['playcount']) for row in self.directory(SAVED)],
                              [('The Lantern Harbour', 1), ("Tomorrow's Orchard", 0)])
        future, = self.directory(UPCOMING)
        self.assertEqual(future['title'], "Tomorrow's Orchard")
        cancelled = self.invoke(BASE + 'select')
        self.assertEqual(cancelled['selections'][0]['preselect'], [0, 3])
        self.assertEqual(cancelled['refreshes'], 0)
        self.assertEqual(self.action(future, 'Remove from my movie list (demo)')['refreshes'], 0)
        self.assertEqual(self.profile.read_bytes(), PROFILE)
        self.assertFalse(self.lock.exists())

    def test_context_actions_and_picker_merge_edits_across_fresh_processes(self):
        # Keep both context commands from the original row while other fields change.
        titles = {row['title']: row for row in self.directory(RELEASED)}
        future, = self.directory(UPCOMING)
        self.assertFalse(self.lock.exists())
        marked = self.action(titles['A Map of Quiet Stars'], 'Mark watched (demo)')
        self.assertEqual(marked['refreshes'], 1)
        self.assertTrue(self.lock.is_file())
        self.assertEqual([row['title'] for row in self.directory(RELEASED)], ['The Last Paper Boat'])
        added = self.action(titles['The Last Paper Boat'], 'Add to my movie list (demo)')
        self.assertEqual(added['refreshes'], 1)
        self.assertEqual(self.invoke(BASE + 'select', choice=[2, 3])['refreshes'], 1)
        removed = self.action(future, 'Remove from my movie list (demo)', confirm=True)
        self.assertEqual(removed['refreshes'], 1)
        self.assertEqual(json.loads(self.profile.read_bytes()), {
            'watched': {'m1': True, 'm4': False, 'e2': True, 'm2': True},
            'selected': ['series', 'saved'], 'saved_movies': ['m1', 'm4']})
        self.assertEqual([row['url'] for row in self.selected_lists()],
                         [BASE + 'list&id=series', SAVED])
        self.assertEqual(self.directory(UPCOMING), [])
        self.assertCountEqual([row['title'] for row in self.directory(SAVED)],
                              ['The Lantern Harbour', 'The Last Paper Boat'])
