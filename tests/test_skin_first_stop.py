"""A first synthetic stop can establish a private Video checkpoint without a prior display."""
from datetime import timedelta
from unittest import TestCase
from unittest.mock import patch

import test_local_restart as video
import test_skin_stop_access as access
from test_skin_source import local
from tools.native_playback import EventResult
from tools.skin_tabs import SkinTabs


class FirstStopTests(TestCase):
    def setUp(self):
        fixture = self.fixture = access.StopAccessTests()
        self.addCleanup(fixture.doCleanups)
        fixture.open()
        self.case = fixture.case
        self.tabs = SkinTabs(fixture.home, cancelled=lambda: False)
        self.card = self.tabs.press('down')
        panel = self.tabs.press('select').panel
        status, self.handle = self.tabs.video.request(panel, requested=True, scope='local',
                                                      local=lambda title: [local(title, video.FILE)],
                                                      prompt=lambda menu: 0)
        self.assertEqual(status, 'accepted')
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.handle.sample(91, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertFalse(self.case.restart._path.exists())

    def save(self):
        args = self.fixture.options.copy()
        del args['episode']
        return self.tabs.video.save_stop(self.handle, restart=self.case.restart, **args)

    def test_private_first_stop_survives_reopen_without_replaying_interactive_callbacks_under_lock(self):
        restart = self.case.restart
        original = self.fixture.probe.return_value
        probes = []

        def profile():
            probes.append(restart._lock.locked())
            return original

        self.fixture.probe.side_effect = profile
        self.assertTrue(self.save())
        self.assertTrue(probes)
        self.assertFalse(any(probes))
        self.assertEqual(self.tabs.video.take_focus(self.handle), self.card)
        restored = self.case.reopen_checkpoint().read(*self.case.owner, self.case.movie.identity,
                                                     video.FILE, video.CUT)
        self.assertEqual((restored.position, restored.duration), (91, 7200))

    def test_withdrawal_after_waiting_for_commit_preserves_the_return_and_writes_nothing(self):
        restart = self.case.restart
        store = restart._store

        def delayed(*args, **kwargs):
            self.fixture.grant['authorized'] = False
            return store(*args, **kwargs)

        with patch.object(restart, '_store', side_effect=delayed):
            self.assertFalse(self.save())
        self.assertEqual(restart._read_row(), ['v1'])
        self.assertEqual(self.tabs.video.take_focus(self.handle), self.card)

    def test_first_widget_write_during_lock_wait_is_not_the_empty_marker(self):
        restart = self.case.restart
        store = restart._store
        self.case.start(position=180)
        self.case.stop()

        def delayed(*args, **kwargs):
            writer = self.case.reopen_checkpoint()
            self.assertTrue(writer.save(self.case.menu, self.case.handle, edition=video.CUT,
                                        at=video.NOW - timedelta(seconds=1)))
            return store(*args, **kwargs)

        with patch.object(restart, '_store', side_effect=delayed):
            self.assertFalse(self.save())
        self.assertEqual(self.case.load().position, 180)

    def test_first_profile_probe_cannot_replace_a_concurrent_widget_stop(self):
        self.case.start(position=500)
        self.case.stop()

        def profile():
            self.fixture.probe.side_effect = None
            self.assertTrue(self.case.save(video.NOW - timedelta(seconds=30)))
            return self.case.owner

        self.fixture.probe.side_effect = profile
        self.assertFalse(self.save())
        self.assertEqual(self.case.load().position, 500)
        self.assertEqual(self.tabs.video.take_focus(self.handle), self.card)
