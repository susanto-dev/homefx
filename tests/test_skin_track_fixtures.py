"""Exact local embedded stream fixtures through the shared synthetic recorder."""
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_native_series import row
from test_skin_discovery import CLOUD, MEDIA
from test_skin_source import EPISODE, FILE, MOVIE, SECOND, local
from tools.skin_details import open_details
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_source import SkinSource
from tools.skin_subtitles import select_subtitle
from tools.skin_tabs import SkinTabs
from tools.skin_tracks import LocalTracks
from tools.skin_view import home_window


OTHER = dict(MOVIE, trakt_id=9)


class TrackFixtureTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        cards = Title('movie', 8, 'Sample'), Title('movie', 9, 'Other'), Title('show', 8, 'Series')
        listing = Playlist(5, 'Private', 'viewer', True, cards)
        catalogue = PlaylistCatalogue('viewer', 4, [listing], lambda: ('viewer', 4))
        self.editor = SavedHome(folder.name, catalogue)
        self.rows = self.editor.rows
        self.rows.pin(5)
        self.window = home_window(self.rows, 201)
        self.movie = open_details(self.rows, self.window, 5, 'movie', 8)
        self.entry = LocalTracks(MOVIE.copy(), FILE, ['en', 'fr'])
        self.fixtures = (self.entry, LocalTracks(OTHER, FILE, ('id',)),
                         LocalTracks(MOVIE, SECOND, ('de',)), LocalTracks(EPISODE, FILE, ('it',)))
        self.source = SkinSource(self.rows, lambda: False, track_fixtures=self.fixtures)

    def start(self, title=MOVIE, path=FILE, *, details=None, choice=None):
        state = self.source.choose(details or self.movie, choice or title, requested=True,
                                   local=[local(title, path)], picker=lambda *_: 0)
        self.assertEqual(state, 'accepted')
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        return handle

    def track(self, handle, picker):
        return select_subtitle(self.source, handle, picker, requested=True).state

    def test_home_then_search_same_file_other_movie_and_stale_callback(self):
        tabs = SkinTabs(self.editor, cancelled=lambda: False, track_fixtures=self.fixtures)
        video = tabs.video

        def start():
            panel = tabs.press('select').panel
            state, handle = video.request(panel, requested=True, scope='local',
                                          local=lambda title: [local(title)], prompt=lambda _: 0)
            self.assertEqual(state, 'accepted')
            handle.callback('onAVStarted')()
            return handle

        home = tabs.press('down')
        first = start()
        picker = Mock(return_value=1)
        self.assertEqual(video.track(first, picker, requested=True).state, 'selected')
        picker.assert_called_once_with(('1. en', '2. fr'))
        first.callback('onPlayBackStopped')()
        self.assertEqual(video.take_focus(first), home)
        for key in ('back', 'right', 'right', 'down'):
            tabs.press(key)
        tabs.active.edit(402, 'Other')
        result = tabs.active.flush()
        second = start()
        picker = Mock(return_value=0)
        self.assertEqual(video.track(first, picker, requested=True).state, 'stale')
        self.assertEqual(video.track(second, picker, requested=True).state, 'selected')
        picker.assert_called_once_with(('1. id',))
        self.assertEqual(video._source.selected_tracks, (1, 0))
        second.callback('onPlayBackStopped')()
        self.assertEqual(video.take_focus(second), result)

    def test_changed_file_miss_and_replay_never_reuse_previous_streams(self):
        for path, labels in ((FILE, ('1. en', '2. fr')), (SECOND, ('1. de',)),
                             ('/homefx-rehearsal/third.mp4', None), (FILE, ('1. en', '2. fr'))):
            handle = self.start(path=path)
            picker = Mock(return_value=0)
            if labels:
                self.assertEqual(self.track(handle, picker), 'selected')
                picker.assert_called_once_with(labels)
            else:
                self.assertEqual(self.track(handle, picker), 'unavailable')
                picker.assert_not_called()
            handle.callback('onPlayBackStopped')()
        self.assertEqual(self.source.selected_tracks, (0, 0, 0))

    def test_same_path_and_show_id_still_require_exact_episode(self):
        show = open_details(self.rows, self.window, 5, 'show', 8)
        following = dict(EPISODE, episode=4)
        view = SeriesSnapshot('viewer', 4, datetime(2026, 12, 1, tzinfo=timezone.utc),
                              [row(EPISODE, False, 44), row(following, False, 45)])
        picker = Mock(return_value=0)
        for index, title in enumerate((EPISODE, following)):
            choice = choose_episode(self.rows, show, lambda: view, lambda _: index)
            handle = self.start(title, details=show, choice=choice)
            self.assertEqual(self.track(handle, picker), 'unavailable' if index else 'selected')
            handle.callback('onPlayBackStopped')()
        picker.assert_called_once_with(('1. it',))

    def test_changed_streams_during_picker_and_changed_identity_before_picker(self):
        handle = self.start()

        def replace(_):
            self.entry.streams.reverse()
            return 0

        self.assertEqual(self.track(handle, replace), 'stale')
        self.entry.streams.reverse()
        self.entry.identity.update(OTHER)
        picker = Mock(return_value=0)
        self.assertEqual(self.track(handle, picker), 'stale')
        picker.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())

    def test_supplied_media_cannot_use_equivalent_local_file(self):
        fixture = LocalTracks(MOVIE, '/homefx-rehearsal/one.mp4', ('fr',))
        self.source = SkinSource(self.rows, lambda: False, track_fixtures=(fixture,))
        status = self.source.discover(self.movie, MOVIE, requested=True, local=None, cloud=None,
                                      scope='supplied', supplied=lambda _: [local(MOVIE, MEDIA)],
                                      picker=lambda *_: 0)
        self.assertEqual(status, 'accepted')
        handle = self.source.media_callbacks
        handle.callback('onAVStarted')()
        picker = Mock(return_value=0)
        self.assertEqual(self.track(handle, picker), 'stale')
        picker.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())

    def test_invalid_conflicting_or_duplicate_fixtures_rejected_without_readers(self):
        reader = Mock()
        for invalid in (reader, (reader,), (self.entry, LocalTracks(MOVIE, FILE, ('es',))),
                        (LocalTracks(dict(MOVIE, trakt_id=True), FILE, ()),),
                        (LocalTracks(MOVIE, MEDIA, ()),), (LocalTracks(MOVIE, CLOUD, ()),),
                        (LocalTracks(MOVIE, FILE, reader),), (LocalTracks(MOVIE, FILE, ['a'] * 65),)):
            with self.assertRaises(ValueError):
                SkinSource(self.rows, lambda: False, track_fixtures=invalid)
        with self.assertRaises(ValueError):
            SkinTabs(self.editor, cancelled=lambda: False, tracks=[], track_fixtures=self.fixtures)
        reader.assert_not_called()
