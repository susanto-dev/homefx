"""Explicit position reads from a recording player bound to one local attempt."""
import unittest
from unittest.mock import Mock, patch

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import SECOND, source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_sampling import PositionSampler
from tools.native_session import RecordingSession


class PositionSamplerTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.player.getPlayingFile = Mock(return_value=FIXTURE)
        self.player.getTime = Mock(return_value=30.5)
        self.player.getTotalTime = Mock(return_value=100)
        self.generation = 4
        self.owner = Mock(side_effect=lambda: self.generation)
        self.session = RecordingSession(self.player, 4, lambda: False, self.owner,
                                        playing_file=self.player.getPlayingFile)
        self.choose()
        self.sampler = PositionSampler(self.session.callbacks)

    def choose(self):
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)

    def deliver(self, name):
        self.assertEqual(self.session.callbacks.callback(name)(), EventResult.ACCEPTED)

    def test_paused_seek_updates_the_next_explicit_resume_offer(self):
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        self.player.getTime.assert_not_called()
        self.deliver('onAVStarted')
        self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)
        self.assertEqual(self.session.current.snapshot().progress, 30.5)
        self.deliver('onPlayBackPaused')
        self.player.getTime.return_value = 9
        self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)
        self.deliver('onPlayBackStopped')
        previous = self.session.current
        self.choose()
        self.deliver('onAVStarted')
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        self.assertEqual(self.player.getTime.call_count, 2)
        seeks = []
        self.assertTrue(self.session.controls.resume(previous, lambda _: True, seeks.append))
        self.assertEqual(seeks, [9])

    def test_unknown_duration_clears_previous_progress_and_bookmark(self):
        self.deliver('onAVStarted')
        for value in (None, 0.0):
            self.player.getTotalTime.return_value = 100
            self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)
            self.player.getTotalTime.return_value = value
            self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)
            result = self.session.current.snapshot()
            self.assertEqual((result.position, result.duration, result.progress), (30.5, None, None))
        self.deliver('onPlayBackStopped')
        self.assertIsNone(self.session.current.stopped_bookmark())

    def test_bad_readings_never_set_position(self):
        self.deliver('onAVStarted')
        for position, duration in ((True, 30), (float('nan'), 20), (-1, 100), (12, False),
                                   (13, 12), (10, 604801), (10, float('inf'))):
            with self.subTest(position=position, duration=duration):
                self.player.getTime.return_value = position
                self.player.getTotalTime.return_value = duration
                self.assertEqual(self.sampler.sample(), EventResult.INVALID)
        self.player.getTime.side_effect = RuntimeError('private')
        self.assertEqual(self.sampler.sample(), EventResult.INVALID)
        self.assertIsNone(self.session.current.snapshot().position)

    def test_nested_sample_and_pause_resume_pair_cannot_mix_readings(self):
        self.deliver('onAVStarted')
        nested = []

        def read():
            nested.append(self.sampler.sample())
            self.deliver('onPlayBackPaused')
            self.deliver('onPlayBackResumed')
            return 21

        self.player.getTime.side_effect = read
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        self.assertEqual(nested, [EventResult.BUSY])
        self.player.getTotalTime.assert_not_called()
        self.assertIsNone(self.session.current.snapshot().position)

    def test_undelivered_pause_is_not_overtaken_by_sampling(self):
        self.deliver('onAVStarted')
        pause = self.session.callbacks.callback('onPlayBackPaused')
        self.player.getPlayingFile.reset_mock()
        self.player.getPlayingFile.side_effect = RuntimeError('file temporarily unavailable')
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        self.player.getPlayingFile.assert_not_called()
        self.player.getTime.assert_not_called()
        self.player.getPlayingFile.side_effect = None
        self.assertEqual(pause(), EventResult.ACCEPTED)
        self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)

    def _pause_in_snapshot(self, after_reads):
        self.deliver('onAVStarted')
        self.player.getPlayingFile.reset_mock()
        pending = []

        def owner():
            reads = self.player.getTime.call_count + self.player.getTotalTime.call_count
            if reads == after_reads and not pending:
                pending.append(self.session.callbacks.callback('onPlayBackPaused'))
                self.player.getPlayingFile.side_effect = RuntimeError('file temporarily unavailable')
            return self.generation

        self.owner.side_effect = owner
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        self.assertEqual(len(pending), 1)
        self.assertEqual(self.player.getPlayingFile.call_count, after_reads)
        self.assertEqual(self.player.getTime.call_count + self.player.getTotalTime.call_count, after_reads)
        self.assertIsNone(self.session.current.snapshot().position)
        self.player.getPlayingFile.side_effect = None
        self.assertEqual(pending[0](), EventResult.ACCEPTED)
        self.player.getTime.return_value = 12
        self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)
        self.deliver('onPlayBackStopped')
        self.assertEqual(self.session.current.stopped_bookmark()['position'], 12)

    def test_pause_in_initial_snapshot_blocks_first_file_probe(self):
        self._pause_in_snapshot(0)

    def test_pause_in_snapshot_between_timer_reads_preserves_recording(self):
        self._pause_in_snapshot(1)

    def test_pause_in_final_snapshot_discards_pair_without_losing_file(self):
        self._pause_in_snapshot(2)

    def test_stop_during_duration_read_vetoes_sample_until_replay(self):
        self.deliver('onAVStarted')
        pending = []

        def read():
            pending.append(self.session.callbacks.callback('onPlayBackStopped'))
            return 100

        self.player.getTotalTime.side_effect = read
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        self.assertEqual(pending[0](), EventResult.ACCEPTED)
        self.assertIsNone(self.session.current.stopped_bookmark())

    def test_class_timer_methods_keep_the_original_recording_receiver(self):
        self.deliver('onAVStarted')
        del self.player.getTime, self.player.getTotalTime
        self.player.elapsed, self.player.length = 15, 90
        with patch.object(RecordingPlayer, 'getTime', lambda player: player.elapsed, create=True), \
                patch.object(RecordingPlayer, 'getTotalTime', lambda player: player.length, create=True):
            self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)
        self.assertEqual(self.session.current.snapshot().position, 15)

    def _same_file_replacement(self):
        self.deliver('onAVStarted')
        self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)
        self.player.getTime.reset_mock()
        self.player.getTotalTime.reset_mock()
        self.player.getTime.return_value = 65
        other = RecordingPlayer()
        other.getPlayingFile = Mock(return_value=FIXTURE)
        other.getTime = Mock(return_value=80)
        other.getTotalTime = Mock(return_value=120)
        return other

    def _assert_stale_pair(self, other):
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        other.getTime.assert_not_called()
        other.getTotalTime.assert_not_called()
        self.assertEqual(self.session.current.snapshot().position, 30.5)

    def test_replaced_selection_player_cannot_supply_timers_for_the_same_file(self):
        other = self._same_file_replacement()
        self.session.current._player = other
        self._assert_stale_pair(other)
        self.player.getTime.assert_not_called()
        self.player.getTotalTime.assert_not_called()

    def test_late_sampler_cannot_adopt_a_matching_replacement_on_both_sides(self):
        other = self._same_file_replacement()
        self.session.current._player = self.session._player = other
        self.session.current._playing_file = self.session._playing_file = other.getPlayingFile
        self.sampler = PositionSampler(self.session.callbacks)
        self._assert_stale_pair(other)
        other.getPlayingFile.assert_not_called()

    def test_session_player_change_during_position_read_blocks_duration(self):
        other = self._same_file_replacement()

        def position():
            self.session._player = other
            return 65

        self.player.getTime.side_effect = position
        self._assert_stale_pair(other)
        self.player.getTime.assert_called_once_with()
        self.player.getTotalTime.assert_not_called()

    def test_matching_file_probe_replaced_during_duration_read_discards_pair(self):
        other = self._same_file_replacement()

        def duration():
            self.session.current._playing_file = other.getPlayingFile
            return 100

        self.player.getTotalTime.side_effect = duration
        self._assert_stale_pair(other)
        self.player.getTotalTime.assert_called_once_with()

    def test_position_read_cannot_redirect_duration_to_another_recording(self):
        self.deliver('onAVStarted')
        original = self.player.getTotalTime
        replacement = Mock(return_value=80)

        def position():
            self.player.getTotalTime = replacement
            return 30

        self.player.getTime.side_effect = position
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        original.assert_not_called()
        replacement.assert_not_called()
        self.assertIsNone(self.session.current.snapshot().position)

    def test_duration_probe_cannot_replace_position_and_overwrite_last_sample(self):
        self.deliver('onAVStarted')
        self.assertEqual(self.sampler.sample(), EventResult.ACCEPTED)
        self.player.getTime.return_value = 65
        replacement = Mock(return_value=3)

        def duration():
            self.player.getTime = replacement
            return 100

        self.player.getTotalTime.side_effect = duration
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        replacement.assert_not_called()
        self.deliver('onPlayBackStopped')
        self.assertEqual(self.session.current.snapshot().position, 30.5)

    def test_file_switch_during_duration_read_vetoes_position(self):
        self.deliver('onAVStarted')

        def read():
            self.player.getPlayingFile.return_value = SECOND
            return 100

        self.player.getTotalTime.side_effect = read
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        self.assertIsNone(self.session.current.snapshot().position)

    def test_account_change_during_position_read_blocks_duration_read(self):
        self.deliver('onAVStarted')

        def read():
            self.generation += 1
            return 30

        self.player.getTime.side_effect = read
        self.assertEqual(self.sampler.sample(), EventResult.STALE)
        self.player.getTotalTime.assert_not_called()
        self.assertEqual(self.session.current.snapshot().state, 'session_changed')
