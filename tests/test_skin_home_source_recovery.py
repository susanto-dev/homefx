"""Keep a valid Home episode after Back, retire a corrected one at picker exit."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_home_episode_actions as episodes
import test_skin_saved_next as saved
from test_skin_source import local


class HomeSourceRecoveryTests(TestCase):
    def open(self):
        case = episodes.HomeEpisodeActionTests()
        self.addCleanup(case.doCleanups)
        self.flow = case.open()
        self.case = case
        self.remote = case.remote
        self.video = self.flow.tabs.video
        self.panel = self.flow.refresh(case.original).panel
        self.assertEqual(self.panel.progress, 'S1E2 · Resume at 2:07 · Local')
        self.reader = Mock(side_effect=lambda title: [local(title)])

    def request(self, panel, prompt):
        return self.video.request(panel, requested=True, scope='local', local=self.reader, prompt=prompt)

    def test_replaced_episode_clears_saved_label_and_allows_a_fresh_choice_in_place(self):
        self.open()

        def replace_episode(_):
            self.case.data.snapshot.series[1].update(id='trakt:episode:122', trakt_id=122)
            return 0

        self.assertEqual(self.request(self.panel, replace_episode), ('cancelled', None))
        self.assertEqual(self.video._source.recorded, ())
        self.assertEqual(self.remote.panel.progress, '')
        self.assertEqual(self.request(self.panel, self.fail), ('invalid', None))
        show = self.flow.tabs.press('right')
        self.assertEqual((show.state, show.episode, show.actions), ('details', '', ('Choose episode',)))
        self.assertTrue(self.remote.choose_episode(show.panel, self.case.data.series, lambda _: 0))
        state, handle = self.request(self.remote.panel, lambda _: 0)
        self.assertEqual(state, 'accepted')
        self.assertEqual([call.args[0]['episode'] for call in self.reader.call_args_list], [2, 1])
        self.case.data.read.assert_called_once()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.video.take_focus(handle), self.case.card)

    def test_cancelled_source_keeps_unchanged_resume_and_needs_no_new_episode_choice(self):
        self.open()
        self.assertEqual(self.request(self.panel, lambda _: -1), ('cancelled', None))
        self.assertIs(self.remote.panel, self.panel)
        state, handle = self.request(self.panel, lambda _: 0)
        self.assertEqual(state, 'accepted')
        self.case.data.read.assert_called_once()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.video.take_focus(handle), self.case.card)

    def test_correction_to_confirmed_next_retires_its_name_but_preserves_the_show(self):
        case = saved.SavedNextTests()
        self.addCleanup(case.doCleanups)
        case.open()
        case.case.snapshot.series[-1]['title'] = 'Crossing'
        self.assertTrue(case.choose(show_titles=True))
        view = case.remote.refresh_details(case.remote.panel)
        self.assertEqual((view.episode, view.episode_title), ('S2E1', 'Crossing'))

        def correct(_):
            case.activity.return_value = None
            return 0

        case.prompt.side_effect = correct
        self.assertNotEqual(case.request()[0], 'accepted')
        self.assertEqual((case.remote.panel.title, case.remote.panel.episode_title), ('Series', ''))
        self.assertEqual(case.request(), ('invalid', None))
        case.reader.assert_called_once()
        self.assertEqual(case.video._source.recorded, ())
        self.assertEqual(case.tabs.press('back'), case.card)

    def test_hidden_home_pin_clears_resume_and_reports_lost_focus_once(self):
        self.open()

        def hide(_):
            self.case.data.home.rows.hide(1)
            return -1

        self.assertNotEqual(self.request(self.panel, hide)[0], 'accepted')
        self.assertIsNone(self.remote.panel)
        self.assertEqual(self.flow.tabs.press('back').state, 'selection_lost')
        self.assertEqual(self.flow.tabs.press('back').state, 'tab')
        self.assertEqual(self.video._source.recorded, ())
