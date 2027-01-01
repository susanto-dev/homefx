"""Only fixture reads contribute to wait labels, including after Finish."""
from unittest import TestCase

import test_widget_discovery as discovery


class MenuWaitTests(TestCase):
    def setUp(self):
        self.case = case = discovery.WidgetDiscoveryTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.menus = []

    def choose(self, **options):
        case = self.case

        def show(menu):
            self.menus.append(menu)
            case.now += 8_000_000_000
            return 'finish' if menu.finish else None

        readers = dict(local=case.reader('local', 3_000_000, discovery.FILE),
                       supplied=case.reader('supplied', 7_000_000, discovery.MEDIA),
                       cloud=case.reader('cloud', 90_000_000, 'cloud:one'))
        status = case.discover(compact=True, picker=show, when_ready=lambda _: 0, **dict(readers, **options))
        self.assertEqual(status, 'cancelled')
        case.assert_no_recording()

    def test_wait_excludes_two_dialog_pauses_and_keeps_first_match(self):
        self.choose()
        first, final = self.menus
        self.assertEqual((first.wait, first.pending), ('Sources checked in 3 ms', ('supplied', 'cloud')))
        self.assertEqual((final.wait, final.pending), ('First match in 3 ms · Sources checked in 100 ms', ()))
        self.assertEqual([group for group, _ in self.case.reads], ['local', 'supplied', 'cloud'])

    def test_failed_local_never_appears_as_pending_or_retried(self):
        def failed(title):
            self.case.now += 2_000_000
            raise TimeoutError

        self.choose(local=failed)
        first, final = self.menus
        self.assertEqual((first.unknown, first.pending), (('local', 'cloud'), ('cloud',)))
        self.assertEqual((final.unknown, final.pending), (('local',), ()))
        self.assertEqual(final.wait, 'First match in 9 ms · Sources checked in 99 ms')
        self.assertEqual([group for group, _ in self.case.reads], ['supplied', 'cloud'])
