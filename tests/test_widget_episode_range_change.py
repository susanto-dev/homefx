"""Correct a Video episode range once without restarting the season picker."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_picker as episodes


class EpisodeRangeChangeTests(TestCase):
    def setUp(self):
        self.case = episodes.VideoEpisodePickerTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_change_last_range_in_place_then_return_to_original_episode(self):
        season = self.case.season(500)
        with patch.object(season, '_current', wraps=season._current) as current:
            reopen = Mock(side_effect=[4, 9, None, 4, 8, 9])
            self.assertIsNone(season.choose_episode(reopen, requested=True, show_titles=True))
            baseline = season.choose_episode(reopen, requested=True, show_titles=True)
            self.assertEqual((reopen.call_count, current.call_count), (6, 8))
            current.reset_mock()
            switch = Mock(side_effect=[4, 9, ('range', 8), 9])
            chosen = season.choose_episode(switch, requested=True, show_titles=True)
            self.assertEqual((switch.call_count, current.call_count), (4, 6))
            self.assertEqual(switch.call_args_list, [reopen.call_args_list[i] for i in (0, 1, 2, 5)])
        self.assertEqual(chosen.identity, baseline.identity)
        self.assertEqual(chosen.identity['episode'], 490)
        self.assertEqual(self.case.flow.data.calls, [])

        video, tags = self.case.flow.flow.record(chosen, 98, save=True)
        self.case.flow.data.library.clear()
        folder = video.take_folder(self.case.flow.read, requested=True, origins=tags)
        self.case.flow.data.calls.clear()
        view, focus = folder.display()
        self.assertEqual(view['items'][focus]['episode'], 490)
        earlier = folder.choose_episode(Mock(side_effect=[4, 8, ('range', 0), 0]), requested=True)
        self.assertEqual(earlier.identity['episode'], 401)
        self.assertEqual(folder.display()[1], focus)
        self.assertEqual(self.case.flow.data.calls, [])

    def test_sparse_matches_still_confirm_a_single_last_choice(self):
        season = self.case.season(21)
        for row in season.display()['items']:
            if row['episode'] % 2:
                row['title'] = 'Orbit'
        picker = Mock(side_effect=[0, ('range', 1), 0])
        result = season.choose_episode(picker, requested=True, title_query='orbit')
        self.assertEqual(picker.call_args.args[0], ('S1E21 · Orbit',))
        self.assertEqual(result.identity['episode'], 21)

    def test_no_unoffered_same_repeated_or_cancelled_corrections(self):
        season = self.case.season(12)
        with patch.object(season, '_select_current') as bind:
            for answers in ([('range', 1)], [0, ('range', 0)], [0, ('range', True)],
                            [0, ('range', 2)], [0, ('range', -1)], [0, ('range', 1), None],
                            [0, ('range', 1), ('range', 0)]):
                with self.subTest(answers=answers):
                    picker = Mock(side_effect=answers)
                    self.assertIsNone(season.choose_episode(picker, requested=True))
                    self.assertEqual(picker.call_count, len(answers))
            exact = Mock(return_value=('range', 0))
            self.assertIsNone(season.choose_episode(exact, requested=True, episode_number=1))
            exact.assert_called_once()
            bind.assert_not_called()

    def test_correction_must_recheck_shown_titles_and_folder_before_new_menu(self):
        season = self.case.season(12)
        row = next(row for row in season.display()['items'] if row['episode'] == 1)

        def correct(labels):
            if len(labels) == 2:
                return 0
            row['title'] = 'Changed'
            return ('range', 1)

        picker = Mock(side_effect=correct)
        self.assertIsNone(season.choose_episode(picker, requested=True, show_titles=True))
        self.assertEqual(picker.call_count, 2)

        def withdraw(labels):
            if len(labels) == 2:
                return 0
            self.case.flow.data.library.select_lists([])
            return ('range', 1)

        picker = Mock(side_effect=withdraw)
        self.assertIsNone(season.choose_episode(picker, requested=True))
        self.assertEqual(picker.call_count, 2)
