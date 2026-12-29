"""One recorder remains reserved until a correlated terminal event."""
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession
from resources.lib.playback_events import MAX_ID


class RecordingSessionTests(unittest.TestCase):
    def setUp(self):
        self.start_session()

    def start_session(self):
        self.player = RecordingPlayer()
        self.generation, self.cancelled, self.now = 4, False, 0
        self.session = RecordingSession(self.player, 4, lambda: self.cancelled,
                                        lambda: self.generation, clock=lambda: self.now)

    def choose(self, picker=lambda _: 0):
        return self.session.choose(MOVIE, [source()], picker)

    def test_nested_and_competing_choices_cannot_reach_picker(self):
        picker = Mock(return_value=0)
        blocked = []

        def select(_):
            with ThreadPoolExecutor(max_workers=2) as workers:
                blocked.extend(workers.map(self.choose, [picker] * 4))
            return 0

        def playing():
            blocked.append(self.choose(picker))

        self.player.on_play = playing
        self.assertEqual(self.choose(select), PlaybackResult.ACCEPTED)
        self.assertEqual(blocked, [PlaybackResult.ALREADY_ATTEMPTED] * 5)
        picker.assert_not_called()
        self.assertEqual(self.player.items, [FIXTURE])

    def test_waiting_playing_and_paused_block_new_choice_until_end(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        events = self.session.callbacks
        for name in ('onAVStarted', 'onPlayBackPaused', 'onPlayBackEnded'):
            self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
            self.assertEqual(events.callback(name)(), EventResult.ACCEPTED)
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.player.items, [FIXTURE, FIXTURE])

    def test_lost_acknowledgement_keeps_reservation_until_error(self):
        self.player.on_play = Mock(side_effect=TimeoutError)
        self.assertEqual(self.choose(), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackError')(), EventResult.ACCEPTED)
        self.player.on_play = None
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)

    def test_av_start_losing_observation_inside_final_owner_check_keeps_reservation(self):
        reads, events = [], []

        def owner():
            if self.player.items:
                reads.append(self.generation)
                # The first read belongs to the post-play snapshot. The next
                # pumps a tagged AV start whose own account check fails.
                if len(reads) == 2:
                    events.append(self.session.callbacks.callback('onAVStarted')())
                elif len(reads) == 3:
                    raise OSError('synthetic account unavailable')
            return self.generation

        self.session = RecordingSession(self.player, 4, lambda: False, owner, clock=lambda: self.now)
        self.assertEqual(self.choose(), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(events, [EventResult.TERMINAL])
        self.assertEqual(self.session.current.snapshot().state, 'unavailable')
        self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_correlated_stop_before_acknowledgement_releases_recorder(self):
        events = []
        self.player.on_play = lambda: events.append(self.session.callbacks.callback('onPlayBackStopped')())
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(events, [EventResult.ACCEPTED])
        self.player.on_play = None
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.player.items, [FIXTURE, FIXTURE])

    def test_lost_observation_does_not_release_player(self):
        for field, value, state in (('generation', 5, 'session_changed'),
                                    ('cancelled', True, 'cancelled'), ('now', 30, 'expired')):
            with self.subTest(state=state):
                self.start_session()
                self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
                setattr(self, field, value)
                self.assertEqual(self.session.current.snapshot().state, state)
                self.assertEqual(self.choose(), PlaybackResult.ALREADY_ATTEMPTED)
                self.assertEqual(self.player.items, [FIXTURE])

    def test_cancel_before_dispatch_allows_new_choice_without_id_reuse(self):
        def cancel(_):
            self.cancelled = True
            return 0

        self.assertEqual(self.choose(cancel), PlaybackResult.CANCELLED)
        self.assertIsNone(self.session.current)
        self.assertIsNone(self.session.callbacks)
        self.cancelled = False
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.current.observe(1, 4, 1, 'error'), EventResult.STALE)
        self.assertEqual(self.session.current.observe(2, 4, 1, 'error'), EventResult.ACCEPTED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_tagged_start_inside_play_cannot_make_the_next_captured_stop_stale(self):
        starts = []

        def start():
            starts.append(self.session.current.observe(1, 4, 1, 'av_started'))

        self.player.on_play = start
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(starts, [EventResult.ACCEPTED])
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.sequence, 2)
        self.player.on_play = None
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.player.items, [FIXTURE, FIXTURE])

    def test_only_accepted_tags_advance_capture_and_never_renumber_delayed_events(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        callbacks, current = self.session.callbacks, self.session.current
        self.assertEqual(callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        delayed = callbacks.sample(4, 100)
        self.assertEqual(current.observe(1, 4, 7, 'sample', 12, 100), EventResult.ACCEPTED)
        self.assertEqual(current.observe(2, 4, MAX_ID, 'stopped'), EventResult.STALE)
        self.assertEqual(current.observe(1, 4, MAX_ID, 'resumed'), EventResult.INVALID)
        self.assertEqual(delayed(), EventResult.STALE)
        self.assertEqual(callbacks.sequence, 7)
        self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(current.stopped_bookmark()['position'], 12)

    def test_older_delivery_cannot_rewind_queued_stop_or_wrap_sequence(self):
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        callbacks, current = self.session.callbacks, self.session.current
        self.assertEqual(current.observe(1, 4, MAX_ID - 2, 'av_started'), EventResult.ACCEPTED)
        sample = callbacks.sample(12, 100)
        stop = callbacks.callback('onPlayBackStopped')
        self.assertEqual(sample(), EventResult.ACCEPTED)
        self.assertEqual(callbacks.sequence, MAX_ID)
        self.assertEqual(callbacks.sample(34, 100)(), EventResult.INVALID)
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(current.stopped_bookmark()['position'], 12)

    def test_last_id_is_usable_but_never_wraps(self):
        self.session._last_id = MAX_ID - 1
        self.assertEqual(self.choose(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.current.observe(MAX_ID, 4, 1, 'stopped'), EventResult.ACCEPTED)
        self.assertEqual(self.choose(), PlaybackResult.STATE_UNAVAILABLE)
        self.assertEqual(self.player.items, [FIXTURE])
