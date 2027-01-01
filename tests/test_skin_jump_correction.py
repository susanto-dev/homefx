"""Correct a mistaken group without fetching intervening lists or titles."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_header_jump as header
import test_skin_local_page_picker as local
import test_skin_page_picker as trakt
from tools import skin_unified_search


class JumpCorrectionTests(TestCase):
    def test_local_jump_stays_inside_last_hundred_and_preserves_focus(self):
        case = local.LocalPagePickerTests()
        first = case.open()
        retry = Mock(side_effect=[4, 0, None, 4, 9, 9])
        case.probe.reset_mock()
        self.assertEqual(case.remote.pick_page(retry), first)
        target = case.remote.pick_page(retry)
        original = case.probe.call_count
        case.open()
        case.probe.reset_mock()
        correct = Mock(side_effect=[4, 0, ('range', 9), 9])
        self.assertEqual(case.remote.pick_page(correct), target)
        self.assertEqual((target.page, target.cards[0][1]), (500, 9981))
        self.assertEqual((retry.call_count, correct.call_count), (6, 4))
        self.assertLess(case.probe.call_count, original)
        self.assertEqual(correct.call_args, retry.call_args)
        self.assertEqual(case.remote.press('select').panel.title, 'Night 9981')
        self.assertEqual(case.remote.press('back'), target)

    def test_cancel_and_unoffered_replies_never_move_or_select(self):
        case = local.LocalPagePickerTests()
        first = case.open(2221)
        for replies in ([1, 0, ('range', 2)], [1, 0, ('range', 0)], [1, 0, ('range', True)],
                        [1, 0, ('range', 1), None], [1, 0, ('range', 1), ('range', 0)]):
            prompt = Mock(side_effect=replies)
            self.assertEqual(case.remote.pick_page(prompt), first)
            self.assertEqual(prompt.call_count, len(replies))
        self.assertEqual(case.remote.pick_page(Mock(side_effect=[1, 0, ('range', 1), 1])).page, 112)

    def test_withdrawal_during_correction_does_not_draw_replacement(self):
        case = local.LocalPagePickerTests()
        case.open()

        def change(*_):
            if prompt.call_count == 1:
                return 0
            case.catalogue.revoke(1)
            return ('range', 1)

        prompt = Mock(side_effect=change)
        self.assertEqual(case.remote.pick_page(prompt).state, 'selection_lost')
        self.assertEqual(prompt.call_count, 2)

    def test_header_and_title_corrections_require_separate_choices(self):
        case = header.HeaderJumpTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.press('down')
        case.press('down')
        view = case.press('jump', prompt=Mock(side_effect=[9, ('range', 0), 3]))
        self.assertEqual((view.page, view.focus), (1, 3))
        self.assertIn('Queue 4 ·', view.labels[3])
        case.preview.assert_not_called()
        self.assertEqual(case.press('select').preview.cards[0][1], 4)

        search = trakt.PagePickerTests()
        search.setUp()
        with patch.object(skin_unified_search, '_trakt_page', wraps=skin_unified_search._trakt_page) as scan:
            first = search.open()
            self.assertEqual(search.remote.pick_title(Mock(side_effect=[0, ('range', 1), None])), first)
            panel = search.remote.pick_title(Mock(side_effect=[0, ('range', 1), 9])).panel
            self.assertEqual(panel.title, 'Night 20')
            self.assertEqual(search.remote.press('back').card, 19)
            scan.assert_called_once()
