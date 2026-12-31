"""Reuse stable synthetic colors between independently settled strips only."""
import gc
from unittest import TestCase
from unittest.mock import Mock
from weakref import ref

import test_skin_visible_artwork as visible
from tools.skin_artwork import Artwork, SwatchSnapshot


class OverlapTests(TestCase):
    def setUp(self):
        self.case = visible.VisibleArtworkTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.tabs = self.case.tabs
        self.press = self.tabs.press
        self.stable = SwatchSnapshot(self.case.read)

    def deliver(self, view, read, first=0):
        ticket = self.tabs.queue_artwork(view, first=first, count=5)
        return self.tabs.flush_artwork(ticket, read=read, cancelled=self.case.cancelled, featured=True)

    def compare(self, view):
        def slide(reader):
            self.case.probe.reset_mock()
            self.case.cancelled.reset_mock()
            self.case.read.reset_mock()
            strips = [self.deliver(view, reader, first) for first in range(5)]
            self.assertEqual(self.case.cancelled.call_count, 30)
            self.assertEqual(strips[-1].row.featured, ('Night 5', 'Movie', 5))
            return strips, self.case.read.call_count, self.case.probe.call_count

        original, reads, checks = slide(self.case.read)
        stable, reused, guarded = slide(self.stable)
        self.assertEqual(stable, original)
        self.assertEqual((reads, checks, reused, guarded), (25, 120, 9, 88))
        self.assertEqual([c.args[1] for c in self.case.read.call_args_list], [5, 4, 3, 2, 1, 6, 7, 8, 9])

    def test_five_settled_strips_on_home_my_list_and_search(self):
        self.press('down')
        for _ in range(4):
            home = self.press('right')
        self.compare(home)
        for key in ('back', 'right', 'down', 'down', 'select'):
            self.press(key)
        self.compare(self.tabs.active.find_title('Night 5'))
        for key in ('back', 'back', 'back', 'right', 'down'):
            self.press(key)
        self.tabs.active.edit(401, 'Night')
        self.tabs.active.flush()
        for _ in range(4):
            search = self.press('right')
        self.compare(search)

    def test_shrinking_the_viewport_drops_colors_that_left_the_screen(self):
        view = self.press('down')
        original = self.deliver(view, self.stable)
        self.case.read.reset_mock()
        short = self.tabs.artwork(view, first=0, count=1, read=self.stable, cancelled=self.case.cancelled)
        self.assertEqual(short.slots, (1,) + (None,) * 19)
        self.case.read.assert_not_called()
        self.assertEqual(self.deliver(view, self.stable), original)
        self.assertEqual([c.args[1] for c in self.case.read.call_args_list], [2, 3, 4, 5])

    def test_focus_budget_retries_a_miss_and_a_new_snapshot_refreshes_the_same_reader(self):
        self.press('left')
        self.press('down')
        self.assertTrue(self.tabs.set_artwork_limit(1))
        self.press('back')
        self.press('right')
        view = self.press('down')
        self.case.read.side_effect = [OSError(), 1, 2, 3, 4]
        for reader, color in ((self.stable, None), (self.stable, 1), (self.stable, 1),
                              (SwatchSnapshot(self.case.read), 2), (self.case.read, 3), (self.case.read, 4)):
            result = self.deliver(view, reader)
            self.assertEqual(result.slots[:5], (color, None, None, None, None))
        self.assertEqual(self.case.read.call_count, 5)

    def test_cancellation_discards_overlap_and_final_withdrawal_hides_even_reused_labels(self):
        view = self.press('down')
        original = self.deliver(view, self.stable)
        self.case.cancelled.side_effect = [False, True]
        self.assertEqual(self.deliver(view, self.stable), Artwork('cancelled'))
        self.case.cancelled.side_effect = None
        self.assertEqual(self.deliver(view, self.stable), original)
        self.assertEqual(self.case.read.call_count, 10)
        self.case.cancelled.reset_mock()

        def withdraw():
            if self.case.cancelled.call_count == 6:
                self.case.catalogue.revoke(1)
            return False

        self.case.cancelled.side_effect = withdraw
        self.assertEqual(self.deliver(view, self.stable), Artwork('stale'))
        self.assertEqual(self.case.read.call_count, 10)

    def test_new_search_view_cannot_inherit_colors_or_retain_old_reader_and_query(self):
        view = self.case.search()
        read = Mock(return_value=7)
        stable = SwatchSnapshot(read)
        self.deliver(view, stable)
        self.tabs.active.edit(401, 'Night 2')
        current = self.tabs.active.flush()
        self.assertEqual(self.deliver(current, stable).row.featured, ('Night 2', 'Movie', 7))
        self.assertEqual(read.call_count, 10)
        refs = ref(current), ref(stable), ref(read)
        self.tabs.active.edit(401, 'Other')
        del current, stable, read
        gc.collect()
        self.assertTrue(all(reference() is None for reference in refs))
