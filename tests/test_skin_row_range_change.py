"""Correct one ten-row range without reopening Home or repeating saved pin discovery."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_row_picker as home
import test_skin_saved_pin_filter as saved


class RowRangeChangeTests(TestCase):
    def home(self):
        case = home.RowPickerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def search(self):
        case = saved.SavedPinFilterTests()
        self.addCleanup(case.doCleanups)
        case.open()
        return case

    def test_home_reaches_row_100_without_reopening_or_previewing_the_wrong_range(self):
        for correction in (False, True):
            with self.subTest(correction=correction):
                case = self.home()
                probe = case.catalogue._probe = Mock(return_value=case.scope)
                prompt = Mock(side_effect=[0, ('range', 9), 9] if correction else [0, None, 9, 9])
                if not correction:
                    self.assertEqual(case.remote.pick_row(prompt).state, 'filter')
                card = case.remote.pick_row(prompt)
                self.assertEqual((prompt.call_count, probe.call_count), (3, 14) if correction else (4, 18))
                self.assertEqual(card.window.rows[0].list_id, 100)
                case.read.assert_called_once()
                self.assertEqual(case.read.call_args.args[0], 100)
                self.assertEqual(case.remote.press('up').state, 'filter')

    def test_saved_search_correction_avoids_second_membership_scan(self):
        for correction in (False, True):
            with self.subTest(correction=correction):
                case = self.search()
                probe = case.catalogue._probe = Mock(return_value=case.case.scope)
                prompt = Mock(side_effect=[0, ('range', 9), 9] if correction else [0, None, 9, 9])
                with patch.object(case.catalogue, '_containing_pins', wraps=case.catalogue._containing_pins) as scan:
                    if not correction:
                        self.assertIs(case.refresh(prompt).panel, case.panel)
                    result = case.refresh(prompt)
                self.assertEqual((prompt.call_count, scan.call_count, probe.call_count),
                                 (3, 1, 30) if correction else (4, 2, 42))
                self.assertEqual(result.panel.progress, 'Resume at 2:07 · Local')
                case.case.read.assert_called_once_with(case.case.video.ref)
                self.assertEqual(case.tabs.press('back'), case.card)

    def test_name_filter_maps_single_last_match_back_to_original_home_pin(self):
        case = self.home()
        # Rows 1, 10–19 and 100 match the prefix. Hide one for a singleton final range.
        case.rows.hide(10)
        prompt = Mock(side_effect=[('filter', 'row (1'), 0, ('range', 1), None])
        self.assertEqual(case.remote.pick_row(prompt).state, 'filter')
        self.assertEqual(prompt.call_args.args[0], ('11. Row (100) · viewer',))
        case.read.assert_not_called()
        prompt = Mock(side_effect=[('filter', 'row (1'), 1, ('range', 0), 9])
        self.assertEqual(case.remote.pick_row(prompt).window.rows[0].list_id, 19)
        case.read.assert_called_once()

    def test_only_offered_filtered_groups_are_available_and_only_once(self):
        case = self.search()
        for answers in ([('range', 2)], [0, ('range', 0)], [0, ('range', True)], [0, ('range', -1)],
                        [0, ('range', 3)], [0, ('range', 2), 4], [0, ('range', 2), ('range', 1)],
                        [0, ('range', 2), RuntimeError()]):
            with self.subTest(answers=answers):
                prompt = Mock(side_effect=[('filter', 'friend'), *answers])
                self.assertIs(case.refresh(prompt).panel, case.panel)
                self.assertEqual(prompt.call_count, len(answers) + 1)
                if len(answers) == 3:
                    labels = prompt.call_args.args[0]
                    self.assertEqual(len(labels), 4)
                    self.assertIn('Queue 25', labels[-1])
        case.case.read.assert_not_called()

    def test_withdrawal_blocks_new_names_and_reorder_blocks_confirmation(self):
        for tick in (2, 3):
            with self.subTest(tick=tick):
                case = self.home()

                def choose(_):
                    if prompt.call_count == tick:
                        if tick == 2:
                            case.catalogue.revoke(100)
                        else:
                            case.rows.move(100, 2)
                    return (0, ('range', 9), 9)[prompt.call_count - 1]

                prompt = Mock(side_effect=choose)
                self.assertEqual(case.remote.pick_row(prompt).state, 'selection_lost')
                self.assertEqual(prompt.call_count, tick)
                case.read.assert_not_called()
