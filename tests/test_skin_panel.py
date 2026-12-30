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

    def test_last_profile_check_cannot_restore_an_old_movie_position(self):
        checks = []
        snapshot = self.snapshot(120)

        def probe():
            checks.append(True)
            if len(checks) == limit:
                snapshot.identity.clear()
            return self.scope

        self.source._probe = probe
        limit = None
        self.assertEqual(details_panel(self.rows, self.selection, snapshot).state, 'resume')
        limit = len(checks)
        checks.clear()
        self.assertEqual(details_panel(self.rows, self.selection, snapshot), DetailsPanel('unavailable'))

    def test_first_card_probe_cannot_redirect_next_to_another_episode(self):
        from dataclasses import replace
        from test_native_next import NEXT
        from test_native_playback import EPISODE
        from test_native_series import row

        show = Title('show', EPISODE['show_trakt_id'], 'Series')
        listing = Playlist(3, 'Weekend', 'viewer', True, (show,))
        catalogue = PlaylistCatalogue('viewer', 1, [listing], lambda: self.scope)
        rows = HomeRows(catalogue)
        rows.pin(3)
        selection = open_details(rows, home_window(rows, 203), 3, 'show', show.id)
        base = self.snapshot(120)
        local = replace(base.local, identity=EPISODE, completed=True, position=None)
        series = [row(EPISODE, True, 31), row(NEXT, False, 32)]
        snapshot = replace(base, identity=EPISODE, local=local, successor=NEXT.copy(), series=series,
                           as_of=datetime(2026, 12, 29, tzinfo=timezone.utc))
        self.assertEqual(details_panel(rows, selection, snapshot).state, 'next')

        def redirect():
            snapshot.successor['episode'] = 2
            series[1] = row(snapshot.successor, False, 33)
            return self.scope

        catalogue._probe = redirect
        self.assertEqual(details_panel(rows, selection, snapshot), DetailsPanel('unavailable'))

    def test_loss_of_unpinned_playlist_does_not_hide_the_selected_card(self):
        movie = Title('movie', 7, 'Film')
        keep = Playlist(3, 'Weekend', 'viewer', True, (movie,))
        other = Playlist(4, 'Other', 'viewer', True, (movie,))
        catalogue = PlaylistCatalogue('viewer', 1, [keep, other], lambda: self.scope)
        rows = HomeRows(catalogue)
        rows.pin(3)
        selection = open_details(rows, home_window(rows, 202), 3, 'movie', 7)

        def revoke(*args):
            view = progress_for(*args)
            catalogue.revoke(4)
            return view

        with patch('tools.skin_panel.progress_for', side_effect=revoke):
            self.assertEqual(details_panel(rows, selection, self.snapshot(120)),
                             DetailsPanel('resume', 'Film', 'Resume at 2:00 · Local'))
