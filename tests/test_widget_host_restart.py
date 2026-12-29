"""A saved Video host choice cannot refresh, cross profiles or replay after restart."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from test_debrid_readiness import ACCOUNT, DebridFixture
from test_direct_readiness_journey import RESOLVED, SOURCE, YES
from test_widget_cloud import _Movie
from tools.cloud_handoff import CloudFixture
from tools.cloud_selection import CloudReads
from tools.direct_restart import DirectRestart
from tools.list_origin import ListOrigin
from tools.source_grants import FixtureRecorder
from tools.widget_source import WidgetSource


class WidgetHostRestartTests(DebridFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.data = _Movie()
        self.addCleanup(self.data.doCleanups)
        self.data.setUp()
        ref = self.data.library.widget_sources()['items'][0]['ref']
        self.origin = ListOrigin(ref, self.data.library.widget_list(ref), 0)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.confirm = Mock(return_value=YES)
        self.restart()

    def restart(self):
        self.provider = DirectRestart(self.path, self.open().session)
        owner = object()
        fixture = CloudFixture(FixtureRecorder(), owner, lambda: owner, lambda *_: True)
        self.menu = WidgetSource(self.initial.generation, lambda: False, lambda: self.initial.generation,
                                 provider=self.provider, cloud_fixture=fixture)

    def choose(self):
        row = dict(identity=self.origin.identity, generation=self.initial.generation, fixture=SOURCE, authorized=True)
        return self.menu.discover(self.origin, requested=True, local=None, cloud=None, scope='supplied',
                                  supplied=lambda _: [row], picker=lambda *_: 0, confirm_host=self.confirm)

    def test_refresh_margin_inside_account_entry_never_claims_a_refresh(self):
        before = len(self.network.calls)
        original = CloudReads.account
        entered = []

        def expire(session, **kwargs):
            entered.append(True)
            self.fixture.tick[0] = 3550
            return original(session, **kwargs)

        with patch.object(CloudReads, 'account', expire):
            self.assertNotEqual(self.choose(), 'ready')
        self.assertEqual(entered, [True])
        self.assertEqual(len(self.network.calls), before)
        self.assertEqual(self.snapshot().generation, self.initial.generation)
        self.confirm.assert_not_called()
        self.assertIsNone(self.menu.host_ticket)

    def test_lost_response_blocks_second_submission_and_reopened_picker(self):
        before = len(self.network.calls)
        self.network.responses.extend([ACCOUNT, RESOLVED[:-5]])
        self.assertEqual(self.choose(), 'ready')
        self.assertEqual(len(self.network.calls), before + 1)
        ticket = self.menu.host_ticket
        self.assertEqual(self.menu.play_host(ticket, self.origin, requested=True), 'resolve_failed')
        self.assertEqual(self.menu.host_recorded, ())
        self.assertEqual(self.menu.play_host(ticket, self.origin, requested=True), 'unavailable')
        self.restart()
        self.assertEqual(self.provider.recovery(), 'uncertain')
        self.assertNotEqual(self.choose(), 'ready')
        self.assertIsNone(self.menu.host_ticket)
        self.confirm.assert_called_once()
        self.assertEqual(len(self.network.calls), before + 2)
        for file in self.path.iterdir():
            self.assertNotIn(SOURCE.encode(), file.read_bytes())
