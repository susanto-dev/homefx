"""Refresh pinned Home details from a synthetic saved Video stop."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_local_restart as video
import test_skin_local_episode as shows
import test_skin_local_progress as movies
from test_skin_source import local
from tools.skin_panel import DetailsPanel
from tools.skin_playlists import Title
from tools.skin_remote import RemoteView
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class SavedHomeRemoteTests(TestCase):
    def open(self, *, series=False, later=False):
        case = shows.SavedEpisodeProgressTests() if series else movies.SavedMovieProgressTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        if later:
            prefix = tuple(Title('movie', i, 'Other') for i in range(100, 121))
            case.pin = replace(case.pin, items=prefix + case.pin.items)
            case.video.items[:0] = [dict(type='movie', movie=dict(ids=dict(trakt=t.id), title=t.title))
                                    for t in prefix]
            case.home = SavedHome(case.video.path, case.catalogue())
        self.tabs = SkinTabs(case.home, cancelled=lambda: False)
        self.options = dict(home_scope=lambda: case.scope, snapshot=case.video.preferences.widget_snapshot,
                            read_list=case.read, grant=case.grant, edition=video.CUT, duration=7200, as_of=video.NOW)
        self.case = case
        return case

    def refresh(self, panel, *, home=None, **changes):
        return self.tabs.active.saved_details(panel, home or self.case.home, self.case.restart,
                                              **dict(self.options, **changes))

    def test_filtered_later_page_refresh_replaces_panel_and_back_restores_exact_card(self):
        case = self.open(later=True)
        before = case.restart._path.read_bytes()
        for key in ('select', 'right', 'down', *(['right'] * 21)):
            card = self.tabs.press(key)
        self.assertEqual((card.control, card.window.page, card.card), (202, 2, 1))
        original = self.tabs.press('select').panel
        case.read.assert_not_called()
        object.__setattr__(original, 'title', 'Substitute')
        view = self.refresh(original)
        self.assertEqual(view, RemoteView('details', 202, panel=DetailsPanel(
            'resume', 'Private movie', 'Resume at 2:07 · Local')))
        self.assertEqual(self.refresh(original).state, 'invalid')
        case.read.assert_called_once_with(case.video.ref)
        current = self.refresh(view.panel, as_of=movies.LATER, read_trakt=case.activity)
        self.assertEqual(current.panel.progress, 'Resume at 0:40 · Trakt')
        self.assertEqual(self.tabs.press('back'), card)
        self.assertEqual(self.refresh(current.panel).state, 'invalid')
        self.assertEqual(case.read.call_count, 2)
        self.assertEqual(case.restart._path.read_bytes(), before)

    def test_equivalent_panel_or_another_editor_cannot_trigger_reads(self):
        case = self.open()
        self.tabs.press('down')
        panel = self.tabs.press('select').panel
        other = SavedHome(case.video.path, case.catalogue())
        self.assertEqual(self.refresh(panel, home=other).state, 'invalid')
        self.assertEqual(self.refresh(replace(panel)).state, 'invalid')
        case.read.assert_not_called()
        self.assertEqual(self.refresh(panel).state, 'details')

    def test_saved_stop_does_not_replace_source_choice_or_callback_return(self):
        case = self.open()
        card = self.tabs.press('down')
        original = self.tabs.press('select').panel
        saved = self.refresh(original).panel
        reader = Mock(side_effect=lambda title: [local(title)])
        options = dict(scope='local', local=reader, prompt=Mock(side_effect=[-1, 0]))
        request = self.tabs.video.request
        self.assertEqual(request(original, requested=True, **options), ('invalid', None))
        self.assertEqual(request(saved, requested=False, **options), ('ignored', None))
        reader.assert_not_called()
        self.assertEqual(request(saved, requested=True, **options), ('cancelled', None))
        self.assertIs(self.tabs.active.panel, saved)
        status, handle = request(saved, requested=True, **options)
        self.assertEqual(status, 'accepted')
        self.assertIsNone(self.tabs.active.panel)
        self.assertEqual(self.refresh(saved).state, 'busy')
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.tabs.video.take_focus(handle), card)
        self.assertIsNone(self.tabs.video.take_focus(handle))
        case.read.assert_called_once_with(case.video.ref)

    def test_episode_requires_a_current_choice_and_cancel_clears_it(self):
        case = self.open(series=True)
        self.tabs.press('down')
        card = self.tabs.press('right')
        panel = self.tabs.press('select').panel
        choose = self.tabs.active.choose_episode
        self.assertEqual(self.refresh(panel).state, 'invalid')
        self.assertTrue(choose(panel, case.series, lambda _: 1))
        self.assertFalse(choose(panel, case.series, lambda _: -1))
        self.assertEqual(self.refresh(panel).state, 'invalid')
        case.read.assert_not_called()
        self.assertTrue(choose(panel, case.series, lambda _: 1))
        current = self.refresh(panel).panel
        self.assertEqual(current, DetailsPanel('resume', 'Series', 'S1E2 · Resume at 2:07 · Local'))
        self.assertEqual(self.tabs.press('back'), card)
        self.assertEqual(self.refresh(self.tabs.press('select').panel).state, 'invalid')
        case.read.assert_called_once_with(case.video.ref)

    def test_withdrawal_during_read_closes_details_and_discards_return(self):
        case = self.open()
        self.tabs.press('down')
        panel = self.tabs.press('select').panel
        observed = []

        def read_list(ref):
            result = case.read(ref)
            observed.append(self.tabs.press('back').state)
            observed.append(self.refresh(panel).state)
            case.home.rows.hide(1)
            return result

        case.restart.read = Mock(wraps=case.restart.read)
        self.assertEqual(self.refresh(panel, read_list=read_list), RemoteView('selection_lost'))
        self.assertEqual(observed, ['busy', 'busy'])
        case.restart.read.assert_not_called()
        self.assertIsNone(self.tabs.active.panel)
        self.assertEqual(self.refresh(panel).state, 'invalid')
        self.assertEqual(self.tabs.press('back').state, 'tab')

    def test_changing_or_declining_episode_retires_saved_label_and_source_target(self):
        case = self.open(series=True)
        self.tabs.press('down')
        self.tabs.press('right')
        self.tabs.press('select')
        remote = self.tabs.active
        for index in (0, -1):
            self.assertTrue(remote.choose_episode(remote.panel, case.series, lambda _: 1))
            saved = self.refresh(remote.panel).panel
            self.assertTrue(saved.progress)
            self.assertEqual(remote.choose_episode(saved, case.series, lambda _: index), index == 0)
            self.assertEqual(remote.panel, DetailsPanel('empty', 'Series'))
            self.assertEqual(self.refresh(saved).state, 'invalid')
            self.assertEqual(self.tabs.video.request(saved, requested=True, prompt=Mock()), ('invalid', None))
        self.assertEqual(self.refresh(remote.panel).state, 'invalid')
        self.assertEqual(case.read.call_count, 2)
