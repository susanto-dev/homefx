"""Only an explicit, current stream choice can reach the recorder."""

import unittest
from unittest.mock import Mock

from tools.native_tracks import pick_track


class ManualTrackTests(unittest.TestCase):
    def setUp(self):
        self.player = Mock(spec=['getAvailableSubtitleStreams', 'setSubtitleStream'])
        self.read = self.player.getAvailableSubtitleStreams
        self.read.return_value = ['eng']
        self.select = self.player.setSubtitleStream
        self.select.return_value = None
        self.active = True

    def pick(self, picker, preferred=None):
        return pick_track(self.player, picker, lambda: self.active, preferred)

    def test_duplicate_languages_and_hidden_names_keep_original_indices(self):
        self.read.return_value = ['EN', '', 'eng', 'eng', '[B]secret', 'https://private', 'private.srt']
        picker = Mock(return_value=3)
        self.assertEqual(self.pick(picker, 'ENG'), 'selected')
        picker.assert_called_once_with(('1. en', '2. Unknown', '3. eng (preferred)', '4. eng (preferred)',
                                        '5. Unknown', '6. Unknown', '7. Unknown'))
        self.select.assert_called_once_with(3)

    def test_even_one_preferred_track_requires_explicit_choice(self):
        for choice, status in ((-1, 'cancelled'), (-2, 'invalid'), (False, 'invalid'), (1, 'invalid')):
            with self.subTest(choice=choice):
                picker = Mock(return_value=choice)
                self.assertEqual(self.pick(picker, 'eng'), status)
                picker.assert_called_once_with(('1. eng (preferred)',))
        self.select.assert_not_called()

    def test_unavailable_or_malformed_stream_lists_never_prompt(self):
        picker = Mock()
        for values in ([], None, 'eng', ['eng', None], ['eng'] * 65, ['x' * 257]):
            with self.subTest(values=values):
                self.read.return_value = values
                self.assertEqual(self.pick(picker), 'unavailable')
        picker.assert_not_called()
        self.select.assert_not_called()

    def test_in_place_change_to_hidden_name_rejects_same_visible_labels(self):
        self.read.return_value = ['one.srt', 'eng']

        def choose(labels):
            self.read.return_value[0] = 'two.srt'
            return 0

        self.assertEqual(self.pick(choose), 'stale')
        self.select.assert_not_called()

    def test_track_swap_inside_ownership_probe_invalidates_the_read(self):
        for read_number, outcome in ((1, 'stale'), (2, 'stale'), (3, 'uncertain')):
            with self.subTest(read_number=read_number):
                self.player.reset_mock()
                self.read.return_value = ['first.srt', 'second.srt']
                picker = Mock(return_value=0)

                def active(stage=read_number):
                    if self.read.call_count == stage:
                        self.read.return_value[:] = ['second.srt', 'first.srt']
                    return True

                self.assertEqual(pick_track(self.player, picker, active), outcome)
                if read_number == 1:
                    picker.assert_not_called()
                if read_number == 3:
                    self.select.assert_called_once_with(0)
                else:
                    self.select.assert_not_called()

    def test_stop_during_final_stream_read_blocks_dispatch(self):
        def reread():
            self.active = False
            return ['eng']

        self.read.side_effect = lambda: ['eng'] if self.read.call_count == 1 else reread()
        self.assertEqual(self.pick(lambda _: 0), 'stale')
        self.select.assert_not_called()

    def test_hidden_track_replacement_during_setter_leaves_choice_uncertain(self):
        streams = ['first.srt', 'eng']
        self.read.return_value = streams

        def replace(index):
            streams[index] = 'second.srt'

        self.select.side_effect = replace
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)

    def test_failed_stream_read_after_setter_is_not_a_reason_to_retry(self):
        self.read.side_effect = [['eng'], ['eng'], TimeoutError('private')]
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)

    def test_lost_setter_result_is_uncertain_and_never_retried(self):
        self.select.side_effect = TimeoutError('private')
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)
