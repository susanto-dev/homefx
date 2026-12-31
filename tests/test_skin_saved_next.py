"""One saved episode completion, a separate Next choice and an independent local source."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

import test_skin_remote_saved as saved
from test_local_restart import ACCOUNT, CUT, FILE, NOW
from test_native_series import row
from test_skin_local_progress import LATER
from test_skin_source import SECOND, local
from tools.history_restart import HistoryRestart, HistoryView
from tools.native_playback import EventResult
from tools.reporting_restart import ReportingRestart
from tools.resume_choice import Activity
from tools.skin_playlists import Title
from tools.skin_tabs import SkinTabs
from tools.widget_completion import WidgetCompletion


class SavedNextTests(TestCase):
    def open(self, *, search=False, retired=False):
        flow = saved.SavedHomeRemoteTests()
        self.addCleanup(flow.doCleanups)
        case = self.case = flow.open(series=True)
        self.tabs = flow.tabs
        self.video = flow.tabs.video
        self.options = dict(flow.options, as_of=LATER)
        self.reporting = ReportingRestart(case.video.path, lambda: case.scope)
        self.confirm = Mock(return_value=True)
        self.identity = case.origin.identity
        self.successor = dict(self.identity, season=2, episode=1)
        self.activity = Mock(return_value=Activity(*case.scope, self.identity, CUT, 7200, LATER,
                                                   None, True, completed=True))
        if retired:
            widget = case.video
            widget.start(origin=case.origin, position=None)
            review = WidgetCompletion(widget.menu, exclusive=lambda: True, played_through=lambda *_: True,
                                      unmodified=lambda *_: True, outcome=lambda *_: 'scrobble')
            self.assertEqual(review.report(widget.handle), ('recorded', False))
            self.assertEqual(widget.handle.sample(7000, 7200)(), EventResult.ACCEPTED)
            self.assertEqual(widget.handle.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
            self.assertEqual(review.report(widget.handle, local_stop=widget.restart, edition=CUT, at=LATER),
                             ('watched', False))
            self.assertTrue(review.local_retired)
            case.restart = widget.reopen_checkpoint()
            case.restart.read = Mock(wraps=case.restart.read)
            self.activity.return_value = None
        self.original = case.restart._path.read_bytes()
        for item in case.snapshot.series:
            item.update(watched=True, aired_unwatched=False)
        case.snapshot.series.append(row(self.successor, False, 40))
        self.full = Mock(return_value=replace(case.snapshot, as_of=LATER))
        if search:
            self.options['list_id'] = 1
            for key in ('right', 'right', 'down'):
                self.tabs.press(key)
            self.tabs.active.edit(403, 'Series')
            self.card = self.tabs.active.flush()
        else:
            self.tabs.press('down')
            self.card = self.tabs.press('right')
        self.remote = self.tabs.active
        panel = self.tabs.press('select').panel
        self.assertTrue(self.remote.choose_episode(panel, case.series, lambda _: 1))
        self.reader = Mock(return_value=[local(self.successor, SECOND)])
        self.prompt = Mock(return_value=0)

    def choose(self, **changes):
        args = dict(self.options, requested=True, restart=self.case.restart, reporting=self.reporting,
                    successor=self.successor, confirm=self.confirm, series=self.full, read_trakt=self.activity)
        return self.video.saved_next(self.remote.panel, **dict(args, **changes))

    def request(self):
        return self.video.request(self.remote.panel, requested=True, scope='local',
                                  local=self.reader, prompt=self.prompt)

    def test_home_reopens_retired_widget_pause_confirms_next_then_returns_to_the_original_card(self):
        self.open(retired=True)
        self.assertTrue(self.choose(read_trakt=None))
        self.confirm.assert_called_once()
        self.assertEqual(self.confirm.call_args.args[0].progress, 'Next · S2E1')
        self.assertEqual(self.full.call_count, 2)
        self.reader.assert_not_called()
        self.assertEqual(self.video._source.recorded, ())
        status, handle = self.request()
        self.assertEqual(status, 'accepted')
        self.reader.assert_called_once_with(self.successor)
        self.case.read.assert_called_once_with(self.case.video.ref)
        self.case.restart.read.assert_called_once()
        self.assertEqual(self.video._source.recorded, (SECOND,))
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.video.take_focus(handle), self.card)
        self.assertIsNone(self.video.take_focus(handle))
        self.assertEqual(self.case.restart._path.read_bytes(), self.original)

    def choose_pinned_next(self):
        prompt = Mock(return_value=0)
        result = self.remote.saved_details(self.remote.panel, self.case.home, self.case.restart,
                                           pin_prompt=prompt, read_trakt=self.activity, **self.options)
        self.assertEqual(result.panel.progress, 'S1E2 · Completed')
        self.assertFalse(self.choose(list_id=2))
        self.assertTrue(self.choose())
        self.assertEqual(self.remote.panel.episode, 'S2E1')
        prompt.assert_called_once()
        return prompt

    def test_search_reuses_the_verified_visible_pin_without_a_second_prompt(self):
        self.open(search=True)
        del self.options['list_id']
        self.choose_pinned_next()
        status, handle = self.request()
        self.assertEqual(status, 'accepted')
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.video.take_focus(handle), self.card)

    def stop_successor(self):
        status, handle = self.request()
        self.assertEqual(status, 'accepted')
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(handle.sample(83, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        args = dict(self.options, grant=local(self.successor, SECOND), at=LATER + timedelta(minutes=1),
                    restart=self.case.restart)
        del args['duration'], args['as_of']
        return handle, args

    def test_one_pin_per_search_journey_to_successor_stop_restart_resume_and_exact_alias_return(self):
        self.open(search=True)
        del self.options['list_id']
        pin = self.choose_pinned_next()
        self.assertEqual(self.tabs.press('right').panel.episode, 'S2E1')
        self.assertEqual(self.case.read.call_count, 2)
        handle, args = self.stop_successor()
        self.assertFalse(self.video.save_stop(handle, list_id=2, **args))
        self.assertEqual(self.case.read.call_count, 2)
        self.assertTrue(self.video.save_stop(handle, **args))
        self.assertEqual(self.case.read.call_count, 3)
        self.reader.assert_called_once_with(self.successor)
        self.prompt.assert_called_once()
        pin.assert_called_once()
        self.assertEqual(self.video.take_focus(handle), self.card)
        self.assertIsNone(self.video.take_focus(handle))

        self.case.home = self.case.open_home()
        self.case.restart = self.case.video.reopen_checkpoint()
        self.options['as_of'] = args['at']
        self.full.return_value = replace(self.full.return_value, as_of=args['at'])
        self.tabs = SkinTabs(self.case.home, cancelled=lambda: False)
        self.video = self.tabs.video
        for key in ('right', 'right', 'down'):
            self.tabs.press(key)
        self.remote = self.tabs.active
        self.remote.edit(403, 'Series')
        original = self.remote.flush()
        action = self.tabs.press('down')
        aliases = (Title('show', 30, 'Other series'), Title('show', 20, 'Series alias'))
        self.tabs.press('select', fixture=aliases)
        alias = self.tabs.press('right')
        self.assertEqual((alias.source, alias.card), ('trakt', 1))
        panel = self.tabs.press('select').panel
        self.assertTrue(self.remote.choose_episode(panel, self.full, lambda _: 1))
        pin = self.choose_pinned_next()
        opts = dict(self.options, grant=args['grant'])
        self.case.read.reset_mock()
        self.reader.reset_mock()
        details = self.remote.saved_details(self.remote.panel, self.case.home, self.case.restart, **opts)
        self.assertEqual(details.panel.progress, 'S2E1 · Resume at 1:23 · Local')
        self.case.read.assert_called_once_with(self.case.video.ref)
        status, handle = self.request()
        self.assertEqual(status, 'accepted')
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        picker = Mock(return_value=0)
        self.assertEqual(self.video.saved_startup(handle, restart=self.case.restart, started_ns=0,
                                                  picker=picker, **opts), ('resume', 83))
        self.reader.assert_called_once_with(self.successor)
        self.assertEqual(self.case.read.call_count, 3)
        pin.assert_called_once()
        picker.assert_called_once()
        self.assertEqual(handle.sample(83, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(self.video.landing(handle, 1))
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.video.take_focus(handle), alias)
        self.assertEqual(self.tabs.press('back'), action)
        self.assertEqual(self.tabs.press('up'), original)

    def test_substitution_or_cancellation_does_not_read_video_or_replace_the_successor(self):
        self.open(search=True)
        del self.options['list_id']
        self.choose_pinned_next()
        opts = dict(self.options, grant=local(self.successor, SECOND))
        self.case.read.reset_mock()
        panel = self.remote.panel

        def details(**changes):
            return self.remote.saved_details(panel, self.case.home, self.case.restart, **dict(opts, **changes))

        self.assertEqual(details(list_id=2).state, 'invalid')
        cancel = Mock(return_value=-1)
        self.assertIs(details(pin_prompt=cancel).panel, panel)
        self.assertIs(self.remote.panel, panel)
        cancel.assert_called_once()
        self.case.read.assert_not_called()
        self.assertEqual(self.tabs.press('back'), self.card)

    def test_manual_reselection_of_the_same_successor_cannot_borrow_the_next_pin(self):
        self.open(search=True)
        del self.options['list_id']
        self.choose_pinned_next()
        self.assertTrue(self.remote.choose_episode(self.remote.panel, self.full, lambda _: 2))
        handle, args = self.stop_successor()
        self.case.read.reset_mock()
        self.assertFalse(self.video.save_stop(handle, **args))
        self.case.read.assert_not_called()
        self.assertEqual(self.case.restart._path.read_bytes(), self.original)
        self.assertEqual(self.video.take_focus(handle), self.card)

    def test_resaving_the_layout_after_successor_confirmation_blocks_the_refresh_before_video(self):
        self.open(search=True)
        del self.options['list_id']
        self.choose_pinned_next()
        self.case.home.save()
        self.case.read.reset_mock()
        result = self.remote.saved_details(self.remote.panel, self.case.home, self.case.restart,
                                           **dict(self.options, grant=local(self.successor, SECOND)))
        self.assertEqual(result.state, 'selection_lost')
        self.case.read.assert_not_called()
        self.reader.assert_not_called()

    def test_explicit_intent_and_pin_are_required_before_private_reads(self):
        self.open(search=True)
        self.assertFalse(self.choose(requested=False))
        self.assertFalse(self.choose(list_id=None))
        self.case.read.assert_not_called()
        self.case.restart.read.assert_not_called()
        self.activity.assert_not_called()
        self.full.assert_not_called()
        self.confirm.assert_not_called()

    def test_decline_or_nested_turn_leaves_no_source_choice(self):
        self.open()
        results = []

        def decline(panel):
            results.append((self.tabs.press('back').state, self.choose(), self.request()[0]))
            return False

        self.assertFalse(self.choose(confirm=decline))
        self.assertEqual(results, [('busy', False, 'busy')])
        self.assertEqual(self.request()[0], 'invalid')
        self.reader.assert_not_called()
        self.full.assert_called_once()
        self.assertEqual(self.tabs.press('back'), self.card)

    def test_verified_pause_without_newer_completion_never_requests_a_successor(self):
        for change in (None, dict(at=NOW), dict(at=NOW - timedelta(seconds=1)), dict(verified=False),
                       dict(account='other'), dict(edition='different'), dict(at=None),
                       dict(at=LATER + timedelta(seconds=1))):
            with self.subTest(change=change):
                self.open()
                self.activity.return_value = replace(self.activity.return_value, **change) if change else None
                self.assertFalse(self.choose())
                self.full.assert_not_called()
                self.confirm.assert_not_called()

    def test_newer_rewatch_after_completion_prevents_next(self):
        self.open(retired=True)
        later = LATER + timedelta(minutes=1)
        self.activity.return_value = Activity(*self.case.scope, self.identity, CUT, 7200, later, 55, True)
        self.assertFalse(self.choose(as_of=later))
        self.full.assert_not_called()
        self.confirm.assert_not_called()

    def test_wrong_series_or_replaced_completed_episode_cannot_inherit_confirmation(self):
        for change in ('scope', 'time', 'replacement', 'earlier'):
            with self.subTest(change=change):
                self.open()
                series = [item.copy() for item in self.case.snapshot.series]
                if change == 'replacement':
                    series[1].update(trakt_id=999, id='trakt:episode:999')
                if change == 'earlier':
                    series[0].update(watched=False, aired_unwatched=True)
                self.full.return_value = replace(self.full.return_value, series=series,
                                                 account='other' if change == 'scope' else ACCOUNT,
                                                 as_of=NOW if change == 'time' else LATER)
                self.assertFalse(self.choose())
                self.confirm.assert_not_called()

    def test_pending_report_blocks_private_progress_before_any_lookups(self):
        self.open()
        self.assertEqual(self.reporting._deliver(4, lambda: True, lambda: False, lambda: True), 'pending')
        self.assertFalse(self.choose())
        self.case.read.assert_not_called()
        self.case.restart.read.assert_not_called()
        self.confirm.assert_not_called()

    def test_reconciliation_or_withdrawal_during_confirmation_retires_the_offer(self):
        for change in ('report', 'list', 'activity', 'journal', 'series'):
            with self.subTest(change=change):
                self.open()

                def withdraw(_):
                    if change == 'report':
                        self.reporting._deliver(4, lambda: True, lambda: True, lambda: True)
                    elif change == 'list':
                        self.case.video.preferences.save(ACCOUNT, [])
                    elif change == 'activity':
                        self.activity.return_value = None
                    elif change == 'journal':
                        self.case.save_stop(45, LATER)
                    else:
                        self.case.snapshot.series[-1].update(watched=True, aired_unwatched=False)
                    return True

                self.confirm.side_effect = withdraw
                self.assertFalse(self.choose())
                self.confirm.assert_called_once()
                self.assertEqual(self.request()[0], 'invalid')
                self.reader.assert_not_called()

    def test_correction_during_source_picker_prevents_dispatch(self):
        self.open(search=True)
        self.assertTrue(self.choose())

        def correct(_):
            self.activity.return_value = None
            return 0

        self.prompt.side_effect = correct
        self.assertNotEqual(self.request()[0], 'accepted')
        self.prompt.assert_called_once()
        self.assertEqual(self.video._source.recorded, ())
        self.assertEqual(self.tabs.press('back'), self.card)

    def test_local_group_may_not_replay_the_previous_file(self):
        self.open()
        self.assertTrue(self.choose())
        self.reader.return_value.append(local(self.successor, FILE))
        self.assertNotEqual(self.request()[0], 'accepted')
        self.assertEqual(self.video._source.recorded, ())

    def test_pending_viewing_correction_blocks_next_after_approval_before_disclosing_the_title(self):
        self.open()
        self.assertTrue(self.choose())
        view = HistoryView(4, 'episode', 22, ((17, LATER),), True)
        record = Mock(side_effect=TimeoutError())
        history = HistoryRestart(self.case.video.path, lambda: self.case.scope, lambda: True,
                                 lambda *_: view, record)
        self.assertEqual(history.choose(view, 'undo_latest', lambda _: True), 'pending')
        self.assertNotEqual(self.request()[0], 'accepted')
        self.reader.assert_not_called()
        record.assert_called_once()
        self.assertEqual(self.reporting.recovery(), 'pending')

    def test_cancel_during_saved_list_read_does_not_fetch_the_series(self):
        self.open()
        cancelled = Mock(return_value=False)
        self.video._source._cancelled = cancelled

        def read_list(ref):
            result = self.case.read(ref)
            cancelled.return_value = True
            return result

        self.assertFalse(self.choose(read_list=read_list))
        self.case.read.assert_called_once()
        self.full.assert_not_called()
        self.confirm.assert_not_called()
        self.assertEqual(self.tabs.press('back'), self.card)

    def test_successor_pause_reopens_only_its_own_file_and_edition(self):
        self.open(retired=True)
        self.assertTrue(self.choose())
        status, handle = self.request()
        self.assertEqual(status, 'accepted')
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(handle.sample(67, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        later = LATER + timedelta(minutes=2)
        grant = local(self.successor, SECOND)
        args = dict(self.options, grant=grant, at=later, restart=self.case.restart)
        del args['duration'], args['as_of']
        self.assertTrue(self.video.save_stop(handle, **args))
        self.assertEqual(self.video.take_focus(handle), self.card)
        reopened = self.case.video.reopen_checkpoint()
        previous = reopened.read(*self.case.scope, self.identity, FILE, CUT, episode_id=22, include_completion=True)
        self.assertTrue(previous.completed)
        self.assertIsNone(reopened.read(*self.case.scope, self.successor, FILE, CUT, episode_id=40))
        self.assertIsNone(reopened.read(*self.case.scope, self.successor, SECOND, 'other', episode_id=40))
        self.case.home = self.case.open_home()
        self.tabs = SkinTabs(self.case.home, cancelled=lambda: False)
        self.video = self.tabs.video
        self.tabs.press('down')
        self.card = self.tabs.press('right')
        self.remote = self.tabs.active
        panel = self.tabs.press('select').panel
        self.assertTrue(self.remote.choose_episode(panel, self.full, lambda _: 2))
        view = self.remote.saved_details(self.remote.panel, self.case.home, reopened,
                                         **dict(self.options, grant=grant, as_of=later))
        self.assertEqual(view.panel.progress, 'S2E1 · Resume at 1:07 · Local')
        status, handle = self.request()
        self.assertEqual(status, 'accepted')
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        picker = Mock(return_value=0)
        self.assertEqual(self.video.saved_startup(handle, restart=reopened, started_ns=0, picker=picker,
                                                  **dict(self.options, as_of=later, grant=grant)), ('resume', 67))
        picker.assert_called_once()
        self.assertEqual(handle.sample(67, 7200)(), EventResult.ACCEPTED)
        self.assertTrue(self.video.landing(handle, 1))
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.video.take_focus(handle), self.card)
