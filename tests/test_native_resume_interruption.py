"""An interruption without a sequence number cannot disappear at Resume landing."""
from unittest import TestCase

import test_native_adapter_evidence as evidence
from test_native_adapter_evidence import NS, NOW
from tools.native_playback import EventResult


class ResumeInterruptionTests(TestCase):
    def start(self):
        case = evidence.AdapterEvidenceTests()
        case.setUp()
        case.start()
        return case

    def finish(self, case):
        self.assertFalse(case.adapter.observe_landing(2 * NS, origins=case.tags))
        case.measure(95, 96)
        case.unverified()

    def test_malformed_pause_in_dialog_before_landing_and_during_timer_never_grants_next(self):
        for moment in ('dialog', 'waiting', 'position'):
            with self.subTest(moment=moment):
                case = self.start()
                results = []

                def interrupt():
                    results.append(case.adapter.capture('onPlayBackPaused', origins=case.tags, at_ns=True)())

                def answer(*_):
                    if moment == 'dialog':
                        interrupt()
                    return 'beginning'

                decision = case.adapter.resume(origins=case.tags, started_ns=0, as_of=NOW,
                                               read=case.read, prompt=answer)
                self.assertEqual(decision, ('stale' if moment == 'dialog' else 'beginning', None))
                if moment == 'waiting':
                    interrupt()
                elif moment == 'position':
                    case.position.side_effect = lambda: interrupt() or 0
                self.assertFalse(case.adapter.observe_landing(NS, origins=case.tags))
                self.assertEqual(results, [EventResult.INVALID])
                self.assertEqual(case.position.call_count, int(moment == 'position'))
                case.position.side_effect = None
                self.finish(case)

    def test_bad_poll_cannot_be_replaced_by_a_later_valid_zero(self):
        for invalid in ('timestamp', 'seek', 'position'):
            with self.subTest(invalid=invalid):
                case = self.start()
                self.assertEqual(case.decide('beginning'), ('beginning', None))
                case.position.return_value = None if invalid == 'position' else 0
                self.assertEqual(case.adapter.sample(origins=case.tags,
                                                     at_ns=-1 if invalid == 'timestamp' else NS,
                                                     seek=0 if invalid == 'seek' else False), EventResult.INVALID)
                case.position.return_value = 0
                self.assertFalse(case.adapter.observe_landing(NS, origins=case.tags))
                self.assertEqual(case.position.call_count, int(invalid == 'position'))
                self.finish(case)

    def test_foreign_or_late_invalid_notification_cannot_veto_the_current_recording(self):
        case = self.start()
        self.assertEqual(case.decide('beginning'), ('beginning', None))
        self.assertEqual(case.adapter.capture('onPlayBackPaused', origins=(), at_ns=True)(), EventResult.INVALID)
        self.assertTrue(case.adapter.observe_landing(NS, origins=case.tags))
        case.measure(95, 96)
        case.event('onPlayBackEnded')
        self.assertEqual(case.adapter.capture('onPlayBackPaused', origins=case.tags, at_ns=True)(), EventResult.INVALID)
        self.assertEqual(case.offer(), ('watched', True))
        case.next_prompt.assert_called_once()
