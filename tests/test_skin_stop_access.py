"""Check stop permissions before storage without requiring an earlier pause."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_local_restart as video
import test_skin_local_episode as shows
from tools.skin_details import open_details
from tools.skin_local_progress import _stop_access
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_typing import TypingSearch
from tools.skin_view import home_window


class StopAccessTests(TestCase):
    def open(self, *, search=False):
        case = self.case = video.LocalRestartTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.probe = Mock(return_value=case.owner)
        items = (Title('movie', 10, 'Local film'), Title('show', 20, 'Series'))
        pin = Playlist(1, 'Private', video.ACCOUNT, True, items)
        self.catalogue = PlaylistCatalogue(*case.owner, [pin], self.probe)
        self.home = SavedHome(case.path, self.catalogue)
        rows = self.home.rows
        rows.pin(1)
        self.home.save()
        if search:
            self.tab = TypingSearch(rows)
            self.tab.edit(402, 'Alias')
            self.tab.flush()
            page = self.tab.search_trakt((Title('movie', 10, 'Public alias'),))
            self.selection = page.select(rows, 'movie', 10)
        else:
            self.selection = open_details(rows, home_window(rows, 202), 1, 'movie', 10)
        self.read = Mock(return_value=case.view)
        self.grant = dict(identity=case.movie.identity, generation=4, fixture=video.FILE, authorized=True)
        self.options = dict(episode=None, list_id=1 if search else None, home_scope=lambda: case.owner,
                            snapshot=case.preferences.widget_snapshot, read_list=self.read, grant=self.grant,
                            edition=video.CUT, at=video.NOW)

    def access(self, **changes):
        with self.home.rows._dialog_lock:
            return _stop_access(self.home, self.selection, self.case.restart, **dict(self.options, **changes))

    def test_first_stop_can_be_prepared_before_journal_exists_without_interactive_commit_probes(self):
        for search in (False, True):
            with self.subTest(search=search):
                self.open(search=search)
                restart = self.case.restart
                self.assertFalse(restart._path.exists())
                with patch.object(restart, 'read', side_effect=AssertionError):
                    identity, fixture, episode_id, current = self.access()
                    self.assertEqual((identity, fixture, episode_id), (self.case.movie.identity, video.FILE, None))
                    self.probe.reset_mock()
                    self.assertTrue(current())
                    self.probe.assert_not_called()
                    self.read.assert_called_once_with(self.case.ref)
                self.assertFalse(restart._path.exists())

    def test_requires_saved_visible_pin_and_explicit_search_list_before_video_read(self):
        self.open(search=True)
        for key in (None, True, 2):
            self.assertIsNone(self.access(list_id=key))
        self.assertIsNone(self.access(edition=''))
        self.assertIsNone(self.access(at=video.NOW.replace(tzinfo=None)))
        self.home.rows.hide(1)
        self.assertIsNone(self.access())
        self.read.assert_not_called()

    def test_local_commit_vetoes_withdrawal_even_if_the_title_still_matches(self):
        for change in ('layout', 'list', 'account', 'grant', 'visibility', 'guard'):
            with self.subTest(change=change):
                self.open(search=True)
                current = self.access()[3]
                if change == 'layout':
                    self.home.save()
                elif change == 'list':
                    self.case.preferences.save(video.ACCOUNT, [])
                elif change == 'account':
                    self.case.owner = ('another', 4)
                elif change == 'grant':
                    self.grant['fixture'] = '/homefx-rehearsal/replacement.mkv'
                elif change == 'visibility':
                    self.catalogue.revoke(1)
                else:
                    self.case.view['guard'] = lambda: None
                self.assertFalse(current())
                self.read.assert_called_once()

    def test_episode_replacement_at_identical_coordinates_fails_without_another_series_read(self):
        case = shows.SavedEpisodeProgressTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        with case.home.rows._dialog_lock:
            identity, fixture, episode_id, current = _stop_access(
                case.home, case.selection, case.restart, episode=case.episode, list_id=None,
                home_scope=lambda: case.scope, snapshot=case.video.preferences.widget_snapshot,
                read_list=case.read, grant=case.grant, edition=video.CUT, at=video.NOW)
            self.assertEqual((identity, fixture, episode_id),
                             (case.origin.identity, video.FILE, case.snapshot.series[1]['trakt_id']))
            case.series.reset_mock()
            self.assertTrue(current())
            case.snapshot.series[1].update(trakt_id=99, id='trakt:episode:99')
            self.assertFalse(current())
            case.series.assert_not_called()
            case.read.assert_called_once()
