"""Recover from a wrong compact episode group without restarting the show."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_episode_find as search
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE
from tools.skin_episodes import SeriesSnapshot


class CompactEpisodeGroupTests(TestCase):
    def setUp(self):
        self.search = search.EpisodeFindTests()
        self.search.setUp()
        self.home = self.search.case

    def test_search_from_short_tail_to_full_group_then_exact_return(self):
        case, home = self.search, self.home
        rows = [dict(aired(2, i), title='Orbit' if i % 2 else 'Other') for i in range(2002, 0, -1)]
        self.assertTrue(home.index.publish(SeriesSnapshot(*home.scope, NOW, rows)))
        restart = Mock(side_effect=[1, None, 0, 9, 9, 9])
        self.assertFalse(case.choose('orbit', picker=restart, range_picker=restart))
        self.assertTrue(case.choose('orbit', picker=restart, range_picker=restart))
        self.assertEqual((restart.call_count, home.series.call_count), (6, 7))
        home.series.reset_mock()
        correct = Mock(side_effect=[1, ('range', 0), 9, 9, 9])
        self.assertTrue(case.choose('orbit', picker=correct, range_picker=correct))
        self.assertEqual((correct.call_count, home.series.call_count), (5, 6))
        self.assertEqual(correct.call_args_list, [restart.call_args_list[i] for i in (0, 1, 3, 4, 5)])
        self.assertEqual(correct.call_args_list[1].args[0], ('S2E2001 · Unwatched · Orbit',))
        case.local.assert_not_called()
        self.assertEqual(case.request(), 'accepted')
        case.local.assert_called_once_with(dict(EPISODE, episode=1999))
        handle = case.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(case.remote.take_focus(handle), case.result)
        case.lookup.assert_called_once()

    def choose_home(self, rows, prompt):
        home = self.home
        snapshot = SeriesSnapshot(*home.scope, NOW, rows)
        return home.home.choose_episode(home.panel, lambda: snapshot, prompt, range_picker=prompt,
                                        season_picker=prompt, compact=True, show_titles=True)

    def test_home_from_nested_range_to_short_tail_requires_confirmation_and_spends_correction(self):
        rows = [aired(1, 1)] + [aired(2, i) for i in range(101, 0, -1)]
        for reply in (None, ('season', 0), ('range', 0), 0):
            prompt = Mock(side_effect=[1, 0, ('range', 1), reply])
            self.assertEqual(self.choose_home(rows, prompt), reply == 0)
            self.assertEqual(prompt.call_count, 4)
            self.assertEqual(prompt.call_args.args[0], ('S2E101 · Unwatched',))
            self.assertEqual(self.home.source.recorded, ())

    def test_home_short_tail_rechecks_original_scope_through_nested_menus(self):
        for change in ('title', 'boundary', 'repeat', 'back', 'withdraw'):
            with self.subTest(change=change):
                self.check_rejected_change(change)

    def check_rejected_change(self, change):
        rows = [dict(aired(2, i), title='[Orbit]') for i in range(1, 102)]

        def answer(labels):
            if prompt.call_count == 1:
                return 1
            if prompt.call_count == 2:
                if change == 'title':
                    rows[-1]['title'] = '(Orbit)'
                return 'range', 0
            if change == 'boundary':
                rows.pop()
            elif change == 'withdraw':
                self.home.catalogue.revoke(3)
            elif change == 'repeat':
                return 'range', 1
            elif change == 'back':
                return None
            return 0

        prompt = Mock(side_effect=answer)
        self.assertFalse(self.choose_home(rows, prompt))
        self.assertEqual(prompt.call_count, 2 if change == 'title' else 3)
