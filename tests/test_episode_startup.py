"""Saved episode directories must reopen with current progress or fail closed."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tracemalloc
from unittest import TestCase
from unittest.mock import patch

from tools import benchmark_episode_startup as startup


class EpisodeStartupTests(TestCase):
    def test_reopens_measure_both_directories_and_recheck_private_membership(self):
        with patch.object(startup, 'perf_counter_ns', side_effect=[10, 30, 35, 50] * 4):
            sample = startup.measure()
        self.assertEqual(sample['disconnected_gets'], 0)
        self.assertFalse(sample['live_network'] or sample['tv_measurement'])
        for phase in ('first_open', 'reopen'):
            for name, count, gets, elapsed in (('seasons', 2, 10, 20), ('episodes', 24, 8, 15)):
                result = sample[phase][name]
                self.assertEqual((result['rows'], result['gets']), (count, gets))
                self.assertEqual((result['membership_gets'], result['history_gets']), (5, 2))
                self.assertEqual(result['directory_ns'], elapsed)
                self.assertGreater(result['peak_bytes'], 0)
        self.assertNotRegex(str(sample), r'plugin://|trakt-list|synthetic|ref=|/users/')

    def test_stale_episode_progress_cannot_count_as_a_fast_reopen(self):
        service = startup._Series
        respond = service.respond

        def stale(self, host, method, path, body, headers):
            status, data = respond(self, host, method, path, body, headers)
            paths = [request[2] for request in self.requests]
            if path == startup._PROGRESS and self.watched == 2 and startup._INDEX not in paths:
                data['seasons'][1]['episodes'][1]['completed'] = False
            return status, data

        with TemporaryDirectory() as root, patch.object(service, 'respond', stale):
            with self.assertRaises(AssertionError):
                startup._journey(Path(root), True)
        self.assertFalse(tracemalloc.is_tracing())

    def test_timing_rejects_saved_folders_that_attempt_reads_after_disconnect(self):
        workload = startup.load._Workload
        invoke = workload.open
        disconnected = False

        def unexpected_read(self, service, target):
            nonlocal disconnected
            result = invoke(self, service, target)
            if disconnected:
                service.requests.append(('api.trakt.tv', 'GET', startup.load.SETTINGS, None))
            if target == '?action=disconnect':
                disconnected = True
            return result

        with TemporaryDirectory() as root, patch.object(workload, 'open', unexpected_read):
            with self.assertRaises(AssertionError):
                startup._journey(Path(root), False)
        self.assertTrue(disconnected)
