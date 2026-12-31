"""Check the integrated recording rehearsal without host timing thresholds."""
from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import patch

from tools import benchmark_skin_journey as benchmark
from tools.skin_video import TabVideo


class SkinJourneyBenchmarkTests(TestCase):
    def test_only_explicit_actions_read_fixtures_and_return_restores_both_pages(self):
        report = benchmark.measure(repetitions=2)
        self.assertEqual((report['playlists'], report['titles'], report['fixture_titles']), (100, 10000, 2000))
        self.assertEqual(report['focus'], dict(page=2, index=8, control=402, local_index=1))
        phases = report['phases']
        self.assertEqual({name: sample['reads'] for name, sample in phases.items()}, {
            'fresh_posters': {'swatches': 30, 'cancel_checks': 36},
            'adjacent_posters': {'swatches': 10, 'cancel_checks': 36},
            'local': {'local_scans': 1},
            'cancel_loading': {},
            'cancel_response': {'fixture_requests': 1},
            'explicit_trakt': {'fixture_requests': 1, 'fixture_scans': 1},
            'navigate': {},
            'details': {},
            'cancel': {'provider_reads': 1},
            'record': {'provider_reads': 1},
            'start': {},
            'stop': {},
            'return': {},
            'back': {},
        })
        for sample in phases.values():
            self.assertGreaterEqual(sample['median_ns'], 0)
        self.assertNotIn('Title', json.dumps(report))
        self.assertNotIn(benchmark._FILE, json.dumps(report))

    def test_lost_card_invalidates_sample(self):
        restore = TabVideo.take_focus

        def lose_card(video, handle):
            result = restore(video, handle)
            return replace(result, card=0) if result is not None else None

        with patch.object(TabVideo, 'take_focus', lose_card):
            with self.assertRaisesRegex(ValueError, 'lost_focus'):
                benchmark.measure(repetitions=1)

    def test_cancellation_cannot_hide_a_recording(self):
        request = TabVideo.request

        def ignore_back(video, panel, **options):
            options['prompt'] = lambda menu: 0
            request(video, panel, **options)
            return 'cancelled', None

        with patch.object(TabVideo, 'request', ignore_back):
            with self.assertRaisesRegex(ValueError, 'failed_cancel'):
                benchmark.measure(repetitions=1)

    def test_invalid_sample_count(self):
        for count in (True, 0, 1.5):
            with self.assertRaisesRegex(ValueError, 'invalid_sample_count'):
                benchmark.measure(repetitions=count)
