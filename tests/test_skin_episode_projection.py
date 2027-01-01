"""Project only the requested coordinate after validating a full mutable series."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_episode_find as search
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE
from tools import skin_episodes as episodes


class EpisodeProjectionTests(TestCase):
    def setUp(self):
        self.flow = search.EpisodeFindTests()
        self.flow.setUp()
        self.case = self.flow.case

    def snapshot(self, rows):
        return episodes.SeriesSnapshot(*self.case.scope, NOW, rows)

    def test_exact_final_episode_through_redraw_recording_and_search_return(self):
        rows = [dict(aired(2, n), title=f'Chapter {n}') for n in range(1, 5001)]
        read = Mock(return_value=self.snapshot(rows))
        flow = self.flow
        with (patch.object(episodes.trakt_views, '_regular_progress',
                           wraps=episodes.trakt_views._regular_progress) as validate,
              patch.object(episodes, '_option', wraps=episodes._option) as option,
              patch.object(episodes, '_name', wraps=episodes._name) as name):
            self.assertTrue(flow.choose(None, episode_key=(2, 5000), show_titles=True, read=read))
            flow.picker.assert_called_once_with(('S2E5000 · Unwatched · Chapter 5000',))
            flow.panel = flow.remote.refresh_details(flow.remote.panel).panel
            self.assertEqual((flow.panel.episode, flow.panel.episode_title), ('S2E5000', 'Chapter 5000'))
            self.assertEqual(flow.source.recorded, ())
            self.assertEqual(flow.request(), 'accepted')
            flow.local.assert_called_once_with(dict(EPISODE, episode=5000))
            handle = flow.source.local_callbacks
            handle.callback('onPlayBackStopped')()
            self.assertEqual(flow.remote.take_focus(handle), flow.result)
            self.assertEqual((read.call_count, validate.call_count), (8, 13))
            self.assertTrue(all(call.args[0] is rows for call in validate.call_args_list))
            self.assertEqual((option.call_count, name.call_count), (13, 13))
            self.assertTrue(all(call.args[0] is rows[-1] for call in option.call_args_list))

    def test_invalid_unselected_tail_still_vetoes_the_first_coordinate(self):
        rows = [dict(aired(2, 1), title='Opening'), aired(2, 2)]
        snapshot = self.snapshot(rows)
        rows.append(dict(rows[-1]))
        self.assertFalse(self.flow.choose(None, episode_key=(2, 1), read=lambda: snapshot, show_titles=True))
        self.flow.picker.assert_not_called()
        rows.pop()
        self.assertTrue(self.flow.choose(None, episode_key=(2, 1), read=lambda: snapshot, show_titles=True))

        def invalidate(*_):
            rows[-1]['progress'] = 101
            return 0

        self.assertNotEqual(self.flow.request(invalidate), 'accepted')
        self.assertEqual(self.flow.source.recorded, ())

    def test_gap_before_later_season_never_selects_its_same_number(self):
        rows = [dict(aired(1, 1), title='First'), dict(aired(2, 2), title='Second')]
        snapshot = self.snapshot(rows)
        self.assertTrue(self.case.index.publish(snapshot))
        for read in (lambda: snapshot, self.case.index):
            self.assertFalse(self.case.home.choose_episode(self.case.panel, read, self.flow.picker,
                                                           episode_key=(1, 2), show_titles=True))
        self.flow.picker.assert_not_called()
