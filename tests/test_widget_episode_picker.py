"""Number-based navigation without changing Video's progress-sorted directories."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_returned_show as returned
from tools.native_playback import EventResult


class VideoEpisodePickerTests(TestCase):
    def setUp(self):
        self.flow = flow = returned.ReturnedShowTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.page = flow.page()

    def season(self, size=None, selection='aired_unwatched'):
        data = self.flow.data
        if size is not None:
            data.episodes = [data.episode(i, '2026-11-01T00:00:00Z') for i in range(1, size + 1)]
            data.progress = [dict(number=i, completed=False) for i in range(1, size + 1)]
        result = self.page.open_season(0, 1, self.flow.read, requested=True, episode_filter=selection)
        data.calls.clear()
        return result

    def test_last_of_five_hundred_then_resume_an_earlier_episode_without_moving_focus(self):
        flow = self.flow
        season = self.season(500)
        view = season.display()
        order = [row['episode'] for row in view['items']]
        self.assertNotEqual(order, sorted(order))
        self.assertEqual(order.index(500) + 1, 500)
        menus = []

        def last(labels):
            menus.append(labels)
            return len(labels) - 1

        chosen = season.choose_episode(last, requested=True)
        self.assertEqual([len(labels) for labels in menus], [5, 10, 10])
        self.assertEqual([labels[-1] for labels in menus], ['S1E401–S1E500', 'S1E491–S1E500', 'S1E500'])
        self.assertEqual((chosen.identity['episode'], chosen._source), (500, flow.route))
        self.assertEqual([row['episode'] for row in season.display()['items']], order)
        self.assertEqual(sum(map(len, menus)), 25)  # Down from the first slot, then Select per menu.
        self.assertEqual(flow.data.calls, [])
        video, tags = flow.flow.record(chosen, 98, save=True)
        flow.data.library.clear()
        folder = video.take_folder(flow.read, requested=True, origins=tags)
        self.assertEqual(len(flow.data.calls), 7)
        flow.data.calls.clear()
        returned_view, focus = folder.display()
        self.assertEqual(returned_view['items'][focus]['episode'], 500)
        pick = Mock(side_effect=[0, 0, 2])
        earlier = folder.choose_episode(pick, requested=True)
        self.assertEqual(earlier.identity, flow.episode.identity)
        replay, tag = flow.flow.record(earlier, 143)
        self.assertEqual(replay.capture('onPlayBackStopped', origins=tag)(), EventResult.ACCEPTED)
        self.assertEqual(folder.display()[1], focus)
        self.assertEqual(self.page.display()[1], 1)
        self.assertEqual(flow.data.calls, [])

    def test_single_last_row_still_requires_choice_and_reentrant_selection_is_ignored(self):
        season = self.season(11)
        nested = []

        def cancel(labels):
            nested.append(season.select(0, requested=True))
            nested.append(self.page.select(1, requested=True))
            return 1 if len(labels) == 2 else None

        self.assertIsNone(self.page.choose_episode(self.fail, requested=True))
        self.assertIsNone(season.choose_episode(self.fail, requested=False))
        self.assertIsNone(season.choose_episode(cancel, requested=True))
        self.assertEqual(nested, [None] * 4)
        picker = Mock(side_effect=[1, 0])
        self.assertEqual(season.choose_episode(picker, requested=True).identity['episode'], 11)
        self.assertEqual(picker.call_args.args[0], ('S1E11',))
        self.assertEqual(self.flow.data.calls, [])

    def test_unfiltered_season_omits_upcoming_and_undated_rows_and_rechecks_airing(self):
        season = self.season(selection='all')
        picker = Mock(return_value=4)
        self.assertEqual(season.choose_episode(picker, requested=True).identity['episode'], 7)
        picker.assert_called_once_with(('S1E1', 'S1E2', 'S1E3', 'S1E4', 'S1E7'))
        row = season.display()['items'][4]

        def change(_):
            row.update(release_status='aired', aired_unwatched=True)
            return 4

        self.assertIsNone(season.choose_episode(change, requested=True))
        self.assertEqual(self.flow.data.calls, [])

    def test_sibling_correction_during_range_prevents_next_prompt(self):
        season = self.season(100)
        row = season.display()['items'][0]

        def withdraw(_):
            row.update(watched=True, aired_unwatched=False)
            return 9

        picker = Mock(side_effect=withdraw)
        self.assertIsNone(season.choose_episode(picker, requested=True))
        picker.assert_called_once()
        self.assertIsNone(season.display())
        self.assertEqual(self.flow.data.calls, [])
