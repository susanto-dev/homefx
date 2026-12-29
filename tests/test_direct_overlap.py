"""Inspect a second private provider session while a fabricated POST awaits its reply."""
import unittest
from unittest.mock import Mock, patch

import test_direct_restart as fixtures
from resources.lib.debrid_auth import AuthError
from resources.lib.playback import PlaybackResult


class DirectOverlapTests(unittest.TestCase):
    def setUp(self):
        self.data = fixtures.DirectRestartTests()
        self.addCleanup(self.data.doCleanups)
        self.data.setUp()
        self.addCleanup(self.data.tearDown)

    def overlap(self, response):
        data = self.data
        first, selected = data.session, data.prepare()
        data.restart()
        second, competing = data.session, data.prepare()
        before = len(data.network.calls)
        data.network.responses.append(response)
        observations = []

        def during_receive():
            # The memory socket invokes this hook after sendall but before
            # returning any response bytes. A truncated reply can poll twice.
            if observations:
                return
            sock = data.network.sockets[-1]
            observations.append((b''.join(sock.sent).startswith(b'POST /rest/1.0/unrestrict/link '),
                                 sock.wire == response))
            data.restart()
            observations.append(data.provider.recovery(expected_generation=selected[2]))
            observations.append(second.play(*competing))
            observations.append(data.provider.recovery())

        data.network.tick = during_receive
        result = first.play_with_recovery(*selected)
        data.network.tick = None
        self.assertEqual(observations, [(True, True), 'uncertain', PlaybackResult.RESOLVE_FAILED, 'uncertain'])
        self.assertEqual(second.play(*competing), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(data.network.calls), before + 1)
        data.restart()
        return result

    def test_first_success_clears_only_after_reply_and_never_replays_competitor(self):
        self.assertEqual(self.overlap(fixtures.RESOLVED), (PlaybackResult.ACCEPTED, None))
        self.assertEqual(self.data.provider.recovery(), 'idle')
        self.data.player.assert_called_once_with(fixtures.MEDIA, fixtures.EPISODE, 0)

    def test_lost_reply_keeps_the_same_barrier_after_reopen(self):
        self.assertEqual(self.overlap(fixtures.RESOLVED[:-5]), (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        self.data.assert_blocked('uncertain')

    def test_pending_resolution_inside_last_cloud_guard_prevents_private_get(self):
        data = self.data
        competing, selected = data.session, data.prepare()
        data.restart()
        provider = data.provider
        session = provider._session
        snapshot = session._resolution_snapshot
        outcomes = []
        armed = prepared = False

        def guard():
            if armed and not outcomes:
                outcomes.append(competing.play_with_recovery(*selected))
            return False

        reads = provider.cloud_reads(selected[2], guard)
        ready = reads._ready

        def before_request(generation):
            # Arm only the view probe after grant validation, not the
            # earlier cancellation or account preparation checks.
            nonlocal armed
            result = snapshot(generation)
            armed = prepared
            return result

        def prepare(generation):
            nonlocal prepared
            result = ready(generation)
            prepared = True
            return result

        data.network.responses.append(fixtures.RESOLVED[:-5])
        with (patch.object(reads, '_ready', prepare),
              patch.object(session, '_resolution_snapshot', before_request),
              patch.object(session, '_api') as private_get):
            with self.assertRaises(AuthError):
                reads.account(expected_generation=selected[2])
            self.assertEqual(private_get.call_count, 0)
        self.assertEqual(outcomes, [(PlaybackResult.RESOLVE_FAILED, 'uncertain')])
        data.assert_blocked('uncertain')

    def test_already_pending_resolution_blocks_cloud_before_view_probe(self):
        data = self.data
        selected = data.prepare()
        data.network.responses.append(fixtures.RESOLVED[:-5])
        self.assertEqual(data.session.play_with_recovery(*selected), (PlaybackResult.RESOLVE_FAILED, 'uncertain'))
        data.restart()
        guard = Mock(return_value=False)
        reads = data.provider.cloud_reads(selected[2], guard)
        before = len(data.network.calls)
        with self.assertRaises(AuthError):
            reads.downloads()
        guard.assert_not_called()
        self.assertEqual(len(data.network.calls), before)

    def test_legacy_pending_marker_blocks_prepared_and_fresh_choices(self):
        data = self.data
        selected = data.prepare()
        session = data.session
        before = len(data.network.calls)
        data.provider._save(['v1', 'pending', *data.provider._identity()])
        marker = data.provider._path.read_bytes()
        data.assert_blocked('uncertain')
        self.assertEqual(session.play(*selected), PlaybackResult.RESOLVE_FAILED)
        self.assertEqual(data.provider._path.read_bytes(), marker)
        self.assertEqual(len(data.network.calls), before)
        data.player.assert_not_called()
