"""Bound repeated title matching without trusting a mutable saved season."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_picker as episodes
from tools import widget_episode_picker as choices


class VideoTitleWorkTests(TestCase):
    def setUp(self):
        self.case = episodes.VideoEpisodePickerTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_500_matches_checked_once_with_all_range_and_origin_guards(self):
        season = self.case.season(500)
        for row in season.display()['items']:
            row['title'] = f"Episode {row['episode']} " + 'É' * 220

        picker = Mock(side_effect=[4, 9, 9])
        with patch.object(choices, '_match', wraps=choices._match) as match, \
                patch.object(season, '_current', wraps=season._current) as current:
            result = season.choose_episode(picker, requested=True, title_query='éÉ')
            self.assertEqual(result.identity['episode'], 500)
            self.assertEqual([len(call.args[0]) for call in picker.call_args_list], [5, 10, 10])
            self.assertEqual(match.call_count, 500)
            self.assertEqual(current.call_count, 5)

            # Back on a new request has its own inputs and stops before binding.
            match.reset_mock()
            current.reset_mock()
            picker = Mock(side_effect=[4, None])
            self.assertIsNone(season.choose_episode(picker, requested=True, title_query='éÉ'))
            self.assertEqual(match.call_count, 500)
            self.assertEqual(current.call_count, 2)
        self.assertEqual(self.case.flow.data.calls, [])

    def test_same_string_becoming_known_during_range_changes_membership(self):
        season = self.case.season(12)
        rows = season.display()['items']
        for row in rows:
            row['title'] = 'Chapter'
        rows[-1]['title_unknown'] = True

        def reveal(_):
            rows[-1]['title_unknown'] = False
            return 1

        picker = Mock(side_effect=reveal)
        with patch.object(choices, '_match', wraps=choices._match) as match:
            self.assertIsNone(season.choose_episode(picker, requested=True, title_query='chapter'))
            picker.assert_called_once()
            self.assertEqual(match.call_count, 13)
        self.assertEqual(self.case.flow.data.calls, [])

    def test_unrelated_correction_allowed_but_original_hit_must_remain_known(self):
        season = self.case.season(12)
        hit, other = season.display()['items'][:2]
        hit['title'] = 'Orbit'

        def correct(_):
            other['title'] = 'Corrected'
            return 0

        chosen = season.choose_episode(correct, requested=True, title_query='Orbit')
        self.assertEqual(chosen.identity['episode'], hit['episode'])

        def hide(_):
            hit['title_unknown'] = True
            return 0

        self.assertIsNone(season.choose_episode(hide, requested=True, title_query='Orbit'))
        self.assertEqual(self.case.flow.data.calls, [])
