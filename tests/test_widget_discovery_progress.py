"""Saved Video progress and Back before a potentially slow source group."""
from unittest import TestCase

import test_widget_discovery as discovery
from tools.source_discovery import DiscoveryTiming


class VideoProgressTests(TestCase):
    def setUp(self):
        case = self.case = discovery.WidgetDiscoveryTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.groups = []

    def discover(self, proceed, **options):
        case = self.case

        def update(group):
            self.groups.append(group)
            case.now += 30_000
            return proceed(group)

        return case.discover(before_group=update, search=case.reader('external', 700, 'cloud:extra'),
                             reviewed=True, configured=True, enabled=True, **options)

    def test_back_before_cloud_skips_wait_and_a_new_local_pass_can_restore_focus(self):
        case = self.case
        menu = case.source_menu
        self.assertEqual(self.discover(lambda group: group != 'cloud'), 'cancelled')
        self.assertEqual(self.groups, ['local', 'supplied', 'cloud'])
        self.assertEqual(menu.waits_ns, dict(local=3, supplied=7))
        self.assertEqual(menu.timing, DiscoveryTiming(first_match_ns=3, total_ns=10))
        case.picker.assert_not_called()
        case.assert_no_recording()
        self.assertEqual(self.discover(lambda _: True, scope='local'), 'accepted')
        self.assertEqual(self.groups[3:], ['local'])
        self.assertEqual(menu.timing, DiscoveryTiming(3, 3, 3, 3))
        self.assertEqual(menu.recorded, (discovery.FILE,))
        self.assertEqual(case.calls, [])
        handle = menu.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        case.items.reverse()
        fresh = case.reopen().widget_list(case.ref)
        self.assertEqual(menu.take_focus(handle, case.ref, fresh), 1)
        self.assertIsNone(menu.take_focus(handle, case.ref, fresh))

    def test_saved_view_withdrawn_during_alternatives_prevents_title_disclosure(self):
        case = self.case
        case.picker.return_value = 'search'

        def withdraw(group):
            if group == 'external':
                case.preferences.save('synthetic-a', [])
            return True

        self.assertEqual(self.discover(withdraw), 'cancelled')
        self.assertEqual(self.groups, ['local', 'supplied', 'cloud', 'external'])
        self.assertEqual([group for group, _ in case.reads], self.groups[:-1])
        self.assertEqual(case.source_menu.timing, DiscoveryTiming(3, 100, 100, 100))
        case.picker.assert_called_once()
        case.assert_no_recording()
        self.assertIsNone(case.source_menu.host_ticket)
