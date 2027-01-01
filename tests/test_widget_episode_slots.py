"""Bound the saved season picker to row positions without changing progress order."""
from random import Random
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_recheck_cost as guarded
from tools import widget_episode_picker as picker


class EpisodeSlotTests(TestCase):
    def setUp(self):
        case = self.case = guarded.EpisodeRecheckCostTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        sample = case.view['items'][0]
        rows = [dict(sample, episode=2 * i, trakt_id=100 + i, id=f'trakt:episode:{100 + i}',
                     title=f'Chapter {i}') for i in range(1, 5001)]
        Random(897).shuffle(rows)
        case.view['items'] = rows
        self.season = case.open()

    def test_sparse_ranges_keep_only_slots_and_map_back_to_the_exact_title(self):
        rows = self.case.view['items']
        order = [row['episode'] for row in rows]
        prompts = Mock(side_effect=[4, 9, 9, ('range', 8), 9])
        narrow = picker._narrow_pages

        def inspect(slots, *args):
            self.assertEqual(len(slots), 5000)
            self.assertTrue(all(type(slot) is int for slot in slots))
            self.assertEqual([order[i] for i in slots], list(range(2, 10001, 2)))
            return narrow(slots, *args)

        with patch.object(picker, '_narrow_pages', inspect):
            choice = self.season.choose_episode(prompts, requested=True, show_titles=True)
        self.assertEqual([call.args[0][-1] for call in prompts.call_args_list],
                         ['S1E8002–S1E10000', 'S1E9802–S1E10000', 'S1E9982–S1E10000',
                          'S1E10000 · Chapter 5000', 'S1E9980 · Chapter 4990'])
        self.assertEqual((choice.identity['episode'], choice._item[-1]), (9980, 5090))
        self.assertEqual([row['episode'] for row in self.season.display()['items']], order)
        self.assertEqual(self.case.page.display()[1], 1)
        self.assertEqual(self.case.flow.data.calls, [])

    def test_sibling_reorder_before_a_narrower_range_does_not_retarget_a_slot(self):
        rows = self.case.view['items']

        def change(_):
            rows[0], rows[-1] = rows[-1], rows[0]
            return 4

        prompt = Mock(side_effect=change)
        self.assertIsNone(self.season.choose_episode(prompt, requested=True, title_query='chapter'))
        prompt.assert_called_once()
        self.assertEqual(self.case.flow.data.calls, [])
