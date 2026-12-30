"""Only the chosen synthetic file can supply playback progress or completion."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import unittest
from unittest.mock import Mock

from test_native_next import evidence
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import SECOND, source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class PlayingFileTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.player.getPlayingFile = Mock(return_value=SECOND)
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4,
                                        playing_file=self.player.getPlayingFile)

    def choose(self):
        candidates = [source(FIXTURE, EPISODE), source(SECOND, EPISODE)]
        return self.session.choose(EPISODE, candidates, lambda _: 1)

    def event(self, name):
        return self.session.callbacks.callback(name)()

    def test_synchronous_start_checks_the_picked_file_and_allows_matching_completion(self):
        starts = []
        self.player.on_play = lambda: starts.append(self.event('onAVStarted'))
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.player.items, [SECOND])
        self.assertEqual(starts, [EventResult.ACCEPTED])
        self.player.getPlayingFile.assert_called_once_with()
        self.assertEqual(self.event('onPlayBackEnded'), EventResult.ACCEPTED)
        self.assertTrue(self.session.offer_next(self.session.current, evidence(), lambda _: True, evidence))

    def test_failed_file_check_inside_play_leaves_start_uncertain_until_tagged_stop(self):
        for value in (FIXTURE, TimeoutError('private')):
            with self.subTest(value=type(value).__name__):
                starts = []
                self.player.on_play = lambda events=starts: events.append(self.event('onAVStarted'))
                self.player.getPlayingFile.side_effect = [value]
                result = self.choose()
                self.assertEqual(starts, [EventResult.STALE])
                self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
                self.assertEqual(self.event('onPlayBackStopped'), EventResult.ACCEPTED)
                self.assertIsNone(self.session.current.stopped_bookmark())
                self.assertEqual(result, PlaybackResult.START_UNCERTAIN)
        self.assertEqual(self.player.items, [SECOND, SECOND])
        self.assertEqual(self.player.getPlayingFile.call_count, 2)

    def test_pending_file_check_cannot_block_acknowledgement_or_release_recorder(self):
        checking, release = Event(), Event()
        starts = []

        def verify():
            checking.set()
            if not release.wait(5):
                raise TimeoutError()
            return SECOND

        def play():
            starts.append(worker.submit(self.session.callbacks.callback('onAVStarted')))
            checking.wait(5)

        self.player.getPlayingFile.side_effect = verify
        self.player.on_play = play
        with ThreadPoolExecutor(max_workers=1) as worker:
            try:
                self.assertEqual(self.choose(), PlaybackResult.START_UNCERTAIN)
                self.assertTrue(checking.is_set())
                self.assertFalse(starts[0].done())
                self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
            finally:
                release.set()
            self.assertEqual(starts[0].result(), EventResult.ACCEPTED)
        self.assertEqual(self.session.current.snapshot().state, 'playing')
        self.assertEqual(self.player.items, [SECOND])
        self.player.getPlayingFile.assert_called_once_with()

    def test_unverified_start_requires_a_terminal_event_and_a_fresh_dispatch(self):
        for value in (FIXTURE, SECOND.upper(), SECOND.encode(), None, TimeoutError('private')):
            with self.subTest(result=type(value).__name__):
                self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
                self.player.getPlayingFile.side_effect = [value, SECOND]
                self.assertEqual(self.event('onAVStarted'), EventResult.STALE)
                self.assertEqual(self.event('onAVStarted'), EventResult.STALE)
                self.assertEqual(self.session.current.snapshot().state, 'waiting')
                self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
                self.assertEqual(self.event('onPlayBackError'), EventResult.ACCEPTED)
        self.player.getPlayingFile.side_effect = None
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)

    def test_switch_before_delivery_invalidates_even_the_earlier_partial_bookmark(self):
        for name in ('sample', 'onPlayBackPaused', 'onPlayBackResumed', 'onPlayBackEnded'):
            with self.subTest(event=name):
                self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
                self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)
                callbacks = self.session.callbacks
                self.assertEqual(callbacks.sample(10, 100)(), EventResult.ACCEPTED)
                if name == 'onPlayBackResumed':
                    self.assertEqual(self.event('onPlayBackPaused'), EventResult.ACCEPTED)
                pending = callbacks.sample(50, 100) if name == 'sample' else callbacks.callback(name)
                self.player.getPlayingFile.return_value = FIXTURE
                self.assertEqual(pending(), EventResult.STALE)
                self.player.getPlayingFile.return_value = SECOND
                self.assertEqual(self.event('onPlayBackEnded'), EventResult.STALE)
                prompt = Mock(return_value=True)
                self.assertFalse(self.session.offer_next(self.session.current, evidence(), prompt, evidence))
                prompt.assert_not_called()
                self.assertEqual(self.event('onPlayBackStopped'), EventResult.ACCEPTED)
                self.assertIsNone(self.session.current.stopped_bookmark())

    def test_same_file_replacement_before_delayed_start_needs_a_tagged_stop(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        pending = self.session.callbacks.callback('onAVStarted')
        other = RecordingPlayer()
        other.getPlayingFile = Mock(return_value=SECOND)
        self.session._player = self.session.current._player = other
        self.session._playing_file = self.session.current._playing_file = other.getPlayingFile
        self.assertEqual(pending(), EventResult.STALE)
        self.assertEqual(self.session.current.snapshot().state, 'waiting')
        self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.event('onPlayBackStopped'), EventResult.ACCEPTED)
        self.assertTrue(self.session.callbacks.terminal_accepted)
        other.getPlayingFile.assert_not_called()
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)

    def test_restoration_after_capture_cannot_revalidate_a_replaced_reader(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)
        callbacks = self.session.callbacks
        self.assertEqual(callbacks.sample(10, 100)(), EventResult.ACCEPTED)
        replacement = Mock(return_value=SECOND)
        self.session.current._playing_file = replacement
        sample = callbacks.sample(75, 100)
        self.session.current._playing_file = self.player.getPlayingFile
        self.assertEqual(sample(), EventResult.STALE)
        self.assertEqual(self.session.current.snapshot().position, 10)
        self.assertEqual(self.event('onPlayBackEnded'), EventResult.STALE)
        self.assertEqual(self.event('onPlayBackStopped'), EventResult.ACCEPTED)
        self.assertIsNone(self.session.current.stopped_bookmark())
        replacement.assert_not_called()

    def test_matching_file_reply_cannot_hide_recorder_change_inside_reader(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)

        def replace():
            self.session._player = RecordingPlayer()
            return SECOND

        self.player.getPlayingFile.side_effect = replace
        self.assertEqual(self.session.callbacks.sample(40, 60)(), EventResult.STALE)
        self.session._player = self.player
        self.player.getPlayingFile.side_effect = None
        self.assertIsNone(self.session.current.snapshot().position)
        self.assertEqual(self.event('onPlayBackEnded'), EventResult.STALE)
        self.assertEqual(self.event('onPlayBackError'), EventResult.ACCEPTED)

    def test_detached_reader_before_delayed_stop_cannot_export_progress(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.sample(15, 60)(), EventResult.ACCEPTED)
        stop = self.session.callbacks.callback('onPlayBackStopped')
        self.session._playing_file = None
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertIsNone(self.session.current.stopped_bookmark())

    def test_cached_reader_cannot_outlive_original_player_method(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        pending = self.session.callbacks.callback('onAVStarted')
        original = self.player.getPlayingFile
        self.player.getPlayingFile = Mock(return_value=SECOND)
        self.assertEqual(pending(), EventResult.STALE)
        original.assert_not_called()
        self.player.getPlayingFile.assert_not_called()
        self.assertEqual(self.event('onPlayBackStopped'), EventResult.ACCEPTED)

    def test_owner_probe_during_stop_cannot_export_detached_bookmark(self):
        armed = False

        def owner():
            if armed:
                self.session._player = RecordingPlayer()
            return 4

        self.session = RecordingSession(self.player, 4, lambda: False, owner, playing_file=self.player.getPlayingFile)
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.sample(15, 60)(), EventResult.ACCEPTED)
        armed = True
        self.assertEqual(self.event('onPlayBackStopped'), EventResult.ACCEPTED)
        armed = False
        self.assertIsNot(self.session._player, self.player)
        self.session._player = self.player
        self.assertIsNone(self.session.current.stopped_bookmark())

    def test_stop_inside_file_probe_wins_over_earlier_sample(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)
        nested = []

        def probe():
            nested.append(self.event('onPlayBackStopped'))
            return SECOND

        self.player.getPlayingFile.side_effect = probe
        self.assertEqual(self.session.callbacks.sample(25, 60)(), EventResult.STALE)
        self.assertEqual(nested, [EventResult.ACCEPTED])
        self.assertEqual(self.session.current.snapshot().state, 'stopped')
        self.assertIsNone(self.session.current.stopped_bookmark())

    def test_old_and_foreign_samples_do_not_probe_or_poison_the_active_file(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.event('onAVStarted'), EventResult.ACCEPTED)
        delayed = self.session.callbacks.sample(10, 100)
        self.assertEqual(self.session.callbacks.sample(30, 100)(), EventResult.ACCEPTED)
        self.player.getPlayingFile.reset_mock()
        self.player.getPlayingFile.return_value = FIXTURE
        self.assertEqual(delayed(), EventResult.STALE)
        current = self.session.current
        self.assertEqual(current.observe(2, 4, 5, 'sample', 50, 100), EventResult.STALE)
        self.assertEqual(current.observe(1, 5, 5, 'sample', 50, 100), EventResult.STALE)
        self.assertEqual(self.event('onPlayBackStopped'), EventResult.ACCEPTED)
        self.assertEqual(current.stopped_bookmark()['position'], 30)
        self.player.getPlayingFile.assert_not_called()
