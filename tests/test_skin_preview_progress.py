"""Explicitly use a local Search preview as the saved Video progress pin."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote_saved as saved
import test_skin_saved_pin_filter as shared
from tools.native_playback import EventResult
from tools.skin_search_remote import SearchView


class PreviewProgressTests(TestCase):
    def open(self, *, series=False, hidden=False, staged=False):
        flow = saved.SavedHomeRemoteTests()
        self.addCleanup(flow.doCleanups)
        self.case = flow.open(series=series, later=not series)
        self.options = flow.options
        if hidden or staged:
            self.case.home.rows.hide(1)
            if staged:
                self.case.home.save()
                self.case.home.rows.pin(1)
            flow.tabs = saved.SkinTabs(self.case.home, cancelled=lambda: False)
        self.tabs = flow.tabs
        for key in ('right', 'right', 'down'):
            self.tabs.press(key)
        self.remote = self.tabs.active
        self.remote.edit(403 if series else 402, 'Private')
        self.card = self.remote.flush()
        self.header = self.remote.matching_lists()
        self.tabs.press('select')
        self.preview = self.remote.find_title('Series' if series else 'Private movie')
        self.panel = self.tabs.press('select').panel
        self.case.read.assert_not_called()

    def refresh(self, **changes):
        options = dict(self.options, use_preview=True)
        return self.remote.saved_details(self.panel, self.case.home, self.case.restart, **dict(options, **changes))

    def test_filtered_second_page_to_saved_startup_and_exact_find_return(self):
        self.open()
        self.assertEqual((self.preview.page, self.preview.focus), (2, 1))
        panel = self.refresh().panel
        self.assertEqual(panel.progress, 'Resume at 2:07 · Local')
        self.case.read.assert_called_once_with(self.case.video.ref)
        video = self.tabs.video
        status, handle = video.request(panel, requested=True, scope='local',
                                       local=lambda _: [self.case.grant], prompt=lambda _: 0)
        self.assertEqual(status, 'accepted')
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        args = dict(self.options, restart=self.case.restart, started_ns=0, picker=Mock(return_value=0))
        self.assertEqual(video.saved_startup(handle, list_id=2, **args), ('stale', None))
        args['picker'].assert_not_called()
        self.assertEqual(video.saved_startup(handle, **args), ('resume', 127))
        self.assertEqual(handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(video.landing(handle, 1))
        self.assertEqual(self.case.read.call_count, 4)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(video.take_focus(handle), self.preview)
        self.assertEqual(self.tabs.press('back'), self.header)
        self.assertEqual(self.tabs.press('back'), self.card)

    def test_100_aliases_need_no_picker_no_other_membership_or_preview(self):
        flow = shared.SavedPinFilterTests()
        self.addCleanup(flow.doCleanups)
        flow.open()
        remote, case = flow.remote, flow.case
        remote.edit(402, 'Weekend')
        remote.flush()
        remote.matching_lists()
        remote.press('select')
        preview = remote.find_title('movie')
        flow.panel = remote.press('select').panel
        with (patch.object(flow.catalogue, '_containing_pins') as scan,
              patch.object(flow.catalogue, 'preview') as pages):
            result = remote.saved_details(flow.panel, case.home, case.restart, use_preview=True,
                                          home_scope=lambda: case.scope, snapshot=case.video.preferences.widget_snapshot,
                                          read_list=case.read, grant=case.grant, edition=saved.video.CUT,
                                          duration=7200, as_of=saved.video.NOW)
        self.assertEqual(result.panel.progress, 'Resume at 2:07 · Local')
        case.read.assert_called_once_with(case.video.ref)
        scan.assert_not_called()
        pages.assert_not_called()
        self.assertEqual(remote.press('back'), preview)

    def test_episode_requires_explicit_choice_and_an_unambiguous_request(self):
        self.open(series=True)
        prompt = Mock()
        self.assertEqual(self.refresh(), SearchView('invalid'))
        self.assertTrue(self.remote.choose_episode(self.panel, self.case.series, lambda _: 1))
        for args in (dict(use_preview=1), dict(use_preview=False), dict(list_id=1), dict(pin_prompt=prompt)):
            self.assertEqual(self.refresh(**args), SearchView('invalid'))
        prompt.assert_not_called()
        self.case.read.assert_not_called()
        self.assertEqual(self.refresh().panel.progress, 'S1E2 · Resume at 2:07 · Local')
        self.assertEqual(self.tabs.press('back'), self.preview)

    def test_hidden_pin_stays_on_details_and_back_needs_no_private_read(self):
        self.open(hidden=True)
        self.assertIs(self.refresh().panel, self.panel)
        self.assertEqual(self.tabs.press('back'), self.preview)
        self.assertEqual(self.refresh(), SearchView('invalid'))
        self.case.read.assert_not_called()

    def test_staged_visibility_does_not_override_saved_hidden_pin(self):
        self.open(staged=True)
        self.assertEqual(self.refresh(), SearchView('selection_lost'))
        self.case.read.assert_not_called()

    def test_busy_back_or_regular_title_details_never_supply_a_preview_pin(self):
        self.open()
        with self.case.home.rows._dialog_lock:
            self.assertEqual(self.refresh(), SearchView('busy'))
        self.assertEqual(self.tabs.press('back'), self.preview)
        self.assertEqual(self.tabs.press('back'), self.header)
        self.assertEqual(self.tabs.press('back'), self.card)
        self.panel = self.tabs.press('select').panel
        self.assertIsNotNone(self.panel)
        self.assertEqual(self.refresh(), SearchView('invalid'))
        self.case.read.assert_not_called()

    def test_layout_rewritten_during_read_withdraws_progress_and_focus(self):
        self.open()

        saved = []

        def read(ref):
            result = self.case.read(ref)
            self.case.home.save()
            saved.append(ref)
            return result

        self.assertEqual(self.refresh(read_list=read), SearchView('selection_lost'))
        self.assertEqual(saved, [self.case.video.ref])
        self.assertIsNone(self.remote.panel)
        self.assertEqual(self.remote.flush(), SearchView('input'))
