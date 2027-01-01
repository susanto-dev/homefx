"""Change a compact episode page once without repeating earlier range menus."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_episode_find as search
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE
from tools.skin_episodes import SeriesSnapshot


class EpisodeRangeChangeTests(TestCase):
    def setUp(self):
        self.search = search.EpisodeFindTests()
        self.search.setUp()
        self.home = self.search.case

    def test_search_corrects_the_last_range_of_5000_then_returns_to_the_same_result(self):
        case = self.search
        home = self.home
        rows = [dict(aired(2, i), title=f'Chapter {i}') for i in range(5000, 0, -1)]
        self.assertTrue(home.index.publish(SeriesSnapshot(*home.scope, NOW, rows)))
        reopen = Mock(side_effect=[4, 9, 9, None, 4, 9, 8, 9])
        self.assertFalse(case.choose('Chapter', picker=reopen, range_picker=reopen))
        self.assertTrue(case.choose('Chapter', picker=reopen, range_picker=reopen))
        self.assertEqual((reopen.call_count, home.series.call_count), (8, 9))
        home.series.reset_mock()
        correct = Mock(side_effect=[4, 9, 9, ('range', 8), 9])
        self.assertTrue(case.choose('Chapter', picker=correct, range_picker=correct))
        self.assertEqual((correct.call_count, home.series.call_count), (5, 6))
        self.assertEqual(correct.call_args_list, [reopen.call_args_list[i] for i in (0, 1, 2, 3, 7)])
        self.assertEqual(correct.call_args.args[0][-1], 'S2E4990 · Unwatched · Chapter 4990')
        case.local.assert_not_called()
        self.assertEqual(case.request(), 'accepted')
        case.local.assert_called_once_with(dict(EPISODE, episode=4990))
        handle = case.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(case.remote.take_focus(handle), case.result)
        case.lookup.assert_called_once()

    def choose_home(self, rows, prompt, **kwargs):
        home = self.home
        view = SeriesSnapshot(*home.scope, NOW, rows)
        return home.home.choose_episode(home.panel, lambda: view, prompt, range_picker=prompt,
                                        compact=True, show_titles=True, **kwargs)

    def test_home_sparse_range_stays_in_selected_season_and_confirms_a_single_result(self):
        rows = [dict(aired(s, i), title='Orbit' if i % 2 else 'Other')
                for s in (1, 3) for i in range(21, 0, -1)]
        prompt = Mock(side_effect=[1, 0, ('range', 1), 0])
        self.assertTrue(self.choose_home(rows, prompt, season_picker=prompt, title_query='orbit'))
        self.assertEqual(prompt.call_args_list[1].args[0], ('S3E1–S3E19', 'S3E21'))
        self.assertEqual(prompt.call_args.args[0], ('S3E21 · Unwatched · Orbit',))
        self.assertEqual(self.home.source.recorded, ())

    def test_changed_visible_title_or_shifted_boundary_prevents_replacement(self):
        for correction in ('name', 'boundary', 'withdraw'):
            with self.subTest(correction=correction):
                rows = [dict(aired(2, i), title='[Orbit]') for i in range(1, 22)]

                def change(labels):
                    if len(labels) == 3:
                        return 0
                    if correction == 'name':
                        rows[0]['title'] = '(Orbit)'
                    elif correction == 'boundary':
                        rows.pop()
                    else:
                        self.home.catalogue.revoke(3)
                    return 'range', 1

                prompt = Mock(side_effect=change)
                self.assertFalse(self.choose_home(rows, prompt))
                self.assertEqual(prompt.call_count, 2)

    def test_no_unoffered_repeat_or_implied_selection_and_back_still_cancels(self):
        rows = [aired(2, i) for i in range(1, 12)]
        for answers in ([0, ('range', 0)], [0, ('range', True)], [0, ('range', 2)],
                        [0, ('range', 1), None], [0, ('range', 1), ('range', 0)]):
            with self.subTest(answers=answers):
                prompt = Mock(side_effect=answers)
                self.assertFalse(self.choose_home(rows, prompt))
                self.assertEqual(prompt.call_count, len(answers))
        exact = Mock(return_value=('range', 0))
        self.assertFalse(self.choose_home(rows, exact, episode_key=(2, 1)))
        exact.assert_called_once()
