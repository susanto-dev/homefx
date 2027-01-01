"""Only a delivered, exact duplicate can be ignored for a fresh timer pair."""
from unittest import TestCase

import test_native_adapter_evidence as evidence
from test_native_adapter_evidence import NS
from tools.native_playback import EventResult


class TimedDuplicateTests(TestCase):
    def setUp(self):
        case = self.case = evidence.AdapterEvidenceTests()
        case.setUp()
        case.start()

    def duplicate(self, name, at_ns):
        case = self.case
        before = case.episode._selected._events._sequence
        delivery = case.adapter.capture(name, origins=case.tags, at_ns=at_ns)
        self.assertEqual(delivery(), EventResult.INVALID)
        self.assertEqual(delivery(), EventResult.STALE)
        self.assertEqual(case.episode._selected._events._sequence, before)

    def pause(self):
        self.case.measure(0, 0)
        self.case.measure(10, 10)
        self.case.event('onPlayBackPaused', 10 * NS)

    def test_duplicate_start_and_resume_preserve_fresh_stop_after_subtitle_search(self):
        case = self.case
        self.duplicate('onAVStarted', 0)
        self.pause()

        def dialog():
            case.event('onPlayBackResumed', 70 * NS)
            self.duplicate('onPlayBackResumed', 70 * NS)
            self.duplicate('onPlayBackResumed', 70 * NS)
            return 'cancelled'

        self.assertEqual(case.adapter.search_subtitles(dialog, requested=True, origins=case.tags), 'cancelled')
        self.assertEqual(case.position.call_count, 2)
        case.measure(95, 155)
        case.event('onPlayBackStopped')
        self.assertEqual(case.episode.snapshot().position, 95)
        self.assertEqual(case.position.call_count, 3)

    def test_duplicate_pause_permits_fresh_measurement_but_not_completion_or_next(self):
        case = self.case
        self.pause()
        self.duplicate('onPlayBackPaused', 10 * NS)
        case.measure(10, 40)
        case.event('onPlayBackResumed', 70 * NS)
        case.measure(95, 155)
        case.unverified()

    def test_missing_or_different_times_cannot_bridge_a_gap(self):
        self.pause()
        case = self.case
        case.event('onPlayBackResumed', 70 * NS)
        for stamp in (None, 71 * NS, 70 * NS):
            self.duplicate('onPlayBackResumed', stamp)
            self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=155 * NS), EventResult.STALE)
        self.assertEqual(case.position.call_count, 2)
        case.unverified()

    def test_a_pending_duplicate_is_never_skipped_and_failed_poll_still_costs_coverage(self):
        case = self.case
        self.pause()
        case.event('onPlayBackResumed', 70 * NS)
        pending = case.adapter.capture('onPlayBackResumed', origins=case.tags, at_ns=70 * NS)
        self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=80 * NS), EventResult.STALE)
        self.assertEqual(case.position.call_count, 2)
        self.assertEqual(pending(), EventResult.INVALID)
        case.measure(95, 155)
        case.unverified()

    def test_duplicate_start_does_not_reopen_resume_or_validate_a_pending_landing(self):
        case = self.case
        self.assertEqual(case.decide(0), ('resume', 25))
        self.duplicate('onAVStarted', 0)
        self.assertEqual(case.session.callbacks.sequence, 2)
        self.assertFalse(case.adapter.observe_landing(NS, origins=case.tags))
        self.assertEqual(case.decide(0), ('stale', None))
        case.position.assert_not_called()

    def test_delayed_duplicate_after_retirement_cannot_unlock_a_read(self):
        case = self.case
        delivery = case.adapter.capture('onAVStarted', origins=case.tags, at_ns=0)
        case.episode._selected = None
        self.assertEqual(delivery(), EventResult.STALE)
        self.assertEqual(case.adapter.sample(origins=case.tags), EventResult.STALE)
        case.position.assert_not_called()
