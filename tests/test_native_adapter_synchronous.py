"""A tagged recorder starts inside play(), before the first position read."""
from unittest import TestCase

import test_native_adapter_evidence as evidence
from test_native_adapter_evidence import NS
from tools.native_playback import EventResult, PlaybackResult


class EarlySubtitlePauseTests(TestCase):
    def setUp(self):
        case = self.case = evidence.AdapterEvidenceTests()
        case.setUp()

        def start(item, origin):
            case.tags = (origin,)
            case.event('onAVStarted', 0)

        case.record.side_effect = start

    def open_before_first_sample(self, pause=NS):
        case = self.case
        case.choose(case.adapter)
        case.episode = case.session.current
        self.assertEqual(case.review.report(case.episode), 'recorded')
        polls = []

        def dialog():
            case.event('onPlayBackPaused', pause)
            for tick in (10, 20, 30):
                polls.append(case.adapter.sample(origins=case.tags, at_ns=tick * NS))
            case.event('onPlayBackResumed', 40 * NS)
            return 'cancelled'

        self.assertEqual(case.adapter.search_subtitles(dialog, requested=True, origins=case.tags), 'cancelled')
        self.assertEqual(polls, [EventResult.BUSY] * 3)
        case.position.assert_not_called()
        self.assertIsNone(case.episode.snapshot().position)
        return case

    def test_watch_from_zero_after_closing_dialog_offers_next_once(self):
        case = self.open_before_first_sample()
        case.measure(0, 40)
        case.measure(95, 135)
        case.event('onPlayBackEnded')
        self.assertEqual(case.offer(), ('watched', True))
        self.assertEqual(case.offer(), ('duplicate', False))
        case.next_prompt.assert_called_once()
        case.record.assert_called_once()
        self.assertEqual(case.position.call_count, 2)

    def test_dialog_time_cannot_cover_a_jump(self):
        case = self.open_before_first_sample()
        case.measure(0, 40)
        case.measure(95, 100)
        case.unverified()

    def test_untimed_pause_cannot_establish_continuity(self):
        case = self.open_before_first_sample(pause=None)
        case.measure(0, 40)
        case.measure(95, 135)
        case.unverified()

    def test_owner_lost_before_acknowledgement_never_reissues_recording(self):
        case = self.case
        start = case.record.side_effect

        def withdraw(item, origin):
            start(item, origin)
            case.owner.return_value = 5

        case.record.side_effect = withdraw
        result = case.session.choose(evidence.EPISODE, [evidence.source(identity=evidence.EPISODE)], lambda _: 0)
        self.assertEqual(result, PlaybackResult.START_UNCERTAIN)
        case.record.assert_called_once()
        case.position.assert_not_called()

    def test_pause_already_queued_before_acknowledgement_is_not_reordered(self):
        case = self.case
        start = case.record.side_effect
        queued = []

        def early_pause(item, origin):
            start(item, origin)
            queued.append(case.adapter.capture('onPlayBackPaused', origins=case.tags, at_ns=NS))

        case.record.side_effect = early_pause
        case.choose(case.adapter)
        case.episode = case.session.current
        self.assertEqual(case.review.report(case.episode), 'stale')
        self.assertEqual(queued.pop()(), EventResult.ACCEPTED)
        case.event('onPlayBackResumed', 40 * NS)
        case.measure(0, 40)
        case.measure(95, 135)
        case.event('onPlayBackEnded')
        self.assertFalse(case.adapter.evidence(evidence.EPISODE, 4, 1, case.episode.snapshot()))
