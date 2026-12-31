"""Confirm an exact aired episode in the open season before separate source and resume choices."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_picker as picker
from tools.native_playback import EventResult


class ExactEpisodeTests(TestCase):
    def setUp(self):
        case = self.case = picker.VideoEpisodePickerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.flow = case.flow

    def test_last_episode_reopens_the_same_saved_stop_after_one_confirmation(self):
        season = self.case.season(500)
        # A number remains useful even when the title is unavailable.
        season.display()['items'][-1].update(title_unknown=True)
        ranges = Mock(side_effect=[4, 9, 9])
        exact = Mock(return_value=0)
        with patch.object(season, '_current', wraps=season._current) as check:
            last = season.choose_episode(ranges, requested=True)
            self.assertEqual(sum(len(call.args[0]) for call in ranges.call_args_list), 25)
            self.assertEqual(check.call_count, 5)
            check.reset_mock()
            chosen = season.choose_episode(exact, requested=True, episode_number=500)
            exact.assert_called_once_with(('S1E500',))
            self.assertEqual(check.call_count, 3)
        self.assertEqual((chosen.identity, chosen._source), (last.identity, self.flow.route))
        self.assertEqual(self.flow.data.calls, [])

        video, tags = self.flow.flow.record(chosen, 98, save=True)
        self.flow.data.library.clear()
        folder = video.take_folder(self.flow.read, requested=True, origins=tags)
        self.assertEqual(len(self.flow.data.calls), 7)
        self.flow.data.calls.clear()
        view, focus = folder.display()
        self.assertEqual(view['items'][focus]['episode'], 500)
        earlier = folder.choose_episode(exact, requested=True, episode_number=3)
        self.assertEqual(earlier.identity, self.flow.episode.identity)
        # The recording helper requires an explicit source, confirms Resume
        # at the saved offset and checks a separate landing sample.
        latest = folder.choose_episode(exact, requested=True, episode_number=500)
        self.assertEqual(latest.identity, chosen.identity)
        for origin, offset in ((earlier, 143), (latest, 98)):
            replay, stamp = self.flow.flow.record(origin, offset)
            self.assertEqual(replay.capture('onPlayBackStopped', origins=stamp)(), EventResult.ACCEPTED)
        self.assertEqual(folder.display()[1], focus)
        self.assertEqual(self.case.page.display()[1], 1)
        self.assertEqual(self.flow.data.calls, [])

    def test_unknown_unaired_filtered_or_invalid_number_never_falls_back(self):
        season = self.case.season(selection='all')
        prompt = Mock(return_value=0)
        for number in (True, '1', 1.0, 0, -1, 5, 6, 8, 10001):
            self.assertIsNone(season.choose_episode(prompt, requested=True, episode_number=number))
        self.assertIsNone(season.choose_episode(prompt, requested=True, episode_number=1, title_query='1'))
        self.assertIsNone(season.choose_episode(prompt, requested=False, episode_number=1))
        narrowed = self.case.season()
        self.assertIsNone(narrowed.choose_episode(prompt, requested=True, episode_number=1))
        prompt.assert_not_called()
        self.assertEqual(self.flow.data.calls, [])

    def test_cancel_or_change_during_confirmation_does_not_bind_a_replacement(self):
        season = self.case.season(12)
        items = season.display()['items']
        for answer in (None, True, 1):
            self.assertIsNone(season.choose_episode(lambda _: answer, requested=True, episode_number=3))

        def reorder(labels):
            self.assertEqual(labels, ('S1E3',))
            items.reverse()
            return 0

        self.assertIsNone(season.choose_episode(reorder, requested=True, episode_number=3))
        self.assertIsNone(season.display())
        self.assertEqual(self.flow.data.calls, [])
