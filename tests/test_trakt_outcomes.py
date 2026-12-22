"""Single-item write responses and subsequent reads over fabricated HTTP only."""
from inspect import signature
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx'))
from resources.lib.request_limits import RequestLimits
from resources.lib.service_runtime import build_trakt
from resources.lib.trakt_actions import ActionResult
from resources.lib.trakt_auth import AuthError, TokenSet
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_library import Library, MemoryCache
from resources.lib.trakt_session import Session
from resources.lib.trakt_tokens import TokenStore
from resources.lib.trakt_transport import Transport
from test_trakt_actions import NOW, history, listed
from test_trakt_transport import Connections, wire


OWN = '/users/me/lists/7/items'
ITEMS = OWN + '?extended=full&page={}&limit=100'
WATCHED = '/users/me/watched/movies'
PAUSED = '/sync/playback?page=1&limit=100'
HISTORY = '/sync/history'
KEY = 'trakt-list:7'


def movie(ident):
    return {'type': 'movie', 'movie': {'ids': {'trakt': ident}, 'title': f'Synthetic {ident}'}}


def mutate(session, generation, *args):
    # Also exercise the earlier inactive contract at dcf9fb7, before the pin.
    if 'expected_generation' in signature(session.mutate).parameters:
        return session.mutate(*args, expected_generation=generation)
    return session.mutate(*args)


class TraktOutcomeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name)
        for target in ('socket.create_connection', 'socket.getaddrinfo'):
            guard = patch(target, side_effect=AssertionError('network forbidden'))
            blocked = guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(blocked.assert_not_called)
        self.now = 1000
        self.store = TokenStore(self.profile, clock=self.clock)
        self.store.install(TokenSet('synthetic-first', 'synthetic-refresh', 5000))
        self.network = Connections([])
        self.expected = []
        self.session = self.reopen()
        self.generation = self.session.cache_key()
        self.library = Library(self.session, cache=MemoryCache(clock=self.clock))

    def clock(self):
        return self.now

    def reopen(self):
        limits = RequestLimits(self.profile, 'trakt', clock=self.clock)
        transport = Transport(connection_factory=self.network, rate_limits=limits, clock=self.clock)
        return Session(TokenStore(self.profile, clock=self.clock), transport.oauth_request,
                       transport.api_request, 'synthetic-client', 'urn:synthetic',
                       clock=self.clock, monotonic=self.clock, mutation_request=transport.mutation_request)

    def reply(self, path, data, *, post=None, status=200, extra=(), truncate=False, account='first'):
        body = json.dumps(data).encode()
        payload = wire(body, status=status, headers=[('Content-Type', 'application/json'),
                       ('Content-Length', str(len(body))), *extra])
        self.network.responses.append(payload[:-5] if truncate else payload)
        self.expected.append((path, post, account))

    def tearDown(self):
        # Verify the actual serialized requests outside the callbacks. A retry
        # would leave an extra connection attempt even if the app caught it.
        self.assertEqual(len(self.network.calls), len(self.expected))
        self.assertFalse(self.network.responses)
        for (host, _), sock, (path, post, account) in zip(
                self.network.calls, self.network.sockets, self.expected, strict=True):
            self.assertEqual(host, 'api.trakt.tv')
            self.assertTrue(sock.closed)
            head, body = b''.join(sock.sent).split(b'\r\n\r\n', 1)
            method = 'GET' if post is None else 'POST'
            self.assertEqual(head.splitlines()[0], f'{method} {path} HTTP/1.1'.encode())
            self.assertIn(f'Authorization: Bearer synthetic-{account}'.encode(), head.splitlines())
            self.assertEqual(json.loads(body) if body else None, post)

    def indexes(self):
        self.reply('/users/me/lists?page=1&limit=100', [{'ids': {'trakt': 7}, 'name': 'Private fixture'}])
        self.reply('/users/likes/lists?page=1&limit=100', [])

    def mark(self, data, *, kind='movie', **options):
        self.reply(HISTORY, data, post={kind + 's': [{'ids': {'trakt': 11},
                   'watched_at': '2026-11-12T12:00:00Z'}]}, **options)
        return mutate(self.session, self.generation, 'mark_watched', kind, 11, NOW)

    def test_confirmed_history_invalidates_the_view_without_an_implicit_read(self):
        self.indexes()
        self.library.lists()
        guard = self.library.capture_view_guard()
        self.assertEqual(self.mark(history()), ActionResult('confirmed', 'added'))
        with self.assertRaisesRegex(ApiError, 'data_changed'):
            guard()
        self.assertEqual(len(self.network.calls), 3)
        self.reply(WATCHED, [{'movie': movie(11)['movie'], 'plays': 1}])
        self.assertEqual(self.reopen().read('watched_movies'), (11,))

    def test_existing_movie_on_owned_list_is_not_counted_as_a_new_add(self):
        self.indexes()
        [ref] = self.library.lists()
        response = listed(added=0, existing=1)
        response['list']['item_count'] = 1
        self.reply(OWN, response, status=201, post={'movies': [{'ids': {'trakt': 11}}]})
        result = mutate(self.session, self.generation, 'add_movie_to_list', ref, 11)
        self.assertEqual(result, ActionResult('already_present', 'already_in_list'))
        self.indexes()
        self.reply(ITEMS.format(1), [movie(11)])
        self.assertEqual(self.library.list_items(ref.key), [movie(11)])

    def test_truncated_history_reply_then_incomplete_and_complete_movie_snapshots(self):
        def reads(watched, extra=()):
            self.indexes()
            self.reply(ITEMS.format(1), [movie(11)])
            self.reply(PAUSED, [])
            self.reply(WATCHED, watched, extra=extra)
        reads([])
        self.assertIs(self.library.movie_view(KEY, NOW)[0]['watched'], False)
        result = self.mark(history(), truncate=True)
        self.assertEqual(result, ActionResult('uncertain', 'request_outcome_unknown'))
        reads([], [('X-Pagination-Page-Count', '2')])
        with self.assertRaisesRegex(ApiError, 'invalid_pagination'):
            self.library.movie_view(KEY, NOW)
        reads([{'movie': movie(11)['movie'], 'plays': 1}])
        self.assertIs(self.library.movie_view(KEY, NOW)[0]['watched'], True)
        self.assertEqual(result.outcome, 'uncertain')

    def test_server_error_then_unchanged_episode_progress_does_not_replay_history(self):
        def episode():
            self.reply('/shows/20/seasons/1?extended=full', [{'season': 1, 'number': 2,
                       'ids': {'trakt': 11}, 'title': 'Synthetic', 'first_aired': '2020-01-01T00:00:00Z'}])
            self.reply('/shows/20/progress/watched?hidden=false&specials=false',
                       {'seasons': [{'number': 1, 'episodes': [{'number': 2, 'completed': False}]}]})
            self.reply(PAUSED, [])
            return self.library.episode_view(20, 1, NOW)[0]
        self.assertIs(episode()['watched'], False)
        result = self.mark({'error': 'synthetic-private'}, kind='episode', status=503)
        self.assertEqual(result, ActionResult('uncertain', 'request_outcome_unknown'))
        self.assertIs(episode()['watched'], False)

    def test_ambiguous_list_add_requires_complete_membership_read(self):
        self.indexes()
        [ref] = self.library.lists()
        entries = [movie(i) for i in range(100, 200)]
        self.reply(ITEMS.format(1), entries, extra=[('X-Pagination-Page-Count', '1')])
        self.assertEqual(len(self.library.list_items(ref.key)), 100)
        self.reply(OWN, listed(added=1, existing=1), status=201, post={'movies': [{'ids': {'trakt': 11}}]})
        result = mutate(self.session, self.generation, 'add_movie_to_list', ref, 11)
        self.assertEqual(result, ActionResult('uncertain', 'invalid_response'))
        for status in (503, 200):
            self.indexes()
            self.reply(ITEMS.format(1), entries, extra=[('X-Pagination-Page-Count', '2')])
            self.reply(ITEMS.format(2), [movie(11)], status=status, extra=[('X-Pagination-Page-Count', '2')])
            if status == 503:
                with self.assertRaisesRegex(ApiError, 'service'):
                    self.library.list_items(ref.key)
            else:
                self.assertEqual(self.library.list_items(ref.key), entries + [movie(11)])

    def test_late_unauthorized_response_cannot_reset_or_reconcile_against_replacement(self):
        self.indexes()
        self.library.lists()
        guard = self.library.capture_view_guard()
        def replace():
            self.network.sockets[-1].tick = None
            self.store.install(TokenSet('synthetic-second', 'synthetic-next', 5000))
        self.network.tick = replace
        result = self.mark({}, status=401)
        self.network.tick = None
        self.assertEqual(result, ActionResult('uncertain', 'session_changed'))
        with self.assertRaisesRegex(AuthError, 'session_changed'):
            guard()
        self.assertNotEqual(self.session.cache_key(), self.generation)
        self.reply('/users/settings', {'user': {'ids': {'uuid': 'synthetic-b'}}}, account='second')
        self.assertEqual(self.reopen().read('settings')['user']['ids']['uuid'], 'synthetic-b')

    def test_write_cooldown_blocks_fresh_session_reads_until_explicit_reopen(self):
        result = self.mark({}, status=429, extra=[('Retry-After', '17')])
        self.assertEqual(result, ActionResult('failed', 'rate_limit', 17))
        self.now += 16
        with self.assertRaisesRegex(ApiError, 'rate_limit') as error:
            self.reopen().read('watched_movies')
        self.assertEqual(error.exception.retry_after, 1)
        self.assertEqual(len(self.network.calls), 1)
        self.now += 1
        self.reply(WATCHED, [])
        self.assertEqual(self.reopen().read('watched_movies'), ())

    def test_account_limit_is_not_a_timed_cooldown_or_permission_to_retry(self):
        result = self.mark({}, status=420, extra=[('Retry-After', '17')])
        self.assertEqual(result, ActionResult('failed', 'account_limit'))
        self.reply(WATCHED, [])
        self.assertEqual(self.reopen().read('watched_movies'), ())

    def test_standard_assembly_still_cannot_send_writes(self):
        runtime = build_trakt(self.profile, 'synthetic-client', 'urn:synthetic',
                              clock=self.clock, monotonic=self.clock, connection_factory=self.network)
        result = mutate(runtime.session, self.generation, 'mark_watched', 'movie', 11, NOW)
        self.assertEqual(result, ActionResult('failed', 'writes_disabled'))
