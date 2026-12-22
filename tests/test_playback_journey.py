"""Assembled provider and playback contracts with fabricated HTTP and AV events."""
from functools import partial
from inspect import signature
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx'))
from resources.lib.debrid_auth import VERIFY_URL
from resources.lib.playback import PlaybackAttempt, PlaybackResult
from resources.lib.playback_events import EventResult, Observation, PlaybackEvents
from resources.lib.service_runtime import build_debrid
from tests.test_debrid_transport import Connections, wire


EPISODE = {'kind': 'episode', 'show_trakt_id': 12, 'season': 1, 'episode': 3}
SOURCE = 'https://host.example/synthetic-source?key=a+b&part=2'
MEDIA = 'https://cdn.example/synthetic-media?signature=fixture'
RESOLVED = wire(json.dumps(dict(id='demo', filename='unrelated.mp4', filesize=100,
                                download=MEDIA)).encode())


class PlaybackJourneyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.profile = Path(directory.name) / 'profile'
        self.now, self.elapsed, self.cancelled = 1000, 0, False
        self.connections = Connections([])
        self.reply(device_code='synthetic-code', user_code='DEMO', interval=5,
                   expires_in=60, verification_url=VERIFY_URL)
        self.reply(client_id='synthetic-bound', client_secret='synthetic-secret')
        self.reply(access_token='synthetic-first', refresh_token='synthetic-refresh',
                   expires_in=120, token_type='Bearer')
        login = self.runtime().session
        login.begin_login()
        self.elapsed = 5
        self.assertEqual(login.poll_login(), 'authorized')
        self.runtime_after_restart = self.runtime()
        self.session = self.runtime_after_restart.session
        self.generation = self.session.current_generation()
        self.assertEqual(len(self.connections.calls), 3)
        self.player = Mock(return_value=True)

    def runtime(self):
        return build_debrid(self.profile, 'synthetic-public', clock=lambda: self.now,
                            monotonic=lambda: self.elapsed, cancelled=lambda: self.cancelled,
                            connection_factory=self.connections)

    def reply(self, **body):
        self.connections.responses.append(wire(json.dumps(body).encode()))

    def attempt(self):
        # Also exercise the baseline at 842a65d, before the generation keyword.
        resolve = self.session.unrestrict
        if 'expected_generation' in signature(resolve).parameters:
            resolve = partial(resolve, expected_generation=self.generation)
        return PlaybackAttempt(resolve, self.player, lambda: self.cancelled,
                               self.session.current_generation, self.generation,
                               clock=lambda: self.elapsed)

    def observer(self):
        return PlaybackEvents(17, self.generation, lambda: self.cancelled,
                              self.session.current_generation, clock=lambda: self.elapsed)

    def run_once(self, attempt, expected, calls=4):
        result = attempt.run(EPISODE, SOURCE, resume=12.5)
        self.assertEqual(result, expected)
        self.assertEqual(attempt.run(EPISODE, SOURCE), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(len(self.connections.calls), calls)
        self.assertTrue(all(sock.closed for sock in self.connections.sockets))
        self.assert_private(attempt, result)

    def assert_private(self, *objects):
        diagnostic = repr((self.runtime_after_restart, self.session, self.session.status(), objects))
        self.assertNotIn('synthetic-', diagnostic)
        self.assertNotIn(str(self.profile), diagnostic)
        self.assertNotIn('signature=fixture', diagnostic)

    def test_refresh_invalidates_old_attempt_then_one_dispatch_and_correlated_events(self):
        old = self.attempt()
        self.now += 90
        self.reply(access_token='synthetic-new', refresh_token='synthetic-next',
                   expires_in=3600, token_type='Bearer')
        self.reply(type='premium', premium=100, expiration='2030-01-01T00:00:00Z')
        self.assertEqual(self.session.account().type, 'premium')
        self.run_once(old, PlaybackResult.SESSION_CHANGED, calls=5)
        self.player.assert_not_called()

        self.generation = self.session.current_generation()
        self.connections.responses.append(RESOLVED)
        events = self.observer()
        self.run_once(self.attempt(), PlaybackResult.ACCEPTED, calls=6)
        self.player.assert_called_once_with(MEDIA, EPISODE, 12.5)
        request = b''.join(self.connections.sockets[-1].sent)
        headers, form = request.split(b'\r\n\r\n', 1)
        self.assertTrue(headers.startswith(b'POST /rest/1.0/unrestrict/link HTTP/1.1'))
        self.assertIn(b'Authorization: Bearer synthetic-new', headers)
        self.assertEqual(parse_qs(form.decode(), strict_parsing=True), {'link': [SOURCE]})
        self.assertEqual(events.snapshot(), Observation('waiting'))
        generation = self.generation
        self.assertEqual(events.observe(17, generation, 1, 'av_started'), EventResult.ACCEPTED)
        self.assertEqual(events.observe(17, generation, 2, 'av_started'), EventResult.INVALID)
        self.assertEqual(events.observe(17, generation, 2, 'sample', 25, 100), EventResult.ACCEPTED)
        self.assertEqual(events.observe(17, generation, 3, 'paused'), EventResult.ACCEPTED)
        self.assertEqual(events.snapshot(), Observation('paused', 25, 100, 25))
        self.assertEqual(events.observe(17, generation, 4, 'resumed'), EventResult.ACCEPTED)
        self.assertEqual(events.observe(17, generation, 5, 'sample', 100, 100), EventResult.ACCEPTED)
        self.assertEqual(events.observe(17, generation, 6, 'ended'), EventResult.ACCEPTED)
        self.assertEqual(events.observe(17, generation, 7, 'av_started'), EventResult.TERMINAL)
        self.assertEqual(events.snapshot(), Observation('ended', 100, 100, 100, None))
        self.assert_private(events, events.snapshot())
        self.assertEqual(len(self.connections.calls), 6)
        self.assertFalse((self.profile / 'trakt').exists())
        for path in self.profile.rglob('*'):
            if path.is_file():
                data = path.read_bytes()
                for marker in (b'synthetic-source', b'synthetic-media', b'signature=fixture'):
                    self.assertNotIn(marker, data)

    def test_failed_or_truncated_resolution_never_reaches_player(self):
        for index, response in enumerate((wire(status=403), RESOLVED[:-7]), 1):
            with self.subTest(index=index):
                self.connections.responses.append(response)
                self.run_once(self.attempt(), PlaybackResult.RESOLVE_FAILED, calls=3 + index)
                self.player.assert_not_called()

    def test_cancellation_before_and_during_resolution(self):
        self.cancelled = True
        self.run_once(self.attempt(), PlaybackResult.CANCELLED, calls=3)
        self.cancelled = False
        self.connections.responses.append(RESOLVED)
        self.connections.tick = lambda: setattr(self, 'cancelled', True)
        self.run_once(self.attempt(), PlaybackResult.RESOLVE_FAILED)
        self.assertTrue(self.cancelled)
        self.assertIn(b'POST /rest/1.0/unrestrict/link', b''.join(self.connections.sockets[-1].sent))
        self.player.assert_not_called()

    def test_unknown_cancellation_blocks_resolution_and_invalidates_dispatch_confirmation(self):
        self.cancelled = None
        self.connections.responses.append(RESOLVED)
        self.run_once(self.attempt(), PlaybackResult.STATE_UNAVAILABLE, calls=3)
        self.player.assert_not_called()

        self.cancelled = False
        events = self.observer()
        def dispatch(url, metadata, resume):
            events.observe(17, self.generation, 1, 'av_started')
            events.observe(17, self.generation, 2, 'sample', 20, 100)
            self.cancelled = None
            return True
        self.player.side_effect = dispatch
        self.run_once(self.attempt(), PlaybackResult.START_UNCERTAIN)
        self.player.assert_called_once_with(MEDIA, EPISODE, 12.5)
        self.assertEqual(events.snapshot(), Observation('unavailable'))

    def test_other_runtime_disconnects_during_resolution(self):
        other = self.runtime()
        self.connections.responses.append(RESOLVED)
        def disconnect():
            self.connections.sockets[-1].tick = None
            other.disconnect(expected_generation=self.generation)
        self.connections.tick = disconnect
        self.run_once(self.attempt(), PlaybackResult.RESOLVE_FAILED)
        self.assertEqual(self.session.status()['state'], 'disconnected')
        self.player.assert_not_called()

    def test_player_rejection_consumes_attempt(self):
        self.connections.responses.append(RESOLVED)
        self.player.return_value = False
        self.run_once(self.attempt(), PlaybackResult.START_REJECTED)
        self.player.assert_called_once_with(MEDIA, EPISODE, 12.5)

    def test_lost_dispatch_reply_after_av_start_and_disconnect_during_pause(self):
        self.connections.responses.append(RESOLVED)
        events = self.observer()
        def lose_reply(url, metadata, resume):
            events.observe(17, self.generation, 1, 'av_started')
            raise OSError('private dispatch failure ' + url)
        self.player.side_effect = lose_reply
        self.run_once(self.attempt(), PlaybackResult.START_UNCERTAIN)
        self.player.assert_called_once_with(MEDIA, EPISODE, 12.5)
        self.assertEqual(events.snapshot(), Observation('playing'))
        self.assertEqual(events.observe(17, self.generation, 2, 'sample', 40, 100), EventResult.ACCEPTED)
        self.assertEqual(events.observe(17, self.generation, 3, 'paused'), EventResult.ACCEPTED)
        self.assertTrue(self.runtime().disconnect(expected_generation=self.generation))
        self.assertEqual(events.observe(17, self.generation, 4, 'resumed'), EventResult.TERMINAL)
        self.assertEqual(events.snapshot(), Observation('unavailable'))
        self.assertEqual(len(self.connections.calls), 4)
