"""A plain key on the same Search details must not discard the chosen saved list."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_saved_pin_filter as shared
import test_skin_saved_pin_flow as pins
from tools.skin_search_remote import SearchView


class SearchPinRedrawTests(TestCase):
    def open(self):
        choice = pins.SavedPinFlowTests()
        self.addCleanup(choice.doCleanups)
        flow = choice.open(series=True)
        self.assertEqual(choice.choose().panel.progress, 'S1E2 · Resume at 2:07 · Local')
        self.choice = choice
        return flow

    def test_remote_keys_and_cancelled_source_keep_episode_for_startup_and_exact_return(self):
        flow = self.open()
        remote = flow.tabs.active
        original = remote.panel
        for key in ('left', 'right', 'up', 'down', 'select'):
            view = flow.tabs.press(key)
            self.assertEqual((view.state, view.panel.episode, view.panel.progress), ('details', 'S1E2', ''))
        self.assertEqual(flow.video.request(original, requested=True, prompt=self.fail), ('invalid', None))
        self.assertEqual(flow.video.request(remote.panel, requested=True, scope='local',
                                            local=lambda _: [flow.case.grant], prompt=lambda _: -1),
                         ('cancelled', None))
        flow.case.read.assert_called_once()
        flow.start()
        self.assertEqual(flow.decide(), ('resume', 127))
        flow.land(127)
        flow.stop()
        self.choice.prompt.assert_called_once()
        self.assertEqual(flow.case.read.call_count, 4)

    def test_explicit_refresh_rechecks_the_same_pin_without_another_hundred_list_picker(self):
        shared_case = shared.SavedPinFilterTests()
        self.addCleanup(shared_case.doCleanups)
        shared_case.open()
        case, remote = shared_case.case, shared_case.remote
        prompt = Mock(side_effect=[9, 9])
        with patch.object(shared_case.catalogue, '_containing_pins',
                          wraps=shared_case.catalogue._containing_pins) as scan:
            self.assertEqual(shared_case.refresh(prompt).state, 'details')
            panel = shared_case.tabs.press('right').panel
            self.assertEqual(panel.progress, '')
            case.read.assert_called_once_with(case.video.ref)
            fresh = remote.saved_details(panel, case.home, case.restart, home_scope=lambda: case.scope,
                                         snapshot=case.video.preferences.widget_snapshot, read_list=case.read,
                                         grant=case.grant, edition=shared.movies.video.CUT,
                                         duration=7200, as_of=shared.movies.video.NOW)
            self.assertEqual(fresh.panel.progress, 'Resume at 2:07 · Local')
            self.assertEqual((scan.call_count, prompt.call_count, case.read.call_count), (1, 2, 2))
        self.assertEqual(shared_case.tabs.press('back'), shared_case.card)

    def test_resaved_layout_or_episode_cancellation_cannot_renew_the_choice(self):
        flow = self.open()
        flow.case.home.save()
        self.assertEqual(flow.tabs.press('left'), SearchView('selection_lost'))
        self.assertIsNone(flow.tabs.active.panel)
        flow.case.read.assert_called_once()

        flow = self.open()
        remote = flow.tabs.active
        panel = flow.tabs.press('up').panel
        self.assertFalse(remote.choose_episode(panel, flow.case.series, lambda _: -1))
        self.assertEqual(remote.panel.episode, '')
        self.assertTrue(remote.choose_episode(remote.panel, flow.case.series, lambda _: 1))
        flow.start()
        self.assertEqual(flow.decide(), ('stale', None))
        flow.case.read.assert_called_once()
        flow.picker.assert_not_called()
        flow.stop()
