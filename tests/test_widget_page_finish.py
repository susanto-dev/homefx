"""Finish a saved Video pass without backing out of a numbered source page."""
from unittest import TestCase

import test_widget_compact_sources as compact


class PageFinishTests(TestCase):
    def setUp(self):
        flow = self.flow = compact.WidgetCompactSourceTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.case, self.source = flow.case, flow.source

    def groups(self):
        return [name for name, _ in self.case.reads]

    def choose(self, *answers, **changes):
        options = dict(when_ready=lambda _: 0, finish_on_page=True)
        return self.flow.choose(*answers, **dict(options, **changes))

    def test_numbered_page_to_last_link_without_repeating_local_read(self):
        self.assertEqual(self.choose(0, 'finish', 3, 9), 'accepted')
        self.assertEqual([m.finish for m in self.flow.menus], ['Finish checking'] * 2 + [None] * 2)
        self.assertEqual(self.groups(), ['local', 'supplied', 'cloud'])
        self.assertEqual(self.source.timing.total_ns, 100)
        self.assertEqual(self.source.media_recorded, (self.flow.links[-1]['fixture'],))
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.case.calls, [])

    def test_back_then_reopen_to_same_link_repeats_local_read(self):
        self.assertEqual(self.flow.choose(0, None, when_ready=lambda _: 0), 'cancelled')
        self.assertEqual(self.flow.choose(3, 9), 'accepted')
        self.assertEqual(self.groups(), ['local', 'local', 'supplied', 'cloud'])
        self.assertEqual(self.case.now - len(self.flow.menus) * 1000, 103)
        self.assertEqual(self.source.media_recorded, (self.flow.links[-1]['fixture'],))

    def test_corrected_page_can_finish_but_never_confirms_a_source(self):
        self.assertEqual(self.choose(0, ('range', 0), 'finish', 2, None), 'cancelled')
        corrected = self.flow.menus[2]
        self.assertEqual((corrected.other_ranges, corrected.finish), ((), 'Finish checking'))
        self.assertEqual(self.groups(), ['local', 'supplied', 'cloud'])
        self.case.assert_no_recording()

    def test_grant_lost_on_finish_prevents_remaining_reads(self):
        def lost():
            self.flow.files[0]['authorized'] = False
            return 'finish'

        self.assertEqual(self.choose(0, lost), 'cancelled')
        self.assertEqual(self.groups(), ['local'])
        self.case.assert_no_recording()

    def test_invalid_opt_in_or_second_finish_never_reads_again(self):
        for options in (dict(finish_on_page=1), dict(compact=False), dict(when_ready=None)):
            self.assertEqual(self.choose(**options), 'invalid')
        self.assertEqual(self.groups(), [])
        self.assertEqual(self.choose(0, 'finish', 3, 'finish'), 'invalid')
        self.assertEqual(self.groups(), ['local', 'supplied', 'cloud'])
        self.case.assert_no_recording()
