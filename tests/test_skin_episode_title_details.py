"""Display the last confirmed name only while its exact episode remains current."""
from unittest import TestCase

import test_skin_episode_find as episodes
import test_skin_remote_saved as saved
from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE
from tools.skin_episodes import SeriesSnapshot


NAME = 'Finale [Part $2]'
PLAIN = 'Finale (Part ＄2)'


class SavedEpisodeTitleTests(TestCase):
    def setUp(self):
        self.flow = saved.SavedHomeRemoteTests()
        self.addCleanup(self.flow.doCleanups)
        self.case = self.flow.open(series=True)
        self.case.snapshot.series[1].update(title=NAME, title_unknown=False)
        self.case.series.reset_mock()
        self.tabs = self.flow.tabs

    def choose(self):
        remote = self.tabs.active
        panel = self.tabs.press('select').panel
        self.assertTrue(remote.choose_episode(panel, self.case.series, lambda _: 0,
                                               episode_key=(1, 2), show_titles=True))
        self.assertEqual(self.case.series.call_count, 2)
        view = remote.refresh_details(panel)
        self.assertEqual(self.case.series.call_count, 3)
        self.assertIs(remote.panel, view.panel)
        self.assertEqual((view.panel.title, view.panel.episode_title), ('Series', PLAIN))
        self.assertEqual(remote.refresh_details(panel).state, 'invalid')
        object.__setattr__(view.panel, 'episode_title', 'Substitute')
        return view

    def test_home_saved_stop_uses_verified_name_and_cancel_retires_both(self):
        self.tabs.press('down')
        card = self.tabs.press('right')
        view = self.choose()
        self.assertEqual(view.episode, 'S1E2')
        refreshed = self.flow.refresh(view.panel)
        self.assertEqual((refreshed.episode, refreshed.episode_title), ('S1E2', PLAIN))
        self.assertEqual(refreshed.panel.progress, 'S1E2 · Resume at 2:07 · Local')
        self.assertEqual(self.case.series.call_count, 5)
        self.case.read.assert_called_once()
        remote = self.tabs.active
        self.assertFalse(remote.choose_episode(refreshed.panel, self.case.series, lambda _: None,
                                               episode_key=(1, 2), show_titles=True))
        self.assertEqual((remote.panel.episode_title, remote.panel.progress), ('', ''))
        self.assertEqual(self.tabs.press('back'), card)
        self.assertEqual(self.tabs.press('select').panel.episode_title, '')

    def test_search_saved_stop_requires_current_name_and_rejects_renamed_series(self):
        for key in ('right', 'right', 'down'):
            self.tabs.press(key)
        remote = self.tabs.active
        remote.edit(403, 'Series')
        remote.flush()
        view = self.choose()
        panel = self.flow.refresh(view.panel, list_id=1).panel
        self.assertEqual((panel.episode, panel.episode_title), ('S1E2', PLAIN))
        self.assertEqual(panel.progress, 'S1E2 · Resume at 2:07 · Local')
        self.assertEqual(self.case.series.call_count, 6)
        self.case.read.assert_called_once()
        self.case.snapshot.series[1]['title'] = 'Renamed'
        self.assertEqual(self.flow.refresh(panel, list_id=1).state, 'selection_lost')
        self.assertIsNone(remote.panel)


class EpisodeTitleRedrawTests(TestCase):
    def setUp(self):
        self.flow = episodes.EpisodeFindTests()
        self.flow.setUp()
        self.case = self.flow.case
        rows = [dict(aired(2, 1), title=NAME), dict(aired(2, 2), title=NAME, title_unknown=True)]
        self.assertTrue(self.case.index.publish(SeriesSnapshot(*self.case.scope, NOW, rows)))

    def test_search_name_is_display_only_and_does_not_survive_return(self):
        remote = self.flow.remote
        self.assertTrue(self.flow.choose(None, episode_key=(2, 1), show_titles=True))
        self.flow.panel = remote.refresh_details(remote.panel).panel
        self.assertEqual((self.flow.panel.episode, self.flow.panel.episode_title), ('S2E1', PLAIN))
        self.assertEqual(self.flow.request(), 'accepted')
        self.flow.local.assert_called_once_with(dict(EPISODE, episode=1))
        handle = self.case.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(remote.take_focus(handle), self.flow.result)
        self.assertEqual(remote.press('select').panel.episode_title, '')

    def test_home_hidden_or_unknown_name_stays_empty_and_withdrawal_closes_panel(self):
        remote = self.case.home
        for number, show, label in ((1, False, ''), (2, True, ''), (1, True, PLAIN)):
            self.assertTrue(remote.choose_episode(remote.panel, self.case.series, lambda _: 0,
                                                   episode_key=(2, number), show_titles=show))
            view = remote.refresh_details(remote.panel)
            self.assertEqual((view.episode, view.episode_title), (f'S2E{number}', label))
        self.case.index.withdraw()
        self.assertEqual(remote.refresh_details(remote.panel).state, 'selection_lost')
        self.assertIsNone(remote.panel)
