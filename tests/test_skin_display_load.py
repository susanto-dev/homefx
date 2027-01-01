"""Compare the Settings estimate with the first real offline Home window."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import test_skin_display_composition as composition
from tools.skin_playlists import Title
from tools.skin_view import home_window


class DisplayLoadTests(TestCase):
    def setUp(self):
        self.case = composition.CompositionTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def test_filtering_alone_does_not_change_the_forecast_or_read_previews(self):
        case = self.case
        source = case.editor.rows._snapshot()
        with (patch.object(source, 'preview') as preview,
              patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers):
            self.assertEqual(case.dialog(('composition', 'series_only'), 'only_matches', 'apply'), 'changed')
            self.assertEqual(headers.call_count, 2)
            preview.assert_not_called()
        before, filtered, limited = case.pages
        self.assertEqual(before.home_summary, 'Home opens with 3 titles in 2 rows · 72 more rows on demand')
        self.assertEqual(filtered.home_summary, before.home_summary)
        self.assertEqual(limited.home_summary, 'Home opens with 2 titles in 2 rows · 23 more rows on demand')
        self.assertTrue(case.tabs.save())
        window = home_window(case.reopen().rows, 201)
        self.assertEqual([len(row.cards) for row in window.rows], [1, 1])
        self.assertIsNotNone(window.next_id)

    def test_empty_pins_and_long_rows_follow_saved_order_and_the_page_limit(self):
        case = self.case
        case.lists[-1] = replace(case.lists[-1], items=tuple(Title('movie', i, 'Film') for i in range(1, 101)))
        case.open(case.reopen())
        self.assertEqual(case.dialog('clear', 99, 98, 100, 'back'), 'cancelled')
        self.assertEqual([page.home_summary for page in case.pages[1:]], [
            'Home is empty', 'Home is empty', 'Home opens with 1 title in 1 row',
            'Home opens with 21 titles in 2 rows'])
        self.assertEqual(len(case.visible(case.reopen())), 99)
