"""Reuse the stable palette only while Find stays on the same guarded page."""
from unittest import TestCase

import test_skin_adjacent_artwork as adjacent
from tools.skin_artwork import Artwork


class FindArtworkTests(TestCase):
    def walk(self, scope, reuse):
        case = self.case = adjacent.AdjacentArtworkTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.open_row(scope, reuse_adjacent=reuse)
        view = case.press('find', query='Night')
        fixture = case.case
        for probe in (fixture.read, fixture.cancelled, fixture.probe):
            probe.reset_mock()
        results = [case.deliver(view)]
        for key in ['find_next'] * 4 + ['find_previous'] * 4:
            results.append(case.deliver(case.press(key)))
        self.assertEqual([result.row.focus for result in results], [0, 1, 2, 3, 4, 3, 2, 1, 0])
        self.assertEqual(fixture.cancelled.call_count, 54)
        return results, fixture.read.call_count, fixture.probe.call_count

    def test_forward_and_reverse_preserve_focus_captions_and_cancellation(self):
        for scope in ('local', 'trakt', 'list', 'home'):
            with self.subTest(scope=scope):
                original, reads, probes = self.walk(scope, False)
                reused, fewer, checks = self.walk(scope, True)
                self.assertEqual(reused, original)
                self.assertEqual((reads, fewer, probes - checks), (45, 5, 80))

    def test_preview_crossing_and_wrap_need_fresh_slots(self):
        self.walk('list', True)
        case = self.case
        wrapped = case.press('find_previous')
        self.assertEqual(case.deliver(wrapped).slots, (21, 22, 23))
        self.assertEqual(case.deliver(case.press('find_next')).slots[:5], (1, 2, 3, 4, 5))
        self.assertEqual(case.case.read.call_count, 13)

    def test_cancelled_reuse_retires_colors_and_withdrawal_clears_focus(self):
        self.walk('list', True)
        case = self.case
        case.case.cancelled.side_effect = [False, True]
        view = case.press('find_next')
        self.assertEqual(case.deliver(view), Artwork('cancelled'))
        case.case.cancelled.side_effect = None
        self.assertEqual(case.deliver(view).state, 'ready')
        self.assertEqual(case.case.read.call_count, 10)
        case.case.catalogue.revoke(1)
        self.assertEqual(case.press('find_next').state, 'selection_lost')
