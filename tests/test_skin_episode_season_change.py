"""Correct one explicit compact season choice while retaining the original show."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_episode_find as search
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE
from tools.skin_episodes import SeriesSnapshot


class SeasonCorrectionTests(TestCase):
    def setUp(self):
        self.search = search.EpisodeFindTests()
        self.search.setUp()
        self.home = self.search.case

    def test_wrong_last_season_of_999_then_fresh_source_and_exact_search_return(self):
        case = self.search
        home = self.home
        series = [dict(aired(s, e), title=f'Chapter {e}')
                  for s in range(999, 0, -1) for e in range(5, 0, -1)]
        self.assertTrue(home.index.publish(SeriesSnapshot(*home.scope, NOW, series)))

        def choose(prompt):
            return case.choose('chapter', picker=prompt, range_picker=prompt, season_picker=prompt)

        reopen = Mock(side_effect=[9, 9, 8, None, 9, 9, 7, 4])
        self.assertFalse(choose(reopen))
        self.assertTrue(choose(reopen))
        self.assertEqual((reopen.call_count, home.series.call_count), (8, 9))
        home.series.reset_mock()
        switch = Mock(side_effect=[9, 9, 8, ('season', 7), 4])
        self.assertTrue(choose(switch))
        self.assertEqual((switch.call_count, home.series.call_count), (5, 6))
        self.assertEqual(switch.call_args_list, [reopen.call_args_list[i] for i in (0, 1, 2, 3, 7)])
        self.assertEqual(switch.call_args.args[0][-1], 'S998E5 · Unwatched · Chapter 5')
        case.local.assert_not_called()
        self.assertEqual(case.request(), 'accepted')
        case.local.assert_called_once_with(dict(EPISODE, season=998, episode=5))
        handle = case.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(case.remote.take_focus(handle), case.result)
        case.lookup.assert_called_once()

    def choose_home(self, rows, prompt, **changes):
        case = self.home
        view = SeriesSnapshot(*case.scope, NOW, rows)
        options = dict(compact=True, show_titles=True, range_picker=prompt, season_picker=prompt)
        return case.home.choose_episode(case.panel, lambda: view, prompt, **dict(options, **changes))

    def test_replacement_keeps_title_filter_then_requires_range_and_singleton_choice(self):
        rows = [dict(aired(1, 1), title='Orbit')]
        rows.extend(dict(aired(3, n), title='Orbit' if n % 2 else 'Away') for n in range(1, 22))
        for reply in (None, ('season', 0), ('range', 0), 0):
            prompt = Mock(side_effect=[0, ('season', 1), 1, reply])
            self.assertEqual(self.choose_home(rows, prompt, title_query='orbit'), reply == 0)
            self.assertEqual(prompt.call_args_list[2].args[0], ('S3E1–S3E19', 'S3E21'))
            self.assertEqual(prompt.call_args.args[0], ('S3E21 · Unwatched · Orbit',))
            self.assertEqual(self.home.source.recorded, ())

    def test_new_membership_renamed_visible_title_or_lost_show_blocks_the_second_page(self):
        for change in ('season', 'replacement', 'name', 'lost'):
            with self.subTest(change=change):
                rows = [dict(aired(2, 1), title='[Orbit]'), aired(4, 3)]

                def correct(labels):
                    if labels[0] == 'Season 2':
                        return 0
                    if change == 'season':
                        rows.append(aired(1, 1))
                    elif change == 'replacement':
                        rows[1]['trakt_id'] += 1
                    elif change == 'name':
                        rows[0]['title'] = '(Orbit)'
                    else:
                        self.home.catalogue.revoke(3)
                    return 'season', 1

                prompt = Mock(side_effect=correct)
                self.assertFalse(self.choose_home(rows, prompt))
                self.assertEqual(prompt.call_count, 2)

    def test_only_the_last_explicit_menu_accepts_a_different_season(self):
        rows = [aired(s, 1) for s in range(1, 12)]
        for answers in ([0, 0, ('season', 0)], [0, 0, ('season', True)], [0, 0, ('season', 10)],
                        [0, 0, ('season', -1)], [1, ('season', 0)]):
            prompt = Mock(side_effect=answers)
            self.assertFalse(self.choose_home(rows, prompt))
            self.assertEqual(prompt.call_count, len(answers))
        direct = Mock(return_value=('season', 1))
        self.assertFalse(self.choose_home(rows, direct, episode_key=(1, 1)))
        direct.assert_called_once()
