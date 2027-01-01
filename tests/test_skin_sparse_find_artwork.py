"""Check stable poster reuse between nonconsecutive matches on one page."""
from unittest import TestCase

import test_skin_adjacent_artwork as adjacent
from tools.skin_artwork import Artwork


class SparseFindArtworkTests(TestCase):
    def walk(self, scope, reuse):
        case = self.case = adjacent.AdjacentArtworkTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.open_row(scope, reuse_adjacent=reuse)
        view = case.press('find', query='1')
        fixture = case.case
        for callback in (fixture.read, fixture.cancelled, fixture.probe):
            callback.reset_mock()

        def render(current):
            return case.tabs.artwork(current, first=0, count=12, read=case.stable,
                                     cancelled=fixture.cancelled, featured=True)

        strips = [render(view)]
        for key in ('find_next', 'find_previous'):
            strips.append(render(case.press(key)))
        self.assertEqual([strip.row.focus for strip in strips], [0, 9, 0])
        self.assertEqual(fixture.cancelled.call_count, 39)
        return strips, fixture.read.call_count, fixture.probe.call_count

    def test_skip_eight_unmatched_titles_then_reverse_without_repainting_the_strip(self):
        for scope in ('home', 'list', 'local', 'trakt'):
            with self.subTest(scope=scope):
                before, reads, probes = self.walk(scope, False)
                after, fewer, checks = self.walk(scope, True)
                self.assertEqual(before, after)
                self.assertEqual((reads, fewer, probes - checks), (36, 12, 48))

    def test_cancel_during_sparse_jump_discards_reusable_slots(self):
        self.walk('local', True)
        case = self.case
        case.case.cancelled.side_effect = [False, True]
        view = case.press('find_next')
        self.assertEqual(case.deliver(view, 7), Artwork('cancelled'))
        case.case.cancelled.side_effect = None
        case.case.read.reset_mock()
        self.assertEqual(case.deliver(view, 7).row.featured, ('Night 10', 'Movie', 10))
        self.assertEqual(case.case.read.call_count, 5)

    def test_offset_viewport_reads_only_new_slots_and_rechecks_withdrawal(self):
        self.walk('list', True)
        case = self.case
        case.case.read.reset_mock()
        view = case.press('find_next')
        self.assertEqual(case.deliver(view, 9).slots[9:14], (10, 11, 12, 13, 14))
        self.assertEqual([c.args[1] for c in case.case.read.call_args_list], [13, 14])
        case.case.cancelled.reset_mock()

        def withdraw():
            if case.case.cancelled.call_count == 6:
                case.case.catalogue.revoke(1)
            return False

        case.case.cancelled.side_effect = withdraw
        self.assertEqual(case.deliver(case.press('find_previous')), Artwork('stale'))
