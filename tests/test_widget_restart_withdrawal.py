"""A saved row must remain visible through the last comparison of two progress records."""
from unittest import TestCase
from unittest.mock import Mock

import test_tagged_restart_comparison as comparison
from test_continue_widget_library import FeedSession
from test_widget_tagged_restart import ACCOUNT, STALE, Recording
from resources.lib.trakt_library import Library
from tools.native_origin import ContinueOrigin


class RestartWithdrawalTests(TestCase):
    def setUp(self):
        self.flow = comparison.TaggedRestartComparisonTests()
        self.addCleanup(self.flow.doCleanups)
        self.flow.setUp()
        self.flow.case.calls.clear()

    def withdraw(self, tick):
        flow = self.flow

        def activity():
            if flow.read.call_count == tick:
                flow.case.preferences.save(ACCOUNT, [])
            return flow.remote

        flow.read.side_effect = activity

    def check_spent(self, tick):
        flow = self.flow
        self.assertFalse(flow.replay.land())
        self.assertEqual(flow.decide(), STALE)
        self.assertEqual((flow.read.call_count, flow.checkpoint.call_count), (tick, tick))
        self.assertEqual(flow.path.read_bytes(), flow.saved)
        self.assertEqual(flow.case.calls, [])

    def test_withdrawal_during_comparison_suppresses_private_prompt(self):
        self.withdraw(2)
        self.assertEqual(self.flow.decide(), STALE)
        self.flow.replay.prompt.assert_not_called()
        self.check_spent(2)

    def test_withdrawal_after_consent_cannot_return_an_offset(self):
        self.withdraw(4)
        self.assertEqual(self.flow.decide(), STALE)
        self.flow.replay.prompt.assert_called_once()
        self.check_spent(4)
        self.flow.replay.position.assert_not_called()

    def test_withdrawal_during_landing_cannot_accept_a_matching_measurement(self):
        self.withdraw(6)
        self.assertEqual(self.flow.decide(), ('resume', 40))
        self.check_spent(6)
        self.flow.replay.position.assert_called_once()

    def test_last_library_probe_cannot_transfer_the_resume_to_a_different_profile(self):
        flow = self.flow
        origin = flow.replay.origin
        library = origin._library_guard

        def switch():
            library()
            if flow.read.call_count == 2:
                flow.case.scope = ('synthetic-b', 4)

        origin._library_guard = switch
        self.assertEqual(flow.decide(), STALE)
        flow.replay.prompt.assert_not_called()
        self.check_spent(2)

    def test_continue_feed_disconnected_during_comparison_blocks_prompt_without_reloading(self):
        case = self.flow.case
        feed = FeedSession()
        feed.generation = 4
        library = Library(feed, preferences=case.preferences)
        ref = library.widget_continue_sources()['items'][0]['ref']

        def open_movie():
            return Recording(case, ContinueOrigin(ref, library.widget_continue(ref), 1))

        case.write(open_movie())
        replay = open_movie()
        feed.calls.clear()
        read = Mock()

        def activity():
            if read.call_count == 2:
                feed.disconnect()

        # A second interactive poll could change the independent activity
        # after comparison. Only the original feed guard may run here.
        late = []
        original = replay.origin._guard

        def interactive():
            if read.call_count == 2:
                late.append(True)
            return original()

        replay.origin._guard = interactive
        read.side_effect = activity
        self.assertEqual(replay.decide(read_trakt=read), STALE)
        self.assertEqual(late, [])
        replay.prompt.assert_not_called()
        self.assertEqual(read.call_count, 2)
        self.assertEqual(feed.calls, [])
