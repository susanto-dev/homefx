"""A recording may still be waiting for its duration at position zero."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_native_adapter_evidence as evidence
from test_native_adapter_evidence import NS
from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventResult


class InitialDurationTests(TestCase):
    def start(self):
        case = evidence.AdapterEvidenceTests()
        case.duration = Mock(return_value=0)

        def recorder(*args, **options):
            options['duration'] = case.duration
            return RecordingAdapter(*args, **options)

        with patch.object(evidence, 'RecordingAdapter', recorder):
            case.setUp()
        case.start()
        return case

    def test_initial_zero_polls_then_watch_from_known_zero_offer_next_once(self):
        case = self.start()
        case.measure(0, 1)
        case.duration.return_value = None
        case.event('onPlayBackPaused', 2 * NS)
        case.measure(0, 10)
        self.assertIsNone(case.episode.snapshot().duration)
        case.event('onPlayBackResumed', 12 * NS)
        case.duration.return_value = 100
        case.measure(0, 13)
        case.measure(95, 108)
        case.event('onPlayBackEnded')
        self.assertEqual(case.offer(), ('watched', True))
        self.assertEqual(case.offer(), ('duplicate', False))
        case.next_prompt.assert_called_once()
        case.record.assert_called_once()
        self.assertEqual((case.position.call_count, case.duration.call_count), (4, 4))

    def test_waiting_time_and_a_nonzero_first_known_sample_earn_nothing(self):
        for first in (0, 1, 90):
            with self.subTest(first=first):
                case = self.start()
                case.measure(0, 1)
                case.duration.return_value = 100
                case.measure(first, 100)
                case.measure(95, 105 if first == 0 else 195)
                case.unverified()

    def test_only_ordered_successful_zero_polls_before_known_duration_can_wait(self):
        for gap in ('nonzero', 'seek', 'backwards', 'failure', 'lost duration'):
            with self.subTest(gap=gap):
                case = self.start()
                if gap == 'lost duration':
                    case.duration.return_value = 100
                    case.measure(0, 0)
                    case.duration.return_value = 0
                case.measure(1 if gap == 'nonzero' else 0, 3, seek=gap == 'seek')
                if gap == 'failure':
                    case.duration.side_effect = RuntimeError
                    self.assertEqual(case.adapter.sample(origins=case.tags, at_ns=4 * NS), EventResult.INVALID)
                    case.duration.side_effect = None
                case.duration.return_value = 100
                case.measure(0, 2 if gap == 'backwards' else 5)
                case.measure(95, 100)
                case.unverified()
