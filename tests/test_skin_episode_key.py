"""Confirm a known season and episode without stepping through range menus."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_episode_find as episodes
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE
from tools.skin_episodes import SeriesSnapshot


class EpisodeKeyTests(TestCase):
    def setUp(self):
        self.flow = episodes.EpisodeFindTests()
        self.flow.setUp()
        self.case = self.flow.case

    def test_search_to_final_episode_then_exact_recording_return(self):
        flow = self.flow
        snapshot = SeriesSnapshot(*self.case.scope, NOW,
                                  [aired(s, e) for s in range(50, 0, -1) for e in range(24, 0, -1)])
        self.assertTrue(self.case.index.publish(snapshot))
        self.assertTrue(flow.choose(None, episode_key=(50, 24)))
        flow.picker.assert_called_once_with(('S50E24 · Unwatched',))
        flow.range.assert_not_called()
        flow.season.assert_not_called()
        self.assertEqual(self.case.series.call_count, 2)
        self.assertFalse(flow.source.recorded)
        self.assertEqual(flow.request(), 'accepted')
        flow.local.assert_called_once_with(dict(EPISODE, season=50, episode=24))
        callbacks = flow.source.local_callbacks
        callbacks.callback('onPlayBackStopped')()
        self.assertEqual(flow.remote.take_focus(callbacks), flow.result)
        self.assertEqual(flow.remote.press('back'), flow.action)
        self.assertEqual(flow.remote.press('up'), flow.card)
        flow.lookup.assert_called_once()

    def test_home_raw_snapshot_missing_cancelled_or_replaced_choice(self):
        rows = [aired(2, 7), aired(1, 7, True)]
        read = Mock(return_value=SeriesSnapshot(*self.case.scope, NOW, rows))
        choose = self.case.home.choose_episode
        picker = Mock(return_value=0)
        self.assertTrue(choose(self.case.panel, read, picker, episode_key=(1, 7)))
        picker.assert_called_once_with(('S1E7 · Watched',))
        self.assertFalse(choose(self.case.panel, read, self.fail, episode_key=(1, 8)))
        self.assertFalse(choose(self.case.panel, read, lambda _: None, episode_key=(2, 7)))

        def change(_):
            rows.pop()
            return 0

        self.assertFalse(choose(self.case.panel, read, change, episode_key=(1, 7)))
        self.assertFalse(self.case.source.recorded)

    def test_invalid_or_conflicting_input_never_opens_a_menu(self):
        for key in ((True, 2), (1, 0), ('1', 4), (1000, 1), (1, 10001), (1,), [1, 2], (1, 2, 3)):
            self.assertFalse(self.flow.choose(None, episode_key=key))
        self.assertFalse(self.flow.choose('Chapter', episode_key=(2, 7)))
        self.case.series.assert_not_called()
        self.flow.picker.assert_not_called()
