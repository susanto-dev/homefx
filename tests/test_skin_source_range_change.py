"""Correct one compact source range on the same guarded recording pass."""
from unittest import TestCase

import test_skin_compact_sources as compact
from test_skin_discovery import HOST
from test_skin_source import MOVIE, local


class ChangeRangeTests(TestCase):
    def setUp(self):
        flow = self.flow = compact.CompactSourcesTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)

    def test_wrong_first_range_to_link_20_skips_reopening_and_all_three_rereads(self):
        flow = self.flow
        flow.case.open()
        self.assertEqual(flow.request(0, None), ('cancelled', None))
        flow.case.check_return(flow.request(3, 9))
        self.assertEqual(flow.calls, ['local', 'supplied', 'cloud'] * 2)
        self.assertEqual((len(flow.views), flow.now), (4, 20_200_000_000))
        flow.case.panel = flow.case.tabs.press('select').panel
        flow.calls.clear()
        flow.views.clear()
        flow.now = 0

        flow.case.check_return(flow.request(0, ('range', 2), 9))
        self.assertEqual(flow.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual((len(flow.views), flow.now), (3, 15_100_000_000))
        root, first, last = flow.views
        self.assertEqual(root.other_ranges, ())
        self.assertEqual(first.other_ranges, root.choices[1:])
        self.assertEqual(last.other_ranges, ())
        self.assertEqual(last.choices[-1], 'Supplied link 20')
        self.assertEqual(flow.source.media_recorded, (flow.links[-1]['fixture'],) * 2)
        for view in flow.views:
            self.assertLessEqual(len(view.choices), 10)
            self.assertEqual(view.notices, ('Could not check RD Cloud',))
            self.assertEqual(view.wait, 'First match in 4 ms · Sources checked in 100 ms')

    def test_search_change_backwards_uses_visible_indices_after_unsupported_entries(self):
        flow = self.flow
        flow.case.open(402)
        flow.links[0] = local(MOVIE, HOST)
        flow.case.check_return(flow.request(1, ('range', 0), 0, scope='supplied'))
        self.assertEqual(flow.calls, ['supplied'])
        self.assertEqual(flow.views[1].other_ranges, ('Supplied link 2 – Supplied link 11',))
        self.assertEqual(flow.views[-1].notices, ('Supplied host links unavailable here (1)',))
        self.assertEqual(flow.source.media_recorded, (flow.links[1]['fixture'],))

    def test_replacement_singleton_requires_confirmation_and_cannot_change_again(self):
        flow = self.flow
        flow.case.open()
        flow.files = flow.files[:11]
        for reply in (None, ('range', 0), ('retry', 0), 'finish', 1, False):
            with self.subTest(reply=reply):
                flow.views.clear()
                self.assertIsNone(flow.request(0, ('range', 0), reply, scope='local')[1])
                self.assertEqual(len(flow.views), 3)
                self.assertEqual(flow.views[-1].choices, ('Local file 11',))
                self.assertEqual(flow.source.recorded, ())
        flow.case.check_return(flow.request(0, ('range', 0), 0, scope='local'))
        self.assertEqual(flow.source.recorded, (flow.files[-1]['fixture'],))

    def test_revoked_grant_or_shutdown_blocks_replacement_before_display(self):
        flow = self.flow
        flow.case.open(402)

        def change():
            flow.links[-1]['authorized'] = False
            return 'range', 0

        self.assertIsNone(flow.request(3, change, 0)[1])
        self.assertEqual(len(flow.views), 2)
        flow.links[-1]['authorized'] = True
        flow.views.clear()

        def cancel():
            flow.case.cancelled = True
            return 'range', 1

        self.assertEqual(flow.request(0, cancel, 0), ('cancelled', None))
        self.assertEqual(len(flow.views), 2)
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), ()))
