"""Only actual focus changes within a guarded page can retain title-picker colors."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_adjacent_artwork as adjacent
from tools.skin_artwork import Artwork


class RefocusArtworkTests(TestCase):
    def open(self, scope, reuse=True):
        case = adjacent.AdjacentArtworkTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        view = case.open_row(scope, reuse_adjacent=reuse)
        case.case.probe.reset_mock()
        return case, case.deliver(view)

    def walk(self, scope, reuse, *, titles=False):
        case, start = self.open(scope, reuse)
        results = [start]
        for number in (5, 2, 4, 1):
            if titles:
                view = case.press('title', prompt=Mock(side_effect=[0, number - 1]))
            else:
                view = case.press('find', query=f'Night {number}')
            results.append(case.deliver(view))
        self.assertEqual([item.row.focus for item in results], [0, 4, 1, 3, 0])
        self.assertEqual(case.case.cancelled.call_count, 30)
        return results, case.case.read.call_count, case.case.probe.call_count

    def test_four_new_find_queries_and_list_title_picks_keep_the_same_strip(self):
        for scope, titles in (('home', False), ('list', False), ('list', True), ('local', False), ('trakt', False)):
            with self.subTest(scope=scope, titles=titles):
                fresh, reads, probes = self.walk(scope, False, titles=titles)
                reused, fewer, checks = self.walk(scope, True, titles=titles)
                self.assertEqual(reused, fresh)
                self.assertEqual((reads, fewer, probes - checks), (25, 5, 40))

    def test_cancelled_list_title_dialog_and_find_miss_retire_the_strip(self):
        case, start = self.open('list')
        self.assertEqual(case.deliver(case.press('title', prompt=lambda *_: -1)), start)
        self.assertEqual(case.case.read.call_count, 10)
        self.assertFalse(case.press('find', query='absent').matched)
        self.assertEqual(case.deliver(case.press('find', query='Night 1')), start)
        self.assertEqual(case.case.read.call_count, 15)

    def test_overlap_stops_at_page_change_and_returns_with_fresh_colors(self):
        for scope in ('home', 'list', 'local', 'trakt'):
            with self.subTest(scope=scope):
                case, start = self.open(scope)
                self.assertEqual(case.deliver(case.press('find', query='Night 21')).slots, (21, 22, 23))
                self.assertEqual(case.deliver(case.press('find', query='Night 1')), start)
                self.assertEqual(case.case.read.call_count, 13)

    def test_withdrawal_on_last_cancellation_probe_discards_every_slot(self):
        for scope in ('home', 'list'):
            with self.subTest(scope=scope):
                case, _ = self.open(scope)
                view = case.press('find', query='Night 5')
                fixture = case.case
                fixture.cancelled.reset_mock()

                def revoke():
                    if fixture.cancelled.call_count == 6:
                        fixture.catalogue.revoke(1)
                    return False

                fixture.cancelled.side_effect = revoke
                self.assertEqual(case.deliver(view), Artwork('stale'))
                self.assertEqual(fixture.read.call_count, 5)
                self.assertIsNone(case.tabs._swatches)
