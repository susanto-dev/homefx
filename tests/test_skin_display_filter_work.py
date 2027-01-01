"""Review several types of pinned lists in one offline Display dialog."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_display_composition as composition
from tools import skin_visibility as display


class DisplayFilterWorkTests(TestCase):
    def setUp(self):
        case = self.case = composition.CompositionTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.source = case.editor.rows._snapshot()
        self.classify = self.enterContext(patch.object(display, '_composition', wraps=display._composition))
        self.previews = self.enterContext(patch.object(self.source, 'preview'))

    def test_mix_guest_films_and_mixed_lists_with_personal_series_in_pin_order(self):
        case = self.case
        with patch.object(self.source, '_pin_headers', wraps=self.source._pin_headers) as headers:
            self.assertEqual(case.dialog('clear', ('composition', 'mixed'), ('filter', 'Guest'), 'show_matches',
                                         ('composition', 'movies_only'), 'show_matches', ('filter', 'viewer'),
                                         ('composition', 'series_only'), 'show_matches', ('filter', ''),
                                         ('composition', 'mixed'), 'apply'), 'changed')
            self.assertEqual((len(case.pages), case.probes, headers.call_count), (12, 16, 2))
        self.assertEqual([(p.matches, p.checked_matches) for p in case.pages[-2:]], [(25, 13), (25, 13)])
        self.assertEqual(case.visible(case.editor), [key for key in case.keys if key % 8 in (4, 5, 2)])
        self.assertLessEqual(self.classify.call_count, 100)
        self.previews.assert_not_called()

    def test_text_only_needs_no_groups_and_withdrawal_stops_return_to_mixed(self):
        case = self.case
        self.assertEqual(case.dialog(('filter', 'Guest'), 'back'), 'cancelled')
        self.classify.assert_not_called()
        replies = iter((('composition', 'mixed'), ('composition', 'series_only'), ('composition', 'mixed')))
        shown = []

        def reply(page):
            shown.append(page.composition)
            if page.composition == 'series_only':
                self.source.revoke(4)
            return next(replies)

        self.assertEqual(case.tabs.press('select', prompt=reply).state, 'stale')
        self.assertEqual(shown, ['all', 'mixed', 'series_only'])
        self.previews.assert_not_called()
