"""A second explicit link must not overlap an issued or ambiguous recording."""
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import Mock

from test_direct_playback import LINK, MEDIA, MOVIE
from tools.direct_selection import DirectSelection
from tools.direct_session import DirectRecordingSession
from resources.lib.debrid_client import Download
from resources.lib.playback import PlaybackResult
from resources.lib.playback_events import MAX_ID, EventResult


class DirectRecordingTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.generation, self.now, self.cancelled = 7, 0, False
        self.provider.current_generation.side_effect = lambda: self.generation
        self.download = Download('fixture', MEDIA, 'demo.mp4', 42)
        self.provider.unrestrict.return_value = self.download
        self.player = Mock(return_value=True)
        self.session = DirectRecordingSession(self.provider, self.player, lambda: self.cancelled,
                                              clock=lambda: self.now)

    def play(self):
        selection = DirectSelection(MOVIE, LINK, 7).confirm(
            title_matches=True, authorized=True, host_supported=True)
        return self.session.play(selection, MOVIE, 7)

    def test_reservation_precedes_resolution_and_survives_synchronous_stop_until_return(self):
        attempts = []

        def resolve(*args, **kwargs):
            with ThreadPoolExecutor(max_workers=2) as workers:
                attempts.extend(workers.map(lambda _: self.play(), range(4)))
            return self.download

        def record(*args):
            attempts.append(self.session.callbacks.callback('onPlayBackStopped')())
            attempts.append(self.play())
            return True

        self.provider.unrestrict.side_effect = resolve
        self.player.side_effect = record
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        self.assertEqual(attempts, [PlaybackResult.ALREADY_ATTEMPTED] * 4
                         + [EventResult.ACCEPTED, PlaybackResult.ALREADY_ATTEMPTED])
        self.provider.unrestrict.assert_called_once()
        self.player.assert_called_once()

    def test_rejection_after_av_start_cannot_release_the_player(self):
        def contradictory(*args):
            self.session.callbacks.callback('onAVStarted')()
            return False

        self.player.side_effect = contradictory
        self.assertEqual(self.play(), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(self.session.snapshot().state, 'playing')
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackError')(), EventResult.ACCEPTED)
        self.player.side_effect = None
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)

    def test_start_captured_before_rejection_reserves_player_through_delayed_delivery(self):
        pending = []

        def reject(*args):
            pending.append(self.session.callbacks.callback('onAVStarted'))
            return False

        self.player.side_effect = reject
        self.assertEqual(self.play(), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(self.session.snapshot().state, 'waiting')
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(pending[0](), EventResult.ACCEPTED)
        self.assertEqual(self.session.snapshot().state, 'playing')
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
        self.provider.unrestrict.assert_called_once()
        self.player.assert_called_once()

    def test_explicit_rejection_allows_a_new_selection_but_expiry_does_not(self):
        self.player.return_value = False
        self.assertEqual(self.play(), PlaybackResult.START_REJECTED)
        self.assertIsNone(self.session.callbacks)
        self.assertIsNone(self.session.snapshot())
        self.player.return_value = True
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        self.now = 30
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.session.snapshot().state, 'expired')
        self.assertEqual(self.provider.unrestrict.call_count, 2)

    def test_observer_setup_rechecks_deadline_clock_and_ownership_before_recorder(self):
        for now, generation, expected in ((60, 7, PlaybackResult.EXPIRED),
                                          (0, 7, PlaybackResult.STATE_UNAVAILABLE),
                                          (1, 8, PlaybackResult.SESSION_CHANGED)):
            with self.subTest(now=now, generation=generation):
                readings = iter([0, 1, 1])

                def clock():
                    try:
                        return next(readings)
                    except StopIteration:
                        self.generation = generation
                        return now

                self.session._clock = clock
                self.assertEqual(self.play(), expected)
                self.assertIsNone(self.session.callbacks)
        self.player.assert_not_called()

    def test_attempt_id_exhaustion_blocks_resolution(self):
        self.session._last_id = MAX_ID
        self.assertEqual(self.play(), PlaybackResult.STATE_UNAVAILABLE)
        self.provider.unrestrict.assert_not_called()
