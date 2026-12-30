"""An approved next episode still needs its own source and explicit picker."""
import copy
import pickle
import unittest
from unittest.mock import Mock

from test_native_next import NEXT, evidence
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import SECOND, source
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class NextSelectionTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.candidates = [source(SECOND, NEXT)]
        self.original = [source(identity=EPISODE)]

    def ended(self):
        session = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        self.assertEqual(session.choose(EPISODE, self.original, lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        return session, session.current

    def test_replaced_player_cannot_inherit_or_retry_an_approved_successor(self):
        session, previous = self.ended()
        self.assertTrue(session.offer_next(previous, evidence(), lambda _: True, evidence))
        replacement = RecordingPlayer()
        session._player = replacement
        picker = Mock(return_value=0)
        self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.CANCELLED)
        session._player = self.player
        self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_not_called()
        self.assertEqual(replacement.items, [])
        self.assertEqual(self.player.items, [FIXTURE])

    def test_rebound_play_method_cannot_take_over_after_approval(self):
        session, previous = self.ended()
        self.assertTrue(session.offer_next(previous, evidence(), lambda _: True, evidence))
        replacement = RecordingPlayer()
        self.player.play = replacement.play
        picker = Mock(return_value=0)
        self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.CANCELLED)
        picker.assert_not_called()
        self.assertEqual(replacement.items, [])
        self.assertEqual(self.player.items, [FIXTURE])

    def test_proxy_play_method_must_still_target_the_original_recorder(self):
        class Proxy:
            def __getattr__(proxy, name):
                return getattr(proxy.target, name)

        original = self.player
        self.player = Proxy()
        self.player.target = original
        session, previous = self.ended()
        self.assertTrue(session.offer_next(previous, evidence(), lambda _: True, evidence))
        replacement = RecordingPlayer()
        self.player.target = replacement
        self.assertEqual(session.choose_next(previous, self.candidates, lambda _: 0), PlaybackResult.CANCELLED)
        self.assertEqual(replacement.items, [])
        self.assertEqual(original.items, [FIXTURE])

    def test_session_detached_in_prompt_cannot_recheck_or_publish_offer(self):
        session, previous = self.ended()
        read = Mock(return_value=evidence())

        def detach(_):
            previous._session = None
            return True

        self.assertFalse(session.offer_next(previous, evidence(), detach, read))
        read.assert_not_called()
        self.assertEqual(session.choose_next(previous, self.candidates, self.fail), PlaybackResult.ALREADY_ATTEMPTED)

    def test_copy_cannot_dispatch_the_same_approved_successor_twice(self):
        session, previous = self.ended()
        self.assertTrue(session.offer_next(previous, evidence(), lambda _: True, evidence))
        for duplicate in (copy.copy, copy.deepcopy, pickle.dumps):
            with self.subTest(operation=duplicate.__name__):
                with self.assertRaisesRegex(TypeError, '^noncopyable_recording_session$'):
                    duplicate(session)
        picker = Mock(return_value=0)
        self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.ACCEPTED)
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_called_once()
        self.assertEqual(self.player.items, [FIXTURE, SECOND])

    def test_missing_evidence_reader_or_decline_cannot_open_picker(self):
        picker = Mock(return_value=0)
        for reader in (None, evidence):
            session, previous = self.ended()
            prompt = Mock(return_value=False)
            self.assertFalse(session.offer_next(previous, evidence(), prompt, reader))
            self.assertEqual(prompt.call_count, int(reader is not None))
            self.assertFalse(session.offer_next(previous, evidence(), lambda _: True, evidence))
            self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_not_called()

    def test_wrong_title_or_relabeled_file_consumes_choice(self):
        alternative = '/homefx-rehearsal/alternate.mkv'
        self.original.append(source(alternative, EPISODE))
        picker = Mock(return_value=0)
        for reason, candidates in (
                ('wrong title', [source(SECOND, EPISODE)]),
                ('played file', [source(FIXTURE, NEXT), source(SECOND, NEXT)]),
                ('unplayed alternative', [source(alternative, NEXT)]),
                ('mixed batch', [source(SECOND, NEXT), source(alternative, NEXT)])):
            with self.subTest(reason=reason):
                session, previous = self.ended()
                self.assertTrue(session.offer_next(previous, evidence(), lambda _: True, evidence))
                self.assertEqual(session.choose_next(previous, candidates, picker), PlaybackResult.INVALID_INPUT)
                self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.ALREADY_ATTEMPTED)
                self.assertIsNone(session.current)
        picker.assert_not_called()
        self.assertEqual(self.player.items, [FIXTURE] * 4)

    def test_back_or_changed_evidence_at_picker_cannot_dispatch(self):
        for choice, latest, result in ((-1, evidence(), PlaybackResult.CANCELLED),
                                       (0, dict(evidence(), watched=True), PlaybackResult.CANCELLED),
                                       (0, TimeoutError(), PlaybackResult.STATE_UNAVAILABLE)):
            session, previous = self.ended()
            read = Mock(side_effect=[evidence(), latest])
            self.assertTrue(session.offer_next(previous, evidence(), lambda _: True, read))
            self.assertEqual(session.choose_next(previous, self.candidates, lambda _: choice), result)
            self.assertEqual(read.call_count, 1 if choice == -1 else 2)
            self.assertIsNone(session.current)
        self.assertEqual(self.player.items, [FIXTURE] * 3)

    def test_same_title_from_another_session_cannot_claim_offer(self):
        _, foreign = self.ended()
        session, previous = self.ended()
        prompt = Mock(return_value=True)
        self.assertFalse(session.offer_next(foreign, evidence(), prompt, evidence))
        prompt.assert_not_called()
        self.assertTrue(session.offer_next(previous, evidence(), prompt, evidence))
        picker = Mock(return_value=0)
        self.assertEqual(session.choose_next(foreign, self.candidates, picker), PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_not_called()
        self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.ACCEPTED)
        picker.assert_called_once()

    def test_intervening_normal_choice_discards_approval_even_on_back(self):
        session, previous = self.ended()
        self.assertTrue(session.offer_next(previous, evidence(), lambda _: True, evidence))
        self.assertEqual(session.choose(EPISODE, self.original, lambda _: -1), PlaybackResult.CANCELLED)
        picker = Mock(return_value=0)
        self.assertEqual(session.choose_next(previous, self.candidates, picker), PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_not_called()
        self.assertEqual(self.player.items, [FIXTURE])

    def test_start_inside_lost_acknowledgement_keeps_callback_target_without_retry(self):
        session, previous = self.ended()
        nested, events = [], []

        def on_play():
            events.append(session.callbacks.callback('onAVStarted')())
            raise TimeoutError()

        def overlap():
            nested.append(session.choose(EPISODE, self.original, lambda _: 0))
            nested.append(session.choose_next(previous, self.candidates, lambda _: 0))

        def approve(_):
            overlap()
            return True

        def pick(_):
            overlap()
            return 0

        self.assertTrue(session.offer_next(previous, evidence(), approve, evidence))
        self.assertIs(session.current, previous)
        self.assertEqual(self.player.items, [FIXTURE])
        self.player.on_play = on_play
        self.assertEqual(session.choose_next(previous, self.candidates, pick), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(nested, [PlaybackResult.ALREADY_ATTEMPTED] * 4)
        self.assertEqual(events, [EventResult.ACCEPTED])
        self.assertEqual(session.current.snapshot().state, 'playing')
        overlap()
        self.assertEqual(nested, [PlaybackResult.ALREADY_ATTEMPTED] * 6)
        self.assertEqual(self.player.items, [FIXTURE, SECOND])
