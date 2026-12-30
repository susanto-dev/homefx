"""Manual subtitle controls on the recording player, without a real service."""
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source

from tools.native_playback import EventResult, LocalSelection, PlaybackResult

REQUEST = {'requested': True, 'attempt_id': 1, 'generation': 4}


class ManualSubtitleTests(unittest.TestCase):
    def start(self, waiting=False):
        self.player = RecordingPlayer()
        self.cancelled, self.generation = False, 4
        selection = LocalSelection(self.player, 1, 4, lambda: self.cancelled, lambda: self.generation,
                                   confirmed=MOVIE, candidates=[source()])
        self.assertEqual(selection.choose(lambda _: 0), PlaybackResult.ACCEPTED)
        if not waiting:
            self.assertEqual(selection.observe(1, 4, 1, 'av_started'), EventResult.ACCEPTED)
        return selection

    def test_only_explicit_requests_for_current_media_can_open_controls(self):
        selection = self.start(waiting=True)
        dialog = Mock()
        self.assertEqual(selection.search_subtitles(dialog, **REQUEST), 'stale')
        self.assertEqual(selection.observe(1, 4, 1, 'av_started'), EventResult.ACCEPTED)
        for change, expected in (({'requested': False}, 'ignored'), ({'requested': 1}, 'ignored'),
                                 ({'attempt_id': True}, 'stale'), ({'attempt_id': 2}, 'stale'),
                                 ({'generation': 3}, 'stale'), ({'generation': 4.0}, 'stale')):
            with self.subTest(change=change):
                for control in (selection.search_subtitles, selection.select_subtitle):
                    self.assertEqual(control(dialog, **(REQUEST | change)), expected)
        dialog.assert_not_called()

    def test_paused_search_reports_only_fixed_outcomes_without_retry_or_resume(self):
        selection = self.start()
        self.assertEqual(selection.observe(1, 4, 2, 'paused'), EventResult.ACCEPTED)
        for result, expected in (('selected', 'selected'), ('no_match', 'no_match'),
                                 ('cancelled', 'cancelled'), (401, 'login_required'),
                                 (406, 'quota'), (429, 'throttled'), (None, 'unavailable'),
                                 ('private URL', 'unavailable'), (RuntimeError('private'), 'unavailable')):
            with self.subTest(expected=expected):
                dialog = Mock(side_effect=[result])
                self.assertEqual(selection.search_subtitles(dialog, **REQUEST), expected)
                dialog.assert_called_once_with()
                self.assertEqual(selection.snapshot().state, 'paused')
        self.assertEqual(self.player.items, [FIXTURE])

    def test_stale_dialog_result_cannot_apply_to_stopped_or_replaced_media(self):
        for event in ('stopped', 'ended', 'error', 'cancel', 'change'):
            with self.subTest(event=event):
                selection = self.start()

                def interrupt(action=event, current=selection):
                    if action == 'cancel':
                        self.cancelled = True
                    elif action == 'change':
                        self.generation += 1
                    else:
                        current.observe(1, 4, 2, action)
                    return 'selected'

                dialog = Mock(side_effect=interrupt)
                self.assertEqual(selection.search_subtitles(dialog, **REQUEST), 'stale')
                self.assertEqual(selection.search_subtitles(dialog, **REQUEST), 'stale')
                dialog.assert_called_once_with()
                self.assertIsNone(selection.snapshot().watched)
                self.assertEqual(self.player.items, [FIXTURE])

    def test_owner_probe_detaching_standalone_player_blocks_search_without_file_reader(self):
        selection = self.start()
        replacement = RecordingPlayer()

        def owner():
            selection._player = replacement
            return 4

        selection._current = owner
        dialog = Mock(return_value='selected')
        self.assertEqual(selection.search_subtitles(dialog, **REQUEST), 'stale')
        dialog.assert_not_called()
        selection._player = self.player
        selection._current = lambda: self.generation
        self.assertEqual(selection.observe(1, 4, 2, 'paused'), EventResult.STALE)
        self.assertEqual(selection.observe(1, 4, 3, 'stopped'), EventResult.ACCEPTED)

    def test_stop_inside_track_setter_cannot_recall_or_repeat_the_command(self):
        selection = self.start()
        self.player.getAvailableSubtitleStreams = Mock(return_value=['eng'])

        def stop(_):
            selection.observe(1, 4, 2, 'stopped')

        self.player.setSubtitleStream = Mock(side_effect=stop)
        self.assertEqual(selection.select_subtitle(lambda _: 0, **REQUEST), 'uncertain')
        self.assertEqual(selection.select_subtitle(lambda _: 0, **REQUEST), 'stale')
        self.player.setSubtitleStream.assert_called_once_with(0)
        self.assertEqual(selection.snapshot().state, 'stopped')

    def test_cancellation_inside_setter_prevents_further_stream_reads(self):
        selection = self.start()

        def streams():
            if self.cancelled:
                reads_after_cancel.append(True)
            return ['eng']

        def cancel(_):
            self.cancelled = True

        reads_after_cancel = []
        self.player.getAvailableSubtitleStreams = streams
        self.player.setSubtitleStream = Mock(side_effect=cancel)
        self.assertEqual(selection.select_subtitle(lambda _: 0, **REQUEST), 'uncertain')
        self.player.setSubtitleStream.assert_called_once_with(0)
        self.assertEqual(reads_after_cancel, [])

    def test_subtitle_dialog_blocks_nested_picker_and_closes_resume_window(self):
        selection = self.start()
        nested, picker, prompt, seek = [], Mock(), Mock(return_value=True), Mock()
        bookmark = {'identity': MOVIE, 'fixture': FIXTURE, 'position': 10, 'duration': 100, 'generation': 4}

        def search():
            nested.append(selection.select_subtitle(picker, **REQUEST))
            nested.append(selection.search_subtitles(picker, **REQUEST))
            nested.append(selection.offer_resume(bookmark, prompt, seek))
            return 'cancelled'

        self.assertEqual(selection.search_subtitles(search, **REQUEST), 'cancelled')
        self.assertEqual(nested, ['busy', 'busy', False])
        self.assertFalse(selection.offer_resume(bookmark, prompt, seek))
        picker.assert_not_called()
        prompt.assert_not_called()
        seek.assert_not_called()
        self.assertEqual(selection.snapshot().state, 'playing')
