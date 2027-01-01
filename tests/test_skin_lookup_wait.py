"""Time one explicit synthetic lookup without timing user callbacks or rebuilding cards."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_search_loading as loading


class LookupWaitTests(TestCase):
    def setUp(self):
        self.flow = flow = loading.SearchLoadingTests()
        flow.setUp()
        self.remote = flow.remote
        self.now = 0
        clock = patch('tools.skin_search_remote.monotonic_ns', side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        flow.loading.side_effect = lambda: self.advance(500)
        flow.cancelled.side_effect = lambda: self.advance(100) or False
        flow.read.side_effect = lambda *_: self.advance(37) or flow.response

    def advance(self, ms):
        self.now += ms * 1_000_000

    def test_one_read_and_two_presentations_despite_five_callbacks(self):
        self.assertIsNone(self.remote.lookup_wait_ns)
        self.flow.probe.reset_mock()
        with patch.object(self.remote, '_show', wraps=self.remote._show) as show:
            self.assertEqual(self.flow.search().source, 'trakt')
            self.assertEqual(show.call_count, 2)
        self.assertEqual(self.flow.probe.call_count, 14)
        self.assertEqual(self.now, 837_000_000)
        self.assertEqual(self.remote.lookup_wait_ns, 37_000_000)
        self.assertEqual(self.remote.press('back'), self.flow.action)
        self.flow.read.assert_called_once()
        self.assertTrue(self.remote.edit(402, 'Fresh'))
        self.assertIsNone(self.remote.lookup_wait_ns)

    def test_failed_reader_is_timed_and_cancelling_retry_clears_wait(self):
        def failed(*_):
            self.advance(42)
            raise TimeoutError

        self.flow.read.side_effect = failed
        self.assertEqual(self.flow.search().state, 'unavailable')
        self.assertEqual(self.remote.lookup_wait_ns, 42_000_000)
        self.flow.cancelled.side_effect = [False, True]
        self.assertEqual(self.flow.search().state, 'cancelled')
        self.assertIsNone(self.remote.lookup_wait_ns)
        self.flow.read.assert_called_once()
        self.assertEqual(self.remote.press('up'), self.flow.card)

    def test_late_cancellation_discards_response_and_loss_clears_duration(self):
        self.flow.cancelled.side_effect = [False, False, True]
        self.assertEqual(self.flow.search().state, 'cancelled')
        self.assertEqual(self.remote.lookup_wait_ns, 37_000_000)
        self.flow.cancelled.side_effect = [False, False, False]
        self.flow.read.side_effect = lambda *_: self.flow.catalogue.revoke(5)
        self.assertEqual(self.flow.search().state, 'selection_lost')
        self.assertIsNone(self.remote.lookup_wait_ns)
