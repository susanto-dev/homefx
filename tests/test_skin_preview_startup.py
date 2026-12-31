"""Name the open Search playlist once, without refreshing progress before startup."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_preview_progress as preview
from test_skin_local_progress import LATER
from tools.native_playback import EventResult


class PreviewStartupTests(TestCase):
    def open(self, **changes):
        flow = self.flow = preview.PreviewProgressTests()
        self.addCleanup(flow.doCleanups)
        flow.open(**changes)
        self.video = flow.tabs.video
        self.reader = Mock(return_value=[flow.case.grant])
        self.choose = Mock(return_value=0)
        self.resume = Mock(return_value=0)
        return flow

    def request(self, **changes):
        options = dict(requested=True, use_preview=True, scope='local', local=self.reader, prompt=self.choose)
        return self.video.request(self.flow.panel, **dict(options, **changes))

    def start(self):
        status, handle = self.request()
        self.assertEqual(status, 'accepted')
        self.reader.assert_called_once()
        self.choose.assert_called_once()
        self.flow.case.read.assert_not_called()
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        return handle

    def decide(self, handle, **changes):
        return self.video.saved_startup(handle, restart=self.flow.case.restart, started_ns=0,
                                        picker=self.resume, **dict(self.flow.options, **changes))

    def test_page_two_movie_resumes_in_three_list_reads_then_saves_and_returns_once(self):
        flow = self.open()
        self.assertEqual((flow.preview.page, flow.preview.focus), (2, 1))
        handle = self.start()
        self.assertEqual(self.decide(handle, list_id=2), ('stale', None))
        flow.case.read.assert_not_called()
        self.assertEqual(self.decide(handle), ('resume', 127))
        self.resume.assert_called_once()
        self.assertEqual(handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(self.video.landing(handle, 1))
        self.assertEqual(flow.case.read.call_count, 3)
        self.assertEqual(handle.sample(310, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        save = dict(flow.options, restart=flow.case.restart, at=LATER)
        del save['duration'], save['as_of']
        self.assertFalse(self.video.save_stop(handle, list_id=2, **save))
        self.assertTrue(self.video.save_stop(handle, **save))
        self.assertEqual(flow.case.video.load().position, 310)
        self.assertEqual(self.video.take_focus(handle), flow.preview)
        self.assertIsNone(self.video.take_focus(handle))
        self.assertEqual(flow.tabs.press('back'), flow.header)

    def test_series_still_needs_an_explicit_episode_before_source_choice(self):
        flow = self.open(series=True)
        self.assertEqual(self.request(), ('invalid', None))
        self.reader.assert_not_called()
        self.assertTrue(flow.remote.choose_episode(flow.panel, flow.case.series, lambda _: 1))
        flow.panel = flow.remote.panel
        handle = self.start()
        self.assertEqual(self.decide(handle), ('resume', 127))
        self.assertEqual(handle.sample(127, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(self.video.landing(handle, 1))
        self.assertEqual(flow.case.read.call_count, 3)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.video.take_focus(handle), flow.preview)

    def test_hidden_or_only_staged_pin_never_reaches_source_reader(self):
        for state in ('hidden', 'staged'):
            with self.subTest(state=state):
                flow = self.open(**{state: True})
                self.assertEqual(self.request(), ('unavailable', None))
                self.reader.assert_not_called()
                flow.case.read.assert_not_called()
                self.assertEqual(flow.tabs.press('back'), flow.preview)

    def test_back_on_source_picker_does_not_bind_a_later_ordinary_request(self):
        flow = self.open()
        self.assertEqual(self.request(prompt=lambda _: -1), ('cancelled', None))
        status, handle = self.request(use_preview=False)
        self.assertEqual(status, 'accepted')
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.decide(handle), ('stale', None))
        self.resume.assert_not_called()
        flow.case.read.assert_not_called()

    def test_layout_replacement_during_source_choice_or_after_dispatch_vetoes_resume(self):
        flow = self.open()

        def replace(_):
            flow.case.home.save()
            return 0

        self.assertEqual(self.request(prompt=replace), ('cancelled', None))
        self.reader.reset_mock()
        handle = self.start()
        flow.case.home.save()
        self.assertEqual(self.decide(handle), ('stale', None))
        self.resume.assert_not_called()
        flow.case.read.assert_not_called()

    def test_episode_changed_by_layout_probe_cannot_replace_the_viewers_choice(self):
        flow = self.open(series=True)
        remote = flow.remote
        self.assertTrue(remote.choose_episode(flow.panel, flow.case.series, lambda _: 1))
        flow.panel = remote.panel
        load = flow.case.home._store.load

        def change():
            self.assertTrue(remote.choose_episode(flow.panel, flow.case.series, lambda _: 0))
            return load()

        with patch.object(flow.case.home._store, 'load', side_effect=change):
            self.assertEqual(self.request(), ('unavailable', None))
        self.reader.assert_not_called()
        flow.case.read.assert_not_called()
