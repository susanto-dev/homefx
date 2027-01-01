"""Correct a subtitle range once without reopening the tagged recording controls."""
from unittest import TestCase
from unittest.mock import Mock

import test_native_compact_tracks as compact
from tools.native_playback import EventResult


class NativeTrackRangeTests(TestCase):
    def setUp(self):
        case = self.case = compact.CompactTrackTests()
        self.addCleanup(case.doCleanups)
        case.setUp()

    def test_one_correction_instead_of_back_and_reopen_keeps_preferred_focus(self):
        case = self.case
        self.assertEqual(case.resume(), ('resume', 25))
        self.assertTrue(case.adapter.observe_landing(1, origins=case.tags))
        case.event('onPlayBackPaused')
        reopen = Mock(side_effect=[0, None, 6, 3])
        self.assertEqual(case.choose(reopen), 'cancelled')
        case.selected.assert_not_called()
        self.assertEqual(case.choose(reopen), 'selected')
        self.assertEqual((reopen.call_count, case.read.call_count), (4, 12))
        case.selected.assert_called_once_with(63, case.tags[0])

        case.read.reset_mock()
        case.selected.reset_mock()
        correct = Mock(side_effect=[0, ('range', 6), 3])
        self.assertEqual(case.choose(correct), 'selected')
        self.assertEqual((correct.call_count, case.read.call_count), (3, 10))
        self.assertEqual(correct.call_args_list, [reopen.call_args_list[i] for i in (0, 1, 3)])
        self.assertEqual(correct.call_args.args, (('61. Unknown', '62. en', '63. id (preferred)',
                                                   '64. id (preferred)'), 2))
        case.selected.assert_called_once_with(63, case.tags[0])
        case.record.assert_called_once()
        case.event('onPlayBackStopped')
        self.assertEqual(case.adapter.session.current.stopped_bookmark()['position'], 25)

    def test_sparse_language_choices_map_back_to_original_stream_even_when_moving_back(self):
        case = self.case
        case.streams = ['fr', 'ID'] * 21
        picker = Mock(side_effect=[2, ('range', 0), 9])
        self.assertEqual(case.adapter.select_subtitle(picker, requested=True, compact=True, language='id',
                                                       origins=case.tags), 'selected')
        self.assertEqual(picker.call_args_list[1].args, (('42. id',), 0))
        self.assertEqual(picker.call_args.args[0][-1], '20. id')
        case.selected.assert_called_once_with(19, case.tags[0])

    def test_back_invalid_or_repeated_corrections_cannot_name_a_track(self):
        case = self.case
        for answers, result in (([0, ('range', 6), None], 'cancelled'),
                                ([0, ('range', 6), -1], 'cancelled'),
                                ([0, ('range', 6), ('range', 1)], 'invalid'),
                                ([0, ('range', 6), 4], 'invalid'),
                                ([('range', 1)], 'invalid'),
                                ([0, ('range', 0)], 'invalid'),
                                ([0, ('range', True)], 'invalid'),
                                ([0, ('range', -1)], 'invalid'),
                                ([0, ('range', 7)], 'invalid')):
            with self.subTest(answers=answers):
                picker = Mock(side_effect=answers)
                self.assertEqual(case.choose(picker), result)
                self.assertEqual(picker.call_count, len(answers))
        # An exact language filter leaves two choices and no range menu.
        picker = Mock(return_value=('range', 1))
        self.assertEqual(case.adapter.select_subtitle(picker, requested=True, compact=True, language='id',
                                                       origins=case.tags), 'invalid')
        picker.assert_called_once()
        case.selected.assert_not_called()

    def test_correction_rechecks_full_stream_snapshot_before_showing_another_page(self):
        case = self.case

        def correction(labels, focus):
            if len(labels) == 7:
                return 0
            case.streams[60] = 'changed.srt'
            return ('range', 6)

        picker = Mock(side_effect=correction)
        self.assertEqual(case.choose(picker), 'stale')
        self.assertEqual((picker.call_count, case.read.call_count), (2, 6))
        case.selected.assert_not_called()

    def test_pending_stop_vetoes_replacement_before_more_reads_or_a_prompt(self):
        case = self.case
        pending = []

        def stop(labels, focus):
            if len(labels) == 7:
                return 0
            pending.append(case.adapter.capture('onPlayBackStopped', origins=case.tags))
            return ('range', 6)

        picker = Mock(side_effect=stop)
        self.assertEqual(case.choose(picker), 'stale')
        self.assertEqual((picker.call_count, case.read.call_count), (2, 4))
        case.selected.assert_not_called()
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
