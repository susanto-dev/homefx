"""Offline first-row measurement includes authorization even for a warm view."""
import tracemalloc
from unittest import TestCase
from unittest.mock import patch

from tools import skin_performance
from tools.skin_view import HomeWindow, home_window


class SkinPerformanceTests(TestCase):
    def test_full_mixed_catalogue_rechecks_access_and_reads_just_one_page(self):
        with patch.object(skin_performance, 'perf_counter_ns', side_effect=[10, 80, 90, 92] * 2):
            result = skin_performance.measure()
        self.assertEqual((result['playlists'], result['titles']), (100, 10000))
        cold, warm = result['cold'], result['warm']
        self.assertEqual((cold['first_row_ns'], warm['first_row_ns']), (70, 2))
        self.assertGreater(cold['header_reads'], warm['header_reads'])
        for sample in (cold, warm):
            self.assertEqual(sample['page_reads'], 1)
            self.assertEqual(sample['headers_returned'], 102 if sample is cold else 2)
            self.assertGreater(sample['profile_probes'], 0)
            self.assertGreater(sample['peak_bytes'], 0)
        self.assertFalse(tracemalloc.is_tracing())

    def test_sparse_layouts_keep_profile_checks_and_limit_returned_headers(self):
        for pins in (3, 100):
            with self.subTest(pins=pins):
                result = skin_performance.measure(pins=pins, visible=3)
                self.assertEqual((result['playlists'], result['titles']), (100, 10000))
                self.assertEqual((result['pins'], result['visible']), (pins, 3))
                for phase, reads, returned, probes in (('cold', 2, pins + 2, 8), ('warm', 1, 2, 6)):
                    sample = result[phase]
                    self.assertEqual((sample['header_reads'], sample['headers_returned']), (reads, returned))
                    self.assertEqual((sample['page_reads'], sample['profile_probes']), (1, probes))

    def test_search_samples_check_membership_and_access_for_sparse_and_dense_pages(self):
        samples = skin_performance.measure_search()
        self.assertEqual({name: row['matches'] for name, row in samples.items()},
                         {'first': 20, 'last': 20, 'single': 1, 'empty': 0})
        for row in samples.values():
            self.assertEqual(row['profile_probes'], 2)
            self.assertGreater(row['peak_bytes'], 0)
        self.assertFalse(tracemalloc.is_tracing())

    def test_missing_results_cannot_be_counted_as_a_fast_search(self):
        with patch.object(skin_performance.PlaylistCatalogue, 'search_titles', return_value=()):
            with self.assertRaisesRegex(ValueError, 'incomplete_search'):
                skin_performance.measure_search()
        self.assertFalse(tracemalloc.is_tracing())

    def test_interrupted_memory_run_cannot_report_a_fast_empty_window(self):
        def window(*args, **kwargs):
            if tracemalloc.is_tracing():
                return HomeWindow('unavailable')
            return home_window(*args, **kwargs)

        with patch.object(skin_performance, 'home_window', side_effect=window):
            with self.assertRaisesRegex(ValueError, 'incomplete_home_window'):
                skin_performance.measure()
        self.assertFalse(tracemalloc.is_tracing())

    def test_existing_profiler_is_left_alone(self):
        with patch.object(tracemalloc, 'is_tracing', return_value=True), patch.object(tracemalloc, 'stop') as stop:
            with self.assertRaisesRegex(RuntimeError, 'existing_memory_trace'):
                skin_performance.measure()
        stop.assert_not_called()
