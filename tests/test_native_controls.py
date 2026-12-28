"""Viewer actions remain bound to one recording even during same-file replay."""
from copy import copy
import gc
import unittest
import weakref
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import SECOND, source
from tools.native_controls import PlaybackControls
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class RecordingControlTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.player.getAvailableSubtitleStreams = Mock(return_value=['eng', 'fra'])
        self.player.setSubtitleStream = Mock(return_value=None)
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4)

    def start(self):
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        return self.session.controls

    def stop_partial(self):
        self.assertEqual(self.session.callbacks.sample(12, 60)(), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        return self.session.current

    def test_previous_controls_cannot_search_or_change_replay_track(self):
        old = self.start()
        self.stop_partial()
        current = self.start()
        dialog = Mock(return_value='selected')
        picker = Mock(return_value=1)
        self.assertEqual(old.search_subtitles(dialog, requested=True), 'stale')
        self.assertEqual(old.select_subtitle(picker, requested=True), 'stale')
        self.assertEqual(current.search_subtitles(dialog, requested=False), 'ignored')
        dialog.assert_not_called()
        picker.assert_not_called()
        self.assertEqual(current.select_subtitle(picker, requested=True, preferred='fra'), 'selected')
        picker.assert_called_once_with(('1. eng', '2. fra (preferred)'))
        self.player.setSubtitleStream.assert_called_once_with(1)

    def test_abandoned_controls_cannot_seek_or_change_subtitles_on_same_file_replay(self):
        self.start()
        previous = self.stop_partial()
        old = self.start()
        callbacks, owner = self.session.callbacks, weakref.ref(self.session)
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        gc.collect()
        self.assertIsNone(owner())
        current = self.start()
        prompt, seek = Mock(return_value=True), Mock(return_value=None)
        dialog, picker = Mock(return_value='selected'), Mock(return_value=1)
        self.assertFalse(old.resume(previous, prompt, seek))
        self.assertEqual(old.search_subtitles(dialog, requested=True), 'stale')
        self.assertEqual(old.select_subtitle(picker, requested=True), 'stale')
        for action in (prompt, seek, dialog, picker, self.player.getAvailableSubtitleStreams,
                       self.player.setSubtitleStream):
            action.assert_not_called()
        self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.session.current.snapshot().state, 'playing')
        self.assertEqual(current.select_subtitle(picker, requested=True), 'selected')
        self.player.setSubtitleStream.assert_called_once_with(1)

    def test_abandoning_session_inside_resume_prompt_blocks_seek(self):
        self.start()
        previous = self.stop_partial()
        current = self.start()

        def approve(_):
            self.session = None
            gc.collect()
            return True

        seek = Mock(return_value=None)
        self.assertFalse(current.resume(previous, approve, seek))
        seek.assert_not_called()

    def test_abandoning_session_during_track_check_preserves_dispatch_uncertainty(self):
        for read, expected, issued in ((4, 'stale', 0), (6, 'uncertain', 1)):
            with self.subTest(read=read):
                self.player.getAvailableSubtitleStreams.reset_mock()
                self.player.setSubtitleStream.reset_mock()

                def owner():
                    if self.player.getAvailableSubtitleStreams.call_count == read:
                        self.session = None
                        gc.collect()
                    return 4

                self.session = RecordingSession(self.player, 4, lambda: False, owner)
                controls = self.start()
                self.assertEqual(controls.select_subtitle(lambda _: 1, requested=True), expected)
                self.assertEqual(self.player.setSubtitleStream.call_count, issued)

    def test_file_switch_after_track_verification_keeps_dispatched_choice_uncertain(self):
        def playing_file():
            if self.player.getAvailableSubtitleStreams.call_count == 6:
                # The picker verifies the stream list, then the outer controls
                # check the playing file once more before returning.
                return next(after_reread, SECOND)
            return FIXTURE

        after_reread = iter([FIXTURE, SECOND])
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4, playing_file=playing_file)
        controls = self.start()
        picker = Mock(return_value=1)
        self.assertEqual(controls.select_subtitle(picker, requested=True), 'uncertain')
        self.assertEqual(controls.select_subtitle(picker, requested=True), 'stale')
        picker.assert_called_once()
        self.player.setSubtitleStream.assert_called_once_with(1)

    def test_failed_final_observation_after_track_dispatch_is_uncertain(self):
        controls = self.start()
        selection = self.session.current
        snapshot = selection.snapshot

        def observe():
            state = snapshot()
            if self.player.getAvailableSubtitleStreams.call_count == 6:
                # The next observation, after track verification, is unavailable.
                selection.snapshot = Mock(side_effect=RuntimeError('private failure'))
            return state

        selection.snapshot = observe
        self.assertEqual(controls.select_subtitle(lambda _: 0, requested=True), 'uncertain')
        self.player.setSubtitleStream.assert_called_once_with(0)

    def test_terminal_callback_inside_search_cannot_open_new_picker_until_return(self):
        controls = self.start()
        picker, nested = Mock(return_value=0), []

        def dialog():
            nested.append(self.session.callbacks.callback('onPlayBackEnded')())
            nested.append(self.session.choose(MOVIE, [source()], picker))
            return 'selected'

        self.assertEqual(controls.search_subtitles(dialog, requested=True), 'stale')
        self.assertEqual(nested, [EventResult.ACCEPTED, PlaybackResult.ALREADY_ATTEMPTED])
        picker.assert_not_called()
        self.start()
        self.assertEqual(len(self.player.items), 2)

    def test_resume_prompt_cannot_seek_across_replay_or_repeat(self):
        self.start()
        previous = self.stop_partial()
        old = self.start()
        recent = self.stop_partial()
        current = self.start()
        prompt, seeks = Mock(return_value=True), []
        self.assertFalse(old.resume(previous, prompt, seeks.append))
        prompt.assert_not_called()
        self.assertTrue(current.resume(recent, prompt, seeks.append))
        self.assertFalse(self.session.controls.resume(recent, prompt, seeks.append))
        prompt.assert_called_once_with(12)
        self.assertEqual(seeks, [12])

    def test_rebinding_controls_cannot_restore_an_older_stop_after_replay(self):
        self.start()
        original = self.stop_partial()
        seeks = []
        self.assertTrue(self.start().resume(original, lambda _: True, seeks.append))
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        recent = self.session.current
        current = self.start()
        with self.assertRaisesRegex(ValueError, '^invalid_controls_target$'):
            PlaybackControls(self.session.current, previous_dispatch=weakref.ref(original))
        prompt = Mock(return_value=True)
        self.assertFalse(current.resume(recent, prompt, seeks.append))
        prompt.assert_not_called()
        self.assertEqual(seeks, [12])

    def test_copied_controls_share_a_decision_spent_before_av_start(self):
        self.start()
        previous = self.stop_partial()
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        duplicate = copy(self.session.controls)
        prompt, seek = Mock(return_value=True), Mock(return_value=None)
        self.assertFalse(self.session.controls.resume(previous, prompt, seek))
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertFalse(duplicate.resume(previous, prompt, seek))
        prompt.assert_not_called()
        seek.assert_not_called()

    def test_copy_cannot_detach_a_selection_from_its_pending_stop(self):
        self.start()
        previous = self.stop_partial()
        self.start()
        current = self.session.current
        with self.assertRaisesRegex(TypeError, '^noncopyable_selection$'):
            copy(current)
        stop = self.session.callbacks.callback('onPlayBackStopped')
        prompt, seek = Mock(return_value=True), Mock(return_value=None)
        self.assertIsNotNone(previous.stopped_bookmark())
        self.assertFalse(self.session.controls.resume(previous, prompt, seek))
        prompt.assert_not_called()
        seek.assert_not_called()
        self.assertEqual(stop(), EventResult.ACCEPTED)

    def test_sample_captured_inside_uncertain_seek_cannot_supply_a_later_bookmark(self):
        self.start()
        previous = self.stop_partial()
        controls = self.start()
        pending = []
        callbacks = self.session.callbacks
        sequence = callbacks.sequence

        def seek(_):
            pending.append(callbacks.sample(2, 60))
            raise TimeoutError()

        self.assertFalse(controls.resume(previous, lambda _: True, seek))
        self.assertEqual(pending[0](), EventResult.STALE)
        self.assertEqual(callbacks.sequence, sequence)
        self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertIsNone(self.session.current.stopped_bookmark())

    def test_fresh_measurement_after_seek_supersedes_in_flight_reading(self):
        self.start()
        previous = self.stop_partial()
        controls = self.start()
        results = []

        def seek(_):
            results.append(self.session.callbacks.sample(2, 60)())

        self.assertTrue(controls.resume(previous, lambda _: True, seek))
        self.assertEqual(results, [EventResult.STALE])
        self.assertEqual(self.session.callbacks.sample(22, 60)(), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.session.current.stopped_bookmark()['position'], 22)
