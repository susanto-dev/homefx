"""Single-owner simulated completion from a saved card, before returning focus."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote_saved as saved
from test_local_restart import ACCOUNT, CUT, FILE, NOW
from test_native_series import row
from test_skin_source import SECOND, local
from tools.native_playback import EventResult
from tools.reporting_restart import ReportingRestart
from tools.skin_tabs import SkinTabs


END = NOW + timedelta(hours=2)
SECOND_NS = 10**9


class SkinCompletionTests(TestCase):
    def open(self, *, series=False, search=False, start=True, duplicate=False):
        flow = saved.SavedHomeRemoteTests()
        self.addCleanup(flow.doCleanups)
        case = self.case = flow.open(series=series)
        self.tabs, self.video = flow.tabs, flow.tabs.video
        self.options = flow.options
        self.reporting = ReportingRestart(case.video.path, lambda: case.scope)
        self.outcome = Mock(return_value='scrobble')
        self.exclusive = Mock(return_value=True)
        self.unmodified = Mock(return_value=True)
        self.binding = dict(restart=case.restart, reporting=self.reporting, exclusive=self.exclusive,
                            unmodified=self.unmodified, outcome=self.outcome)
        self.review = self.video.bind_completion(**self.binding)
        if duplicate:
            with self.assertRaisesRegex(ValueError, 'reporter_already_bound'):
                self.video.bind_completion(**self.binding)
        if search:
            for key in ('right', 'right', 'down'):
                self.tabs.press(key)
            self.tabs.active.edit(403 if series else 402, 'Series' if series else 'movie')
            self.card = self.tabs.active.flush()
        else:
            self.card = self.tabs.press('down')
            if series:
                self.card = self.tabs.press('right')
        remote = self.tabs.active
        panel = self.tabs.press('select').panel
        if series:
            self.assertTrue(remote.choose_episode(panel, case.series, lambda _: 1))
        self.pin = Mock(return_value=0)
        if search:
            saved_view = remote.saved_details(remote.panel, case.home, case.restart,
                                               pin_prompt=self.pin, **self.options)
            self.assertEqual(saved_view.state, 'details')
        self.position = Mock(return_value=0)
        self.duration = Mock(return_value=7200)
        self.before = case.restart._path.read_bytes()
        status, self.handle = self.video.request(remote.panel, requested=True, scope='local',
                                                 local=lambda _: [case.grant], prompt=lambda _: 0,
                                                 position=self.position, duration=self.duration)
        self.assertEqual(status, 'accepted')
        self.event('onAVStarted')
        if start:
            self.assertTrue(self.review.start(self.handle, at_ns=0, **self.options))
            self.assertTrue(self.measure(0))

    def event(self, name):
        self.assertEqual(self.handle.callback(name)(), EventResult.ACCEPTED)

    def measure(self, seconds, elapsed=None):
        self.position.return_value = seconds
        return self.review.sample(self.handle, (elapsed if elapsed is not None else seconds) * SECOND_NS)

    def finish(self):
        return self.review.finish(self.handle, at=END)

    def save_stop(self):
        options = dict(self.options, restart=self.case.restart, at=END + timedelta(seconds=1))
        del options['duration'], options['as_of']
        return self.video.save_stop(self.handle, **options)

    def unchanged(self):
        self.assertEqual(self.case.restart._path.read_bytes(), self.before)

    def test_saved_search_episode_reopens_in_home_and_next_requires_two_separate_choices(self):
        self.open(series=True, search=True)
        self.assertTrue(self.measure(7000))
        self.event('onPlayBackEnded')
        self.assertEqual(self.finish(), ('watched', True))
        self.assertEqual(self.finish(), ('stale', False))
        self.pin.assert_called_once()
        self.outcome.assert_called_once()
        self.assertEqual(self.video.take_focus(self.handle), self.card)
        self.assertIsNone(self.video.take_focus(self.handle))
        case = self.case
        restart = case.video.reopen_checkpoint()
        retired = restart.read(*case.scope, case.origin.identity, FILE, CUT, episode_id=22, include_completion=True)
        self.assertTrue(retired.completed)
        self.assertIsNone(retired.position)
        self.assertEqual(retired.at, END)
        tabs = SkinTabs(case.open_home(), cancelled=lambda: False)
        tabs.press('down')
        card = tabs.press('right')
        successor = dict(case.origin.identity, season=2, episode=1)
        series = [dict(item, watched=True, aired_unwatched=False) for item in case.snapshot.series]
        series.append(row(successor, False, 40))
        current = replace(case.snapshot, series=series, as_of=END)
        panel = tabs.press('select').panel
        self.assertTrue(tabs.active.choose_episode(panel, lambda: current, lambda _: 1))
        confirm = Mock(return_value=True)
        self.assertTrue(tabs.video.saved_next(tabs.active.panel, requested=True, restart=restart,
                                              reporting=self.reporting, successor=successor,
                                              series=lambda: current, confirm=confirm,
                                              **dict(self.options, as_of=END)))
        self.assertEqual(confirm.call_args.args[0].progress, 'Next · S2E1')
        self.assertEqual(tabs.video._source.recorded, ())
        read = Mock(return_value=[local(successor, SECOND)])
        status, handle = tabs.video.request(tabs.active.panel, requested=True, scope='local',
                                             local=read, prompt=lambda _: 0)
        self.assertEqual(status, 'accepted')
        read.assert_called_once_with(successor)
        self.assertEqual(tabs.video._source.recorded, (SECOND,))
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(tabs.video.take_focus(handle), card)

    def test_pause_time_is_excluded_and_only_the_fabricated_reply_decides_completion(self):
        for action, expected in (('pause', ('resume', False)), ('scrobble', ('watched', True))):
            with self.subTest(action=action):
                self.open()
                self.outcome.return_value = action
                self.assertTrue(self.measure(3000))
                self.event('onPlayBackPaused')
                self.assertTrue(self.review.transition(self.handle, 3000 * SECOND_NS))
                self.event('onPlayBackResumed')
                self.assertTrue(self.review.transition(self.handle, 3100 * SECOND_NS))
                self.assertTrue(self.measure(6900, 7000))
                self.event('onPlayBackStopped')
                self.assertEqual(self.finish(), expected)
                self.outcome.assert_called_once()
                self.assertEqual(self.save_stop(), action == 'pause')
                self.assertEqual(self.video.take_focus(self.handle), self.card)

    def test_end_alone_a_seek_skipped_delivery_or_an_impossible_jump_earns_no_credit(self):
        for action in ('end', 'seek', 'omitted', 'jump', 'error'):
            with self.subTest(action=action):
                self.open()
                if action == 'seek':
                    self.assertEqual(self.video.capture_seek(self.handle)(), EventResult.ACCEPTED)
                    self.assertTrue(self.measure(6800))
                    self.assertTrue(self.measure(7000))
                elif action == 'omitted':
                    self.event('onPlayBackPaused')
                    self.event('onPlayBackResumed')
                    self.assertFalse(self.measure(7000))
                elif action == 'jump':
                    self.assertFalse(self.measure(7000, 10))
                elif action == 'error':
                    self.assertTrue(self.measure(7000))
                self.event('onPlayBackError' if action == 'error' else 'onPlayBackEnded')
                self.assertEqual(self.finish(), ('unverified', False))
                self.outcome.assert_not_called()
                self.unchanged()

    def test_uncertain_stop_cannot_replay_or_write_a_pause_and_survives_restart(self):
        self.open()
        self.outcome.side_effect = TimeoutError()
        self.assertTrue(self.measure(7000))
        self.event('onPlayBackStopped')
        self.assertEqual(self.finish(), ('pending', False))
        self.assertFalse(self.save_stop())
        self.assertEqual(self.finish(), ('stale', False))
        self.outcome.assert_called_once()
        self.unchanged()
        self.assertEqual(ReportingRestart(self.case.video.path, lambda: self.case.scope).recovery(), 'pending')
        self.assertEqual(self.video.take_focus(self.handle), self.card)

    def test_newer_widget_progress_before_reporting_remains_authoritative(self):
        self.open(series=True)
        self.assertTrue(self.measure(7000))
        self.event('onPlayBackEnded')
        self.case.save_stop(40, NOW + timedelta(seconds=1))
        self.assertEqual(self.finish(), ('unverified', False))
        self.outcome.assert_not_called()
        current = self.case.video.reopen_checkpoint().read(*self.case.scope, self.case.origin.identity,
                                                            FILE, CUT, episode_id=22)
        self.assertEqual(current.position, 40)

    def test_competing_reporter_correction_list_withdrawal_or_changed_grant_vetoes_submission(self):
        for action in ('owner', 'correction', 'list', 'grant', 'layout'):
            with self.subTest(action=action):
                self.open(search=True)
                self.assertTrue(self.measure(7000))
                self.event('onPlayBackEnded')
                if action == 'owner':
                    self.exclusive.return_value = False
                elif action == 'correction':
                    self.unmodified.return_value = False
                elif action == 'list':
                    self.case.video.preferences.save(ACCOUNT, [])
                elif action == 'grant':
                    self.case.grant['authorized'] = False
                else:
                    self.case.home.save()
                self.assertEqual(self.finish(), ('unverified', False))
                self.outcome.assert_not_called()
                self.unchanged()

    def test_local_write_failure_never_retries_a_confirmed_outcome_or_restores_a_pause(self):
        self.open()
        self.assertTrue(self.measure(7000))
        self.event('onPlayBackStopped')
        with patch.object(self.case.restart, '_store', side_effect=OSError('private')):
            self.assertEqual(self.finish(), ('watched', False))
        self.assertFalse(self.save_stop())
        self.assertEqual(self.finish(), ('stale', False))
        self.outcome.assert_called_once()
        self.unchanged()

    def test_queued_terminal_and_nested_submission_cannot_consume_return_or_duplicate_the_response(self):
        self.open()
        with self.assertRaises(ValueError):
            self.video.bind_completion(**self.binding)
        self.assertTrue(self.measure(7000))
        terminal = self.handle.callback('onPlayBackEnded')
        self.assertEqual(self.finish(), ('stale', False))
        self.assertEqual(terminal(), EventResult.ACCEPTED)
        nested = []

        def report(*_):
            nested.append((self.finish(), self.video.take_focus(self.handle)))
            return 'scrobble'

        self.outcome.side_effect = report
        self.assertEqual(self.finish(), ('watched', True))
        self.assertEqual(nested, [(('busy', False), None)])
        self.assertEqual(self.video.take_focus(self.handle), self.card)

    def test_one_reporter_before_dispatch_and_one_start_per_handle(self):
        self.open(duplicate=True)
        self.assertFalse(self.review.start(self.handle, at_ns=0, **self.options))
        self.assertTrue(self.measure(6900))
        self.event('onPlayBackEnded')
        self.assertEqual(self.finish(), ('watched', True))
        self.outcome.assert_called_once()

    def test_failed_start_cannot_leave_an_observer_on_the_recording(self):
        self.open(start=False)
        self.exclusive.side_effect = [True, False]
        self.assertFalse(self.review.start(self.handle, at_ns=0, **self.options))
        self.exclusive.side_effect = None
        self.assertFalse(self.measure(0))
        self.position.assert_not_called()
        self.event('onPlayBackEnded')
        self.assertEqual(self.finish(), ('stale', False))
        self.outcome.assert_not_called()
        self.unchanged()

    def test_reject_a_future_pause_and_a_completion_no_newer_than_the_pause(self):
        self.open(start=False)
        options = dict(self.options, as_of=NOW - timedelta(seconds=1))
        self.assertFalse(self.review.start(self.handle, at_ns=0, **options))
        self.assertTrue(self.review.start(self.handle, at_ns=0, **self.options))
        self.assertTrue(self.measure(0))
        self.assertTrue(self.measure(7000))
        self.event('onPlayBackEnded')
        self.assertEqual(self.review.finish(self.handle, at=NOW), ('unverified', False))
        self.outcome.assert_not_called()
        self.unchanged()

    def test_switching_profiles_before_observation_prevents_private_list_reads(self):
        self.open(start=False)
        self.case.scope = ('other', 4)
        self.assertFalse(self.review.start(self.handle, at_ns=0, **self.options))
        self.case.read.assert_not_called()
        self.outcome.assert_not_called()
        self.unchanged()

    def test_movie_and_manual_episode_cannot_adopt_another_delivery_at_any_stage(self):
        for series in (False, True):
            for stage in ('before', 'pending', 'after', 'commit'):
                with self.subTest(series=series, stage=stage):
                    self.open(series=series, search=series)
                    self.assertTrue(self.measure(7000))
                    self.event('onPlayBackEnded')
                    other = ReportingRestart(self.case.video.path, lambda: self.case.scope)
                    deliver = self.reporting._deliver
                    store = self.case.restart._store
                    competing = Mock(return_value=True)

                    def interleave(*args, **kwargs):
                        if stage == 'before':
                            other._deliver(4, lambda: True, competing, lambda: True)
                        result = deliver(*args, **kwargs)
                        if stage == 'after':
                            other._deliver(4, lambda: True, competing, lambda: True)
                        return result

                    def respond(*_):
                        if stage == 'pending':
                            other._transaction(lambda identity, row: other._save(row))
                        return 'scrobble'

                    def commit(*args, **kwargs):
                        if stage == 'commit':
                            other._deliver(4, lambda: True, competing, lambda: True)
                        return store(*args, **kwargs)

                    self.outcome.side_effect = respond
                    expected = {'before': 'unverified', 'pending': 'pending'}.get(stage, 'watched')
                    with (patch.object(self.reporting, '_deliver', side_effect=interleave),
                          patch.object(self.case.restart, '_store', side_effect=commit) as write):
                        self.assertEqual(self.finish(), (expected, False))
                    self.assertEqual(write.call_count, int(stage == 'commit'))
                    self.assertEqual(competing.call_count, int(stage != 'pending'))
                    self.assertEqual(self.outcome.call_count, int(stage != 'before'))
                    self.assertEqual(self.reporting.recovery(), 'pending' if stage == 'pending' else 'idle')
                    self.assertEqual(self.finish(), ('stale', False))
                    self.unchanged()
