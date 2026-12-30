"""Return a position only to the matching, still-current Continue view."""
import unittest
from unittest.mock import Mock

from test_native_next import NEXT, evidence
from test_native_playback import EPISODE, MOVIE, RecordingPlayer
from test_native_selection import SECOND, source
from test_native_series import row
from tools.native_origin import ContinueOrigin
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


REF = 'a' * 64


def view(guard=lambda: None):
    return dict(items=[dict(EPISODE, trakt_id=17, playable=False, item_ref='b' * 64)], guard=guard)


class RecordingReturnTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.generation = 4
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: self.generation)
        self.guard = Mock(return_value=None)
        self.origin = ContinueOrigin(REF, view(self.guard), 0)

    def start(self):
        result = self.session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0, origin=self.origin)
        self.assertEqual(result, PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        return self.session.current

    def test_reader_replacement_in_fresh_view_cannot_return_focus(self):
        previous = self.start()
        self.assertEqual(self.session.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

        def replace():
            self.session._playing_file = lambda: None

        self.assertIsNone(self.session.return_index(previous, REF, view(replace)))
        self.session._playing_file = None
        self.assertIsNone(self.session.return_index(previous, REF, view()))

    def test_selection_retired_by_view_check_cannot_return_focus(self):
        previous = self.start()
        self.assertEqual(self.session.callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)

        def retire():
            self.session._current = None

        self.assertIsNone(self.session.return_index(previous, REF, view(retire)))

    def test_series_cannot_replace_the_recorded_continue_episode(self):
        previous = self.start()
        self.session.callbacks.callback('onPlayBackEnded')()
        read = Mock(return_value=[row(EPISODE, True, 721), row(NEXT, False, 722)])
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(previous, NEXT, read, prompt))
        read.assert_called_once_with(EPISODE['show_trakt_id'])
        prompt.assert_not_called()
        self.assertEqual(self.session.return_index(previous, REF, view()), 0)

    def test_consumed_return_retires_late_next_without_a_series_read(self):
        previous = self.start()
        self.session.callbacks.callback('onPlayBackEnded')()
        self.assertEqual(self.session.return_index(previous, REF, view()), 0)
        read = Mock(return_value=[row(EPISODE, True, 17), row(NEXT, False, 18)])
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(previous, NEXT, read, prompt))
        self.assertFalse(self.session.offer_next(previous, evidence(), prompt, evidence))
        read.assert_not_called()
        prompt.assert_not_called()

    def test_confirmed_successor_keeps_its_series_id_through_the_next_completion(self):
        previous = self.start()
        self.assertIsNone(self.session.return_index(previous, REF, view()))
        self.session.callbacks.callback('onPlayBackEnded')()
        read = Mock(return_value=[row(EPISODE, True, 17), row(NEXT, False, 18)])
        self.assertTrue(self.session.offer_from_series(previous, NEXT, read, lambda _: True))
        self.assertEqual(self.session.choose_next(previous, [source(SECOND, NEXT)], lambda _: 0),
                         PlaybackResult.ACCEPTED)
        self.assertEqual(read.call_count, 3)
        for event in ('onAVStarted', 'onPlayBackEnded'):
            self.assertEqual(self.session.callbacks.callback(event)(), EventResult.ACCEPTED)
        following = dict(NEXT, episode=2)
        read.return_value = [row(NEXT, True, 719), row(following, False, 720)]
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.session.current, following, read, prompt))
        self.assertEqual(read.call_count, 4)
        prompt.assert_not_called()

    def test_origin_mismatch_and_revocation_block_dispatch(self):
        picker = Mock(return_value=0)
        for origin in (self.origin, Mock(spec=ContinueOrigin)):
            self.assertEqual(self.session.choose(MOVIE, [source()], picker, origin=origin),
                             PlaybackResult.INVALID_INPUT)
        picker.assert_not_called()

        def revoke(_):
            self.guard.side_effect = RuntimeError()
            return 0

        for select in (revoke, picker):
            result = self.session.choose(EPISODE, [source(identity=EPISODE)], select, origin=self.origin)
            self.assertEqual(result, PlaybackResult.CANCELLED)
        picker.assert_not_called()
        self.assertEqual(self.player.items, [])

    def test_revocation_during_startup_clock_read_retires_the_selection(self):
        ticks = []

        def clock():
            ticks.append(0)
            if len(ticks) == 3:
                self.guard.side_effect = RuntimeError('private view')
            return 0

        self.session = RecordingSession(self.player, 4, lambda: False, lambda: self.generation, clock=clock)
        result = self.session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0, origin=self.origin)
        self.assertEqual(result, PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [])
        self.assertIsNone(self.session.current)
        self.assertIsNone(self.session.callbacks)
        self.assertIsNone(self.session.controls)

        # A fresh explicit choice still receives its own synchronous AV start.
        starts = []
        self.player.on_play = lambda: starts.append(self.session.callbacks.callback('onAVStarted')())
        self.assertEqual(self.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(starts, [EventResult.ACCEPTED])

    def test_continue_guard_cannot_mask_cancellation_or_an_account_switch(self):
        for stage in ('before_picker', 'before_dispatch', 'second_view_check'):
            for expected in (PlaybackResult.CANCELLED, PlaybackResult.SESSION_CHANGED):
                with self.subTest(stage=stage, expected=expected):
                    cancelled = Mock(return_value=False)
                    owner = Mock(return_value=4)
                    picker = Mock(return_value=0)

                    def change_owner():
                        if expected == PlaybackResult.CANCELLED:
                            cancelled.return_value = True
                        else:
                            owner.return_value = 5

                    def arm_final_check():
                        self.guard.side_effect = change_owner

                    def clock():
                        if self.guard.side_effect is None:
                            self.guard.side_effect = arm_final_check if stage == 'second_view_check' else change_owner
                        return 0

                    self.guard.side_effect = change_owner if stage == 'before_picker' else None
                    session = RecordingSession(self.player, 4, cancelled, owner, clock=clock)
                    result = session.choose(EPISODE, [source(identity=EPISODE)], picker, origin=self.origin)
                    self.assertEqual(result, expected)
                    self.assertEqual(picker.call_count, 0 if stage == 'before_picker' else 1)
                    self.assertEqual(self.player.items, [])
                    self.assertIsNone(session.current)
                    self.assertIsNone(session.controls)
                    self.assertIsNone(session.callbacks)

    def test_return_cannot_overlap_search_or_be_replayed(self):
        previous = self.start()
        nested = []

        def search():
            self.session.callbacks.callback('onPlayBackStopped')()
            nested.append(self.session.return_index(previous, REF, view()))
            return 'cancelled'

        self.assertIsNone(self.session.return_index(previous, REF, view()))
        self.session.controls.search_subtitles(search, requested=True)
        self.assertEqual(nested, [None])
        self.assertEqual(self.session.return_index(previous, REF, view()), 0)
        self.assertIsNone(self.session.return_index(previous, REF, view()))

    def test_return_guard_excludes_reentry_and_detects_owner_loss(self):
        previous = self.start()
        self.session.callbacks.callback('onPlayBackError')()
        attempts = []

        def guard():
            attempts.append(self.session.return_index(previous, REF, view()))
            attempts.append(self.session.choose(MOVIE, [source()], lambda _: 0))
            self.generation += 1

        self.assertIsNone(self.session.return_index(previous, REF, view(guard)))
        self.assertEqual(attempts, [None, PlaybackResult.ALREADY_ATTEMPTED])
        self.assertEqual(len(self.player.items), 1)

    def test_last_refreshed_view_check_cannot_return_focus_to_another_account(self):
        previous = self.start()
        self.session.callbacks.callback('onPlayBackStopped')()
        checks = 0

        def guard():
            nonlocal checks
            checks += 1
            if checks == 2:
                self.generation += 1

        self.assertIsNone(self.session.return_index(previous, REF, view(guard)))
        self.assertEqual(checks, 2)
        self.assertIsNone(self.session.return_index(previous, REF, view()))

    def test_final_owner_probe_cannot_return_a_superseded_position(self):
        owner = Mock(return_value=4)
        self.session = RecordingSession(self.player, 4, lambda: False, owner)
        previous = self.start()
        self.session.callbacks.callback('onPlayBackEnded')()

        def reorder():
            fresh['items'].reverse()
            owner.side_effect = None
            return 4

        def guard():
            owner.side_effect = reorder

        fresh = view(guard)
        fresh['items'].append(dict(MOVIE, playable=False, item_ref='c' * 64))
        self.assertIsNone(self.session.return_index(previous, REF, fresh))
        self.assertEqual(fresh['items'][0]['kind'], 'movie')

    def test_pending_successor_and_late_return_cannot_steal_focus(self):
        first = self.start()
        self.session.callbacks.callback('onPlayBackEnded')()
        self.assertTrue(self.session.offer_next(first, evidence(), lambda _: True, evidence))
        self.assertIsNone(self.session.return_index(first, REF, view()))
        second = self.start()
        self.session.callbacks.callback('onPlayBackError')()
        self.assertIsNone(self.session.return_index(first, REF, view()))
        self.assertEqual(self.session.return_index(second, REF, view()), 0)
