"""A second explicit link must not overlap an issued or ambiguous recording."""
from concurrent.futures import ThreadPoolExecutor
import gc
from threading import Event, get_ident
import unittest
from unittest.mock import ANY, Mock, patch

from test_direct_playback import LINK, MEDIA, MOVIE
from test_direct_prepare import YES
from tools.direct_selection import DirectSelection
from tools.direct_session import DirectRecordingSession
from resources.lib.debrid_client import Account, Download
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

    def test_rejection_without_events_releases_even_if_the_dialog_was_cancelled(self):
        retired = []

        def reject(*args):
            retired.append(self.session.callbacks)
            self.cancelled = True
            return False

        self.player.side_effect = reject
        self.assertEqual(self.play(), PlaybackResult.START_REJECTED)
        self.assertIsNone(self.session.callbacks)
        self.assertEqual(retired[0].callback('onAVStarted')(), EventResult.STALE)
        self.provider.unrestrict.assert_called_once()
        self.cancelled = False
        self.player.side_effect = None
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)

    def test_same_account_replay_during_snapshot_cannot_return_retired_progress(self):
        replay = []
        armed = False

        def clock():
            nonlocal armed
            if armed:
                armed = False
                replay.append(self.play())
            return self.now

        self.session = DirectRecordingSession(self.provider, self.player, lambda: False, clock=clock)
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        original = self.session.callbacks
        self.assertEqual(original.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(original.sample(12, 60)(), EventResult.ACCEPTED)
        self.assertEqual(original.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        armed = True
        self.assertIsNone(self.session.snapshot())
        self.assertEqual(replay, [PlaybackResult.ACCEPTED])
        self.assertIsNot(self.session.callbacks, original)
        self.assertEqual(self.session.snapshot().state, 'waiting')
        self.assertEqual(self.provider.unrestrict.call_count, 2)
        self.assertEqual(self.player.call_count, 2)

    def test_account_change_after_accepted_stop_allows_fresh_confirmation(self):
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        old = self.session.callbacks
        self.assertEqual(old.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(old.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.generation = 8
        self.assertEqual(self.session.snapshot().state, 'session_changed')
        self.provider.status.return_value = dict(state='ready', generation=8, login='idle')
        self.provider.account.return_value = Account('free', 0, '2030-01-01T00:00:00Z')
        confirm = Mock(return_value=YES)
        status, choice, generation = self.session.prepare(MOVIE, LINK, confirm)
        self.assertEqual((status, generation), ('ready', 8))
        confirm.assert_called_once_with(MOVIE)
        self.provider.unrestrict.assert_called_once()
        self.assertEqual(self.session.play(choice, MOVIE, generation), PlaybackResult.ACCEPTED)
        self.provider.unrestrict.assert_called_with(LINK, expected_generation=8, cancelled=ANY)
        self.assertEqual(old.callback('onPlayBackError')(), EventResult.TERMINAL)
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)

    def test_stop_captured_but_not_accepted_before_account_change_keeps_reservation(self):
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        stop = self.session.callbacks.callback('onPlayBackStopped')
        self.generation = 8
        self.assertEqual(stop(), EventResult.TERMINAL)
        self.assertEqual(self.session.prepare(MOVIE, LINK, lambda _: YES), ('busy', None, None))
        self.provider.account.assert_not_called()
        self.provider.unrestrict.assert_called_once()

    def test_busy_submission_still_observes_cancellation_without_freeing_recorder(self):
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        self.cancelled = True
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
        self.cancelled = False
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.TERMINAL)
        self.assertEqual(self.session.snapshot().state, 'cancelled')
        self.provider.unrestrict.assert_called_once()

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

    def test_slow_observer_ownership_probe_must_fit_both_deadlines(self):
        for resolution, setup in ((0, 30), (55, 5)):
            with self.subTest(resolution=resolution, setup=setup):
                self.now = 0
                self.session = DirectRecordingSession(self.provider, self.player, lambda: False,
                                                      clock=lambda: self.now, track_player=Mock())

                def resolve(*args, **kwargs):
                    self.now = resolution
                    return self.download

                def owner():
                    if self.session._last_id:
                        self.now = resolution + setup
                    return self.generation

                self.provider.unrestrict.side_effect = resolve
                self.provider.current_generation.side_effect = owner
                self.assertEqual(self.play(), PlaybackResult.EXPIRED)
                self.assertIsNone(self.session.snapshot())
                self.assertIsNone(self.session.callbacks)
                self.assertIsNone(self.session.tracks)
        self.assertEqual(self.provider.unrestrict.call_count, 2)
        self.player.assert_not_called()

    def test_slow_owner_checks_cannot_acknowledge_an_expired_av_window(self):
        def owner():
            if self.session._last_id:
                self.now += 16
            return self.generation

        self.provider.current_generation.side_effect = owner
        self.assertEqual(self.play(), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(self.session.snapshot().state, 'expired')
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
        self.provider.unrestrict.assert_called_once()
        self.player.assert_called_once()

    def test_transient_guard_failure_during_av_start_keeps_dispatch_uncertain(self):
        for field, value, state in (('generation', 8, 'session_changed'),
                                    ('cancelled', True, 'cancelled'),
                                    ('cancelled', None, 'unavailable'),
                                    ('now', -1, 'unavailable')):
            with self.subTest(field=field, value=value):
                self.session = DirectRecordingSession(self.provider, self.player, lambda: self.cancelled,
                                                      clock=lambda: self.now)
                self.provider.reset_mock()
                self.player.reset_mock()
                events = []

                def record(*args, key=field, failure=value):
                    with patch.object(self, key, failure):
                        events.append(self.session.callbacks.callback('onAVStarted')())
                    return True

                self.player.side_effect = record
                self.assertEqual(self.play(), PlaybackResult.START_UNCERTAIN)
                self.assertEqual(events, [EventResult.TERMINAL])
                self.assertEqual(self.session.snapshot().state, state)
                self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
                self.provider.unrestrict.assert_called_once()
                self.player.assert_called_once()

    def test_av_start_in_flight_at_acknowledgement_keeps_the_reservation(self):
        dispatch_thread = get_ident()
        entered, release = Event(), Event()
        deliveries = []

        def owner():
            if get_ident() != dispatch_thread:
                entered.set()
                if not release.wait(5):
                    raise TimeoutError()
            return self.generation

        def record(*args):
            deliveries.append(worker.submit(self.session.callbacks.callback('onAVStarted')))
            return entered.wait(5)

        self.provider.current_generation.side_effect = owner
        self.player.side_effect = record
        with ThreadPoolExecutor(max_workers=1) as worker:
            try:
                self.assertEqual(self.play(), PlaybackResult.START_UNCERTAIN)
                self.assertTrue(entered.is_set())
                self.assertFalse(deliveries[0].done())
            finally:
                release.set()
            self.assertEqual(deliveries[0].result(), EventResult.ACCEPTED)
        self.assertEqual(self.session.snapshot().state, 'playing')
        self.assertEqual(self.play(), PlaybackResult.ALREADY_ATTEMPTED)
        self.provider.unrestrict.assert_called_once()
        self.player.assert_called_once()

    def test_timely_av_start_remains_valid_after_slow_recorder_acknowledgement(self):
        def record(*args):
            self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
            self.now = 30
            return True

        self.player.side_effect = record
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.snapshot().state, 'playing')

    def test_cancellation_inside_final_owner_probe_blocks_recorder_after_resolution(self):
        def owner():
            if self.session._last_id:
                self.cancelled = True
            return self.generation

        self.provider.current_generation.side_effect = owner
        self.assertEqual(self.play(), PlaybackResult.CANCELLED)
        self.assertIsNone(self.session.callbacks)
        self.provider.unrestrict.assert_called_once()
        self.player.assert_not_called()

    def test_attempt_id_exhaustion_blocks_resolution(self):
        self.session._last_id = MAX_ID
        self.assertEqual(self.play(), PlaybackResult.STATE_UNAVAILABLE)
        self.provider.unrestrict.assert_not_called()

    def with_tracks(self):
        tracks = Mock()
        tracks.getAvailableSubtitleStreams.return_value = ['eng']
        tracks.setSubtitleStream.return_value = None
        self.session = DirectRecordingSession(self.provider, self.player, lambda: self.cancelled,
                                              track_player=tracks)
        return tracks

    def test_retained_callbacks_do_not_keep_abandoned_track_controls_active(self):
        tracks = self.with_tracks()
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        callbacks, controls = self.session.callbacks, self.session.tracks
        self.assertEqual(callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.session = None
        gc.collect()
        picker = Mock(return_value=0)
        self.assertEqual(controls.select_subtitle(picker, requested=True), 'stale')
        picker.assert_not_called()
        tracks.getAvailableSubtitleStreams.assert_not_called()
        tracks.setSubtitleStream.assert_not_called()
        self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

    def test_abandoning_origin_during_track_check_distinguishes_issued_command(self):
        for read, result, issued in ((4, 'stale', 0), (6, 'uncertain', 1)):
            with self.subTest(read=read):
                tracks = self.with_tracks()
                self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
                callbacks, controls = self.session.callbacks, self.session.tracks
                self.assertEqual(callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

                def owner():
                    # The player rechecks the account after reading streams
                    # immediately before and after the recording setter.
                    if tracks.getAvailableSubtitleStreams.call_count == read:
                        self.session = None
                    return self.generation

                self.provider.current_generation.side_effect = owner
                self.assertEqual(controls.select_subtitle(lambda _: 0, requested=True), result)
                self.assertEqual(tracks.setSubtitleStream.call_count, issued)
                self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

    def test_rejection_clears_handle_and_late_picker_cannot_target_new_play(self):
        self.assertIsNone(self.session.tracks)
        tracks = self.with_tracks()
        old = []

        def reject(*args):
            old.append(self.session.tracks)
            return False

        self.player.side_effect = reject
        self.assertEqual(self.play(), PlaybackResult.START_REJECTED)
        self.assertIsNone(self.session.tracks)
        self.player.side_effect = None
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(old[0].select_subtitle(lambda _: 0, requested=True), 'stale')
        tracks.getAvailableSubtitleStreams.assert_not_called()

    def test_synchronous_start_only_allows_choice_after_dispatch_returns(self):
        tracks = self.with_tracks()
        results = []

        def start(*args):
            results.append(self.session.callbacks.callback('onAVStarted')())
            results.append(self.session.tracks.select_subtitle(lambda _: 0, requested=True))
            raise TimeoutError()

        self.player.side_effect = start
        self.assertEqual(self.play(), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(results, [EventResult.ACCEPTED, 'stale'])
        tracks.getAvailableSubtitleStreams.assert_not_called()
        self.assertEqual(self.session.callbacks.callback('onPlayBackPaused')(), EventResult.ACCEPTED)
        self.assertEqual(self.session.tracks.select_subtitle(lambda _: 0, requested=True), 'selected')
        tracks.setSubtitleStream.assert_called_once_with(0)

    def test_terminal_event_inside_setter_keeps_reservation_until_return(self):
        tracks = self.with_tracks()
        results = []

        def stop(_):
            results.append(self.session.callbacks.callback('onPlayBackStopped')())
            results.append(self.play())

        tracks.setSubtitleStream.side_effect = stop
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.session.tracks.select_subtitle(lambda _: 0, requested=True), 'uncertain')
        self.assertEqual(results, [EventResult.ACCEPTED, PlaybackResult.ALREADY_ATTEMPTED])
        self.provider.unrestrict.assert_called_once()
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)

    def test_inflight_account_loss_vetoes_track_change_or_invalidates_acknowledgement(self):
        main = get_ident()
        for read, expected, issued in ((4, 'stale', 0), (6, 'uncertain', 1)):
            with self.subTest(read=read):
                self.generation = 7
                tracks = self.with_tracks()
                self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
                self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
                entered, release = Event(), Event()
                deliveries = []
                probes = 0

                def owner():
                    nonlocal probes
                    if get_ident() != main:
                        self.generation = 8
                        entered.set()
                        if not release.wait(5):
                            raise TimeoutError()
                        return self.generation
                    observed = self.generation
                    if tracks.getAvailableSubtitleStreams.call_count == read:
                        probes += 1
                        # The final probe is returning the old account while
                        # the pause callback is observing its replacement.
                        if probes == 2:
                            deliveries.append(worker.submit(self.session.callbacks.callback('onPlayBackPaused')))
                            entered.wait(5)
                    return observed

                with ThreadPoolExecutor(max_workers=1) as worker:
                    try:
                        self.provider.current_generation.side_effect = owner
                        result = self.session.tracks.select_subtitle(lambda _: 0, requested=True)
                        self.assertTrue(entered.is_set())
                        self.assertFalse(deliveries[0].done())
                    finally:
                        release.set()
                        self.provider.current_generation.side_effect = lambda: self.generation
                    self.assertEqual(deliveries[0].result(), EventResult.TERMINAL)
                self.assertEqual(self.session.snapshot().state, 'session_changed')
                self.assertEqual(result, expected)
                self.assertEqual(tracks.setSubtitleStream.call_count, issued)

    def test_stop_during_final_owner_probe_suppresses_setter(self):
        tracks = self.with_tracks()
        events = []

        def owner():
            nonlocal probes
            if tracks.getAvailableSubtitleStreams.call_count == 4:
                probes += 1
                # First the observer snapshot, then the final ownership check.
                if probes == 2:
                    events.append(self.session.callbacks.callback('onPlayBackStopped')())
            return 7

        probes = 0
        self.provider.current_generation.side_effect = owner
        self.assertEqual(self.play(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.session.tracks.select_subtitle(lambda _: 0, requested=True), 'stale')
        self.assertEqual(events, [EventResult.ACCEPTED])
        tracks.setSubtitleStream.assert_not_called()
