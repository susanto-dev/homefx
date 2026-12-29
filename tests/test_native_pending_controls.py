"""A captured notification can veto a control before the observer receives it."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event, get_ident
import unittest
from unittest.mock import Mock

from test_native_next import NEXT, evidence
from test_native_playback import EPISODE, RecordingPlayer
from test_native_selection import source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class PendingControlTests(unittest.TestCase):
    def start(self, session):
        self.assertEqual(session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def test_stop_during_picker_blocks_setter_but_only_delivery_releases_recorder(self):
        player = RecordingPlayer()
        player.getAvailableSubtitleStreams = Mock(return_value=['eng'])
        player.setSubtitleStream = Mock(return_value=None)
        session = RecordingSession(player, 4, lambda: False, lambda: 4)
        self.start(session)
        pending = []

        def pick(_):
            pending.append(session.callbacks.callback('onPlayBackStopped'))
            return 0

        self.assertEqual(session.controls.select_subtitle(pick, requested=True), 'stale')
        player.setSubtitleStream.assert_not_called()
        self.assertEqual(session.current.snapshot().state, 'playing')
        picker = Mock(return_value=0)
        self.assertEqual(session.choose(EPISODE, [source(identity=EPISODE)], picker), PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_not_called()
        self.assertEqual(pending[0](), EventResult.ACCEPTED)
        self.start(session)
        self.assertEqual(session.controls.select_subtitle(picker, requested=True), 'selected')
        player.setSubtitleStream.assert_called_once_with(0)

    def test_account_switch_in_pending_pause_blocks_search_and_track_dispatch(self):
        main = get_ident()
        for target in ('search', 'setter'):
            with self.subTest(target=target):
                player = RecordingPlayer()
                player.getAvailableSubtitleStreams = Mock(return_value=['eng'])
                player.setSubtitleStream = Mock(return_value=None)
                entered, release = Event(), Event()
                deliveries = []
                generation, probes = 4, 0
                armed = False

                def owner():
                    nonlocal generation, probes
                    if get_ident() != main:
                        generation = 5
                        entered.set()
                        if not release.wait(5):
                            raise TimeoutError()
                        return generation
                    observed = generation
                    if armed and (target == 'search' or player.getAvailableSubtitleStreams.call_count == 4):
                        probes += 1
                        # First the snapshot, then the final ownership probe.
                        if probes == 2:
                            deliveries.append(worker.submit(session.callbacks.callback('onPlayBackPaused')))
                            entered.wait(5)
                    return observed

                session = RecordingSession(player, 4, lambda: False, owner)
                self.start(session)
                dialog = Mock(return_value='cancelled')
                with ThreadPoolExecutor(max_workers=1) as worker:
                    try:
                        armed = True
                        if target == 'search':
                            result = session.controls.search_subtitles(dialog, requested=True)
                        else:
                            result = session.controls.select_subtitle(lambda _: 0, requested=True)
                        self.assertTrue(entered.is_set())
                        self.assertFalse(deliveries[0].done())
                    finally:
                        release.set()
                    self.assertEqual(deliveries[0].result(), EventResult.TERMINAL)
                dialog.assert_not_called()
                player.setSubtitleStream.assert_not_called()
                self.assertEqual(result, 'stale')

    def test_duplicate_start_under_replacement_account_blocks_bookmark_and_seek(self):
        for action in ('bookmark', 'seek'):
            with self.subTest(action=action):
                armed, probes, generation = False, 0, 4
                events = []

                def owner():
                    nonlocal probes, generation
                    observed = generation
                    if armed:
                        probes += 1
                        # Trigger the outer ownership check after the snapshot.
                        # Only the stopped bookmark has private measurements.
                        if probes == (3 if action == 'bookmark' else 2):
                            generation = 5
                            events.append(session.callbacks.callback('onAVStarted')())
                    return observed

                def approve(_):
                    nonlocal armed
                    armed = True
                    return True

                session = RecordingSession(RecordingPlayer(), 4, lambda: False, owner)
                self.start(session)
                self.assertEqual(session.callbacks.sample(12, 60)(), EventResult.ACCEPTED)
                self.assertEqual(session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
                if action == 'bookmark':
                    armed = True
                    self.assertIsNone(session.current.stopped_bookmark())
                else:
                    previous = session.current
                    self.assertIsNotNone(previous.stopped_bookmark())
                    self.start(session)
                    seek = Mock(return_value=None)
                    self.assertFalse(session.controls.resume(previous, approve, seek))
                    seek.assert_not_called()
                self.assertEqual(events, [EventResult.TERMINAL])
                self.assertEqual(session.current.snapshot().state, 'session_changed')

    def test_pending_end_blocks_search_and_only_accepted_end_permits_next(self):
        session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: 4)
        self.start(session)
        previous = session.current
        end = session.callbacks.callback('onPlayBackEnded')
        dialog = Mock(return_value='selected')
        self.assertEqual(session.controls.search_subtitles(dialog, requested=True), 'stale')
        dialog.assert_not_called()
        prompt = Mock(return_value=True)
        self.assertFalse(session.offer_next(previous, evidence(), prompt, evidence))
        prompt.assert_not_called()
        self.assertEqual(end(), EventResult.ACCEPTED)
        self.assertTrue(session.offer_next(previous, evidence(), prompt, evidence))
        prompt.assert_called_once_with(NEXT)

    def test_late_error_still_vetoes_search_without_manufacturing_a_stop(self):
        session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: 4)
        self.start(session)
        error = session.callbacks.callback('onPlayBackError')
        self.assertEqual(session.callbacks.sample(12, 60)(), EventResult.ACCEPTED)
        self.assertEqual(error(), EventResult.STALE)
        self.assertEqual(session.current.snapshot().state, 'playing')
        dialog = Mock(return_value='selected')
        self.assertEqual(session.controls.search_subtitles(dialog, requested=True), 'stale')
        dialog.assert_not_called()

    def test_notification_captured_during_resume_confirmation_vetoes_seek(self):
        for event in ('sample', 'onPlayBackPaused', 'onPlayBackStopped'):
            with self.subTest(event=event):
                session = RecordingSession(RecordingPlayer(), 4, lambda: False, lambda: 4)
                self.start(session)
                self.assertEqual(session.callbacks.sample(12, 60)(), EventResult.ACCEPTED)
                self.assertEqual(session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
                previous = session.current
                self.start(session)
                pending, seeks = [], []

                def confirm(_):
                    callbacks = session.callbacks
                    pending.append(callbacks.sample(30, 60) if event == 'sample' else callbacks.callback(event))
                    return True

                self.assertFalse(session.controls.resume(previous, confirm, seeks.append))
                self.assertEqual(seeks, [])
                self.assertEqual(pending[0](), EventResult.ACCEPTED)
