"""Exercise HTTPS framing with in-memory sockets; never use a service account."""
import http.client
import io
import json
import socket
import ssl
import sys
import unittest
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addons/plugin.video.homefx"))
from resources.lib.trakt_auth import DeviceLogin, LocalRefreshLimit
from resources.lib.trakt_client import Client, ApiError
from resources.lib.trakt_transport import Transport, TransportError


class MemorySocket:
    def __init__(self, wire, tick=None, chunk=8192):
        self.wire, self.tick, self.chunk = wire, tick, chunk
        self.closed = False
        self.sent, self.timeouts = [], []

    def settimeout(self, value):
        self.timeouts.append(value)

    def sendall(self, data):
        self.sent.append(bytes(data))

    def recv_into(self, target):
        if self.tick:
            self.tick()
        count = min(len(target), len(self.wire), self.chunk)
        target[:count] = self.wire[:count]
        self.wire = self.wire[count:]
        return count

    def makefile(self, mode, buffering=0):
        sock = self
        class Reader(io.RawIOBase):
            def readable(self):
                return True

            def readinto(self, target):
                return sock.recv_into(target)
        return Reader()

    def close(self):
        self.closed = True


def wire(body=b'{}', status=200, headers=None):
    entries = [("Content-Type", "application/json"), ("Content-Length", str(len(body)))]
    if headers is not None:
        entries = headers
    return ("HTTP/1.1 %s Fixture\r\n" % status +
            "".join(k + ": " + v + "\r\n" for k, v in entries) + "\r\n").encode() + body


class Connections:
    def __init__(self, responses, tick=None, chunk=8192, connect_hook=None):
        self.responses = list(responses)
        self.tick, self.chunk, self.connect_hook = tick, chunk, connect_hook
        self.calls, self.sockets = [], []

    def __call__(self, host, **kwargs):
        self.calls.append((host, kwargs))
        memory = MemorySocket(self.responses.pop(0), self.tick, self.chunk)
        self.sockets.append(memory)
        hook = self.connect_hook
        class Connection(http.client.HTTPSConnection):
            def connect(self):
                if hook:
                    hook()
                self.sock = memory
        return Connection(host, **kwargs)


HEADERS = {"Authorization": "Bearer synthetic-access", "trakt-api-key": "synthetic-client",
           "trakt-api-version": "2", "Content-Type": "application/json"}


class RequestHeaderTests(unittest.TestCase):
    def test_all_oauth_requests_send_required_public_headers_without_bearer_or_secret(self):
        cases = [('/oauth/device/code', {'client_id': 'synthetic-client'}),
                 ('/oauth/device/token', {'client_id': 'synthetic-poll-client', 'code': 'private-device-fixture'}),
                 ('/oauth/token', {'client_id': 'synthetic-refresh-client', 'redirect_uri': 'urn:synthetic',
                                  'grant_type': 'refresh_token', 'refresh_token': 'private-refresh-fixture'})]
        factory = Connections([wire() for _ in cases])
        transport = Transport(connection_factory=factory)
        for index, (path, body) in enumerate(cases):
            with self.subTest(path=path):
                transport.oauth_request('POST', path, body)
                head, payload = b''.join(factory.sockets[index].sent).split(b'\r\n\r\n', 1)
                lines = head.split(b'\r\n')[1:]
                pairs = [line.split(b': ', 1) for line in lines]
                headers = {key.lower(): value for key, value in pairs}
                self.assertEqual(len(pairs), len(headers))
                self.assertEqual(headers[b'host'], b'auth.trakt.tv')
                self.assertEqual(headers[b'trakt-api-key'], body['client_id'].encode())
                self.assertEqual(headers[b'trakt-api-version'], b'2')
                self.assertEqual(headers[b'content-type'], b'application/json')
                self.assertEqual(headers[b'user-agent'], b'HomeFX (+https://github.com/susanto-dev/homefx)')
                self.assertNotIn(b'authorization', headers)
                self.assertNotIn(b'private-device-fixture', head)
                self.assertNotIn(b'private-refresh-fixture', head)
                self.assertNotIn(b'client_secret', head + payload)
                self.assertEqual(json.loads(payload), body)
                self.assertEqual(factory.calls[index][0], 'auth.trakt.tv')
                self.assertTrue(factory.calls[index][1]['context'].check_hostname)
                self.assertEqual(factory.calls[index][1]['context'].verify_mode, ssl.CERT_REQUIRED)
                self.assertTrue(factory.sockets[index].closed)
        self.assertEqual(len(factory.calls), 3)

    def test_api_adds_fixed_user_agent_without_mutating_or_accepting_caller_overrides(self):
        factory = Connections([wire()])
        headers = dict(HEADERS)
        transport = Transport(connection_factory=factory)
        transport.api_request('GET', '/users/settings', headers)
        sent = b''.join(factory.sockets[0].sent)
        self.assertIn(b'User-Agent: HomeFX (+https://github.com/susanto-dev/homefx)\r\n', sent)
        self.assertEqual(headers, HEADERS)
        with self.assertRaises(TransportError):
            transport.api_request('GET', '/users/settings', dict(headers, **{'User-Agent': 'other-app'}))
        self.assertEqual(len(factory.calls), 1)

    def test_forbidden_device_request_returns_once_without_reading_private_error_body(self):
        factory = Connections([wire(b'private-error-body', status=403)])
        result = Transport(connection_factory=factory).oauth_request(
            'POST', '/oauth/device/code', {'client_id': 'synthetic-client'})
        self.assertEqual(result.status, 403)
        self.assertIsNone(result.body)
        self.assertNotIn('private-error-body', repr(result))
        self.assertEqual(len(factory.calls), 1)
        self.assertTrue(factory.sockets[0].closed)

    def test_real_http_framing_tls_hosts_and_callback_compatibility(self):
        responses = [wire(b'{"device_code":"synthetic-device","user_code":"DEMO",'
                          b'"verification_url":"https://trakt.tv/activate",'
                          b'"expires_in":600,"interval":5}'),
                     wire(b'{"token_type":"bearer","access_token":"synthetic-access",'
                          b'"refresh_token":"synthetic-refresh","created_at":1000,"expires_in":3600}'),
                     wire(b'{"user":{"ids":{"slug":"synthetic-user"}}}')]
        factory = Connections(responses)
        now = [0]
        transport = Transport(connection_factory=factory, clock=lambda: now[0])
        login = DeviceLogin(transport.oauth_request, "synthetic-client", lambda: now[0])
        login.begin()
        now[0] = 5
        self.assertEqual(login.poll(), "authorized")
        client = Client(transport.api_request, "synthetic-client", login.tokens.access_token)
        self.assertEqual(client.settings()["user"]["ids"]["slug"], "synthetic-user")
        self.assertEqual([host for host, _ in factory.calls], ["auth.trakt.tv", "auth.trakt.tv", "api.trakt.tv"])
        for _, kwargs in factory.calls:
            self.assertEqual(kwargs["port"], 443)
            self.assertEqual(kwargs["timeout"], 10)
            self.assertTrue(kwargs["context"].check_hostname)
            self.assertEqual(kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(all(sock.closed for sock in factory.sockets))
        sent = b"".join(factory.sockets[2].sent)
        self.assertIn(b"Host: api.trakt.tv\r\n", sent)
        self.assertIn(b"Authorization: Bearer synthetic-access\r\n", sent)
        self.assertNotIn(b"client_secret", b"".join(b"".join(s.sent) for s in factory.sockets))

    def test_invalid_targets_headers_and_methods_never_connect(self):
        factory = Connections([])
        transport = Transport(connection_factory=factory)
        paths = ["https://other.invalid/users/settings", "//other.invalid/path", "//[private",
                 "/users/settings#fragment", "/users/../settings", "/users/%2e%2e/settings",
                 "/users/settings?access_token=synthetic", "/users/settings?page=1&page=2",
                 "/users/settings?limit=101", "/users/settings?extended=secret", "/sync/history",
                 "/users/settings\r\nAuthorization: secret"]
        for path in paths:
            with self.subTest(path=path), self.assertRaisesRegex(TransportError, "^invalid_request$"):
                transport.api_request("GET", path, HEADERS)
        for headers in ({**HEADERS, "Host": "other.invalid"},
                        {**HEADERS, "Authorization": "Bearer secret\r\nvalue"},
                        {**HEADERS, "Authorization": "Bearer secret value"},
                        {**HEADERS, "Authorization": "Bearer "},
                        {**HEADERS, "trakt-api-key": "secret\nvalue"}):
            with self.assertRaisesRegex(TransportError, "^invalid_request$"):
                transport.api_request("GET", "/users/settings", headers)
        with self.assertRaises(TransportError):
            transport.api_request("POST", "/users/settings", HEADERS)
        with self.assertRaises(TransportError):
            transport.api_request("GET", "/users/settings", HEADERS, {})
        for path, body in [("/oauth/device/code", {"client_id": "synthetic", "client_secret": "forbidden"}),
                           ("/oauth/device/code", {"client_id": "secret\nvalue"}),
                           ("https://other.invalid/oauth/device/code", {"client_id": "synthetic"}),
                           ("/oauth/token", {"client_id": "synthetic", "redirect_uri": "urn:synthetic",
                                             "grant_type": "authorization_code", "refresh_token": "synthetic"})]:
            with self.assertRaises(TransportError):
                transport.oauth_request("POST", path, body)
        self.assertFalse(factory.calls)


class ReadRouteTests(unittest.TestCase):
    def assert_api_requests(self, factory, expected):
        self.assertEqual([host for host, _ in factory.calls], ["api.trakt.tv"] * len(expected))
        self.assertEqual(len(factory.sockets), len(expected))
        for sock, line in zip(factory.sockets, expected):
            self.assertTrue(b"".join(sock.sent).startswith(line + b"\r\n"), line)

    def assert_rejected_paths(self, paths):
        factory = Connections([])
        transport = Transport(connection_factory=factory)
        for path in paths:
            with self.subTest(path=path), self.assertRaisesRegex(TransportError, "^invalid_request$"):
                transport.api_request("GET", path, HEADERS)
        self.assertEqual(factory.calls, [])

    def test_detail_and_calendar_paths_use_fixed_host_and_exact_extended_query(self):
        factory = Connections([wire(b'{"ids":{"trakt":9},"title":"Movie"}'),
            wire(b'{"ids":{"trakt":30},"title":null,"season":0,"number":1}'), wire(b'[]')])
        client = Client(Transport(connection_factory=factory).api_request, "id", "token")
        client.movie_details(9)
        client.episode_details(7, 0, 1)
        client.calendar_shows("2026-11-13", 7)
        self.assert_api_requests(factory, [
            b"GET /movies/9?extended=full HTTP/1.1",
            b"GET /shows/7/seasons/0/episodes/1?extended=full HTTP/1.1",
            b"GET /calendars/my/shows/2026-11-13/7?extended=full HTTP/1.1",
        ])
        self.assert_rejected_paths([
            "/movies/9", "/movies/9?extended=full&page=1",
            "/shows/7/seasons/1/episodes/1?extended=images",
            "/calendars/all/shows/2026-11-13/7?extended=full",
            "/calendars/my/shows/2026-02-30/7?extended=full",
            "/calendars/my/shows/2026-11-13/32?extended=full",
            "/calendars/my/shows/2026-11-13/7?extended=full&group=day",
        ])

    def test_series_contract_uses_exact_routes_and_explicit_special_scope(self):
        factory = Connections([wire(b'[{"number":0,"ids":{"trakt":9}}]'),
                               wire(b'{"seasons":[]}')])
        client = Client(Transport(connection_factory=factory).api_request, "id", "token")
        self.assertEqual(client.show_seasons(7)["seasons"][0]["number"], 0)
        self.assertEqual(client.show_progress(7, True)["show_id"], 7)
        self.assert_api_requests(factory, [
            b"GET /shows/7/seasons?extended=full HTTP/1.1",
            b"GET /shows/7/progress/watched?hidden=false&specials=true HTTP/1.1",
        ])
        self.assert_rejected_paths([
            "/shows/7/seasons", "/shows/7/seasons?extended=episodes",
            "/shows/7/seasons?extended=full&page=1", "/shows/7/progress/watched?specials=true",
            "/shows/7/progress/watched?hidden=true&specials=true",
            "/shows/7/progress/watched?hidden=false&specials=true&count_specials=false",
            "/shows/7/progress/watched?hidden=false&specials=1",
        ])

    def test_encoded_metadata_search_and_related_stay_on_fixed_api_host(self):
        from urllib.parse import parse_qs
        factory = Connections([wire(b'[]'), wire(b'[]')])
        transport = Transport(connection_factory=factory)
        client = Client(transport.api_request, "synthetic-client", "synthetic-access")
        self.assertEqual(client.search_titles("Rain & 雨: (Part 2)"), [])
        self.assertEqual(client.related_movies(42), [])
        request = b"".join(factory.sockets[0].sent).split(b"\r\n", 1)[0].decode()
        query = parse_qs(request.split("?", 1)[1].split(" ", 1)[0])
        self.assertEqual(query["fields"], ["title"])
        self.assertIn("雨", query["query"][0])
        self.assertIn(b"GET /movies/42/related?page=1&limit=100 HTTP/1.1",
                      b"".join(factory.sockets[1].sent))
        self.assertEqual([host for host, _ in factory.calls], ["api.trakt.tv"] * 2)
        for path in ("/search/movie?query=%FF&fields=title&page=1&limit=100",
                     "/search/movie?query=%0A&fields=title&page=1&limit=100",
                     "/search/movie?query=ok&fields=title&page=1&limit=100&personalized=true",
                     "/movies/42/related?page=1&limit=100&query=private",
                     "/users/settings?query=Rain%20"):
            with self.assertRaises(TransportError):
                transport.api_request("GET", path, HEADERS)
        self.assertEqual(len(factory.calls), 2)

    def test_complete_movie_snapshot_endpoint_has_no_pagination_query(self):
        factory = Connections([wire(b'[]')])
        transport = Transport(connection_factory=factory)
        client = Client(transport.api_request, "synthetic-client", "synthetic-access")
        self.assertEqual(client.watched_movies(), ())
        self.assertIn(b"GET /users/me/watched/movies HTTP/1.1", b"".join(factory.sockets[0].sent))
        for suffix in ("?page=1", "?limit=100", "?extended=full"):
            with self.assertRaises(TransportError):
                transport.api_request("GET", "/users/me/watched/movies" + suffix, HEADERS)
        self.assertEqual(len(factory.calls), 1)

    def test_movie_snapshot_rejects_transport_pagination_markers(self):
        for header in ("X-Pagination-Item-Count", "X-Pagination-Custom"):
            with self.subTest(header=header):
                factory = Connections([wire(b'[]', headers=[
                    ("Content-Type", "application/json"), ("Content-Length", "2"),
                    (header, "42")])])
                client = Client(Transport(connection_factory=factory).api_request,
                                "synthetic-client", "synthetic-access")
                with self.assertRaises(ApiError):
                    client.watched_movies()
                self.assertEqual(len(factory.calls), 1)

    def test_valid_read_routes_preserve_pagination(self):
        paths = ["/users/me/lists?page=1&limit=100", "/users/likes/lists?page=2&limit=50",
                 "/users/synthetic-user/lists/123/items?extended=full&page=1&limit=100",
                 "/sync/playback?page=1&limit=100", "/shows/12/progress/watched?hidden=false&specials=false",
                 "/shows/12/seasons/1?extended=full"]
        factory = Connections([wire(b'[]') for _ in paths])
        transport = Transport(connection_factory=factory)
        for path in paths:
            self.assertEqual(transport.api_request("GET", path, HEADERS).body, [])
        self.assert_api_requests(factory, [("GET " + path + " HTTP/1.1").encode() for path in paths])


class RateLimitTests(unittest.TestCase):
    def test_shared_limits_observe_429_and_block_without_socket(self):
        from resources.lib.request_limits import RequestLimits
        now = [1000]
        with tempfile.TemporaryDirectory() as profile:
            factory = Connections([wire(status=429, headers=[("Retry-After", "7"),
                                   ("Content-Length", "0")]), wire()])
            limiter = RequestLimits(profile, "trakt", clock=lambda: now[0])
            first = Transport(connection_factory=factory, rate_limits=limiter)
            self.assertEqual(first.api_request("GET", "/users/settings", HEADERS).status, 429)
            other = Transport(connection_factory=factory,
                rate_limits=RequestLimits(profile, "trakt", clock=lambda: now[0]))
            blocked = other.api_request("GET", "/users/settings", HEADERS)
            self.assertEqual((blocked.status, blocked.headers), (429, {"retry-after": "7"}))
            self.assertEqual(len(factory.calls), 1)
            self.assertTrue(factory.sockets[0].closed)
            now[0] += 7
            self.assertEqual(other.api_request("GET", "/users/settings", HEADERS).status, 200)
            self.assertEqual(len(factory.calls), 2)

    def test_local_cooldown_defers_refresh_until_later_invocation_but_wire_429_consumes_it(self):
        from resources.lib.request_limits import RequestLimits
        from resources.lib.trakt_auth import AuthError, TokenSet
        from resources.lib.trakt_session import Session
        from resources.lib.trakt_tokens import TokenStore

        now = [1000]
        with tempfile.TemporaryDirectory() as profile:
            def clock():
                return now[0]

            def session():
                limits = RequestLimits(profile, "trakt", clock=clock)
                transport = Transport(connection_factory=factory, rate_limits=limits)
                return Session(TokenStore(profile, clock=clock), transport.oauth_request,
                               transport.api_request, "synthetic-client", "urn:synthetic", clock=clock)

            rotated = {"access_token": "new-access", "refresh_token": "new-refresh",
                       "token_type": "bearer", "created_at": 1007, "expires_in": 3600}
            factory = Connections([wire(json.dumps(rotated).encode()),
                                   wire(status=429, headers=[("Retry-After", "7"), ("Content-Length", "0")])])
            store = TokenStore(profile, clock=clock)
            old = TokenSet("old-access", "old-refresh", 1001)
            store.install(old)
            generation = store.snapshot().generation
            RequestLimits(profile, "trakt", clock=clock).observe(429, {"retry-after": "7"})
            with self.assertRaisesRegex(AuthError, "^rate_limit$"):
                session().read("settings")
            self.assertEqual(factory.calls, [])
            self.assertEqual(store.snapshot().tokens, old)
            self.assertEqual(store.snapshot().generation, generation + 1)
            self.assertIsNone(store.claim_refresh(generation))
            self.assertEqual(session().status()["state"], "refresh_required")

            now[0] += 7
            self.assertEqual(session().cache_key(), generation + 2)
            self.assertEqual(store.snapshot().tokens.refresh_token, "new-refresh")
            self.assertEqual(len(factory.calls), 1)
            self.assertIn(b"old-refresh", b"".join(factory.sockets[0].sent))

            now[0] = 4600
            with self.assertRaisesRegex(AuthError, "^reauthentication_required$"):
                session().cache_key()
            self.assertEqual(len(factory.calls), 2)
            self.assertIn(b"new-refresh", b"".join(factory.sockets[1].sent))
            self.assertEqual(store.snapshot().state, "reauth")
            self.assertIsNone(store.snapshot().tokens)

    def test_limit_failures_are_sanitized_and_configuration_is_optional(self):
        class Broken:
            def reserve(self):
                raise RuntimeError("private path and account")
            def observe(self, status, headers):
                raise RuntimeError("private server data")
        factory = Connections([wire()])
        transport = Transport(connection_factory=factory, rate_limits=Broken())
        with self.assertRaisesRegex(TransportError, "^transport_failed$"):
            transport.api_request("GET", "/users/settings", HEADERS)
        self.assertEqual(factory.calls, [])
        broken = Broken()
        broken.reserve = lambda: 0
        with self.assertRaisesRegex(TransportError, "^transport_failed$"):
            Transport(connection_factory=factory, rate_limits=broken).api_request("GET", "/users/settings", HEADERS)
        self.assertTrue(factory.sockets[0].closed)
        with self.assertRaisesRegex(TransportError, "invalid_configuration"):
            Transport(rate_limits=object())


class ResponseTests(unittest.TestCase):
    def assert_rejected_response(self, response, reason, **limits):
        factory = Connections([response])
        with self.assertRaisesRegex(TransportError, reason):
            Transport(connection_factory=factory, **limits).api_request("GET", "/users/settings", HEADERS)
        self.assertEqual(len(factory.calls), 1)
        self.assertTrue(factory.sockets[0].closed)

    def test_redirect_is_not_followed_or_exposed(self):
        response = wire(b'private body', 302, [("Location", "https://other.invalid/secret")])
        self.assert_rejected_response(response, "^redirect_refused$")

    def test_error_response_keeps_only_safe_metadata_and_discards_html(self):
        factory = Connections([wire(b'<html>synthetic-private-body</html>', 429,
                             [("Retry-After", "120"), ("Authorization", "synthetic-private"),
                              ("Content-Type", "text/html")])])
        result = Transport(connection_factory=factory).api_request("GET", "/users/settings", HEADERS)
        self.assertEqual(result.status, 429)
        self.assertEqual(result.headers, {"retry-after": "120"})
        self.assertIsNone(result.body)
        self.assertNotIn("private", repr(result))
        self.assertTrue(factory.sockets[0].closed)

    def test_strict_json_rejects_ambiguous_malformed_or_deep_bodies(self):
        payloads = [b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":Infinity}', b'{"a":1e9999}',
                    b'[' * 33 + b']' * 33, b'{"a":' + b'9' * 129 + b'}', b'null', b'"secret"',
                    b'{"a":"\xff"}', b'{"synthetic-private":', b'{}{}']
        for body in payloads:
            with self.subTest(body=body[:30]):
                self.assert_rejected_response(wire(body), "^invalid_json$")
        body = b'{"text":"[brackets] and \\"quoted\\"", "nested":[{"ok":true}]}'
        factory = Connections([wire(body)])
        self.assertTrue(Transport(connection_factory=factory).api_request("GET", "/users/settings", HEADERS).body["nested"][0]["ok"])

    def test_size_limit_with_and_without_content_length(self):
        for headers in (None, [("Content-Type", "application/json")]):
            with self.subTest(headers=headers):
                response = wire(b'[' + b' ' * 1024 + b']', headers=headers)
                self.assert_rejected_response(response, "^response_too_large$", max_bytes=1024)

    def test_response_metadata_and_encoding_are_bounded(self):
        cases = [[("Content-Type", "text/html")], [("Content-Type", "application/json"), ("Content-Encoding", "gzip")],
                 [("Content-Type", "application/json"), ("Content-Length", "9999999999999")],
                 [("Content-Type", "application/json"), ("Retry-After", "1"), ("Retry-After", "2")],
                 [("Content-Type", "application/json"), ("X-Pagination-Page", "x" * 257)],
                 [("Content-Type", "application/json")] + [("X-Fixture-" + str(i), "ok") for i in range(64)]]
        for headers in cases:
            with self.subTest(headers=headers[:2]):
                self.assert_rejected_response(wire(headers=headers), "^invalid_response$")


class DeadlineTests(unittest.TestCase):
    def test_invalid_initial_clock_or_cancellation_signal_never_opens_connection(self):
        for reading, signal in [(bad, False) for bad in (True, -1, float("nan"), float("inf"), 10 ** 12 + 1)] + [
                (1, None), (1, 0), (1, 1)]:
            with self.subTest(reading=reading, signal=signal):
                factory = Connections([wire()])
                transport = Transport(connection_factory=factory, clock=lambda: reading, cancelled=lambda: signal)
                with self.assertRaisesRegex(TransportError, "^transport_failed$"):
                    transport.api_request("GET", "/users/settings", HEADERS)
                self.assertEqual(factory.calls, [])

    def test_receive_rejects_regression_even_above_start_and_invalid_probe(self):
        for reading, signal in ((3, False), (float("nan"), False), (6, None)):
            with self.subTest(reading=reading, signal=signal):
                now, stop = [1], [False]

                def connect():
                    now[0] = 5

                def receive():
                    now[0], stop[0] = reading, signal

                factory = Connections([wire()], tick=receive, connect_hook=connect)
                transport = Transport(connection_factory=factory, clock=lambda: now[0], cancelled=lambda: stop[0])
                with self.assertRaisesRegex(TransportError, "^transport_failed$"):
                    transport.api_request("GET", "/users/settings", HEADERS)
                self.assertEqual(len(factory.calls), 1)
                self.assertTrue(factory.sockets[0].closed)

    def test_factory_time_and_cancellation_are_checked_before_connect(self):
        for spend, cancel, error in ((30, False, "timeout"), (1, True, "cancelled"), (28, False, None)):
            with self.subTest(spend=spend, cancel=cancel):
                now, stop, connects = [0], [False], []
                fixtures = Connections([wire()])

                def factory(*args, **kwargs):
                    connection = fixtures(*args, **kwargs)
                    original = connection.connect

                    def connect():
                        connects.append(connection.timeout)
                        original()

                    connection.connect = connect
                    now[0], stop[0] = spend, cancel
                    return connection

                transport = Transport(connection_factory=factory, clock=lambda: now[0], cancelled=lambda: stop[0])
                if error:
                    with self.assertRaisesRegex(TransportError, "^" + error + "$"):
                        transport.api_request("GET", "/users/settings", HEADERS)
                    self.assertEqual(connects, [])
                else:
                    self.assertEqual(transport.api_request("GET", "/users/settings", HEADERS).status, 200)
                    self.assertEqual(connects, [2])

    def test_shutdown_during_preconnect_clock_blocks_connection(self):
        connected = []
        factory = Connections([wire()], connect_hook=lambda: connected.append(True))
        stopped = False

        def clock():
            nonlocal stopped
            stopped = bool(factory.calls)
            return 1

        transport = Transport(connection_factory=factory, clock=clock, cancelled=lambda: stopped)
        with self.assertRaisesRegex(TransportError, "^cancelled$"):
            transport.api_request("GET", "/users/settings", HEADERS)
        self.assertEqual(len(factory.calls), 1)
        self.assertEqual(connected, [])

    def test_limiter_callbacks_count_toward_deadline_including_error_responses(self):
        now = [0]

        class Limits:
            def reserve(self):
                if local:
                    now[0] += 30
                    return 7
                return 0

            def observe(self, status, headers):
                now[0] += 30

        for local, status in ((True, 429), (False, 403), (False, 429)):
            with self.subTest(local=local, status=status):
                factory = Connections([wire(status=status)])
                transport = Transport(connection_factory=factory, rate_limits=Limits(), clock=lambda: now[0])
                with self.assertRaisesRegex(TransportError, "^timeout$"):
                    transport.api_request("GET", "/users/settings", HEADERS)
                self.assertEqual(len(factory.calls), 0 if local else 1)
                if not local:
                    self.assertTrue(factory.sockets[0].closed)
                body = {"client_id": "client", "refresh_token": "synthetic", "redirect_uri": "urn:test",
                        "grant_type": "refresh_token"}
                if local:
                    deferred = transport.oauth_request("POST", "/oauth/token", body)
                    self.assertIs(type(deferred), LocalRefreshLimit)
                    self.assertEqual(factory.calls, [])
                else:
                    factory.responses.append(wire(status=status))
                    with self.assertRaisesRegex(TransportError, "^timeout$"):
                        transport.oauth_request("POST", "/oauth/token", body)
                    self.assertEqual(len(factory.calls), 2)
                    self.assertTrue(factory.sockets[1].closed)

    def test_cancellation_while_recording_cooldown_blocks_remote_error_result(self):
        observed = []

        class Limits:
            def reserve(self):
                return 0

            def observe(self, status, headers):
                observed.append((status, headers))

        for stage in ("observe", "final_clock"):
            with self.subTest(stage=stage):
                observed.clear()
                stopped = False

                def clock():
                    nonlocal stopped
                    stopped = bool(observed)
                    return 1

                def cancelled():
                    return bool(observed) if stage == "observe" else stopped

                factory = Connections([wire(status=429, headers=[("Retry-After", "7"), ("Content-Length", "0")])])
                transport = Transport(connection_factory=factory, rate_limits=Limits(),
                                      cancelled=cancelled, clock=clock)
                with self.assertRaisesRegex(TransportError, "^cancelled$"):
                    transport.api_request("GET", "/users/settings", HEADERS)
                self.assertEqual(observed, [(429, {"retry-after": "7"})])
                self.assertTrue(factory.sockets[0].closed)

    def test_elapsed_deadline_applies_during_slow_header_receives(self):
        now = [0.0]
        def tick():
            now[0] += 0.6
        factory = Connections([wire()], tick=tick, chunk=1)
        with self.assertRaisesRegex(TransportError, "^timeout$"):
            Transport(connection_factory=factory, clock=lambda: now[0], total_timeout=1).api_request("GET", "/users/settings", HEADERS)
        self.assertEqual(now[0], 1.2)
        self.assertTrue(factory.sockets[0].closed)
        self.assertLess(factory.sockets[0].timeouts[-1], 1)

    def test_elapsed_deadline_applies_during_chunked_body(self):
        now = [0.0]
        body = b'4\r\n[1,2\r\n1\r\n]\r\n0\r\n\r\n'
        response = wire(body, headers=[("Content-Type", "application/json"), ("Transfer-Encoding", "chunked")])
        def tick():
            now[0] += 0.1
        factory = Connections([response], tick=tick, chunk=8)
        with self.assertRaisesRegex(TransportError, "^timeout$"):
            Transport(connection_factory=factory, clock=lambda: now[0], total_timeout=1.2).api_request("GET", "/users/settings", HEADERS)
        self.assertTrue(factory.sockets[0].closed)

    def test_cancel_before_connect_and_after_connected_read(self):
        factory = Connections([])
        with self.assertRaisesRegex(TransportError, "^cancelled$"):
            Transport(connection_factory=factory, cancelled=lambda: True).api_request("GET", "/users/settings", HEADERS)
        self.assertFalse(factory.calls)
        cancelled = [False]
        def tick():
            cancelled[0] = True
        factory = Connections([wire()], tick=tick)
        with self.assertRaisesRegex(TransportError, "^cancelled$"):
            Transport(connection_factory=factory, cancelled=lambda: cancelled[0]).api_request("GET", "/users/settings", HEADERS)
        self.assertTrue(factory.sockets[0].closed)


class ConnectionTests(unittest.TestCase):
    def test_raw_connection_failures_are_redacted_and_not_retried(self):
        def fail():
            raise OSError("synthetic-access-secret in request")
        factory = Connections([wire()], connect_hook=fail)
        with self.assertRaisesRegex(TransportError, "^transport_failed$") as raised:
            Transport(connection_factory=factory).api_request("GET", "/users/settings", HEADERS)
        self.assertTrue(raised.exception.__suppress_context__)
        self.assertNotIn("secret", repr(raised.exception))
        self.assertEqual(len(factory.calls), 1)

    def test_connection_close_preserves_native_reader_until_body_consumed(self):
        for protocol in (b"HTTP/1.0", b"HTTP/1.1"):
            with self.subTest(protocol=protocol):
                reader, writer = socket.socketpair()
                try:
                    payload = wire(b'{"items":[1,2]}', headers=[
                        ("Content-Type", "application/json"), ("Connection", "close")])
                    writer.sendall(payload.replace(b"HTTP/1.1", protocol, 1))
                    writer.shutdown(socket.SHUT_WR)
                    class Connection(http.client.HTTPSConnection):
                        def connect(self):
                            self.sock = reader
                    result = Transport(connection_factory=Connection).api_request("GET", "/users/settings", HEADERS)
                    self.assertEqual(result.body, {"items": [1, 2]})
                    self.assertEqual(reader.fileno(), -1)
                finally:
                    reader.close()
                    writer.close()

    def test_untrusted_transport_exception_text_is_not_propagated(self):
        def fail():
            raise TransportError("synthetic-private-token")
        factory = Connections([wire()], connect_hook=fail)
        with self.assertRaisesRegex(TransportError, "^transport_failed$") as raised:
            Transport(connection_factory=factory).api_request("GET", "/users/settings", HEADERS)
        self.assertTrue(raised.exception.__suppress_context__)

    def test_invalid_configuration_is_rejected(self):
        for kwargs in ({"timeout": 0}, {"timeout": float("nan")}, {"total_timeout": 61},
                       {"max_bytes": 2}, {"max_bytes": True}, {"cancelled": None}):
            with self.assertRaisesRegex(TransportError, "^invalid_configuration$"):
                Transport(**kwargs)


class MutationTransportTests(unittest.TestCase):
    def test_post_201_json_is_parsed_with_same_tls_and_close_guards(self):
        factory = Connections([wire(b'{"added":{"movies":1}}', status=201)])
        body = {'movies': [{'ids': {'trakt': 11}}]}
        result = Transport(connection_factory=factory).mutation_request(
            'POST', '/users/me/lists/7/items', HEADERS, body)
        self.assertEqual(result.status, 201)
        self.assertEqual(result.body, {'added': {'movies': 1}})
        self.assertEqual(factory.calls[0][0], 'api.trakt.tv')
        self.assertTrue(factory.calls[0][1]['context'].check_hostname)
        self.assertTrue(factory.sockets[0].closed)
        self.assertIn(b'POST /users/me/lists/7/items HTTP/1.1', b''.join(factory.sockets[0].sent))
        self.assertIn(b'User-Agent: HomeFX (+https://github.com/susanto-dev/homefx)\r\n',
                      b''.join(factory.sockets[0].sent))

    def test_only_single_explicit_history_or_owned_list_post_can_connect(self):
        factory = Connections([])
        transport = Transport(connection_factory=factory)
        good = {'movies': [{'ids': {'trakt': 11}}]}
        cases = [('DELETE', '/users/me/lists/7/items', good),
                 ('POST', '/sync/history/remove', good),
                 ('POST', '/users/other/lists/7/items', good),
                 ('POST', '/users/me/lists/7/items?secret=x', good),
                 ('POST', '/users/me/lists/7/items', {'movies': good['movies'] * 2}),
                 ('POST', '/users/me/lists/7/items', dict(good, client_secret='synthetic')),
                 ('POST', '/sync/history', good)]
        for method, path, body in cases:
            with self.subTest(path=path), self.assertRaisesRegex(TransportError, '^invalid_request$'):
                transport.mutation_request(method, path, HEADERS, body)
        with self.assertRaisesRegex(TransportError, '^invalid_request$'):
            transport.api_request('POST', '/users/me/lists/7/items', HEADERS, good)
        self.assertEqual(factory.calls, [])

    def test_history_post_json_and_429_safe_header(self):
        factory = Connections([wire(b'{"added":{}}'), wire(b'private', status=429,
                              headers=[('Retry-After', '90')])])
        body = {'episodes': [{'ids': {'trakt': 11}, 'watched_at': '2026-11-12T00:00:00Z'}]}
        transport = Transport(connection_factory=factory)
        self.assertEqual(transport.mutation_request('POST', '/sync/history', HEADERS, body).body,
                         {'added': {}})
        response = transport.mutation_request('POST', '/sync/history', HEADERS, body)
        self.assertEqual(response.headers, {'retry-after': '90'})
        self.assertIsNone(response.body)
        self.assertEqual(len(factory.calls), 2)
