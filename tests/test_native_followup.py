"""An approved next episode still needs its own source and explicit picker."""
import unittest
from unittest.mock import Mock

from test_native_next import NEXT, evidence
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import SECOND, source
from tools.native_followup import NextSelection
from tools.native_playback import EventResult, LocalSelection, PlaybackResult


class NextSelectionTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.candidates = [source(SECOND, NEXT)]

    def ended(self):
        previous = LocalSelection(self.player, 1, 4, lambda: False, lambda: 4,
                                  confirmed=EPISODE, candidates=[source(identity=EPISODE)])
        self.assertEqual(previous.choose(lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(previous.observe(1, 4, 1, 'av_started'), EventResult.ACCEPTED)
        self.assertEqual(previous.observe(1, 4, 2, 'ended'), EventResult.ACCEPTED)
        return NextSelection(previous)

    def test_missing_evidence_reader_or_decline_cannot_open_picker(self):
        picker = Mock(return_value=0)
        for reader in (None, evidence):
            handoff = self.ended()
            prompt = Mock(return_value=False)
            self.assertFalse(handoff.offer(evidence(), prompt, reader))
            self.assertEqual(prompt.call_count, int(reader is not None))
            self.assertFalse(handoff.offer(evidence(), lambda _: True, evidence))
            self.assertIsNone(handoff.choose(2, self.candidates, picker))
        picker.assert_not_called()

    def test_attempt_reuse_wrong_title_or_relabeled_file_consumes_choice(self):
        picker = Mock(return_value=0)
        for attempt, candidates in ((1, self.candidates), (2, [source(SECOND, EPISODE)]),
                                    (2, [source(FIXTURE, NEXT), source(SECOND, NEXT)])):
            handoff = self.ended()
            self.assertTrue(handoff.offer(evidence(), lambda _: True, evidence))
            self.assertIsNone(handoff.choose(attempt, candidates, picker))
            self.assertIsNone(handoff.choose(3, self.candidates, picker))
            self.assertIsNone(handoff.current)
        picker.assert_not_called()
        self.assertEqual(self.player.items, [FIXTURE] * 3)

    def test_back_or_changed_evidence_at_picker_cannot_dispatch(self):
        for choice, latest in ((-1, evidence()), (0, dict(evidence(), watched=True)), (0, TimeoutError())):
            handoff = self.ended()
            read = Mock(side_effect=[evidence(), latest])
            self.assertTrue(handoff.offer(evidence(), lambda _: True, read))
            self.assertIsNone(handoff.choose(2, self.candidates, lambda _: choice))
            self.assertEqual(read.call_count, 1 if choice == -1 else 2)
            self.assertIsNone(handoff.current)
        self.assertEqual(self.player.items, [FIXTURE] * 3)

    def test_start_inside_lost_acknowledgement_keeps_callback_target_without_retry(self):
        handoff = self.ended()
        nested, events = [], []

        def on_play():
            events.append(handoff.current.observe(2, 4, 1, 'av_started'))
            raise TimeoutError()

        def pick(labels):
            nested.append(handoff.choose(3, self.candidates, lambda _: 0))
            return 0

        self.assertTrue(handoff.offer(evidence(), lambda _: True, evidence))
        self.assertIsNone(handoff.current)
        self.assertEqual(self.player.items, [FIXTURE])
        self.player.on_play = on_play
        self.assertIsNone(handoff.choose(2, self.candidates, pick))
        self.assertEqual(nested, [None])
        self.assertEqual(events, [EventResult.ACCEPTED])
        self.assertEqual(handoff.current.snapshot().state, 'playing')
        self.assertIsNone(handoff.choose(3, self.candidates, pick))
        self.assertEqual(self.player.items, [FIXTURE, SECOND])
