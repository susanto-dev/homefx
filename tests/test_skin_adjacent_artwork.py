"""Overlap during real horizontal remote movement over a single settled row."""
import gc
from unittest import TestCase
from weakref import ref

import test_skin_visible_artwork as visible
from tools.skin_artwork import Artwork, SwatchSnapshot
from tools.skin_tabs import SkinTabs


class AdjacentArtworkTests(TestCase):
    def setUp(self):
        case = self.case = visible.VisibleArtworkTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.stable = SwatchSnapshot(case.read)

    def open_row(self, scope, **options):
        self.tabs = SkinTabs(self.case.tabs._editor, **options)
        self.press = self.tabs.press
        if scope == 'home':
            return self.press('down')
        if scope == 'list':
            for key in ('right', 'down', 'down', 'select'):
                self.press(key)
            return self.press('find', query='Night 1')
        for key in ('right', 'right', 'down'):
            self.press(key)
        self.tabs.active.edit(401, 'Night')
        view = self.tabs.active.flush()
        if scope == 'trakt':
            self.press('down')
            view = self.press('select', fixture=self.case.items)
        return view

    def deliver(self, view, first=0, reader=None):
        ticket = self.tabs.queue_artwork(view, first=first, count=5)
        self.assertIsNotNone(ticket)
        return self.tabs.flush_artwork(ticket, read=reader or self.stable, cancelled=self.case.cancelled,
                                       featured=True)

    def walk(self, scope, **options):
        view = self.open_row(scope, **options)
        for callback in (self.case.read, self.case.probe, self.case.cancelled):
            callback.reset_mock()
        strips = [self.deliver(view)]
        for first in range(1, 6):
            strips.append(self.deliver(self.press('right'), first))
        self.assertEqual([strip.row.featured for strip in strips],
                         [(f'Night {i}', 'Movie', i) for i in range(1, 7)])
        self.assertEqual(self.case.cancelled.call_count, 36)
        return strips, self.case.read.call_count, self.case.probe.call_count

    def test_five_remote_steps_with_six_settled_strips_preserve_every_poster(self):
        for scope in ('home', 'local', 'trakt'):
            with self.subTest(scope=scope):
                original, reads, probes = self.walk(scope)
                reused, fewer, checks = self.walk(scope, reuse_adjacent=True)
                self.assertEqual(reused, original)
                self.assertEqual((reads, fewer, probes, checks), (30, 10, 154, 114))
                self.assertEqual([call.args[1] for call in self.case.read.call_args_list], list(range(1, 11)))
                self.case.read.reset_mock()
                self.assertEqual(self.deliver(self.press('left'), 4), original[4])
                self.case.read.assert_called_once_with('movie', 5)

    def test_my_list_and_page_turns_cannot_carry_slot_colors_to_another_page(self):
        for scope in ('list', 'home', 'local'):
            with self.subTest(scope=scope):
                initial = self.open_row(scope, reuse_adjacent=True)
                if scope != 'list':
                    for _ in range(19):
                        initial = self.press('right')
                self.deliver(initial, 0 if scope == 'list' else 15)
                next_page = self.press('right')
                if scope == 'list':
                    self.assertIsNone(next_page.focus)
                    next_page = self.press('find', query='Night 21')
                self.case.read.reset_mock()
                self.assertEqual(self.deliver(next_page).slots, (21, 22, 23))
                self.assertEqual(self.case.read.call_count, 3)

    def test_non_directional_input_and_reader_changes_retire_the_prior_strip(self):
        self.deliver(self.open_row('home', reuse_adjacent=True))
        self.press('select')
        self.deliver(self.press('back'))
        self.deliver(self.press('right'), 1, SwatchSnapshot(self.case.read))
        self.deliver(self.press('right'), 2, self.case.read)
        self.assertEqual(self.case.read.call_count, 20)

    def test_reissued_search_cannot_borrow_a_view_and_old_owners_are_not_retained(self):
        old = self.open_row('local', reuse_adjacent=True)
        reader = SwatchSnapshot(self.case.read)
        self.deliver(old, reader=reader)
        self.tabs.active.edit(401, 'Night')
        self.tabs.active.flush()
        self.deliver(self.press('right'), reader=reader)
        self.assertEqual(self.case.read.call_count, 10)
        refs = ref(old), ref(reader)
        del old, reader
        gc.collect()
        self.assertTrue(all(owner() is None for owner in refs))

    def test_focus_budget_counts_reuse_and_retries_misses_after_a_step(self):
        self.tabs = SkinTabs(self.case.tabs._editor, reuse_adjacent=True)
        self.press = self.tabs.press
        self.press('left')
        self.press('down')
        self.assertTrue(self.tabs.set_artwork_limit(3))
        self.press('back')
        self.press('right')
        self.case.read.side_effect = [1, OSError(), 3, 2, 4]
        start = self.press('down')
        self.assertEqual(self.deliver(start).slots[:5], (1, None, 3, None, None))
        pending = self.tabs.queue_artwork(start, first=0, count=5)
        second = self.press('right')
        self.assertEqual(self.tabs.flush_artwork(pending, read=self.stable, cancelled=self.case.cancelled),
                         Artwork('stale'))
        self.assertEqual(self.deliver(second).slots[:5], (1, 2, 3, None, None))
        self.assertEqual(self.deliver(self.press('right')).slots[:5], (None, 2, 3, 4, None))
        self.assertEqual([call.args[1] for call in self.case.read.call_args_list], [1, 2, 3, 2, 4])

    def test_even_fully_reused_strips_check_cancellation_and_final_withdrawal(self):
        self.deliver(self.open_row('home', reuse_adjacent=True))
        self.case.cancelled.side_effect = [False, True]
        view = self.press('right')
        self.assertEqual(self.deliver(view), Artwork('cancelled'))
        self.case.cancelled.side_effect = None
        self.deliver(view)
        self.assertEqual(self.case.read.call_count, 10)
        self.case.cancelled.reset_mock()

        def withdraw():
            if self.case.cancelled.call_count == 6:
                self.case.catalogue.revoke(1)
            return False

        self.case.cancelled.side_effect = withdraw
        self.assertEqual(self.deliver(self.press('right')), Artwork('stale'))
        self.assertEqual(self.case.read.call_count, 10)
