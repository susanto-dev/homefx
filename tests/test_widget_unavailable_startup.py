"""An explicit subtitle action ends startup even without configured tracks."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_local_restart as restart
from test_widget_resume import STALE
from tools.native_playback import EventResult
from tools.widget_subtitles import search_subtitles, select_subtitle


class UnavailableStartupTests(TestCase):
    def reopen(self):
        flow = restart.WidgetLocalRestartTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.addCleanup(flow.tearDown)
        flow.reopen()
        return flow

    def test_missing_track_or_search_service_closes_saved_resume_before_private_reads(self):
        for action in (select_subtitle, search_subtitles):
            with self.subTest(control=action.__name__):
                flow = self.reopen()
                case = flow.case
                before = flow.restart._path.read_bytes()
                picker = Mock()
                result = action(case.menu, case.handle, picker if action is select_subtitle else None, requested=True)
                self.assertEqual(result, 'unavailable')
                picker.assert_not_called()
                self.assertEqual(flow.decide(), STALE)
                case.read.assert_not_called()
                case.prompt.assert_not_called()
                flow.restart.read.assert_not_called()
                self.assertEqual(case.handle.sequence, 1)
                self.assertFalse(flow.land())
                self.assertEqual(case.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
                self.assertEqual(flow.restart._path.read_bytes(), before)

    def test_ignored_or_busy_request_does_not_consume_startup(self):
        flow = self.reopen()
        case = flow.case
        picker = Mock()
        self.assertEqual(select_subtitle(case.menu, case.handle, picker, requested=False), 'ignored')
        with case.menu._menu._lock:
            self.assertEqual(select_subtitle(case.menu, case.handle, picker, requested=True), 'busy')
        picker.assert_not_called()
        self.assertEqual(flow.decide(), ('resume', 3700))
        case.sample(3700)
        self.assertTrue(flow.land())

    def test_a_captured_stop_keeps_the_control_stale_until_return(self):
        flow = self.reopen()
        case = flow.case
        stop = case.handle.callback('onPlayBackStopped')
        picker = Mock()
        self.assertEqual(select_subtitle(case.menu, case.handle, picker, requested=True), 'stale')
        picker.assert_not_called()
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(flow.decide(), STALE)
        case.read.assert_not_called()
        flow.restart.read.assert_not_called()
