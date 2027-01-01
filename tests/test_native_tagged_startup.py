"""Missing native subtitle fixtures must not leave a late Video resume prompt."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_tagged_restart as restart
from tools.list_origin import ListOrigin
from tools.local_restart import LocalRestart
from tools.native_playback import EventResult
from tools.resume_choice import Activity
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal


class TaggedStartupTests(TestCase):
    def setUp(self):
        case = self.case = restart.TaggedRestartTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.write(case.reopen_movie(), position=75)
        self.checkpoint = LocalRestart(case.profile, lambda: case.scope)
        self.saved = self.checkpoint._path.read_bytes()
        self.checkpoint.read = Mock(wraps=self.checkpoint.read)
        self.prompt = Mock(return_value=0)
        self.picker = Mock(return_value=0)

    def open(self):
        case = self.case
        origin = ListOrigin(case.ref, case.reopen().widget_list(case.ref), 0)
        self.activity = Mock(return_value=Activity(restart.ACCOUNT, 4, origin.identity, 'cut', 900,
                                                   restart.NOW, 40, True))
        record = Mock(return_value=None)
        fixture = LocalFixture(record, lambda: restart.FILE, lambda: 40, lambda: 900)
        self.video = WidgetLocal(4, lambda: case.abort, lambda: 4, local_fixture=fixture,
                                 account=restart.ACCOUNT, restart=self.checkpoint)
        reader = Mock(return_value=[dict(identity=origin.identity, generation=4,
                                         authorized=True, fixture=restart.FILE)])
        self.assertEqual(self.video.discover(origin, requested=True, local=reader, picker=lambda *_: 0), 'accepted')
        self.tags = (record.call_args.args[1],)
        case.calls.clear()

    def start(self):
        self.assertEqual(self.video.capture('onAVStarted', origins=self.tags, at_ns=0)(), EventResult.ACCEPTED)

    def decide(self):
        return self.video.resume(edition='cut', duration=900, as_of=restart.NOW, prompt=self.prompt,
                                 read_trakt=self.activity, origins=self.tags)

    def test_unsupported_manual_actions_close_startup_without_reopening_private_records(self):
        for action in ('track', 'visibility'):
            with self.subTest(action=action):
                self.open()
                self.start()
                if action == 'track':
                    result = self.video.select_subtitle(self.picker, requested=True, origins=self.tags)
                else:
                    result = self.video.set_subtitle_visibility(False, requested=True, origins=self.tags)
                self.assertEqual(result, 'unavailable')
                self.assertEqual(self.decide(), restart.STALE)
                self.assertFalse(self.video.observe_landing(1, origins=self.tags))
                self.picker.assert_not_called()
                self.prompt.assert_not_called()
                self.activity.assert_not_called()
                self.checkpoint.read.assert_not_called()
                self.assertEqual(self.case.calls, [])
                stop = self.video.capture('onPlayBackStopped', origins=self.tags)
                self.assertEqual(stop(), EventResult.ACCEPTED)
                self.assertEqual(self.video.take_focus(self.case.reopen().widget_list, origins=self.tags), 0)
                self.assertEqual(self.checkpoint._path.read_bytes(), self.saved)

    def test_queued_stop_and_withdrawn_row_take_precedence_over_missing_controls(self):
        self.open()
        self.start()
        stop = self.video.capture('onPlayBackStopped', origins=self.tags)
        self.assertEqual(self.video.set_subtitle_visibility(True, requested=True, origins=self.tags), 'stale')
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.open()
        self.start()
        self.case.preferences.save(restart.ACCOUNT, [])
        self.assertEqual(self.video.select_subtitle(self.picker, requested=True, origins=self.tags), 'stale')
        self.picker.assert_not_called()
        self.assertEqual(self.decide(), restart.STALE)
        self.activity.assert_not_called()

    def test_early_ignored_and_busy_controls_preserve_the_corrected_resume(self):
        self.open()
        self.assertEqual(self.video.select_subtitle(self.picker, requested=True, origins=self.tags), 'stale')
        self.start()
        self.assertEqual(self.video.select_subtitle(self.picker, requested=False, origins=self.tags), 'ignored')
        with self.video._menu.local_adapter._adapter.session.current._offer_lock:
            self.assertEqual(self.video.set_subtitle_visibility(False, requested=True, origins=self.tags), 'busy')
        self.picker.assert_not_called()
        self.assertEqual(self.decide(), ('resume', 40))
        self.assertTrue(self.video.observe_landing(1, origins=self.tags))
        self.prompt.assert_called_once()
