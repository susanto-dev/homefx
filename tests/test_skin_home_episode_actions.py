"""Home keeps the explicitly chosen episode visible until Back or a fresh choice."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import test_skin_remote_next as successors
import test_skin_remote_saved as saved
from test_native_next import NEXT
from tools.skin_panel import details_panel


PICK = ('Choose episode',)
READY = PICK + ('Choose personal source',)


class HomeEpisodeActionTests(TestCase):
    def open(self):
        case = saved.SavedHomeRemoteTests()
        self.addCleanup(case.doCleanups)
        data = case.open(series=True)
        movie = case.tabs.press('down')
        self.assertEqual(movie.actions, ())
        self.assertEqual(case.tabs.press('select').actions, ('Choose personal source',))
        self.assertEqual(case.tabs.press('back'), movie)
        self.card = case.tabs.press('right')
        view = case.tabs.press('select')
        self.assertEqual((view.episode, view.actions), ('', PICK))
        self.remote = case.tabs.active
        self.assertTrue(self.remote.choose_episode(view.panel, data.series, lambda _: 1))
        self.assertIs(self.remote.panel, view.panel)
        data.series.reset_mock()
        self.original = view.panel
        self.data = data
        return case

    def test_refresh_and_keys_recheck_only_the_series_back_forgets_choice(self):
        case = self.open()
        current = self.remote.refresh_details(self.original)
        self.assertEqual((current.episode, current.actions), ('S1E2', READY))
        self.assertIsNot(current.panel, self.original)
        for stale in (self.original, replace(current.panel)):
            self.assertEqual(self.remote.refresh_details(stale).state, 'invalid')
            self.assertEqual(case.tabs.video.request(stale, requested=True, prompt=None), ('invalid', None))
        self.data.series.assert_called_once_with()
        for key in ('up', 'right', 'select'):
            before = current.panel
            current = case.tabs.press(key)
            self.assertIsNot(current.panel, before)
            self.assertEqual((current.episode, current.actions), ('S1E2', READY))
        self.assertEqual(self.data.series.call_count, 4)
        self.data.read.assert_not_called()
        self.assertEqual(case.tabs.press('back'), self.card)
        self.assertEqual(case.tabs.press('select').actions, PICK)
        self.assertEqual(case.refresh(self.remote.panel).state, 'invalid')
        self.assertEqual(self.data.series.call_count, 4)

    def test_saved_label_replaced_on_rechoice_and_decline_retires_source_action(self):
        case = self.open()
        view = case.refresh(self.original)
        self.assertEqual((view.episode, view.actions), ('S1E2', READY))
        self.assertIn('Resume', view.panel.progress)
        self.assertTrue(self.remote.choose_episode(view.panel, self.data.series, lambda _: 0))
        self.assertEqual(self.remote.refresh_details(view.panel).state, 'invalid')
        changed = self.remote.refresh_details(self.remote.panel)
        self.assertEqual((changed.episode, changed.actions, changed.panel.progress), ('S1E1', READY, ''))
        self.assertFalse(self.remote.choose_episode(changed.panel, self.data.series, lambda _: -1))
        self.assertEqual(self.remote.refresh_details(changed.panel).state, 'invalid')
        cleared = case.tabs.press('left')
        self.assertEqual((cleared.episode, cleared.actions), ('', PICK))
        self.assertEqual(case.refresh(cleared.panel).state, 'invalid')
        self.data.read.assert_called_once()

    def test_reentrant_redraw_and_access_loss_drop_the_panel_and_return_path(self):
        case = self.open()
        seen = []

        def withdraw():
            seen.append(self.remote.refresh_details(self.original).state)
            seen.append(case.tabs.press('back').state)
            self.data.home.rows.hide(1)
            return self.data.snapshot

        self.data.series.side_effect = withdraw
        lost = self.remote.refresh_details(self.original)
        self.assertEqual(seen, ['busy', 'busy'])
        self.assertEqual((lost.state, lost.actions, lost.episode), ('selection_lost', (), ''))
        self.assertIsNone(self.remote.panel)
        self.assertEqual(case.tabs.press('back').state, 'tab')
        self.data.read.assert_not_called()

    def test_series_removed_during_final_projection_vetoes_the_label(self):
        self.open()

        def project(rows, details):
            panel = details_panel(rows, details)
            self.data.snapshot.series.clear()
            return panel

        with patch('tools.skin_remote.details_panel', side_effect=project):
            view = self.remote.refresh_details(self.original)
        self.assertEqual((view.state, view.episode, view.actions), ('selection_lost', '', ()))
        self.assertIsNone(self.remote.panel)
        self.data.series.assert_called_once_with()
        self.data.read.assert_not_called()

    def test_next_needs_a_separate_request_on_the_latest_display_only(self):
        case = successors.HomeRemoteNextTests()
        case.setUp()
        self.assertTrue(case.remote.choose_next(case.panel, case.read, lambda _: True))
        view = case.remote.press('down')
        self.assertEqual((view.episode, view.actions), ('S3E1', READY))
        self.assertEqual(case.request(), 'invalid')
        case.local.assert_not_called()
        case.pick.assert_not_called()
        case.panel = view.panel
        self.assertEqual(case.request(), 'accepted')
        case.local.assert_called_once_with(NEXT)
        self.assertEqual(case.remote.refresh_details(view.panel).state, 'busy')

    def test_corrected_next_cannot_keep_a_stale_episode_on_screen(self):
        case = successors.HomeRemoteNextTests()
        case.setUp()
        self.assertTrue(case.remote.choose_next(case.panel, case.read, lambda _: True))
        view = case.remote.refresh_details(case.panel)
        case.series[0].update(watched=False, aired_unwatched=True)
        self.assertEqual(case.remote.press('right').state, 'selection_lost')
        self.assertEqual(case.remote.refresh_details(view.panel).state, 'invalid')
        case.local.assert_not_called()
