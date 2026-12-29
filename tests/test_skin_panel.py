"""A progress change cannot carry private details into a different view."""
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import patch

from tools.resume_choice import Activity
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_panel import DetailsPanel, details_panel
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot, progress_for
from tools.skin_view import home_window


class PanelTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        listing = Playlist(3, 'Weekend', 'viewer', True, (Title('movie', 7, '[B]Film'),))
        self.source = PlaylistCatalogue('viewer', 1, [listing], lambda: self.scope)
        self.rows = HomeRows(self.source)
        self.rows.pin(3)
        self.selection = open_details(self.rows, home_window(self.rows, 202), 3, 'movie', 7)

    def snapshot(self, position):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        identity = dict(kind='movie', trakt_id=7)
        local = Activity('viewer', 1, identity, 'cut', 600, now, position, True)
        return ProgressSnapshot('viewer', 1, identity, 'cut', 600, now, local=local)

    def panel(self, position):
        return details_panel(self.rows, self.selection, self.snapshot(position))

    def test_update_and_clear_progress_before_return(self):
        self.assertEqual(self.panel(120), DetailsPanel('resume', '(B)Film', 'Resume at 2:00 · Local'))
        self.assertIn('3:00', self.panel(180).progress)
        self.assertEqual(details_panel(self.rows, self.selection), DetailsPanel('empty', '(B)Film'))
        self.assertEqual(self.selection.return_focus(self.rows)[1:], (0, 0))

    def test_revoked_during_progress(self):
        def revoke(*args):
            view = progress_for(*args)
            self.source.revoke(3)
            return view

        with patch('tools.skin_panel.progress_for', side_effect=revoke):
            self.assertEqual(self.panel(120), DetailsPanel('unavailable'))

    def test_switch_generation_discards_private_title_and_progress(self):
        self.assertEqual(self.panel(120).state, 'resume')
        self.scope = ('viewer', 2)
        self.assertEqual(self.panel(120), DetailsPanel('unavailable'))
