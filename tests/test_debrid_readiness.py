"""Inactive provider lifecycle across fresh assemblies with synthetic HTTP only."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

import test_account_assembly_workflows as fixtures
from resources.lib.account_flow import FlowResult
from resources.lib.debrid_auth import AuthError, RefreshDeferred
from resources.lib.debrid_client import DebridError
from resources.lib.debrid_store import CredentialStore
from test_trakt_transport import Connections, wire

PROVIDER = 'realdebrid'
SOURCE = 'https://host.example/synthetic-private'
ACCOUNT = fixtures.response(dict(type='premium', premium=3600, expiration='2030-01-01T00:00:00Z'))
THROTTLED = wire(status=429, headers=[('Retry-After', '120'), ('Content-Length', '2'),
                                     ('Content-Type', 'application/json')])


def grant(name):
    return fixtures.response(dict(access_token='synthetic-access-' + name,
        refresh_token='synthetic-refresh-' + name, token_type='Bearer', expires_in=3600))


class DebridReadinessTests(unittest.TestCase):
    def setUp(self):
        for name in ('socket.create_connection', 'socket.getaddrinfo'):
            guard = patch(name, side_effect=AssertionError('network forbidden'))
            mock = guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(mock.assert_not_called)
        self.fixture = fixtures.AccountAssemblyWorkflows()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.network = Connections([])
        self.login('first')
        self.initial = self.snapshot()

    def open(self):
        return self.fixture.assemble(PROVIDER, self.network)

    def flow(self):
        return self.fixture.ui_flow(PROVIDER, self.open())

    def snapshot(self):
        return self.fixture.store(PROVIDER).snapshot()

    def login(self, name):
        self.network.responses.extend(fixtures.authorization(PROVIDER)[:2] + [grant(name)])
        before = len(self.network.calls)
        flow, ui, dialog, progress, _ = self.flow()
        self.assertEqual(flow.connect(), FlowResult.AUTHORIZED)
        self.assertEqual(len(self.network.calls), before + 3)
        self.assertEqual(progress.closed, 1)
        self.assertIn('DISPLAY-ONLY', str(progress.messages))
        self.assertNotIn('synthetic-', repr((flow, ui, dialog.messages, progress.messages, self.snapshot())))
        self.assertEqual(self.snapshot().tokens.access_token, 'synthetic-access-' + name)

    def tearDown(self):
        self.assertFalse(self.network.responses)
        self.assertEqual(len(self.network.sockets), len(self.network.calls))
        self.assertTrue(all(sock.closed for sock in self.network.sockets))
        self.assertTrue(all(host == 'api.real-debrid.com' for host, _ in self.network.calls))
        self.assertFalse((self.fixture.profile / 'trakt').exists())

    def reject_old_source(self):
        before = len(self.network.calls)
        with self.assertRaisesRegex(AuthError, '^session_changed$'):
            self.open().session.unrestrict(SOURCE, expected_generation=self.initial.generation)
        self.assertEqual(len(self.network.calls), before)

    def cooldown(self):
        self.fixture.tick[0] = 3500
        self.network.responses.append(THROTTLED)
        with self.assertRaises(DebridError) as caught:
            self.open().session.account()
        self.assertEqual(caught.exception.kind, 'rate_limit')
        self.fixture.tick[0] = 3550
        self.assertEqual(self.open().session.status()['state'], 'refresh_required')

    def test_local_wait_restores_the_grant_consumes_claim_and_allows_one_later_refresh(self):
        self.cooldown()
        claims = []
        complete = CredentialStore.complete_refresh
        def record(store, claim, tokens):
            claims.append(claim)
            return complete(store, claim, tokens)
        with patch.object(CredentialStore, 'complete_refresh', record):
            with self.assertRaisesRegex(RefreshDeferred, '^rate_limited$'):
                self.open().session.account()
        [claim] = claims
        store = self.fixture.store(PROVIDER)
        restored = store.snapshot()
        self.assertEqual(restored.generation, self.initial.generation + 1)
        self.assertEqual(restored.credentials, self.initial.credentials)
        self.assertEqual(restored.tokens, self.initial.tokens)
        self.assertFalse(store.complete_refresh(claim, claim.tokens))
        self.assertFalse(store.fail_refresh(claim))
        self.reject_old_source()
        self.assertEqual(len(self.network.calls), 4)
        self.fixture.tick[0] = 3620
        self.network.responses.extend([grant('rotated'), ACCOUNT])
        self.assertEqual(self.open().session.account().type, 'premium')
        self.assertEqual(len(self.network.calls), 6)
        refresh = b''.join(self.network.sockets[-2].sent)
        self.assertTrue(refresh.startswith(b'POST /oauth/v2/token '))
        form = parse_qs(refresh.split(b'\r\n\r\n', 1)[1].decode())
        self.assertEqual(form['code'], ['synthetic-refresh-first'])
        self.assertIn(b'Bearer synthetic-access-rotated', b''.join(self.network.sockets[-1].sent))
        self.assertEqual(self.snapshot().tokens.refresh_token, 'synthetic-refresh-rotated')

    def test_replacement_wins_at_the_local_refusal_commit_boundary(self):
        self.cooldown()
        complete = CredentialStore.complete_refresh
        def replace(store, claim, tokens):
            self.fixture.seed(PROVIDER)
            return complete(store, claim, tokens)
        with patch.object(CredentialStore, 'complete_refresh', replace):
            with self.assertRaisesRegex(AuthError, '^session_changed$'):
                self.open().session.account()
        self.assertEqual(self.snapshot().tokens.access_token, 'synthetic-access-replacement')
        self.assertEqual(len(self.network.calls), 4)

    def test_disconnect_wins_at_the_local_refusal_commit_boundary(self):
        self.cooldown()
        complete = CredentialStore.complete_refresh
        def disconnect(store, claim, tokens):
            self.assertEqual(self.flow()[0].disconnect(), FlowResult.DISCONNECTED)
            return complete(store, claim, tokens)
        with patch.object(CredentialStore, 'complete_refresh', disconnect):
            with self.assertRaisesRegex(AuthError, '^session_changed$'):
                self.open().session.account()
        self.assertEqual(self.snapshot().state, 'disconnected')
        self.assertEqual(len(self.network.calls), 4)

    def test_expired_claim_cannot_restore_the_grant_after_local_refusal(self):
        self.cooldown()
        complete = CredentialStore.complete_refresh
        def expire(store, claim, tokens):
            self.fixture.tick[0] += 120
            return complete(store, claim, tokens)
        with patch.object(CredentialStore, 'complete_refresh', expire):
            with self.assertRaisesRegex(AuthError, '^session_changed$'):
                self.open().session.account()
        self.assertEqual(self.snapshot().state, 'reauth')
        self.assertEqual(len(self.network.calls), 4)

    def test_truncated_refresh_reply_requires_new_login_without_replay(self):
        self.fixture.tick[0] = 3550
        self.network.responses.append(grant('lost')[:-8])
        with self.assertRaisesRegex(AuthError, '^transport_error$'):
            self.open().session.account()
        with self.assertRaisesRegex(AuthError, '^reauthentication_required$'):
            self.open().session.account()
        self.assertEqual(len(self.network.calls), 4)
        self.assertEqual(self.snapshot().state, 'reauth')
        self.assertIsNone(self.snapshot().tokens)

    def test_provider_429_after_dispatch_cannot_restore_the_refresh_token(self):
        self.fixture.tick[0] = 3550
        self.network.responses.append(THROTTLED)
        with self.assertRaisesRegex(AuthError, '^rate_limited$') as caught:
            self.open().session.account()
        self.assertNotIsInstance(caught.exception, RefreshDeferred)
        self.assertTrue(b''.join(self.network.sockets[-1].sent).startswith(b'POST /oauth/v2/token '))
        self.fixture.tick[0] += 121
        self.assertEqual(self.snapshot().state, 'reauth')
        self.assertIsNone(self.snapshot().tokens)
        with self.assertRaisesRegex(AuthError, '^reauthentication_required$'):
            self.open().session.account()
        self.assertEqual(len(self.network.calls), 4)

    def test_decline_keeps_grant_but_cancel_during_replacement_exchange_does_not(self):
        for action in ('connect', 'disconnect'):
            flow, _, dialog, progress, _ = self.flow()
            dialog.yesno = lambda *args: False
            self.assertEqual(getattr(flow, action)(), FlowResult.CANCELLED)
            self.assertEqual(progress.messages, [])
            self.assertEqual(self.snapshot(), self.initial)
        self.assertEqual(len(self.network.calls), 3)
        self.network.responses.extend(fixtures.authorization(PROVIDER))
        flow, _, dialog, progress, _ = self.flow()
        def cancel():
            if len(self.network.calls) == 6:
                progress.cancel = True
        self.network.tick = cancel
        self.assertEqual(flow.connect(), FlowResult.CANCELLED)
        self.assertIn('removes the current', str(dialog.messages))
        self.assertEqual(progress.closed, 1)
        self.assertEqual(self.snapshot().state, 'disconnected')
        self.reject_old_source()
        self.assertEqual(len(self.network.calls), 6)

    def test_old_disconnect_confirmation_and_resolution_cannot_follow_new_login(self):
        flow, _, dialog, _, _ = self.flow()
        def replace(*args):
            self.login('second')
            return True
        dialog.yesno = replace
        self.assertEqual(flow.disconnect(), FlowResult.SESSION_CHANGED)
        self.reject_old_source()
        self.network.responses.append(ACCOUNT)
        self.assertEqual(self.open().session.account().type, 'premium')
        self.assertIn(b'Bearer synthetic-access-second', b''.join(self.network.sockets[-1].sent))
        self.assertEqual(len(self.network.calls), 7)

    def test_changed_download_total_fails_before_explicit_complete_reopen(self):
        def page(start, end, total):
            data = json.dumps([dict(id=str(i), filename='synthetic-private', filesize=100,
                               download=f'https://cdn.example/private/{i}') for i in range(start, end)]).encode()
            return wire(data, headers=[('Content-Length', str(len(data))), ('Content-Type', 'application/json'),
                                       ('X-Total-Count', str(total))])
        self.network.responses.extend([page(0, 100, 101), page(100, 102, 102)])
        with self.assertRaises(DebridError) as error:
            self.open().session.downloads()
        self.assertEqual(error.exception.kind, 'changed_results')
        self.assertEqual(len(self.network.calls), 5)
        self.network.responses.extend([page(0, 100, 101), page(100, 101, 101)])
        items = self.open().session.downloads()
        self.assertEqual([item.id for item in items], [str(i) for i in range(101)])
        self.assertNotIn('private/', repr(items))
        self.assertEqual(len(self.network.calls), 7)
        for path in self.fixture.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'cdn.example', path.read_bytes())

    def test_process_exit_after_refresh_send_blocks_replay_and_requires_new_login(self):
        child = r"""
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from test_account_assembly_workflows import Connections, build_debrid, wire
def interrupt():
    sent = b''.join(network.sockets[-1].sent)
    if sent.startswith(b'POST /oauth/v2/token ') and b'code=synthetic-refresh-first' in sent:
        os._exit(23)
network = Connections([wire()], tick=interrupt)
build_debrid(Path(sys.argv[2]), 'synthetic-public', clock=lambda: 4550,
             monotonic=lambda: 0, connection_factory=network).session.account()
"""
        result = subprocess.run([sys.executable, '-I', '-c', child, str(Path(__file__).parent),
                                 str(self.fixture.profile)], timeout=15, capture_output=True)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (23, b'', b''))
        self.fixture.tick[0] = 3669
        with self.assertRaisesRegex(AuthError, '^refresh_busy$'):
            self.open().session.account()
        self.fixture.tick[0] += 1
        with self.assertRaisesRegex(AuthError, '^reauthentication_required$'):
            self.open().session.account()
        self.assertEqual(self.snapshot().state, 'reauth')
        self.assertEqual(len(self.network.calls), 3)
        self.login('recovered')
        self.reject_old_source()
