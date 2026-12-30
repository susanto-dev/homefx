"""Check tagged startup boundaries and work counts without host speed thresholds."""
from unittest import TestCase
from unittest.mock import patch

from tools.benchmark_tagged_startup import _sample, measure


class TaggedStartupTests(TestCase):
    def test_local_choice_reaches_one_tagged_timer_pair_or_stops_at_the_failed_stage(self):
        report = measure()
        for name, ms, choices, unavailable, status in (
                ('single', 4, 1, (), 'accepted'),
                ('local', 4, 20, (), 'accepted'),
                ('combined', 100, 60, (), 'accepted'),
                ('cloud_timeout', 510, 40, ('cloud',), 'accepted'),
                ('local_timeout', 500, 0, ('local',), 'cancelled'),
                ('back', 100, 60, (), 'cancelled'),
                ('revoked', 100, 60, (), 'cancelled'),
                ('timer_failure', 100, 60, (), 'timer_failure')):
            with self.subTest(case=name):
                sample = report[name]
                scoped = name in ('single', 'local', 'local_timeout')
                self.assertEqual(sample['reads'], ['local'] if scoped else ['local', 'supplied', 'cloud'])
                self.assertEqual(sample['external_reads'], 0)
                self.assertEqual(sample['reader_wait_ns'], ms * 1_000_000)
                self.assertEqual(sample['viewer_wait_ns'], 30_000_000_000)
                self.assertEqual((sample['choices'], sample['unavailable']), (choices, unavailable))
                self.assertEqual(sample['status'], status)
                self.assertEqual(sample['records'], int(status != 'cancelled'))
                expected = {'cancelled': [], 'accepted': ['position', 'duration'], 'timer_failure': ['position']}
                self.assertEqual(sample['timers'], expected[status])
                wall = sample['median_wall_ns']
                self.assertGreaterEqual(wall['total'], wall['to_picker'])
                self.assertEqual(wall['choice_to_record'] is None, status == 'cancelled')
                self.assertEqual(wall['record_to_av'] is None, status == 'cancelled')
                self.assertEqual(wall['av_to_sample'] is None, status != 'accepted')

    def test_picker_body_excluded_from_processing_and_record_entry_precedes_choose_return(self):
        for viewer in (0, 30_000_000_000):
            with self.subTest(viewer=viewer):
                # Host clock: start, picker entry and exit, record, choose return, AV and sample.
                ticks = [100, 150, 1150, 1180, 1190, 1210, 1230]
                with patch('tools.benchmark_tagged_startup.perf_counter_ns', side_effect=ticks):
                    result = _sample(viewer_ns=viewer)
                self.assertEqual(result['reader_wait_ns'], 100_000_000)
                self.assertEqual(result['viewer_wait_ns'], viewer)
                self.assertEqual(result['wall_ns'], dict(to_picker=50, choice_to_record=30,
                                                         record_to_av=30, av_to_sample=20, total=130))
