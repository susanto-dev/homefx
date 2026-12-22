"""Shared Trakt refreshes and cooldowns exercised by actual Development Video widget reads."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import benchmark_widget_load as load


class WidgetLoadTests(unittest.TestCase):
    def test_held_settings_reads_late_shorter_429_and_full_recovery(self):
        report = load.measure()
        baseline = {
            'personal': dict(success=True, tiles=101, gets=5, item_reads=2, history_reads=0),
            'catalogue': dict(success=True, tiles=161, gets=7, item_reads=4, history_reads=0),
            'movies': dict(success=True, tiles=160, gets=9, item_reads=4, history_reads=2),
        }
        blocked = dict(success=False, tiles=0, gets=0, item_reads=0, history_reads=0)
        self.assertEqual(report, {
            'serial': baseline,
            'concurrent': baseline,
            'limited': {
                'personal': dict(blocked, gets=1),
                'catalogue': dict(blocked, gets=7, item_reads=4),
                'movies': dict(blocked, gets=1),
            },
            'during_cooldown': dict.fromkeys(baseline, blocked),
            'recovered': baseline,
            'expired': {
                'refresh_posts': 1,
                'rows': {'catalogue': baseline['catalogue'], 'movies': blocked, 'personal': blocked},
                'reopened': baseline,
            },
        })

    def test_replacement_during_refresh_rejects_delayed_reply_and_all_old_targets(self):
        with tempfile.TemporaryDirectory() as root, \
                patch('socket.create_connection', side_effect=AssertionError) as network, \
                patch('socket.getaddrinfo', side_effect=AssertionError) as dns:
            sample = load._Workload()
            sample.prepare(Path(root))
            old = sample.targets.copy()
            result = sample.expired_burst(replace=True)
            self.assertEqual(result['refresh_posts'], 1)
            for name in load.ROWS:
                self.assertEqual(result['rows'][name],
                                 dict(success=False, tiles=0, gets=0, item_reads=0, history_reads=0))
                self.assertNotEqual(old[name], sample.targets[name])
                self.assertTrue(result['reopened'][name]['success'])
            self.assertEqual(sum(row['tiles'] for row in result['reopened'].values()), 422)
            network.assert_not_called()
            dns.assert_not_called()

    def test_malformed_retry_after_uses_fallback_only_in_the_affected_profile(self):
        with tempfile.TemporaryDirectory() as root, \
                patch('socket.create_connection', side_effect=AssertionError) as network, \
                patch('socket.getaddrinfo', side_effect=AssertionError) as dns:
            first, other = load._Workload(), load._Workload()
            first.prepare(Path(root) / 'first')
            other.prepare(Path(root) / 'second')
            limited = first.refresh('catalogue', 0, throttle=(load.LIKED[-1], 'invalid'))
            self.assertFalse(limited['success'])
            self.assertEqual(limited['gets'], 7)
            self.assertEqual(first.refresh('movies', 1, blocked=True)['gets'], 0)
            self.assertEqual(other.refresh('movies', 1)['history_reads'], 2)
            self.assertEqual(first.refresh('personal', 59, blocked=True)['gets'], 0)
            self.assertEqual(first.refresh('personal', 60)['tiles'], 101)
            [database] = (first.root / 'profile').rglob('requests.sqlite3')
            data = database.read_bytes()
            for private in (b'synthetic', b'Authorization', b'/users/', b'plugin://', b'Paged'):
                self.assertNotIn(private, data)
            network.assert_not_called()
            dns.assert_not_called()

    def test_benchmark_rejects_silent_submission_failure_as_a_successful_refresh(self):
        with tempfile.TemporaryDirectory() as root:
            sample = load._Workload()
            sample.prepare(Path(root))
            with patch.object(load.dev.VideoScreen, 'addDirectoryItems', return_value=False):
                with self.assertRaises(AssertionError):
                    sample.refresh('catalogue', 0)
