"""Find a visible pin by name or creator after opening the wrong Home range."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_row_picker as home
import test_skin_saved_pin_filter as search


class LatePinFilterTests(TestCase):
    def home(self):
        case = home.RowPickerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def search(self):
        case = search.SavedPinFilterTests()
        self.addCleanup(case.doCleanups)
        case.open()
        return case

    def test_100_pins_open_exact_home_row_without_restarting_jump(self):
        for restart in (True, False):
            with self.subTest(restart=restart):
                case = self.home()
                probe = case.catalogue._probe = Mock(return_value=case.scope)
                prompt = Mock(side_effect=[0, *([None] if restart else []), ('filter', 'Row [100]'), 0])
                if restart:
                    self.assertEqual(case.remote.pick_row(prompt).state, 'filter')
                card = case.remote.pick_row(prompt)
                self.assertEqual((prompt.call_count, probe.call_count), (4, 18) if restart else (3, 14))
                self.assertEqual(prompt.call_args.args[0], ('1. Row (100) · viewer',))
                self.assertEqual(card.window.rows[0].list_id, 100)
                case.read.assert_called_once()
                self.assertEqual(case.read.call_args.args[0], 100)
                self.assertEqual(case.remote.press('select').state, 'details')
                self.assertEqual(case.remote.press('back'), card)

    def test_saved_search_reuses_membership_and_never_reads_an_unselected_list(self):
        for restart in (True, False):
            with self.subTest(restart=restart):
                case = self.search()
                probe = case.catalogue._probe = Mock(return_value=case.case.scope)
                prompt = Mock(side_effect=[1, *([None] if restart else []), ('filter', '  $Weekend '), 0])
                with patch.object(case.catalogue, '_containing_pins', wraps=case.catalogue._containing_pins) as scan:
                    if restart:
                        self.assertIs(case.refresh(prompt).panel, case.panel)
                    result = case.refresh(prompt)
                self.assertEqual((prompt.call_count, scan.call_count, probe.call_count),
                                 (4, 2, 42) if restart else (3, 1, 30))
                self.assertEqual(result.panel.progress, 'Resume at 2:07 · Local')
                case.case.read.assert_called_once_with(case.case.video.ref)
                self.assertEqual(case.tabs.press('back'), case.card)

    def test_creator_filter_requires_explicit_range_and_final_choice_without_more_corrections(self):
        case = self.search()
        for answer in (None, ('range', 1), ('filter', 'Queue 24'), 4):
            prompt = Mock(side_effect=[9, ('filter', 'FRIEND'), 2, answer])
            self.assertIs(case.refresh(prompt).panel, case.panel)
            self.assertEqual(prompt.call_count, 4)
            self.assertEqual(len(prompt.call_args.args[0]), 4)
            self.assertIn('Queue 25', prompt.call_args.args[0][-1])
        case.case.read.assert_not_called()

    def test_late_filter_cannot_disclose_hidden_or_withdrawn_rows(self):
        case = self.home()
        case.rows.hide(100)
        prompt = Mock(side_effect=[0, ('filter', 'Row (100)')])
        self.assertEqual(case.remote.pick_row(prompt).state, 'filter')
        self.assertEqual(prompt.call_count, 2)

        def withdraw(_):
            if prompt.call_count == 1:
                return 0
            case.catalogue.revoke(99)
            return 'filter', 'Row (99)'

        prompt = Mock(side_effect=withdraw)
        self.assertEqual(case.remote.pick_row(prompt).state, 'selection_lost')
        self.assertEqual(prompt.call_count, 2)
        case.read.assert_not_called()
