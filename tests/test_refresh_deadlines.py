"""Fresh account assemblies at transport deadline and cancellation boundaries."""
import unittest
from unittest.mock import patch

import test_account_assembly_workflows as fixtures
from resources.lib import debrid_auth, trakt_auth
from resources.lib.request_limits import RequestLimits
from test_trakt_transport import Connections, wire


class RefreshDeadlineTests(unittest.TestCase):
    def prepare(self, provider):
        self.account = fixtures.AccountAssemblyWorkflows()
        self.account.setUp()
        self.addCleanup(self.account.doCleanups)
        self.provider = provider
        self.account.tick[0] = 3950  # Seeded access expires in 50 seconds, inside the refresh margin.
        self.initial = self.account.seed(provider).snapshot()
        self.network = Connections([])
        self.cancelled = False
        self.post = b'POST /oauth/token ' if provider == 'trakt' else b'POST /oauth/v2/token '

    def snapshot(self):
        return self.account.store(self.provider).snapshot()

    def limits(self):
        return RequestLimits(self.account.profile, self.provider, clock=lambda: 1000 + self.account.tick[0])

    def read(self):
        session = self.account.assemble(self.provider, self.network, cancelled=lambda: self.cancelled).session
        if self.provider == 'trakt':
            return session.read('settings')
        return session.account()

    def interrupt(self, reason):
        if reason == 'timeout':
            self.account.tick[0] += 30  # Exact default transport deadline, still inside the claim TTL.
        else:
            self.cancelled = True

    def test_clock_or_cancellation_during_positive_local_wait_preserves_one_later_refresh(self):
        for provider in ('trakt', 'realdebrid'):
            for reason in ('timeout', 'cancel'):
                with self.subTest(provider=provider, reason=reason):
                    self.prepare(provider)
                    self.limits().observe(429, {'retry-after': '60'})
                    reserve = RequestLimits.reserve
                    waits = []

                    def slow_reserve(limits):
                        wait = reserve(limits)
                        waits.append(wait)
                        self.interrupt(reason)
                        return wait

                    error = trakt_auth.AuthError if provider == 'trakt' else debrid_auth.RefreshDeferred
                    expected = 'rate_limit' if provider == 'trakt' else 'rate_limited'
                    with patch.object(RequestLimits, 'reserve', slow_reserve):
                        with self.assertRaisesRegex(error, '^' + expected + '$'):
                            self.read()
                    self.assertEqual(waits, [60])
                    self.assertEqual(self.network.calls, [])
                    restored = self.snapshot()
                    self.assertEqual(restored.tokens, self.initial.tokens)
                    self.assertEqual(restored.generation, self.initial.generation + 1)
                    if provider == 'realdebrid':
                        self.assertEqual(restored.credentials, self.initial.credentials)

                    # Reopen after both the original access token and the local wait expired.
                    self.cancelled = False
                    self.account.tick[0] = 4010
                    grant = dict(access_token='synthetic-next', refresh_token='synthetic-rotated',
                                 token_type='Bearer', expires_in=3600)
                    if provider == 'trakt':
                        grant.update(token_type='bearer', created_at=5010)
                        reply = {}
                    else:
                        reply = dict(type='premium', premium=3600, expiration='2030-01-01T00:00:00Z')
                    self.network.responses.extend([fixtures.response(grant), fixtures.response(reply),
                                                   fixtures.response(reply)])
                    self.read()
                    self.read()
                    exchange, first, reopened = self.network.sockets
                    self.assertTrue(b''.join(exchange.sent).startswith(self.post))
                    self.assertIn(b'synthetic-refresh-replacement', b''.join(exchange.sent))
                    for sock in (first, reopened):
                        self.assertTrue(b''.join(sock.sent).startswith(b'GET '))
                        self.assertIn(b'Bearer synthetic-next', b''.join(sock.sent))
                    self.assertTrue(all(sock.closed for sock in self.network.sockets))
                    self.assertEqual(self.snapshot().tokens.refresh_token, 'synthetic-rotated')
                    self.assertEqual(self.snapshot().generation, restored.generation + 1)

    def test_interrupted_server_limit_observation_consumes_claim_without_replay(self):
        for provider in ('trakt', 'realdebrid'):
            for reason in ('timeout', 'cancel'):
                with self.subTest(provider=provider, reason=reason):
                    self.prepare(provider)
                    self.network.responses.append(wire(b'', 429, [('Retry-After', '60'), ('Content-Length', '0')]))
                    observe = RequestLimits.observe
                    received = []

                    def slow_observe(limits, status, headers):
                        observe(limits, status, headers)
                        received.append(status)
                        self.interrupt(reason)

                    error = trakt_auth.AuthError if provider == 'trakt' else debrid_auth.AuthError
                    expected = 'reauthentication_required' if provider == 'trakt' else 'transport_error'
                    with patch.object(RequestLimits, 'observe', slow_observe):
                        with self.assertRaisesRegex(error, '^' + expected + '$'):
                            self.read()
                    self.assertEqual(received, [429])
                    exchange, = self.network.sockets
                    self.assertTrue(b''.join(exchange.sent).startswith(self.post))
                    self.assertTrue(exchange.closed)
                    self.assertEqual(self.limits().reserve(), 60 if reason == 'cancel' else 30)
                    self.cancelled = False
                    self.account.tick[0] = 4011
                    self.assertEqual(self.snapshot().state, 'reauth')
                    self.assertIsNone(self.snapshot().tokens)
                    with self.assertRaisesRegex(error, '^reauthentication_required$'):
                        self.read()
                    self.assertEqual(len(self.network.calls), 1)
