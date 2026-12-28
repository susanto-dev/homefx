"""Only an explicit, current stream choice can reach the recorder."""

import unittest
from unittest.mock import Mock, PropertyMock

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

    def test_missing_control_skips_picker_and_does_not_claim_an_uncertain_change(self):
        picker = Mock(return_value=0)
        self.player.setSubtitleStream = None
        self.assertEqual(self.pick(picker), 'unavailable')
        picker.assert_not_called()
        self.select.assert_not_called()

    def test_setter_lookup_failure_after_choice_does_not_dispatch(self):
        def choose(_):
            del self.player.setSubtitleStream
            return 0

        self.assertEqual(self.pick(choose), 'unavailable')
        self.select.assert_not_called()

    def test_stream_change_during_control_lookup_blocks_dispatch(self):
        def replace_stream():
            self.read.return_value = ['fra']
            return self.select

        def choose(_):
            type(self.player).setSubtitleStream = PropertyMock(side_effect=replace_stream)
            return 0

        self.assertEqual(self.pick(choose), 'stale')
        self.select.assert_not_called()

    def test_in_place_change_to_hidden_name_rejects_same_visible_labels(self):
        self.read.return_value = ['one.srt', 'eng']

        def choose(labels):
            self.read.return_value[0] = 'two.srt'
            return 0

        self.assertEqual(self.pick(choose), 'stale')
        self.select.assert_not_called()

    def test_track_swap_inside_ownership_probe_invalidates_the_read(self):
        # A detached result hides a swap until the confirmation read. A
        # shared result can still change during the last probe of each pair.
        for detached in (False, True):
            for stage, expected in (('picker', 'stale'), ('setter', 'stale'), ('result', 'uncertain')):
                with self.subTest(detached=detached, stage=stage):
                    self.player.reset_mock()
                    self.read.return_value = ['first.srt', 'second.srt']
                    self.read.side_effect = (lambda: self.read.return_value.copy()) if detached else None
                    picker = Mock(return_value=0)
                    target = {'picker': 2, 'setter': 4, 'result': 6}[stage] - int(detached)

                    def active(read_number=target):
                        if self.read.call_count == read_number:
                            self.read.return_value[:] = ['second.srt', 'first.srt']
                        return True

                    self.assertEqual(pick_track(self.player, picker, active), expected)
                    if stage == 'picker':
                        picker.assert_not_called()
                    else:
                        picker.assert_called_once()
                    if stage == 'result':
                        self.select.assert_called_once_with(0)
                    else:
                        self.select.assert_not_called()

    def test_stop_during_final_stream_read_blocks_dispatch(self):
        def reread():
            self.active = False
            return ['eng']

        self.read.side_effect = lambda: ['eng'] if self.read.call_count < 4 else reread()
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
        self.read.side_effect = [['eng']] * 4 + [TimeoutError('private')]
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)

    def test_lost_setter_result_is_uncertain_and_never_retried(self):
        self.select.side_effect = TimeoutError('private')
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)
