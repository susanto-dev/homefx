"""One private synthetic stop journal across saved Video recorder restarts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from widget_fixtures import WidgetDirectoryFixture
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult
from tools.reporting_restart import ReportingRestart
from tools.widget_completion import WidgetCompletion
from tools.widget_source import WidgetSource


class WidgetReportingRestartTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.account = 'synthetic-viewer'
        self.reply = Mock(return_value='pause')
        self.ref = self.library.widget_sources()['items'][0]['ref']

    def bind(self, menu):
        self.restart = ReportingRestart(self.path, lambda: (self.account, 4))
        return WidgetCompletion(menu, exclusive=lambda: True, played_through=lambda *_: True,
                                unmodified=lambda *_: True, outcome=self.reply, restart=self.restart)

    def finish(self):
        origin = ListOrigin(self.ref, self.library.widget_list(self.ref), 0)
        menu = WidgetSource(4, lambda: False, lambda: 4, account=self.account)
        review = self.bind(menu)
        rows = [dict(identity=origin.identity, authorized=True, fixture='/homefx-rehearsal/one.mkv', generation=4)]
        self.assertEqual(menu.discover(origin, requested=True, local=lambda _: rows, scope='local',
                                       supplied=None, cloud=None, picker=lambda *_: 0), 'accepted')
        handle = menu.local_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(review.report(handle), ('recorded', False))
        self.assertEqual(handle.sample(20, 100)(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        return review.report(handle)

    def test_different_account_same_generation_cannot_claim_private_checkpoint(self):
        menu = WidgetSource(4, lambda: False, lambda: 4, account='another-viewer')
        with self.assertRaises(ValueError):
            self.bind(menu)
        self.assertFalse(self.restart.matches(None, 4))
        self.assertFalse(self.restart.matches(self.account, 4.0))
        self.assertEqual(list(self.path.iterdir()), [])

    def test_acknowledged_stop_allows_a_new_recording(self):
        self.assertEqual(self.finish(), ('resume', False))
        self.assertEqual(self.restart.recovery(), 'idle')
        self.assertEqual(self.finish(), ('resume', False))
        self.assertEqual(self.reply.call_count, 2)

    def test_unknown_reply_prevents_replay_across_new_recorder(self):
        self.reply.side_effect = TimeoutError('synthetic-lost-reply')
        self.assertEqual(self.finish(), ('pending', False))
        self.reply.side_effect = None
        self.assertEqual(self.finish(), ('pending', False))
        self.assertEqual(self.restart.recovery(), 'pending')
        self.reply.assert_called_once()
        for file in self.path.iterdir():
            for private in (self.account, 'one.mkv', 'synthetic-lost-reply'):
                self.assertNotIn(private.encode(), file.read_bytes())
