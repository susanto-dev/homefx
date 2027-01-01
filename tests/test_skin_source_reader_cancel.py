"""A profile refresh can deliver Back just before a personal movie reader."""
from unittest import TestCase

import test_skin_source_groups as groups
from test_skin_source import MOVIE


class LastReaderProbeTests(TestCase):
    def open(self, tab, origin):
        case = self.case = groups.SourceGroupTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.open(tab)
        self.source = case.video._source
        self.probes = self.elapsed = 0
        self.interrupt = None

        def profile():
            self.probes += 1
            if self.probes == self.interrupt:
                case.cancelled = True
            return case.owner

        def reader(title):
            self.at_read = self.probes
            self.elapsed += 90_000_000
            return case.read(origin)(title)

        case.editor.rows._snapshot()._probe = profile
        self.source._menu._clock = lambda: self.elapsed
        self.options = dict(group_prompt=None, scope=origin, **{origin: reader})
        # Locate the last profile callback without pinning an implementation
        # count. Back from the picker keeps the same panel for the next pass.
        self.assertEqual(case.request(prompt=lambda _: -1, **self.options), ('cancelled', None))
        self.assertEqual(case.reads, [(origin, MOVIE)])
        self.assertEqual(self.source.timing.total_ns, 90_000_000)
        self.interrupt = self.at_read
        self.probes = self.elapsed = 0
        case.reads.clear()

    def test_back_at_final_profile_check_avoids_slow_reader_and_allows_explicit_reopen(self):
        for tab in (None, 402):
            for origin in ('local', 'supplied', 'cloud'):
                with self.subTest(tab=tab, origin=origin):
                    self.open(tab, origin)
                    case = self.case
                    self.assertEqual(case.request(**self.options), ('cancelled', None))
                    self.assertTrue(case.cancelled)
                    self.assertEqual(case.reads, [])
                    self.assertEqual(self.source.timing.total_ns, 0)
                    case.prompt.assert_not_called()
                    self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))
                    self.assertIs(case.tabs.active.panel, case.panel)
                    case.cancelled = False
                    case.check_return(case.request(group_prompt=None, scope='local'))
                    self.assertEqual(case.reads, [('local', MOVIE)])

    def test_last_shutdown_poll_can_withdraw_the_pin_without_reporting_back(self):
        self.open(None, 'supplied')
        case = self.case
        hidden = []

        def cancel():
            if case.cancelled and not hidden:
                case.editor.rows.hide(5)
                hidden.append(5)
            return False

        self.source._cancelled = cancel
        self.assertEqual(case.request(**self.options), ('cancelled', None))
        self.assertEqual(hidden, [5])
        self.assertEqual(case.reads, [])
        case.prompt.assert_not_called()
