"""Refresh cost scales with the saved matches, without committing pending edits."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.skin_layout import _digest
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome


class RefreshCostTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.lists = [Playlist(i, f'List {i}', 'viewer', False, (Title('movie', i, 'Film'),))
                      for i in range(1, 101)]
        self.editor = SavedHome(self.path, self.catalogue())

    def catalogue(self):
        return PlaylistCatalogue('viewer', 2, self.lists, lambda: ('viewer', 2))

    def refresh(self, expected):
        with patch('tools.skin_restart._digest', wraps=_digest) as digest:
            self.editor.refresh(self.catalogue())
        self.assertLessEqual(digest.call_count, expected)

    def reopen(self):
        return SavedHome(self.path, self.catalogue()).rows.settings()

    def test_metadata_refresh_matches_early_hidden_pin_even_with_pending_unpin(self):
        rows = self.editor.rows
        rows.pin(2)
        rows.hide(2)
        self.editor.save()
        rows.unpin(2)
        rows.pin(100)
        self.lists[1] = replace(self.lists[1], name='New heading')
        self.refresh(2)
        self.assertEqual([row.id for row in rows.home()], [100])
        self.assertEqual([(row.name, visible) for row, visible in self.reopen()], [('New heading', False)])

    def test_early_match_does_not_skip_late_privacy_change_on_unsaved_pin(self):
        rows = self.editor.rows
        rows.pin(1)
        self.editor.save()
        rows.pin(100)
        self.lists[-1] = replace(self.lists[-1], private=True)
        self.refresh(1)
        self.assertEqual([row.id for row in rows.home()], [1])
        self.assertEqual([row.id for row, _ in self.reopen()], [1])

    def test_unsaved_layout_needs_no_storage_keys_but_rechecks_the_creator(self):
        self.editor.rows.pin(100)
        self.lists[-1] = replace(self.lists[-1], creator='different')
        self.refresh(0)
        self.assertEqual(self.editor.rows.settings(), ())
        self.assertEqual(self.reopen(), ())
