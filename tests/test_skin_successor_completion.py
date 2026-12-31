"""A saved successor earns its own completion without inheriting a prior recording."""
from dataclasses import replace
from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_completion as first
from test_local_restart import CUT, FILE, NOW
from test_native_series import row
from test_skin_source import SECOND, local
from tools.history_restart import HistoryRestart, HistoryView
from tools.native_playback import EventResult
from tools.reporting_restart import ReportingRestart
from tools.skin_tabs import SkinTabs


END = first.END
LATER = END + timedelta(hours=2)


class SuccessorCompletionTests(TestCase):
    def seed_successor_pause(self):
        tabs = SkinTabs(self.case.open_home(), cancelled=lambda: False)
        tabs.press('down')
        card = tabs.press('right')
        panel = tabs.press('select').panel
        self.assertTrue(tabs.active.choose_episode(panel, lambda: self.view, lambda _: 2))
        state, handle = tabs.video.request(tabs.active.panel, requested=True, scope='local',
                                           local=lambda _: [self.grant], prompt=lambda _: 0)
        self.assertEqual(state, 'accepted')
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(handle.sample(75, 7200)(), EventResult.ACCEPTED)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        opts = dict(self.options, grant=self.grant, restart=self.case.video.reopen_checkpoint(), at=NOW)
        del opts['duration'], opts['as_of']
        self.assertTrue(tabs.video.save_stop(handle, **opts))
        self.assertEqual(tabs.video.take_focus(handle), card)

    def open(self):
        flow = first.SkinCompletionTests()
        self.addCleanup(flow.doCleanups)
        flow.open(series=True, start=False)
        self.case, self.options = flow.case, flow.options
        self.successor = dict(self.case.origin.identity, season=2, episode=1)
        self.grant = local(self.successor, SECOND)
        self.view = replace(self.case.snapshot, series=[*self.case.snapshot.series, row(self.successor, False, 40)])
        self.seed_successor_pause()
        self.assertTrue(flow.review.start(flow.handle, at_ns=0, **flow.options))
        self.assertTrue(flow.measure(0))
        self.assertTrue(flow.measure(7000))
        flow.event('onPlayBackEnded')
        self.assertEqual(flow.finish(), ('watched', True))
        self.assertEqual(flow.video.take_focus(flow.handle), flow.card)
        flow.outcome.assert_called_once()

        # Reopen from Search and choose Next. The second recording has a distinct
        # timer, grant, prior checkpoint, account-bound reporter and source choice.
        self.restart = self.case.video.reopen_checkpoint()
        self.reporting = ReportingRestart(self.case.video.path, lambda: self.case.scope)
        self.tabs = SkinTabs(self.case.open_home(), cancelled=lambda: False)
        self.video = self.tabs.video
        self.reply = Mock(return_value='scrobble')
        self.review = self.video.bind_completion(restart=self.restart, reporting=self.reporting,
                                                 exclusive=lambda: True, unmodified=lambda *_: True,
                                                 outcome=self.reply)
        for key in ('right', 'right', 'down'):
            self.tabs.press(key)
        remote = self.tabs.active
        remote.edit(403, 'Series')
        self.card = remote.flush()
        panel = self.tabs.press('select').panel
        items = [dict(item, watched=True, aired_unwatched=False) for item in self.case.snapshot.series]
        self.view = replace(self.view, as_of=END, series=items + [row(self.successor, False, 40)])
        self.assertTrue(remote.choose_episode(panel, lambda: self.view, lambda _: 1))
        self.assertTrue(self.video.saved_next(remote.panel, requested=True, restart=self.restart,
                                              reporting=flow.reporting, successor=self.successor,
                                              series=lambda: self.view, confirm=lambda _: True,
                                              **dict(self.options, as_of=END, list_id=1)))
        self.position = Mock(return_value=0)
        state, self.handle = self.video.request(remote.panel, requested=True, scope='local',
                                                 local=lambda _: [self.grant], prompt=lambda _: 0,
                                                 position=self.position, duration=lambda: 7200)
        self.assertEqual(state, 'accepted')
        self.original_offer = self.video._source._episode._read
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        opts = dict(self.options, as_of=END, list_id=1, grant=self.grant)
        self.assertTrue(self.review.start(self.handle, at_ns=0, **opts))
        self.assertTrue(self.review.sample(self.handle, 0))
        self.before = self.restart._path.read_bytes()

    def finish(self, seconds=6900):
        self.position.return_value = 6900
        observed = self.review.sample(self.handle, seconds * first.SECOND_NS)
        self.assertEqual(self.handle.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        return observed, self.review.finish(self.handle, at=LATER)

    def test_separate_confirmations_reopen_both_completed_episodes_and_offer_the_third(self):
        self.open()
        observed = []

        def reply(*args):
            observed.append(self.original_offer.retained())
            return 'scrobble'

        self.reply.side_effect = reply
        self.assertEqual(self.finish(), (True, ('watched', True)))
        self.assertEqual(observed, [False])
        self.assertFalse(self.original_offer.retained())
        self.assertEqual(self.review.finish(self.handle, at=LATER), ('stale', False))
        self.reply.assert_called_once()
        self.assertEqual(self.video.take_focus(self.handle), self.card)
        restart = self.case.video.reopen_checkpoint()
        for identity, path, number, at in ((self.case.origin.identity, FILE, 22, END),
                                           (self.successor, SECOND, 40, LATER)):
            result = restart.read(*self.case.scope, identity, path, CUT, episode_id=number, include_completion=True)
            self.assertTrue(result.completed)
            self.assertEqual(result.at, at)

        tabs = SkinTabs(self.case.open_home(), cancelled=lambda: False)
        tabs.press('down')
        tabs.press('right')
        panel = tabs.press('select').panel
        third = dict(self.successor, episode=2)
        series = [dict(item, watched=True, aired_unwatched=False) for item in self.view.series]
        view = replace(self.view, as_of=LATER, series=series + [row(third, False, 41)])
        self.assertTrue(tabs.active.choose_episode(panel, lambda: view, lambda _: 2))
        prompt = Mock(return_value=True)
        self.assertTrue(tabs.video.saved_next(tabs.active.panel, requested=True, restart=restart,
                                              reporting=self.reporting, successor=third, series=lambda: view,
                                              confirm=prompt, **dict(self.options, as_of=LATER, grant=self.grant)))
        self.assertEqual(prompt.call_args.args[0].progress, 'Next · S2E2')
        self.assertEqual(tabs.video._source.recorded, ())

    def test_verified_first_episode_cannot_cover_an_impossible_jump_in_the_second(self):
        self.open()
        self.assertEqual(self.finish(seconds=1), (False, ('unverified', False)))
        self.reply.assert_not_called()
        self.assertEqual(self.restart._path.read_bytes(), self.before)

    def test_lost_acknowledgement_keeps_the_second_pause_and_a_durable_hold(self):
        self.open()
        self.reply.side_effect = TimeoutError()
        self.assertEqual(self.finish(), (True, ('pending', False)))
        self.assertEqual(self.review.finish(self.handle, at=LATER), ('stale', False))
        self.reply.assert_called_once()
        self.assertFalse(self.original_offer.retained())
        self.assertEqual(self.restart._path.read_bytes(), self.before)
        reopened = ReportingRestart(self.case.video.path, lambda: self.case.scope)
        self.assertEqual(reopened.recovery(), 'pending')
        self.assertEqual(self.video.take_focus(self.handle), self.card)

    def test_unrelated_idle_replacement_before_reservation_cannot_be_adopted(self):
        self.open()
        deliver = self.reporting._deliver
        other = ReportingRestart(self.case.video.path, lambda: self.case.scope)
        competing = Mock(return_value=True)

        def before(*args, **kwargs):
            other._deliver(4, lambda: True, competing, lambda: True)
            return deliver(*args, **kwargs)

        with patch.object(self.reporting, '_deliver', side_effect=before):
            self.assertEqual(self.finish(), (True, ('unverified', False)))
        competing.assert_called_once()
        self.reply.assert_not_called()
        self.assertEqual(other.recovery(), 'idle')
        self.assertEqual(self.restart._path.read_bytes(), self.before)
        self.assertFalse(self.original_offer.retained())

    def test_same_pending_bytes_from_another_write_are_not_our_acknowledgement(self):
        self.open()

        def replace_pending(*_):
            other = ReportingRestart(self.case.video.path, lambda: self.case.scope)
            other._transaction(lambda identity, row: other._save(row))
            return 'scrobble'

        self.reply.side_effect = replace_pending
        self.assertEqual(self.finish(), (True, ('pending', False)))
        self.reply.assert_called_once()
        self.assertEqual(self.reporting.recovery(), 'pending')
        self.assertEqual(self.restart._path.read_bytes(), self.before)

    def test_new_report_after_acknowledgement_blocks_retirement_without_replaying(self):
        self.open()
        deliver = self.reporting._deliver
        competing = Mock(return_value=True)

        def after(*args, **kwargs):
            result = deliver(*args, **kwargs)
            deliver(4, lambda: True, competing, lambda: True)
            return result

        with patch.object(self.reporting, '_deliver', side_effect=after):
            self.assertEqual(self.finish(), (True, ('watched', False)))
        self.reply.assert_called_once()
        competing.assert_called_once()
        self.assertEqual(self.reporting.recovery(), 'idle')
        self.assertEqual(self.review.finish(self.handle, at=LATER), ('stale', False))
        self.assertEqual(self.restart._path.read_bytes(), self.before)
        self.assertFalse(self.original_offer.retained())

    def test_manual_correction_even_back_to_idle_blocks_local_retirement(self):
        self.open()
        deliver = self.reporting._deliver
        view = HistoryView(4, 'episode', 40, ((8, NOW), (9, LATER)), True)
        read = Mock(return_value=view)
        history = HistoryRestart(self.case.video.path, lambda: self.case.scope, lambda: True,
                                 read, Mock(side_effect=TimeoutError()))
        results = []

        def after(*args, **kwargs):
            result = deliver(*args, **kwargs)
            results.append(history.choose(view, 'undo_latest', lambda _: True))
            read.return_value = replace(view, plays=view.plays[:1])
            results.append(history.check())
            return result

        with patch.object(self.reporting, '_deliver', side_effect=after):
            self.assertEqual(self.finish(), (True, ('watched', False)))
        self.assertEqual(results, ['pending', 'still_watched'])
        self.assertEqual(self.reporting.recovery(), 'idle')
        self.reply.assert_called_once()
        self.assertEqual(self.restart._path.read_bytes(), self.before)
        self.assertFalse(self.original_offer.retained())
