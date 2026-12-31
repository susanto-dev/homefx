"""Back before an external fixture read, including after manual alternatives."""
from unittest import TestCase

import test_source_discovery as discovery
from tools.source_discovery import DiscoveryTiming


class ExternalProgressTests(TestCase):
    def setUp(self):
        self.case = discovery.DiscoveryTests()
        self.case.setUp()
        self.groups = []
        self.local = []

    def choose(self, on_external, *, manual=False):
        case = self.case

        def update(group):
            self.groups.append(group)
            case.now += 30_000  # Time spent at each progress prompt.
            return on_external() if group == 'external' else True

        if manual:
            self.local.append(discovery.row())
        case.picker.side_effect = ['search', -1] if manual else [-1]
        return case.choose(local=case.reader('local', 3, self.local), before_group=update)

    def assert_skipped(self, *, manual=False):
        case = self.case
        self.assertEqual(self.groups, ['local', 'supplied', 'cloud', 'external'])
        self.assertEqual(case.calls, self.groups[:-1])
        self.assertEqual(case.picker.call_count, int(manual))
        self.assertEqual(case.menu.waits_ns, dict(local=3, supplied=5, cloud=100))
        self.assertEqual(case.menu.timing, DiscoveryTiming(3, 108, 108, 108) if manual else DiscoveryTiming(total_ns=108))
        case.player.play.assert_not_called()

    def test_back_after_confirmed_absence_skips_automatic_wait(self):
        self.assertEqual(self.choose(lambda: False), 'cancelled')
        self.assert_skipped()

    def test_back_after_requesting_alternatives_never_reopens_picker(self):
        self.assertEqual(self.choose(lambda: False, manual=True), 'cancelled')
        self.assert_skipped(manual=True)

    def test_continue_measures_only_readers_and_asks_once(self):
        self.assertEqual(self.choose(lambda: True, manual=True), 'cancelled')
        self.assertEqual(self.groups, ['local', 'supplied', 'cloud', 'external'])
        self.assertEqual(self.case.calls, self.groups)
        self.assertEqual(self.case.menu.timing, DiscoveryTiming(3, 108, 108, 808, manual_calls=1))
        self.assertEqual(self.case.picker.call_count, 2)

    def test_personal_match_has_no_external_prompt_without_manual_request(self):
        self.local.append(discovery.row())
        self.assertEqual(self.choose(lambda: False), 'cancelled')
        self.assertEqual(self.groups, ['local', 'supplied', 'cloud'])
        self.assertEqual(self.case.calls, self.groups)

    def test_personal_refresh_during_external_prompt_vetoes_automatic_search(self):
        def refresh():
            self.local.append(discovery.row())
            return True

        self.assertEqual(self.choose(refresh), 'state_unavailable')
        self.assert_skipped()

    def test_profile_switch_during_manual_progress_cannot_disclose_title(self):
        def switch():
            self.case.owner = 8
            return True

        self.assertEqual(self.choose(switch, manual=True), 'session_changed')
        self.assert_skipped(manual=True)
