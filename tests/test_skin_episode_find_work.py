"""Find reuses only the same published, guarded season scope in one dialog."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_episode_find as search
from test_skin_seasons import aired
from tools import skin_episodes as episodes


class SearchTitleWorkTests(TestCase):
    def setUp(self):
        case = self.case = search.EpisodeFindTests()
        case.setUp()
        case.range.side_effect = case.picker.side_effect = lambda labels: len(labels) - 1
        self.rows = [dict(aired(2, n), title=f'Chapter {n}') for n in range(5000, 0, -1)]
        self.view = episodes.SeriesSnapshot(*case.case.scope, search.NOW, self.rows)
        self.index = case.case.index
        self.assertTrue(self.index.publish(self.view))

    def test_one_projection_for_three_ranges_then_separate_source(self):
        case = self.case
        with patch.object(episodes, '_story_options', wraps=episodes._story_options) as work:
            self.assertTrue(case.choose('chapter'))
            self.assertEqual(work.call_count, 1)
            self.assertEqual(case.case.series.call_count, 5)
            self.assertEqual(case.range.call_count, 3)
            self.assertEqual(case.source.recorded, ())
            self.assertEqual(case.request(), 'accepted')
        case.local.assert_called_once_with(dict(search.EPISODE, episode=5000))
        case.lookup.assert_called_once()

    def test_held_stale_revision_cannot_advance_to_another_range(self):
        case = self.case
        held = self.index()

        def withdraw(_):
            self.index.withdraw()
            return 4

        case.range.side_effect = withdraw
        self.assertFalse(case.choose('chapter', read=lambda: held))
        case.range.assert_called_once()
        case.picker.assert_not_called()

    def test_changed_membership_in_earlier_range_blocks_later_selection(self):
        case = self.case

        def replace(_):
            self.rows[-1]['title'] = 'Opening'
            self.assertTrue(self.index.publish(self.view))
            return 4

        case.range.side_effect = replace
        self.assertFalse(case.choose('chapter'))
        case.range.assert_called_once()
        case.picker.assert_not_called()

    def test_narrowing_to_one_season_keeps_only_its_matching_numbers(self):
        case = self.case
        self.view.series[:] = [dict(aired(s, n), title='Chapter' if n % 2 else 'Other')
                               for s in (4, 2) for n in range(1, 32)]
        self.assertTrue(self.index.publish(self.view))
        case.season.return_value = 0
        with patch.object(episodes, '_story_options', wraps=episodes._story_options) as work:
            self.assertTrue(case.choose('chapter'))
            work.assert_called_once()
        case.range.assert_called_once_with(('S2E1–S2E19', 'S2E21–S2E31'))
        self.assertEqual(case.remote._episode._episode[:2], (2, 31))
