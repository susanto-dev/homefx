"""R8B completion and one Next decision from a synthetic selected show."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call

import test_trakt_episode_filter as episodes
from test_native_series import row
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import EventResult
from tools.reporting_restart import ReportingRestart
from tools.widget_completion import WidgetCompletion
from tools.widget_next import WidgetNext, WidgetSeries
from tools.widget_source import WidgetSource


FILE = '/homefx-rehearsal/one.mkv'
NEXT = dict(kind='episode', show_trakt_id=22, season=1, episode=4)


def swap_recorder(source):
    session = source._menu._local
    other = type(source._local)()
    other.items = source._local.items.copy()
    session.current._player = session._player = source._local = other
    session.current._playing_file = session._playing_file = other.getPlayingFile


class WidgetCompletionTests(TestCase):
    def setUp(self):
        self.data = episodes.EpisodeFilterTests()
        self.addCleanup(self.data.doCleanups)
        self.data.setUp()
        self.route = self.data.ref, self.data.item, 1, 'aired_unwatched'
        self.origin = EpisodeOrigin(self.route, self.data.library.widget_episodes(*self.route), 0)
        self.source = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-account')
        self.exclusive = Mock(return_value=True)
        self.played = Mock(return_value=True)
        self.unchanged = Mock(return_value=True)
        self.outcome = Mock(return_value='scrobble')
        self.review = self.reviewer()
        self.rows = [row(self.origin.identity, True, 103), row(NEXT, False, 104)]
        self.read = Mock(return_value=WidgetSeries(4, datetime(2026, 12, 29, tzinfo=timezone.utc),
                                                   self.rows, lambda: None))
        self.following = WidgetNext(self.origin, 4, NEXT, 104, self.read)
        self.prompt = Mock(return_value=True)
        self.data.calls.clear()

    def reviewer(self, restart=None):
        return WidgetCompletion(self.source, exclusive=self.exclusive, played_through=self.played,
                                unmodified=self.unchanged, outcome=self.outcome, restart=restart)

    def dispatch(self, direct=False):
        fixture = 'https://media.example/one.mp4' if direct else FILE
        choice = dict(authorized=True, generation=4, fixture=fixture, identity=self.origin.identity)
        self.assertEqual(self.source.discover(self.origin, requested=True, scope='supplied' if direct else 'local',
                         local=lambda _: [choice], supplied=lambda _: [choice], cloud=None,
                         picker=lambda *_: 0), 'accepted')
        self.handle = self.source.media_callbacks if direct else self.source.local_callbacks
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)

    def report(self):
        return self.review.report(self.handle, following=self.following, prompt=self.prompt)

    def finish(self, stop='onPlayBackEnded'):
        self.dispatch()
        self.assertEqual(self.report(), ('recorded', False))
        self.assertEqual(self.handle.sample(80, 100)(), EventResult.ACCEPTED)
        self.assertEqual(self.handle.callback(stop)(), EventResult.ACCEPTED)

    def test_observed_scrobble_offers_next_without_authorizing_any_playback(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        self.prompt.assert_called_once_with(NEXT)
        self.assertEqual(self.read.call_args_list, [call(22), call(22)])
        self.assertEqual(self.report(), ('duplicate', False))
        self.outcome.assert_called_once()
        self.assertEqual(self.source.recorded, (FILE,))
        self.assertIsNone(self.source._menu._local._pending)
        self.assertFalse(self.data.calls)
        self.assertEqual(self.source.take_focus(self.handle, self.route,
                                               self.data.library.widget_episodes(*self.route)), 0)
        self.assertEqual(self.report(), ('stale', False))

    def test_same_position_can_mean_pause_or_uncertain_without_replay(self):
        for reply, status in (('pause', 'resume'), (None, 'pending')):
            self.outcome.return_value = reply
            self.finish()
            self.assertEqual(self.report(), (status, False))
            self.assertEqual(self.report(), ('duplicate', False))
        self.assertEqual(self.outcome.call_count, 2)
        self.read.assert_not_called()
        self.prompt.assert_not_called()

    def test_stop_is_not_end_even_after_watched_response(self):
        self.finish('onPlayBackStopped')
        self.assertEqual(self.report(), ('watched', False))
        self.read.assert_not_called()
        self.prompt.assert_not_called()

    def test_no_recorded_start_or_unverified_played_time_cannot_report(self):
        self.dispatch()
        self.handle.sample(99, 100)()
        self.handle.callback('onPlayBackEnded')()
        self.assertEqual(self.report(), ('ignored', False))
        self.finish()
        self.played.return_value = False
        self.assertEqual(self.report(), ('unverified', False))
        self.outcome.assert_not_called()
        self.read.assert_not_called()

    def test_withdrawal_on_final_owner_probe_prevents_stop_submission(self):
        self.check_withdrawal(self.outcome)
        self.outcome.assert_not_called()
        self.read.assert_not_called()

    def test_withdrawal_on_final_owner_probe_hides_next_prompt(self):
        self.check_withdrawal(self.prompt)
        self.outcome.assert_called_once()
        self.read.assert_called_once_with(22)

    def test_cancellation_in_final_row_check_prevents_report(self):
        self.check_cancel(self.outcome)

    def test_cancellation_in_final_row_check_hides_next(self):
        self.check_cancel(self.prompt)
        self.outcome.assert_called_once()

    def test_generation_switch_in_final_row_check_prevents_report(self):
        self.check_cancel(self.outcome, switch=True)

    def test_generation_switch_in_final_row_check_preserves_report_but_hides_next(self):
        self.check_cancel(self.prompt, switch=True)
        self.outcome.assert_called_once()

    def check_cancel(self, boundary, switch=False):
        self.finish()
        guard = Mock(wraps=self.origin._guard)
        self.origin._guard = guard
        entered = []
        boundary.side_effect = lambda *_: entered.append(guard.call_count) or boundary.return_value
        self.assertEqual(self.report(), ('watched', True))
        boundary.side_effect = None
        self.prompt.reset_mock()
        self.outcome.reset_mock()
        self.finish()
        guard.reset_mock()
        def changed():
            return guard.call_count >= entered[0]

        if switch:
            self.source._current = self.source._menu._current = lambda: 5 if changed() else 4
        else:
            self.source._cancelled = changed
        self.assertFalse(self.report()[1])
        self.assertTrue(changed())
        boundary.assert_not_called()

    def check_withdrawal(self, boundary):
        # Calibrate the last generation probe before the chosen boundary.
        probe = Mock(return_value=4)
        entered = []

        def prepare():
            self.finish()
            self.source._current = probe
            probe.reset_mock()

        prepare()
        boundary.side_effect = lambda *_: entered.append(probe.call_count) or boundary.return_value
        self.assertEqual(self.report(), ('watched', True))
        boundary.side_effect = None
        self.prompt.reset_mock()
        self.read.reset_mock()
        self.outcome.reset_mock()

        def withdraw():
            if probe.call_count == entered[0]:
                self.data.library.select_lists([])
            return 4

        prepare()
        probe.side_effect = withdraw
        result = self.report()
        self.assertFalse(self.origin.valid())
        self.prompt.assert_not_called()
        self.assertEqual(result, ('unverified' if boundary is self.outcome else 'watched', False))
        self.assertEqual(self.report(), ('duplicate', False))
        self.assertFalse(self.data.calls)

    def test_deselection_during_outcome_invalidates_positive_answer(self):
        self.finish()

        def remove(*_):
            self.data.library.select_lists([])
            return 'scrobble'

        self.outcome.side_effect = remove
        self.assertEqual(self.report(), ('unverified', False))
        self.report()
        self.outcome.assert_called_once()
        self.read.assert_not_called()

    def lose_reporter(self, callback, *, on_call=1):
        # The next saved-view poll can restore exclusive reporting, but
        # cannot vouch for an answer received under another reporter.
        original = self.origin._guard

        def restore():
            original()
            self.exclusive.return_value = True

        def lose(*_):
            if callback.call_count == on_call:
                self.exclusive.return_value = False
            return callback.return_value

        self.origin._guard = restore
        callback.side_effect = lose

    def test_restored_reporter_cannot_clear_uncertain_scrobble(self):
        with TemporaryDirectory() as folder:
            restart = ReportingRestart(Path(folder), lambda: ('synthetic-account', 4))
            self.source = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-account')
            self.review = self.reviewer(restart)
            self.finish()
            self.lose_reporter(self.outcome)
            self.assertEqual(self.report(), ('pending', False))
            self.exclusive.return_value = True
            self.assertEqual(restart.recovery(), 'pending')
            self.assertEqual(self.report(), ('duplicate', False))
            self.outcome.assert_called_once()
            self.read.assert_not_called()
            self.prompt.assert_not_called()

    def test_restored_reporter_cannot_approve_next_after_series_or_prompt_loss(self):
        for callback, number, prompts, reads in ((self.read, 1, 0, 1), (self.prompt, 1, 1, 1),
                                                 (self.read, 2, 1, 2)):
            with self.subTest(prompts=prompts, reads=reads):
                self.exclusive.return_value = True
                self.finish()
                self.following = WidgetNext(self.origin, 4, NEXT, 104, self.read)
                self.read.reset_mock(side_effect=True)
                self.prompt.reset_mock(side_effect=True)
                self.lose_reporter(callback, on_call=number)
                self.assertEqual(self.report(), ('watched', False))
                self.assertEqual((self.prompt.call_count, self.read.call_count), (prompts, reads))
                self.assertEqual(self.source.recorded[-1], FILE)

    def test_prompt_reentry_and_manual_correction_cancel_approval(self):
        self.finish()
        nested = []

        def correct(_):
            nested.append(self.report())
            self.unchanged.return_value = False
            return True

        self.prompt.side_effect = correct
        self.assertEqual(self.report(), ('watched', False))
        self.assertEqual(nested, [('busy', False)])
        self.outcome.assert_called_once()
        self.assertIsNone(self.source._menu._local._pending)

    def test_another_view_of_same_episode_cannot_supply_successor(self):
        self.finish()
        another = EpisodeOrigin(self.route, self.data.library.widget_episodes(*self.route), 0)
        self.following = WidgetNext(another, 4, NEXT, 104, self.read)
        self.assertEqual(self.report(), ('watched', False))
        self.read.assert_not_called()

    def test_no_second_reporter_direct_callback_or_late_delivery(self):
        with self.assertRaises(ValueError):
            self.reviewer()
        self.finish()
        old = self.handle
        self.dispatch(direct=True)
        self.assertEqual(self.report(), ('stale', False))
        self.assertEqual(self.review.report(old), ('stale', False))
        self.outcome.assert_not_called()

    def _supersede_submission(self, restart=None):
        self.finish()
        original = self.origin._guard
        pending, nested = [], []

        def guard():
            original()
            # The last origin check follows the two correction checks.
            if self.unchanged.call_count == (4 if restart else 2) and not pending:
                if restart:
                    nested.append(restart.recovery())
                pending.append(self.handle.callback('onPlayBackError'))
                nested.append(self.report())

        self.origin._guard = guard
        self.assertEqual(self.report(), ('unverified', False))
        self.assertEqual(nested, (['pending'] if restart else []) + [('busy', False)])
        self.assertEqual(pending[0](), EventResult.TERMINAL)
        self.assertEqual(self.report(), ('duplicate', False))
        self.outcome.assert_not_called()
        self.read.assert_not_called()
        self.prompt.assert_not_called()

    def test_callback_in_last_origin_probe_blocks_unsent_report(self):
        self._supersede_submission()

    def test_failed_correction_check_after_reservation_releases_unsent_report(self):
        with TemporaryDirectory() as folder:
            restart = ReportingRestart(Path(folder), lambda: ('synthetic-account', 4))
            self.source = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-account')
            self.review = self.reviewer(restart)
            self.finish()
            self.unchanged.side_effect = [True, True, ValueError('synthetic probe failure')]
            self.assertEqual(self.report(), ('unverified', False))
            self.assertEqual(restart.recovery(), 'idle')
            self.outcome.assert_not_called()
            self.prompt.assert_not_called()

    def test_callback_after_reservation_releases_unsent_journal(self):
        with TemporaryDirectory() as folder:
            restart = ReportingRestart(Path(folder), lambda: ('synthetic-account', 4))
            self.source = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-account')
            self.review = self.reviewer(restart)
            self._supersede_submission(restart)
            self.assertEqual(restart.recovery(), 'idle')

    def test_capture_does_not_substitute_for_terminal_delivery(self):
        self.dispatch()
        self.assertEqual(self.report(), ('recorded', False))
        self.handle.sample(80, 100)()
        end = self.handle.callback('onPlayBackEnded')
        self.report()
        self.outcome.assert_not_called()
        end()
        self.assertEqual(self.report(), ('watched', True))

    def test_late_view_probe_can_withdraw_successor_after_either_read(self):
        for stage in (1, 2):
            with self.subTest(stage=stage):
                self.finish()
                self.read.reset_mock()
                self.prompt.reset_mock()
                self.rows[1].update(watched=False, aired_unwatched=True)
                original_guard = self.origin._guard
                self.following = WidgetNext(self.origin, 4, NEXT, 104, self.read)
                read_rows = self.following._after_policy
                projected = []

                def project(show, exclusive):
                    result = read_rows(show, exclusive)
                    projected.append(show)
                    return result

                def replace_progress():
                    original_guard()
                    if len(projected) == stage:
                        self.rows[1].update(watched=True, aired_unwatched=False)

                self.following._after_policy = project
                self.origin._guard = replace_progress
                try:
                    self.assertEqual(self.report(), ('watched', False))
                finally:
                    self.origin._guard = original_guard
                self.assertEqual(self.prompt.call_count, stage - 1)
                self.assertTrue(self.rows[1]['watched'])

    def test_last_view_poll_precedes_exclusivity_check_on_both_series_reads(self):
        self.finish()
        original = self.origin._guard
        polls, checked, reads = [], [], []

        def poll():
            original()
            polls.append(True)

        def exclusive():
            checked.append(len(polls))
            return True

        def read(show):
            reads.append((show, checked[-1] == len(polls)))
            return self.read.return_value

        self.origin._guard = poll
        self.exclusive.side_effect = exclusive
        self.read.side_effect = read
        self.assertEqual(self.report(), ('watched', True))
        self.assertEqual(reads, [(22, True), (22, True)])
