"""An inactive download traversal cannot cross a local account change."""
from contextlib import redirect_stderr, redirect_stdout
import io
import unittest

from test_debrid_readiness import DebridFixture, PROVIDER, download_page
from test_trakt_transport import Connections, wire
from resources.lib.account_flow import FlowResult
from resources.lib.debrid_auth import AuthError


class DownloadSwitchTests(DebridFixture, unittest.TestCase):
    def assert_download_get(self, sock, page, account):
        self.assertTrue(sock.closed)
        lines = b''.join(sock.sent).split(b'\r\n')
        self.assertEqual(lines[0], f'GET /rest/1.0/downloads?page={page}&limit=100 HTTP/1.1'.encode())
        self.assertIn(b'Host: api.real-debrid.com', lines)
        self.assertEqual([line for line in lines if line.lower().startswith(b'authorization:')],
                         [f'Authorization: Bearer synthetic-access-{account}'.encode()])

    def interrupt_page_two(self, change, *, unauthorized=False):
        # The first 100 records are already parsed. Page three must never be sent.
        second = (wire(b'{"error":"synthetic-private"}', status=401) if unauthorized
                  else download_page(range(100, 200), 201))
        reads = Connections([download_page(range(100), 201), second])
        session = self.fixture.assemble(PROVIDER, reads).session
        changed = []

        def before_read():
            if len(reads.sockets) == 2 and not changed:
                sock = reads.sockets[-1]
                self.assertTrue(sock.sent and sock.wire == second)
                change()
                changed.append(self.snapshot())

        reads.tick = before_read
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            with self.assertRaisesRegex(AuthError, '^session_changed$') as caught:
                session.downloads()
        self.assertEqual(output.getvalue(), '')
        self.assertEqual(caught.exception.args, ('session_changed',))
        self.assertNotIn('synthetic', repr((session, caught.exception)))
        self.assertEqual(changed, [self.snapshot()])
        self.assertGreater(changed[0].generation, self.initial.generation)
        self.assertEqual(len(reads.calls), 2)
        self.assertEqual(len(reads.sockets), 2)
        for page, sock in enumerate(reads.sockets, 1):
            self.assert_download_get(sock, page, 'first')

    def test_disconnect_discards_parsed_downloads_and_stops_pagination(self):
        def logout():
            flow, *_ = self.flow()
            self.assertEqual(flow.disconnect(), FlowResult.DISCONNECTED)

        self.interrupt_page_two(logout)
        self.assertEqual(self.snapshot().state, 'disconnected')
        before = len(self.network.calls)
        with self.assertRaisesRegex(AuthError, '^reauthentication_required$'):
            self.open().session.downloads()
        self.assertEqual(len(self.network.calls), before)

    def check_replacement(self, *, unauthorized):
        self.interrupt_page_two(lambda: self.login('second'), unauthorized=unauthorized)
        self.network.responses.append(download_page([9001], 1))
        items = self.open().session.downloads()
        self.assertEqual([item.id for item in items], ['9001'])
        self.assertNotRegex(repr(items), 'synthetic|cdn.example|private/9001')
        self.assert_download_get(self.network.sockets[-1], 1, 'second')

    def test_replacement_starts_its_own_downloads_from_page_one(self):
        self.check_replacement(unauthorized=False)

    def test_late_unauthorized_page_cannot_disconnect_replacement(self):
        self.check_replacement(unauthorized=True)
