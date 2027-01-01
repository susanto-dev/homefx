"""Use a number within the open Video season without bypassing confirmation."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_picker as episodes
import test_widget_episode_slots as sparse


class SparseEpisodeJumpTests(TestCase):
    def test_number_inside_broad_find_reaches_the_same_sparse_row_in_two_replies(self):
        flow = sparse.EpisodeSlotTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        season = flow.season

        def choose(prompt):
            return season.choose_episode(prompt, requested=True, title_query='chapter')

        with patch.object(season, '_current', wraps=season._current) as current:
            browse = Mock(side_effect=[4, 9, 9, 9])
            last = choose(browse)
            self.assertEqual((browse.call_count, current.call_count), (4, 6))
            current.reset_mock()
            jump = Mock(side_effect=[('episode', 10000), 0])
            chosen = choose(jump)
            self.assertEqual((jump.call_count, current.call_count), (2, 4))
        self.assertEqual(jump.call_args_list[0], browse.call_args_list[0])
        self.assertEqual(jump.call_args.args[0], ('S1E10000 · Chapter 5000',))
        self.assertEqual(chosen._item, last._item)
        self.assertEqual(flow.case.page.display()[1], 1)
        self.assertEqual(flow.case.flow.data.calls, [])


class EpisodeJumpTests(TestCase):
    def setUp(self):
        self.case = episodes.VideoEpisodePickerTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_nested_jump_and_exact_correction_after_stop_preserve_focus(self):
        season = self.case.season(500)
        picker = Mock(side_effect=[0, ('episode', 500), 0])
        selected = season.choose_episode(picker, requested=True)
        self.assertEqual(selected.identity['episode'], 500)
        self.assertEqual(picker.call_args.args[0], ('S1E500',))
        flow = self.case.flow
        self.assertEqual(flow.data.calls, [])
        video, tags = flow.flow.record(selected, 98, save=True)
        flow.data.library.clear()
        folder = video.take_folder(flow.read, requested=True, origins=tags)
        self.assertEqual(len(flow.data.calls), 7)
        flow.data.calls.clear()
        view, focus = folder.display()
        self.assertEqual(view['items'][focus]['episode'], 500)
        picker = Mock(side_effect=[('episode', 3), 0])
        earlier = folder.choose_episode(picker, requested=True, episode_number=30)
        self.assertEqual([call.args[0] for call in picker.call_args_list], [('S1E30',), ('S1E3',)])
        self.assertEqual(earlier.identity, flow.episode.identity)
        self.assertEqual(folder.display()[1], focus)
        self.assertEqual(flow.data.calls, [])

    def test_misses_cancellation_and_second_changes_never_bind(self):
        season = self.case.season(120)
        season.display()['items'][-1]['title'] = 'Other'
        with patch.object(season, '_select_current') as bind:
            for answers in ([('episode', 120)], [('episode', 121)], [('episode', True)], [('episode', 1.0)],
                            [('episode', 1), None], [('episode', 1), ('episode', 2)],
                            [('episode', 1), ('range', 1)], [0, ('range', 1), ('episode', 2)]):
                with self.subTest(answers=answers):
                    picker = Mock(side_effect=answers)
                    self.assertIsNone(season.choose_episode(picker, requested=True, title_query='episode'))
                    self.assertEqual(picker.call_count, len(answers))
            bind.assert_not_called()

    def test_exact_correction_rejects_same_upcoming_undated_or_unconfirmed_episode(self):
        season = self.case.season(selection='all')
        with patch.object(season, '_select_current') as bind:
            for answers in ([('episode', 3)], [('episode', 5)], [('episode', 6)], [('episode', 7), None],
                            [('episode', 7), ('episode', 2)]):
                with self.subTest(answers=answers):
                    picker = Mock(side_effect=answers)
                    self.assertIsNone(season.choose_episode(picker, requested=True, episode_number=3))
                    self.assertEqual(picker.call_count, len(answers))
            bind.assert_not_called()

    def test_stale_membership_or_shown_name_blocks_another_prompt(self):
        season = self.case.season(12)
        rows = season.display()['items']

        def rename(_):
            rows[-1]['title'] = 'Other'
            return ('episode', 3)

        for mode in (dict(title_query='episode'), dict(episode_number=12, show_titles=True)):
            with self.subTest(mode=mode):
                rows[-1]['title'] = 'Episode 12'
                prompt = Mock(side_effect=rename)
                self.assertIsNone(season.choose_episode(prompt, requested=True, **mode))
                prompt.assert_called_once()

        def withdraw(_):
            self.case.flow.data.library.select_lists([])
            return ('episode', 3)

        prompt = Mock(side_effect=withdraw)
        self.assertIsNone(season.choose_episode(prompt, requested=True))
        prompt.assert_called_once()
        self.assertIsNone(season.display())

    def test_new_confirmation_rechecks_the_actual_replacement_title(self):
        season = self.case.season(12)
        last = season.display()['items'][-1]
        last['title'] = 'Chapter [12]'

        def rename(_):
            if prompt.call_count == 1:
                return ('episode', 12)
            last['title'] = 'Updated'
            return 0

        prompt = Mock(side_effect=rename)
        with patch.object(season, '_select_current') as bind:
            self.assertIsNone(season.choose_episode(prompt, requested=True, episode_number=3, show_titles=True))
            self.assertEqual(prompt.call_args.args[0], ('S1E12 · Chapter (12)',))
            bind.assert_not_called()
