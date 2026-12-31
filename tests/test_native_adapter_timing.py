"""Publish a tagged timer pair only after its observer and readers still agree."""
from unittest import TestCase
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE
from test_native_selection import source
from test_resume_prompt import NOW

from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventResult, PlaybackResult
from tools.resume_choice import Activity
from tools.resume_prompt import ResumeView


class TaggedTimerTests(TestCase):
    def setUp(self):
        self.owner = Mock(return_value=4)
        self.position = Mock(return_value=25)
        self.duration = Mock(return_value=100)
        record = Mock(return_value=None)
        self.adapter = RecordingAdapter(4, lambda: False, self.owner, record=record, playing_file=lambda: FIXTURE,
                                        position=self.position, duration=self.duration, resume_account='synthetic-a')
        session = self.adapter.session
        self.assertEqual(session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.selection = session.current
        self.tags = (record.call_args.args[1],)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=self.tags, at_ns=0)(), EventResult.ACCEPTED)

    def during_delivery(self, action):
        # The pair has both readings and a sequence, but the observer has
        # not finished running its account guard. Fire once in that gap.
        callbacks = self.adapter.session.callbacks
        expected = callbacks.sequence + 1

        def owner():
            if callbacks.sequence == expected:
                self.owner.side_effect = None
                action()
            return 4

        self.owner.side_effect = owner

    def stop(self):
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=self.tags)(), EventResult.ACCEPTED)
        return self.selection.stopped_bookmark()

    def test_raw_observer_sample_does_not_count_as_a_verified_timer_pair(self):
        handle = self.adapter.session.callbacks
        self.assertEqual(handle.sample(90, 100)(), EventResult.ACCEPTED)
        self.assertIsNone(self.selection.snapshot().position)
        self.assertIsNone(self.stop())
        self.position.assert_not_called()

    def test_stop_captured_in_last_guard_cannot_save_unconfirmed_position(self):
        stops = []
        self.during_delivery(lambda: stops.append(self.adapter.capture('onPlayBackStopped', origins=self.tags)))
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.STALE)
        self.assertIsNone(self.selection.snapshot().position)
        self.assertEqual(stops.pop()(), EventResult.ACCEPTED)
        self.assertIsNone(self.selection.stopped_bookmark())

    def test_queued_pause_during_seek_landing_needs_a_fresh_pair_after_delivery(self):
        self.assertEqual(self.adapter.capture('onPlayBackSeek', origins=self.tags)(), EventResult.ACCEPTED)
        pauses = []
        self.during_delivery(lambda: pauses.append(self.adapter.capture('onPlayBackPaused', origins=self.tags)))
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.STALE)
        self.assertIsNone(self.selection.snapshot().position)
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.STALE)
        self.position.assert_called_once_with()
        self.assertEqual(pauses.pop()(), EventResult.ACCEPTED)
        self.position.return_value = 37
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.ACCEPTED)
        self.assertEqual(self.stop()['position'], 37)

    def test_same_file_timer_replacement_cannot_confirm_a_resume_landing(self):
        remote = Activity('synthetic-a', 4, MOVIE, 'cut', 100, NOW, 25, True)
        view = ResumeView('synthetic-a', FIXTURE, 'cut', 100, None, remote)
        self.assertEqual(self.adapter.resume(started_ns=0, as_of=NOW, read=lambda: view,
                                             prompt=lambda *_: 0, origins=self.tags), ('resume', 25))
        replacement = Mock(return_value=25)
        self.adapter._player.getTime = replacement
        self.assertFalse(self.adapter.observe_landing(1, origins=self.tags))
        replacement.assert_not_called()
        self.duration.assert_not_called()
        self.assertIsNone(self.stop())

    def test_profile_switch_at_equal_generation_stops_before_reading_duration(self):
        def changed_profile():
            self.adapter._resume_account = 'synthetic-b'
            return 25

        self.position.side_effect = changed_profile
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.STALE)
        self.duration.assert_not_called()
        self.adapter._resume_account = 'synthetic-a'
        self.assertIsNone(self.stop())

    def test_reader_swap_after_both_readings_never_publishes_the_pair(self):
        self.during_delivery(lambda: setattr(self.adapter._player, 'getTotalTime', lambda: 100))
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.STALE)
        self.adapter._player.getTotalTime = self.duration
        self.assertIsNone(self.stop())
