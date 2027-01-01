"""Repeated keys on a settled row retain only successful stable slots."""
from unittest import TestCase

import test_skin_adjacent_artwork as adjacent

from tools.skin_artwork import Artwork, SwatchSnapshot


class EdgeArtworkTests(TestCase):
    def open(self, scope, reuse=True):
        flow = adjacent.AdjacentArtworkTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        return flow, flow.open_row(scope, reuse_adjacent=reuse)

    def test_both_edges_match_fresh_delivery_on_home_and_search(self):
        for scope in ('home', 'local', 'trakt'):
            for direction, reads, probes, checks in (('left', 5, 184, 66), ('right', 3, 136, 44)):
                with self.subTest(scope=scope, direction=direction):
                    for reuse in (False, True):
                        flow, view = self.open(scope, reuse)
                        if direction == 'right':
                            for _ in range(22):
                                view = flow.press('right')
                        case = flow.case
                        for callback in case.read, case.probe, case.cancelled:
                            callback.reset_mock()
                        strip = flow.deliver(view)
                        for _ in range(10):
                            self.assertEqual(flow.deliver(flow.press(direction)), strip)
                        self.assertEqual(case.read.call_count, reads if reuse else 11 * reads)
                        self.assertEqual(case.cancelled.call_count, checks)
                        self.assertEqual(case.probe.call_count, probes if reuse else probes + 20 * reads)

    def test_retry_miss_but_never_mix_palettes_or_consume_old_ticket(self):
        flow, view = self.open('local')
        flow.case.read.side_effect = [1, OSError(), 3, 4, 5, 2]
        self.assertIsNone(flow.deliver(view).slots[1])
        ticket = flow.tabs.queue_artwork(view, first=0, count=5)
        current = flow.press('left')
        self.assertEqual(flow.tabs.flush_artwork(ticket, read=flow.stable, cancelled=self.fail), Artwork('stale'))
        self.assertEqual(flow.deliver(current).slots[:5], (1, 2, 3, 4, 5))
        self.assertEqual(flow.case.read.call_count, 6)
        other = SwatchSnapshot(lambda kind, key: 99)
        self.assertEqual(flow.deliver(flow.press('left'), reader=other).slots[:5], (99,) * 5)

    def test_cancellation_and_final_withdrawal_discard_the_retained_strip(self):
        flow, view = self.open('home')
        flow.deliver(view)
        flow.case.cancelled.side_effect = [False, True]
        self.assertEqual(flow.deliver(flow.press('left')), Artwork('cancelled'))
        flow.case.cancelled.side_effect = None
        flow.deliver(flow.press('left'))
        self.assertEqual(flow.case.read.call_count, 10)
        flow.case.cancelled.reset_mock()

        def withdraw():
            if flow.case.cancelled.call_count == 6:
                flow.case.catalogue.revoke(1)
            return False

        flow.case.cancelled.side_effect = withdraw
        self.assertEqual(flow.deliver(flow.press('left')), Artwork('stale'))
        self.assertEqual(flow.case.read.call_count, 10)
