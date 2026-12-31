"""Find aired titles within one saved Video season, including its fresh return."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_episode_picker as episodes
from tools.native_playback import EventResult


class SavedSeasonFindTests(TestCase):
    def setUp(self):
        self.case = case = episodes.VideoEpisodePickerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.flow = case.flow
        self.data = self.flow.data

    def test_name_shortcut_to_500_then_a_saved_resume_without_moving_parent_or_episode_focus(self):
        self.data.episodes = [self.data.episode(i, '2026-11-01T00:00:00Z') for i in range(1, 501)]
        self.data.progress = [dict(number=i, completed=False) for i in range(1, 501)]
        self.data.episodes[-1]['title'] = 'Finale'
        self.data.episodes[2]['title'] = 'Orbit [Part $1]'
        season = self.case.season()
        numbers = Mock(side_effect=[4, 9, 9])
        by_number = season.choose_episode(numbers, requested=True)
        self.assertEqual(numbers.call_count, 3)
        title = Mock(return_value=0)
        chosen = season.choose_episode(title, requested=True, title_query='  fInALe  ')
        title.assert_called_once_with(('S1E500 · Finale',))
        self.assertEqual(chosen.identity, by_number.identity)
        self.assertEqual(chosen._source, self.flow.route)
        self.assertEqual(self.data.calls, [])
        video, tags = self.flow.flow.record(chosen, 98, save=True)
        self.data.library.clear()
        folder = video.take_folder(self.flow.read, requested=True, origins=tags)
        self.assertEqual(len(self.data.calls), 7)
        self.data.calls.clear()
        view, focus = folder.display()
        self.assertEqual(view['items'][focus]['episode'], 500)
        # The earlier stop is now found by name in progress order.
        earlier = folder.choose_episode(title, requested=True, title_query='orbit')
        self.assertEqual(title.call_count, 2)
        self.assertEqual(title.call_args.args[0], ('S1E3 · Orbit (Part ＄1)',))
        self.assertEqual(earlier.identity, self.flow.episode.identity)
        replay, stamp = self.flow.flow.record(earlier, 143)
        self.assertEqual(replay.capture('onPlayBackStopped', origins=stamp)(), EventResult.ACCEPTED)
        self.assertEqual(folder.display()[1], focus)
        self.assertEqual(self.case.page.display()[1], 1)
        self.assertEqual(self.data.calls, [])

    def test_noncontiguous_hits_keep_real_coordinates_and_require_a_final_reply(self):
        season = self.case.season(33)
        for row in season.display()['items']:
            if row['episode'] % 3 == 0:
                row['title'] = 'Return'
        picker = Mock(side_effect=[1, None])
        self.assertIsNone(season.choose_episode(picker, requested=True, title_query='Return'))
        self.assertEqual([call.args[0] for call in picker.call_args_list],
                         [('S1E3–S1E30', 'S1E33'), ('S1E33 · Return',)])
        chosen = season.choose_episode(Mock(side_effect=[1, 0]), requested=True, title_query='Return')
        self.assertEqual(chosen.identity['episode'], 33)
        self.assertEqual(self.data.calls, [])

    def test_filtered_out_unknown_unsafe_or_unaired_names_never_fall_back_to_numbers(self):
        season = self.case.season(selection='all')
        rows = season.display()['items']
        rows[0].update(title='Missing', title_unknown=True)
        rows[1].update(title='Missing\n')
        rows[4].update(title='Missing')
        rows[5].update(title='Missing')
        for query in ('Missing', '', True, 'x' * 129, 'bad\n'):
            self.assertIsNone(season.choose_episode(self.fail, requested=True, title_query=query))
        self.assertIsNone(season.choose_episode(self.fail, requested=False, title_query='Synthetic'))
        narrowed = self.case.season()
        self.assertIsNone(narrowed.choose_episode(self.fail, requested=True, title_query='episode 1'))
        self.assertEqual(self.data.calls, [])

    def test_renaming_hit_or_adding_match_during_dialog_invalidates_the_reply(self):
        season = self.case.season(33)
        rows = season.display()['items']
        hit, other = rows[0], rows[1]
        hit['title'] = 'Orbit'

        def add_match(_):
            other['title'] = 'Orbit'
            return 0

        self.assertIsNone(season.choose_episode(add_match, requested=True, title_query='Orbit'))

        def rename(_):
            hit['title'] = 'Orbit 2'
            return 0

        self.assertIsNone(season.choose_episode(rename, requested=True, title_query='Orbit'))
        self.assertIsNotNone(season.display())
        self.assertEqual(self.data.calls, [])
