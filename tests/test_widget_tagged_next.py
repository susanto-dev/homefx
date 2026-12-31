"""A tagged saved episode may offer one verified successor, never a free play."""
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call, patch

from test_native_playback import RecordingPlayer
from test_native_series import row
from tools import native_session, widget_next
from tools.episode_origin import EpisodeOrigin
from tools.local_restart import LocalRestart
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal
from tools.widget_local_review import WidgetLocalReview
from tools.widget_next import WidgetNext, WidgetSeries


CURRENT = dict(kind='episode', show_trakt_id=22, season=1, episode=3)
NEXT = dict(CURRENT, season=2, episode=1)
FIRST = '/homefx-rehearsal/first.mkv'
UNUSED = '/homefx-rehearsal/alternative.mp4'
SECOND = '/homefx-rehearsal/second.mkv'
ROUTE = 'a' * 64, 'b' * 64, 1, 'aired_unwatched'
TARGET = (*ROUTE[:2], 2, ROUTE[3])
NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)


def grant(title, path):
    return dict(identity=title.copy(), generation=4, fixture=path, authorized=True)


def view(title, number, guard):
    item = dict(row(title, False, number), id=f'trakt:episode:{number}', playable=False,
                show_trakt_id=title['show_trakt_id'])
    return dict(items=[item], unsupported_count=0, guard=guard)


class TaggedNextWidgetTests(TestCase):
    def setUp(self):
        profile = TemporaryDirectory()
        self.addCleanup(profile.cleanup)
        self.scope = 'synthetic-a', 4
        self.previous = Mock(return_value=None)
        self.current = Mock(return_value=None)
        self.origin = EpisodeOrigin(ROUTE, view(CURRENT, 103, self.previous), 0)
        self.target = EpisodeOrigin(TARGET, view(NEXT, 201, self.current), 0)
        self.record = Mock(return_value=None)
        self.position = 0
        fixture = LocalFixture(self.record, lambda: self.record.call_args.args[0],
                               lambda: self.position, lambda: 100)
        self.local_stop = LocalRestart(profile.name, lambda: self.scope)
        self.widget = WidgetLocal(4, lambda: False, lambda: 4, local_fixture=fixture,
                                  account=self.scope[0], restart=self.local_stop)
        self.reply = Mock(return_value='scrobble')
        self.exclusive = Mock(return_value=True)
        self.unchanged = Mock(return_value=True)
        self.review = WidgetLocalReview(self.widget, exclusive=self.exclusive,
                                        unmodified=self.unchanged, outcome=self.reply)
        self.revision = Mock(return_value=None)
        self.rows = [row(CURRENT, True, 103), row(NEXT, False, 201)]
        self.series = Mock(return_value=WidgetSeries(4, NOW, self.rows, self.revision))
        self.following = WidgetNext(self.origin, 4, NEXT, 201, self.series)
        self.prompt = Mock(return_value=True)
        self.local = Mock(return_value=[grant(NEXT, SECOND)])
        self.picker = Mock(return_value=0)

    def discover(self, answer=0):
        return self.widget.discover(self.origin, requested=True, picker=lambda *_: answer,
                                    local=lambda title: [grant(title, FIRST), grant(title, UNUSED)])

    def start(self):
        tags = (self.record.call_args.args[1],)
        self.assertEqual(self.widget.capture('onAVStarted', origins=tags, at_ns=0)(), EventResult.ACCEPTED)
        self.assertEqual(self.review.report(origins=tags), ('recorded', None))
        return tags

    def finish(self, *, seek=False, event='onPlayBackEnded'):
        self.assertEqual(self.discover(), 'accepted')
        self.tags = self.start()
        for self.position in (0, 95):
            result = self.widget.sample(origins=self.tags, at_ns=self.position * 1_000_000_000,
                                        seek=seek and self.position > 0)
            self.assertEqual(result, EventResult.ACCEPTED)
        self.assertEqual(self.widget.capture(event, origins=self.tags)(), EventResult.ACCEPTED)

    def offer(self, **changes):
        options = dict(following=self.following, prompt=self.prompt, origins=self.tags, edition='cut', at=NOW)
        return self.review.review_and_offer(**dict(options, **changes))

    def approve(self):
        self.finish()
        self.assertEqual(self.offer(), ('watched', False, True))
        self.prompt.assert_called_once_with(NEXT)
        self.assertEqual(self.series.call_args_list, [call(22), call(22)])
        self.record.assert_called_once_with(FIRST, self.tags[0])
        self.local.assert_not_called()

    def choose(self, **changes):
        options = dict(origin=self.target, requested=True, local=self.local, picker=self.picker, origins=self.tags)
        return self.review.choose_next(**dict(options, **changes))

    def test_cross_season_approval_waits_for_choice_then_returns_to_exact_successor(self):
        self.approve()
        read = Mock(return_value=view(NEXT, 201, self.current))
        self.assertIsNone(self.widget.take_focus(read, origins=self.tags))
        read.assert_not_called()
        self.assertEqual(self.choose(requested=1), 'ignored')
        self.local.assert_not_called()
        self.assertEqual(self.choose(), 'accepted')
        self.local.assert_called_once_with(NEXT)
        self.picker.assert_called_once_with(('Source 1 (MKV)',))
        self.assertEqual(self.series.call_args_list, [call(22)] * 3)
        tags = self.start()
        self.assertNotEqual(tags, self.tags)
        self.assertEqual(self.record.call_args_list, [call(FIRST, self.tags[0]), call(SECOND, tags[0])])
        self.assertEqual(self.widget.capture('onPlayBackEnded', origins=self.tags)(), EventResult.TERMINAL)
        self.assertEqual(self.widget.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
        self.assertIsNone(self.widget.take_focus(read, origins=self.tags))
        read.assert_not_called()
        self.assertEqual(self.widget.take_focus(read, origins=tags), 0)
        self.assertIsNone(self.widget.take_focus(read, origins=tags))
        read.assert_called_once_with(*TARGET)

    def test_long_series_reconciles_each_fresh_read_and_keeps_all_revision_checks(self):
        self.rows.extend(row(dict(NEXT, season=3, episode=n), False, 1000 + n) for n in range(1, 4999))
        for item in self.rows:
            item.update(id=f"trakt:episode:{item['trakt_id']}", show_trakt_id=22, playable=False)
        self.series.side_effect = lambda _: WidgetSeries(4, NOW, self.rows, self.revision)
        self.finish()
        with (patch.object(widget_next, 'reconcile_snapshot', wraps=widget_next.reconcile_snapshot) as view,
              patch.object(native_session, 'reconcile_snapshot', wraps=native_session.reconcile_snapshot) as native):
            self.assertEqual(self.offer(), ('watched', False, True))
            self.assertEqual(self.choose(), 'accepted')
        self.assertEqual(self.series.call_args_list, [call(22)] * 3)
        self.assertEqual(self.revision.call_count, 17)
        self.assertEqual((view.call_count, native.call_count), (3, 3))
        self.assertEqual(self.record.call_count, 2)
        self.assertEqual(self.record.call_args.args[0], SECOND)

    def test_last_row_correction_in_prompt_stops_before_second_read(self):
        earlier = row(dict(CURRENT, episode=1), True, 101)
        self.rows.append(earlier)
        self.finish()

        def correct(_):
            earlier.update(watched=False, aired_unwatched=True)
            return True

        self.assertEqual(self.offer(prompt=correct), ('watched', False, False))
        self.series.assert_called_once_with(22)
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_not_called()
        self.record.assert_called_once()

    def test_successor_uses_same_reporter_with_its_own_attempt_and_evidence(self):
        self.approve()
        self.assertEqual(self.choose(), 'accepted')
        tags = self.start()
        for self.position in (0, 95):
            self.assertEqual(self.widget.sample(origins=tags, at_ns=self.position * 1_000_000_000),
                             EventResult.ACCEPTED)
        self.assertEqual(self.widget.capture('onPlayBackEnded', origins=tags)(), EventResult.ACCEPTED)
        self.assertEqual(self.review.report(origins=tags), ('watched', False))
        self.assertEqual([submission.args[:3] for submission in self.reply.call_args_list],
                         [(CURRENT, 4, 1), (NEXT, 4, 2)])
        self.assertEqual(self.series.call_count, 3)

    def test_decline_keeps_original_focus_available_without_source_disclosure(self):
        self.finish()
        self.prompt.return_value = False
        self.assertEqual(self.offer(), ('watched', False, False))
        self.assertEqual(self.choose(), 'stale')
        self.series.assert_called_once_with(22)
        self.local.assert_not_called()
        read = Mock(return_value=view(CURRENT, 103, self.previous))
        self.assertEqual(self.widget.take_focus(read, origins=self.tags), 0)
        read.assert_called_once_with(*ROUTE)

    def test_old_tag_or_duplicate_request_cannot_authorize_a_second_recording(self):
        self.approve()
        self.assertEqual(self.offer(), ('duplicate', None, False))
        for invalid in ((), (object(),), self.tags * 2):
            self.assertEqual(self.choose(origins=invalid), 'stale')
        self.local.assert_not_called()
        self.assertEqual(self.choose(), 'accepted')
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_called_once()
        self.reply.assert_called_once()
        self.assertEqual(self.record.call_count, 2)

    def test_equivalent_row_from_another_view_cannot_supply_the_proposal(self):
        self.finish()
        other = EpisodeOrigin(ROUTE, view(CURRENT, 103, self.previous), 0)
        proposal = WidgetNext(other, 4, NEXT, 201, self.series)
        self.assertEqual(self.offer(following=proposal), ('watched', False, False))
        self.assertEqual(self.choose(), 'stale')
        self.series.assert_not_called()
        self.prompt.assert_not_called()
        self.local.assert_not_called()

    def test_matching_coordinates_with_replaced_episode_id_spend_approval_without_read(self):
        self.approve()
        replaced = EpisodeOrigin(TARGET, view(NEXT, 202, self.current), 0)
        self.assertEqual(self.choose(origin=replaced), 'stale')
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_not_called()

    def test_different_filter_cannot_borrow_approval(self):
        self.approve()
        other = EpisodeOrigin((*TARGET[:3], 'all'), view(NEXT, 201, self.current), 0)
        self.assertEqual(self.choose(origin=other), 'stale')
        self.local.assert_not_called()

    def test_withdrawn_series_revision_prevents_disclosure_to_local_reader(self):
        self.approve()
        self.revision.return_value = False
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_not_called()
        self.picker.assert_not_called()

    def test_correction_after_approval_blocks_source_disclosure(self):
        self.approve()
        self.unchanged.return_value = False
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_not_called()

    def test_unused_predecessor_file_invalidates_entire_batch(self):
        self.approve()
        self.local.return_value.append(grant(NEXT, UNUSED))
        self.assertEqual(self.choose(), 'invalid_input')
        self.picker.assert_not_called()
        self.assertEqual(self.series.call_count, 2)
        self.record.assert_called_once()

    def test_reader_failure_spends_approval_without_discarding_completed_return(self):
        self.approve()
        self.local.side_effect = TimeoutError('fabricated details')
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.choose(), 'stale')
        self.picker.assert_not_called()
        read = Mock(return_value=view(CURRENT, 103, self.previous))
        self.assertEqual(self.widget.take_focus(read, origins=self.tags), 0)
        read.assert_called_once_with(*ROUTE)

    def test_back_and_reentrant_actions_never_dispatch(self):
        self.finish()
        nested = []

        def reenter(answer):
            nested.append((self.choose(), self.offer(), self.discover()))
            return answer

        self.prompt.side_effect = lambda _: reenter(True)
        self.assertEqual(self.offer(), ('watched', False, True))
        self.picker.side_effect = lambda _: reenter(-1)
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(nested, [('busy', ('busy', None, False), 'busy')] * 2)
        self.assertEqual(self.choose(), 'stale')
        self.assertEqual(self.series.call_count, 2)
        self.record.assert_called_once()

    def test_intervening_discovery_retires_approval_even_on_back(self):
        self.approve()
        self.assertEqual(self.discover(-1), 'cancelled')
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_not_called()

    def test_revoked_original_row_in_picker_skips_final_series_read(self):
        self.approve()
        self.picker.side_effect = lambda _: setattr(self.previous, 'return_value', False) or 0
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.series.call_count, 2)
        self.record.assert_called_once()

    def test_revoked_successor_in_final_series_read_blocks_dispatch(self):
        self.approve()

        def withdraw(_):
            self.current.return_value = False
            return self.series.return_value

        self.series.side_effect = withdraw
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.series.call_count, 3)
        self.record.assert_called_once()

    def restore_in_views(self):
        grant = self.local.return_value[0]
        self.previous.side_effect = self.current.side_effect = lambda: grant.update(authorized=True)
        return grant

    def test_picker_revocation_precedes_any_restoring_view(self):
        self.approve()
        grant = self.restore_in_views()
        self.picker.side_effect = lambda _: grant.update(authorized=False) or 0
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.series.call_count, 2)
        self.record.assert_called_once()

    def test_final_series_revocation_precedes_its_own_restoring_view(self):
        self.approve()
        grant = self.restore_in_views()
        self.series.side_effect = lambda _: grant.update(authorized=False) or self.series.return_value
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.series.call_count, 3)
        self.record.assert_called_once()

    def check_interactive_revocation(self, which):
        self.approve()
        grant = self.local.return_value[0]
        revoked = []

        def change(revoke):
            if revoked:
                grant.update(authorized=True)
            elif revoke and self.local.called:
                grant.update(authorized=False)
                revoked.append(True)

        self.previous.side_effect = lambda: change(which == 'original')
        self.current.side_effect = lambda: change(which == 'successor')
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(revoked, [True])
        self.picker.assert_not_called()
        self.record.assert_called_once()

    def test_original_view_can_permanently_veto_a_grant(self):
        self.check_interactive_revocation('original')

    def test_successor_view_can_permanently_veto_a_grant(self):
        self.check_interactive_revocation('successor')

    def test_last_interactive_view_cannot_outlive_startup_budget(self):
        self.approve()
        trace = []

        def clock():
            trace.append('clock')
            return 41 if 'expired' in trace else 10

        def slow_view():
            if trace.count('clock') >= 7:
                trace.append('expired')

        self.review._adapter.session._clock = clock
        self.current.side_effect = slow_view
        self.assertEqual(self.choose(), 'expired')
        self.assertIn('expired', trace)
        self.assertEqual(self.series.call_count, 3)
        self.record.assert_called_once()

    def test_no_view_or_journal_interaction_after_last_startup_clock(self):
        self.approve()
        trace = []
        recovery = self.review._journal.recovery
        self.review._journal.recovery = lambda: trace.append('journal') or recovery()
        self.review._adapter.session._clock = lambda: trace.append('clock') or 10
        self.current.side_effect = self.previous.side_effect = lambda: trace.append('view')
        self.unchanged.side_effect = lambda *_: trace.append('correction') or True
        self.record.side_effect = lambda *_: trace.append('record')
        self.assertEqual(self.choose(), 'accepted')
        before = trace[:trace.index('record')]
        self.assertIn('journal', before)
        self.assertIn('view', before)
        last = len(before) - 1 - before[::-1].index('clock')
        self.assertIn('correction', before[last:])
        self.assertNotIn('view', before[last:])
        self.assertNotIn('journal', before[last:])

    def test_final_budget_sample_cannot_hide_a_correction(self):
        self.approve()
        ticks = []

        def clock():
            ticks.append(10)
            if len(ticks) == 9:
                self.unchanged.return_value = False
            return 10

        self.review._adapter.session._clock = clock
        self.assertEqual(self.choose(), 'cancelled')
        self.assertFalse(self.unchanged.return_value)
        self.record.assert_called_once()

    def test_grant_withdrawn_by_final_series_read_cannot_be_reused(self):
        self.approve()

        def revoke(_):
            self.local.return_value[0]['authorized'] = False
            return self.series.return_value

        self.series.side_effect = revoke
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.series.call_count, 3)
        self.assertEqual(self.choose(), 'stale')
        self.record.assert_called_once()

    def test_replaced_successor_id_on_final_read_cannot_retarget_file(self):
        self.approve()
        changed = [self.rows[0], row(NEXT, False, 205)]
        self.series.return_value = WidgetSeries(4, NOW, changed, self.revision)
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.series.call_count, 3)
        self.record.assert_called_once()

    def test_ambiguous_completion_cannot_open_series_or_source_reader(self):
        self.finish()
        self.reply.return_value = None
        self.assertEqual(self.offer(), ('pending', None, False))
        self.assertEqual(self.choose(), 'stale')
        self.series.assert_not_called()
        self.local.assert_not_called()

    def test_seek_alone_cannot_open_offer(self):
        self.finish(seek=True)
        self.assertEqual(self.offer(), ('unverified', None, False))
        self.reply.assert_not_called()
        self.series.assert_not_called()

    def test_reported_stop_is_not_an_episode_end(self):
        self.finish(event='onPlayBackStopped')
        self.assertEqual(self.offer(), ('watched', False, False))
        self.reply.assert_called_once()
        self.series.assert_not_called()

    def test_same_generation_profile_change_after_approval_vetoes_reader(self):
        self.approve()
        self.scope = 'synthetic-b', 4
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_not_called()


class NativeNextOriginTests(TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        first = [dict(identity=CURRENT, authorized=True, fixture=FIRST)]
        self.assertEqual(self.session.choose(CURRENT, first, lambda _: 0), PlaybackResult.ACCEPTED)
        self.previous = self.session.current
        for event in ('onAVStarted', 'onPlayBackEnded'):
            self.assertEqual(self.session.callbacks.callback(event)(), EventResult.ACCEPTED)
        series = Mock(return_value=[row(CURRENT, True, 103), row(NEXT, False, 201)])
        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, series, lambda _: True))
        self.files = [dict(identity=NEXT, authorized=True, fixture=SECOND)]
        self.picker = Mock(return_value=0)

    def test_no_origin_preserves_original_picker_contract(self):
        self.assertEqual(self.session.choose_next(self.previous, self.files, self.picker),
                         PlaybackResult.ACCEPTED)
        self.picker.assert_called_once_with(('Source 1 (MKV)',))
        self.assertEqual(self.player.items, [FIRST, SECOND])

    def test_native_caller_cannot_bind_another_id_to_approved_coordinates(self):
        other = EpisodeOrigin(TARGET, view(NEXT, 202, lambda: None), 0)
        self.assertEqual(self.session.choose_next(self.previous, self.files, self.picker, origin=other),
                         PlaybackResult.INVALID_INPUT)
        self.assertEqual(self.session.choose_next(self.previous, self.files, self.picker),
                         PlaybackResult.ALREADY_ATTEMPTED)
        self.picker.assert_not_called()
        self.assertEqual(self.player.items, [FIRST])
