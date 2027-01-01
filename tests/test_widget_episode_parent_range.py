"""Adjust one earlier episode range without reloading or searching the season again."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_picker as episodes
import test_widget_episode_slots as sparse
from tools import widget_episode_picker as choices


class ParentRangeTests(TestCase):
    def season(self, size):
        flow = episodes.VideoEpisodePickerTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        return flow.season(size)

    def test_wrong_hundred_keeps_sparse_search_scope_and_parent_focus(self):
        flow = sparse.EpisodeSlotTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        season = flow.season
        order = [row['episode'] for row in season.display()['items']]

        def choose(dialog):
            return season.choose_episode(dialog, requested=True, title_query='chapter')

        with patch.object(choices, '_match', wraps=choices._match) as match, \
                patch.object(season, '_current', wraps=season._current) as guard:
            reopen = Mock(side_effect=[4, 0, None, 4, 9, 9, 9])
            self.assertIsNone(choose(reopen))
            baseline = choose(reopen)
            self.assertEqual((reopen.call_count, match.call_count, guard.call_count), (7, 10000, 9))
            match.reset_mock()
            guard.reset_mock()
            switch = Mock(side_effect=[4, 0, ('range', 9), 9, 9])
            result = choose(switch)
            self.assertEqual((switch.call_count, match.call_count, guard.call_count), (5, 5000, 7))
            self.assertEqual(switch.call_args_list, [reopen.call_args_list[i] for i in (0, 1, 2, 5, 6)])
        self.assertEqual(result._item, baseline._item)
        self.assertEqual(result.identity['episode'], 10000)
        self.assertEqual([row['episode'] for row in season.display()['items']], order)
        self.assertEqual(flow.case.page.display()[1], 1)
        self.assertEqual(flow.case.flow.data.calls, [])

    def test_short_tail_still_requires_confirmation(self):
        season = self.season(101)
        picker = Mock(side_effect=[0, ('range', 1), None])
        self.assertIsNone(season.choose_episode(picker, requested=True))
        self.assertEqual(picker.call_args.args[0], ('S1E101',))
        picker.side_effect = [0, ('range', 1), 0]
        self.assertEqual(season.choose_episode(picker, requested=True).identity['episode'], 101)

    def test_no_same_unknown_or_second_correction(self):
        season = self.season(120)
        with patch.object(season, '_select_current') as select:
            for answers in ([0, ('range', 0)], [0, ('range', True)], [0, ('range', 2)],
                            [0, ('range', 1), ('range', 0)], [0, ('range', 1), 0, ('range', 1)]):
                with self.subTest(answers=answers):
                    picker = Mock(side_effect=answers)
                    self.assertIsNone(season.choose_episode(picker, requested=True))
                    self.assertEqual(picker.call_count, len(answers))
            select.assert_not_called()

    def test_changed_search_membership_blocks_corrected_menu(self):
        season = self.season(120)
        items = season.display()['items']

        def change(_):
            if picker.call_count == 1:
                return 0
            items[-1]['title'] = 'Replaced'
            return ('range', 1)

        picker = Mock(side_effect=change)
        self.assertIsNone(season.choose_episode(picker, requested=True, title_query='episode'))
        self.assertEqual(picker.call_count, 2)

    def test_saved_list_withdrawal_blocks_corrected_menu(self):
        flow = episodes.VideoEpisodePickerTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        season = flow.season(120)

        def withdraw(_):
            if picker.call_count == 1:
                return 0
            flow.flow.data.library.select_lists([])
            return ('range', 1)

        picker = Mock(side_effect=withdraw)
        self.assertIsNone(season.choose_episode(picker, requested=True))
        self.assertEqual(picker.call_count, 2)
        self.assertIsNone(season.display())
        self.assertEqual(flow.flow.data.calls, [])
