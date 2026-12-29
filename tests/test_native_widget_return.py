"""Offline saved-list choices through the same recorder as Continue Watching."""
from unittest import TestCase
from unittest.mock import Mock

from widget_fixtures import WidgetDirectoryFixture
from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class WidgetReturnTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.player = RecordingPlayer()
        self.generation = 4
        self.recorder = RecordingSession(self.player, 4, lambda: False, lambda: self.generation)
        self.view = self.library.widget_list(self.ref)
        self.origin = ListOrigin(self.ref, self.view, 0)

    def choose(self, picker=lambda _: 0):
        identity = self.origin.identity
        return self.recorder.choose(identity, [source(identity=identity)], picker, origin=self.origin)

    def stop(self):
        for name in ('onAVStarted', 'onPlayBackStopped'):
            self.assertEqual(self.recorder.callbacks.callback(name)(), EventResult.ACCEPTED)

    def test_widget_reopens_on_same_movie_after_reorder_only_after_correlated_stop(self):
        calls = list(self.calls)
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        attempt = self.recorder.current
        self.assertIsNone(self.recorder.return_index(attempt, self.ref, self.view))
        self.stop()
        self.assertEqual(self.calls, calls)
        self.items.reverse()
        fresh = self.reopen().widget_list(self.ref)
        calls = list(self.calls)
        self.assertEqual(self.recorder.return_index(attempt, self.ref, fresh), 1)
        self.assertIsNone(self.recorder.return_index(attempt, self.ref, fresh))
        self.assertEqual(self.calls, calls)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_stale_callback_cannot_release_new_directory_attempt(self):
        self.origin = ListOrigin(self.ref, self.library.widget_list_page(self.ref, 1), 0)
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        stale = self.recorder.callbacks
        first = self.recorder.current
        self.stop()
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        current = self.recorder.current
        fresh = self.reopen().widget_list_page(self.ref, 1)
        self.assertEqual(stale.callback('onPlayBackStopped')(), EventResult.TERMINAL)
        self.assertIsNone(self.recorder.return_index(current, self.ref, fresh))
        self.stop()
        self.assertIsNone(self.recorder.return_index(first, self.ref, fresh))
        self.assertEqual(self.recorder.return_index(current, self.ref, fresh), 0)

    def test_confirmed_movie_must_match_and_access_must_survive_picker(self):
        picker = Mock(return_value=0)
        self.assertEqual(self.recorder.choose(MOVIE, [source()], picker, origin=self.origin),
                         PlaybackResult.INVALID_INPUT)
        picker.assert_not_called()

        def clear(_):
            self.preferences.clear_all()
            return 0

        self.assertEqual(self.choose(clear), PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [])

    def test_removed_movie_does_not_fall_back_to_show_or_reuse_old_view(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.stop()
        self.items.pop(0)
        fresh = self.reopen().widget_list(self.ref)
        attempt = self.recorder.current
        self.assertIsNone(self.recorder.return_index(attempt, self.ref, fresh))
        self.assertIsNone(self.recorder.return_index(attempt, self.ref, self.view))

    def test_uncertain_dispatch_needs_terminal_event_and_current_owner(self):
        self.player.on_play = Mock(side_effect=TimeoutError)
        self.assertEqual(self.choose(), PlaybackResult.START_UNCERTAIN)
        attempt = self.recorder.current
        self.assertIsNone(self.recorder.return_index(attempt, self.ref, self.view))
        self.assertEqual(self.recorder.callbacks.callback('onPlayBackError')(), EventResult.ACCEPTED)
        self.generation += 1
        self.assertIsNone(self.recorder.return_index(attempt, self.ref, self.view))
        self.assertEqual(self.player.items, [FIXTURE])
