"""Correct a short final Video group without restarting a saved season search."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_recheck_cost as guarded
from tools import widget_episode_picker as choices


class ShortRangeTests(TestCase):
    def setUp(self):
        self.case = guarded.EpisodeRecheckCostTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def season(self, count):
        sample = self.case.view['items'][0]
        self.case.view['items'] = [
            dict(sample, episode=i, trakt_id=100 + i, id=f'trakt:episode:{100 + i}',
                 title=f'Chapter {i}' if i % 2 == 0 else 'Other')
            for i in range(count, 0, -1)
        ]
        return self.case.open()

    def test_single_match_in_wrong_thousand_can_reopen_an_earlier_group_without_retyping(self):
        season = self.season(2002)

        def choose(prompt):
            return season.choose_episode(prompt, requested=True, title_query='chapter')

        with (patch.object(choices, '_match', wraps=choices._match) as match,
              patch.object(season, '_current', wraps=season._current) as current):
            reopen = Mock(side_effect=[1, None, 0, 9, 9, 9])
            self.assertIsNone(choose(reopen))
            baseline = choose(reopen)
            self.assertEqual((reopen.call_count, match.call_count, current.call_count), (6, 4004, 8))
            self.assertEqual(reopen.call_args_list[1].args[0], ('S1E2002 · Chapter 2002',))
            match.reset_mock()
            current.reset_mock()
            switch = Mock(side_effect=[1, ('range', 0), 9, 9, 9])
            result = choose(switch)
            self.assertEqual((switch.call_count, match.call_count, current.call_count), (5, 2002, 7))
            self.assertEqual(switch.call_args_list, [reopen.call_args_list[i] for i in (0, 1, 3, 4, 5)])
        self.assertEqual(result._item, baseline._item)
        self.assertEqual(result.identity['episode'], 2000)
        self.assertEqual(self.case.page.display()[1], 1)
        self.assertEqual(self.case.flow.data.calls, [])

    def test_corrected_hundred_needs_an_explicit_episode_and_allows_no_second_change(self):
        season = self.season(109)
        with patch.object(season, '_select_current') as select:
            for replies in ([1, ('range', 0), None], [1, ('range', 0), 9, None],
                            [1, ('range', 0), 9, ('range', 8)], [1, ('range', 1)], [1, ('range', 2)]):
                with self.subTest(replies=replies):
                    picker = Mock(side_effect=replies)
                    self.assertIsNone(season.choose_episode(picker, requested=True))
                    self.assertEqual(picker.call_count, len(replies))
            select.assert_not_called()

    def test_changed_title_or_order_blocks_replacement_before_its_first_menu(self):
        for field in ('title', 'episode'):
            with self.subTest(field=field):
                season = self.season(102)

                def change(_):
                    if picker.call_count == 1:
                        return 1
                    self.case.view['items'][0][field] = 'Changed' if field == 'title' else 103
                    return ('range', 0)

                picker = Mock(side_effect=change)
                self.assertIsNone(season.choose_episode(picker, requested=True, show_titles=True))
                self.assertEqual(picker.call_count, 2)
