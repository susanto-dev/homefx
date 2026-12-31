"""Bind a single episode on either side of a fresh, complete season return."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_returned_show as returned
from tools import episode_origin
from tools.native_playback import EventResult


class SeasonSelectionCostTests(TestCase):
    def setUp(self):
        flow = self.flow = returned.ReturnedShowTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.data = data = flow.data
        data.episodes = [data.episode(i, '2026-11-01T00:00:00Z') for i in range(1, 501)]
        data.progress = [dict(number=i, completed=False) for i in range(1, 501)]
        self.page = flow.page()
        data.calls.clear()

    def choose_three(self, folder, view):
        items = view['items']
        self.assertEqual(len(items), 500)
        indices = (0, 200, 499)
        with patch.object(episode_origin, '_series_rows', wraps=episode_origin._series_rows) as series:
            chosen = [folder.select(i, requested=True) for i in indices]
        self.assertEqual([len(call.args[0]) for call in series.call_args_list], [1, 1, 1])
        for index, episode in zip(indices, chosen):
            self.assertEqual(episode._source, self.flow.route)
            self.assertEqual(episode.identity['episode'], items[index]['episode'])
            self.assertEqual(episode._item[-1], items[index]['trakt_id'])
        self.assertEqual(self.data.calls, [])

    def test_middle_and_last_choices_before_and_after_reordered_resume(self):
        flow = self.flow
        child = self.page.open_season(0, 1, flow.read, requested=True, episode_filter='aired_unwatched')
        self.assertEqual(len(self.data.calls), 3)
        self.data.calls.clear()
        view = child.display()
        self.choose_three(child, view)
        position = next(i for i, item in enumerate(view['items']) if item['episode'] == 3)
        replay, tags = flow.flow.record(child.select(position, requested=True), 143)
        self.assertEqual(replay.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
        self.assertEqual(self.data.calls, [])
        self.data.pauses.clear()
        self.data.library.clear()
        folder = replay.take_folder(flow.read, requested=True, origins=tags)
        self.assertEqual(len(self.data.calls), 7)
        self.data.calls.clear()
        refreshed, focus = folder.display()
        self.assertNotEqual(position, focus)
        self.assertEqual(refreshed['items'][focus]['episode'], 3)
        self.choose_three(folder, refreshed)

    def test_sibling_losing_filter_eligibility_inside_binding_retires_the_whole_child(self):
        view = self.flow.read(*self.flow.route)
        guard = Mock(return_value=None)
        child = self.page.open_season(0, 1, lambda *_: dict(view, guard=guard),
                                      requested=True, episode_filter='aired_unwatched')
        sibling = view['items'][0]

        def correct():
            view['guard']()
            if guard.call_count == 2:
                sibling.update(watched=True, aired_unwatched=False)

        guard.reset_mock()
        guard.side_effect = correct
        self.assertIsNone(child.select(499, requested=True))
        self.assertEqual(guard.call_count, 2)
        sibling.update(watched=False, aired_unwatched=True)
        self.assertIsNone(child.display())
