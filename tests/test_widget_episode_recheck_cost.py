"""Keep the entire guarded season current without rebuilding unchanged episode IDs."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_picker as episodes
from tools import episode_origin


class EpisodeRecheckCostTests(TestCase):
    def setUp(self):
        case = episodes.VideoEpisodePickerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.page, self.flow = case.page, case.flow
        self.view = self.flow.read(*self.flow.route)
        self.flow.data.calls.clear()

    def open(self):
        return self.page.open_season(0, 1, lambda *_: self.view, requested=True, episode_filter='aired_unwatched')

    def test_5000_episode_reader_preserves_all_range_checks_but_only_binds_the_final_choice(self):
        sample = self.view['items'][0]
        self.view['items'] = [dict(sample, episode=i, trakt_id=100 + i, id=f'trakt:episode:{100 + i}')
                              for i in range(1, 5001)]
        season = self.open()
        prompt = Mock(side_effect=[4, 9, 9, 9])
        with patch.object(episode_origin, '_integer', wraps=episode_origin._integer) as bounds, \
                patch.object(season, '_current', wraps=season._current) as guard:
            result = season.choose_episode(prompt, requested=True)
            self.assertEqual(result.identity['episode'], 5000)
            self.assertEqual([len(call.args[0]) for call in prompt.call_args_list], [5, 10, 10, 10])
            self.assertEqual(guard.call_count, 6)
            self.assertEqual([call.args[0] for call in bounds.call_args_list], [sample['show_id'], 5100])
        self.assertEqual(self.page.display()[1], 1)
        self.assertEqual(self.flow.data.calls, [])

    def test_invalid_initial_identifier_and_oversized_trakt_id_cannot_establish_the_snapshot(self):
        last = self.view['items'][-1]
        for change in (dict(id='trakt:episode:1'), dict(trakt_id=2 ** 63, id=f'trakt:episode:{2 ** 63}'),
                       dict(show_id=2 ** 63, show_trakt_id=2 ** 63)):
            with self.subTest(change=change), patch.dict(self.view, items=[dict(last, **change)]):
                with self.assertRaises(ValueError):
                    episode_origin.EpisodeOrigin(self.flow.route, self.view, 0)

    def test_late_sibling_change_in_confirmation_blocks_binding_even_with_the_same_numeric_id(self):
        class Alias(str):
            pass

        last = self.view['items'][-1]
        for change in (dict(id=Alias(last['id'])), dict(id='trakt:episode:1'),
                       dict(trakt_id=float(last['trakt_id'])), dict(watched=True, aired_unwatched=False)):
            with self.subTest(change=change), patch.dict(last):
                season = self.open()

                def update(_):
                    last.update(change)
                    return 0

                with patch.object(season, '_select_current') as bind:
                    self.assertIsNone(season.choose_episode(update, requested=True))
                    bind.assert_not_called()
                self.assertIsNone(season.display())
        self.assertEqual(self.flow.data.calls, [])
