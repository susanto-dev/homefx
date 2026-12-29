"""Selected-list episode focus survives progress changes only on the originating route."""
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
from test_native_playback import FIXTURE, RecordingPlayer
from test_native_selection import source
from test_native_series import row
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class EpisodeReturnTests(TestCase):
    def setUp(self):
        self.data = episodes.EpisodeFilterTests()
        self.addCleanup(self.data.doCleanups)
        self.data.setUp()
        self.route = self.data.ref, self.data.item, 1, 'aired_unwatched'
        self.player = RecordingPlayer()
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        self.origin = EpisodeOrigin(self.route, self.read(), 0)
        self.assertEqual(self.origin.identity, dict(kind='episode', show_trakt_id=22, season=1, episode=3))

    def read(self):
        return self.data.library.widget_episodes(*self.route)

    def choose(self, picker=lambda _: 0):
        identity = self.origin.identity
        return self.session.choose(identity, [source(identity=identity)], picker, origin=self.origin)

    def test_same_coordinates_do_not_authorize_a_replaced_episode_id(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        for event in ('onAVStarted', 'onPlayBackEnded'):
            self.assertEqual(self.session.callbacks.callback(event)(), EventResult.ACCEPTED)
        title = self.origin.identity
        following = dict(title, episode=4)
        read = Mock(return_value=[row(title, True, 721), row(following, False, 722)])
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.session.current, following, read, prompt))
        read.assert_called_once_with(22)
        prompt.assert_not_called()
        self.assertEqual(self.session.return_index(self.session.current, self.route, self.read()), 0)

    def play_and_stop(self):
        calls = list(self.data.calls)
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        current = self.session.current
        self.assertIsNone(self.session.return_index(current, self.route, None))
        for event in ('onAVStarted', 'onPlayBackStopped'):
            self.assertEqual(self.session.callbacks.callback(event)(), EventResult.ACCEPTED)
        self.assertEqual(self.data.calls, calls)
        self.assertEqual(self.player.items, [FIXTURE])
        return current

    def test_progress_reorders_filtered_titles_once_without_extra_requests(self):
        current = self.play_and_stop()
        self.data.pauses.clear()
        self.data.library.clear()
        view = self.read()
        calls = list(self.data.calls)
        index = self.session.return_index(current, self.route, view)
        self.assertNotEqual(index, 0)
        self.assertEqual(view['items'][index]['episode'], 3)
        self.assertIsNone(self.session.return_index(current, self.route, view))
        self.assertEqual(self.data.calls, calls)

    def test_completion_drops_episode_without_selecting_neighbour(self):
        current = self.play_and_stop()
        self.data.progress[2]['completed'] = True
        self.data.library.clear()
        view = self.read()
        self.assertNotIn(3, [item['episode'] for item in view['items']])
        self.assertIsNone(self.session.return_index(current, self.route, view))

    def test_unrelated_candidate_and_revoked_list_cannot_start(self):
        picker = Mock(return_value=0)
        other = dict(self.origin.identity, episode=2)
        self.assertEqual(self.session.choose(other, [source(identity=other)], picker, origin=self.origin),
                         PlaybackResult.INVALID_INPUT)
        picker.assert_not_called()

        def deselect(_):
            self.data.library.select_lists([])
            return 0

        self.assertEqual(self.choose(deselect), PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [])
