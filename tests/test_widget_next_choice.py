"""One explicit source choice after a verified synthetic episode completion."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_widget_completion as fixture
from resources.lib.trakt_library import Library
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import EventResult


SECOND = '/homefx-rehearsal/two.mkv'


class WidgetNextChoiceTests(TestCase):
    def setUp(self):
        case = self.case = fixture.WidgetCompletionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.finish()
        case.data.progress.append({'number': 4, 'completed': False})
        self.library = Library(case.data.library._session, preferences=case.data.library._preferences)
        view = self.library.widget_episodes(*case.route)
        index = next(i for i, row in enumerate(view['items']) if row['episode'] == 4)
        self.origin = EpisodeOrigin(case.route, view, index)
        self.local = Mock(return_value=[dict(fixture=SECOND, authorized=True, generation=4,
                                             identity=fixture.NEXT.copy())])
        self.picker = Mock(return_value=0)

    def choose(self, requested=True, origin=None):
        return self.case.review.choose_next(self.case.handle, origin or self.origin, requested=requested,
                                            local=self.local, picker=self.picker)

    def approve(self):
        self.assertEqual(self.case.report(), ('watched', True))
        self.assertEqual(self.case.read.call_count, 2)
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))
        self.local.assert_not_called()

    def test_same_file_recorder_cannot_spend_next_approval(self):
        self.approve()
        fixture.swap_recorder(self.case.source)
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_not_called()
        self.assertEqual(self.choose(), 'unavailable')

    def test_reassigned_play_after_approval_does_not_receive_successor(self):
        self.approve()
        redirected = self.case.source._local.play = Mock()
        self.assertEqual(self.choose(), 'stale')
        redirected.assert_not_called()
        self.local.assert_not_called()
        self.assertEqual(self.choose(), 'unavailable')

    def test_play_redirected_in_picker_does_not_receive_successor(self):
        self.approve()
        redirected = Mock()
        self.picker.side_effect = lambda *_: setattr(self.case.source._local, 'play', redirected) or 0
        self.assertNotEqual(self.choose(), 'accepted')
        self.picker.assert_called_once()
        redirected.assert_not_called()
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_swap_in_picker_prevents_successor_recording(self):
        self.approve()

        def swap(*_):
            fixture.swap_recorder(self.case.source)
            return 0

        self.picker.side_effect = swap
        self.assertNotEqual(self.choose(), 'accepted')
        self.picker.assert_called_once()
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_approval_requires_fresh_action_and_final_read_then_returns_to_successor(self):
        self.assertEqual(self.choose(), 'unavailable')
        self.approve()
        self.assertEqual(self.choose(1), 'ignored')
        self.local.assert_not_called()
        nested = []

        def select(*_):
            nested.append((self.choose(), self.case.read.call_count))
            return 0

        self.picker.side_effect = select
        self.assertEqual(self.choose(), 'accepted')
        self.assertEqual(nested, [('busy', 2)])
        self.local.assert_called_once_with(fixture.NEXT)
        self.assertEqual(self.case.read.call_count, 3)
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.case.source.recorded, (fixture.FILE, SECOND))
        current = self.case.source.local_callbacks
        self.assertIsNot(current, self.case.handle)
        self.assertEqual(current.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(current.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        view = self.library.widget_episodes(*self.case.route)
        index = self.case.source.take_focus(current, self.case.route, view)
        self.assertEqual(view['items'][index]['trakt_id'], 104)

    def _withdraw_previous_during_read(self, number):
        case = self.case
        previous = Mock(return_value=None)
        snapshot = case.read.return_value

        def read(_):
            if case.read.call_count == number - 1:
                return replace(snapshot, guard=previous)
            if case.read.call_count == number:
                previous.return_value = False
            return replace(snapshot)

        case.read.side_effect = read
        return previous

    def test_post_prompt_refresh_cannot_replace_revoked_proposal(self):
        case = self.case
        previous = self._withdraw_previous_during_read(2)
        self.assertEqual(case.report(), ('watched', False))
        case.prompt.assert_called_once_with(fixture.NEXT)
        previous.return_value = None
        self.assertEqual(case.report(), ('duplicate', False))
        case.outcome.assert_called_once()
        self.assertEqual(self.choose(), 'unavailable')
        self.assertIsNone(case.following.rows(22))
        self.assertEqual(case.read.call_count, 2)
        self.local.assert_not_called()
        self.assertEqual(case.source.recorded, (fixture.FILE,))

    def test_final_refresh_cannot_replace_revoked_approval(self):
        previous = self._withdraw_previous_during_read(3)
        self.approve()
        self.assertNotEqual(self.choose(), 'accepted')
        previous.return_value = None
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.case.read.call_count, 3)
        self.case.outcome.assert_called_once()
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def check_reporter_loss(self, callback, *, reads, picks):
        self.approve()
        self.case.lose_reporter(callback, on_call=callback.call_count + 1)
        self.assertNotEqual(self.choose(), 'accepted')
        self.case.exclusive.return_value = True
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.picker.call_count, picks)
        self.assertEqual(self.case.read.call_count, reads)
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_reporter_loss_during_source_read_hides_picker(self):
        self.check_reporter_loss(self.local, reads=2, picks=0)

    def test_reporter_loss_in_picker_prevents_final_read(self):
        self.check_reporter_loss(self.picker, reads=2, picks=1)

    def test_reporter_loss_during_final_read_prevents_successor(self):
        self.check_reporter_loss(self.case.read, reads=3, picks=1)

    def test_back_spends_approval_without_third_read(self):
        self.approve()
        self.picker.return_value = -1
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.case.read.call_count, 2)
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_mismatched_episode_consumes_offer_before_source_lookup(self):
        self.approve()
        self.assertEqual(self.choose(origin=self.case.origin), 'stale')
        self.assertEqual(self.choose(), 'unavailable')
        self.local.assert_not_called()

    def test_consuming_return_retires_approval(self):
        self.approve()
        view = self.library.widget_episodes(*self.case.route)
        self.assertIsNotNone(self.case.source.take_focus(self.case.handle, self.case.route, view))
        self.assertEqual(self.choose(), 'stale')
        self.local.assert_not_called()

    def test_previous_file_hidden_in_new_batch_blocks_all_choices(self):
        self.approve()
        self.local.return_value.append(dict(self.local.return_value[0], fixture=fixture.FILE))
        self.assertNotEqual(self.choose(), 'accepted')
        self.picker.assert_not_called()
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_reread_rejects_newly_watched_successor_without_replay(self):
        self.approve()

        def change(*_):
            rows = [dict(row) for row in self.case.rows]
            rows[1].update(watched=True, aired_unwatched=False)
            self.case.read.return_value = replace(self.case.read.return_value, rows=rows)
            return 0

        self.picker.side_effect = change
        self.assertNotEqual(self.choose(), 'accepted')
        self.assertEqual(self.case.read.call_count, 3)
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_successor_refresh_can_withdraw_original_view_before_series_read(self):
        self.approve()
        following = self.case.following
        matches = following.matches

        def finish(origin, **guards):
            guard = origin._guard

            def refresh():
                result = guard()
                self.case.origin._guard = lambda: False
                return result

            origin._guard = refresh
            return matches(origin, **guards)

        following.matches = Mock(side_effect=finish)
        self.assertNotEqual(self.choose(), 'accepted')
        following.matches.assert_called_once()
        self.assertEqual(self.case.read.call_count, 2)
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_last_original_view_probe_can_revoke_series_before_read(self):
        revision = Mock(return_value=None)
        self.case.read.return_value = replace(self.case.read.return_value, guard=revision)
        self.approve()
        following = self.case.following
        matches = following.matches

        def finish(origin, **guards):
            guard = self.case.origin._guard
            probes = []

            def refresh():
                probes.append(True)
                if len(probes) == 2:
                    revision.return_value = False
                return guard()

            self.case.origin._guard = refresh
            return matches(origin, **guards)

        following.matches = finish
        self.assertNotEqual(self.choose(), 'accepted')
        self.assertIs(revision.return_value, False)
        self.assertEqual(self.case.read.call_count, 2)
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_account_switch_during_picker_stops_before_private_read(self):
        self.approve()
        self.picker.side_effect = lambda *_: setattr(self.case.source, '_account', 'synthetic-b') or 0
        self.assertNotEqual(self.choose(), 'accepted')
        self.assertEqual(self.case.read.call_count, 2)
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_correction_at_recorder_boundary_blocks_recording(self):
        self.approve()
        recorder = self.case.source._local
        current = recorder.current_handle

        def correct():
            self.case.unchanged.return_value = False
            return current()

        recorder.current_handle = Mock(side_effect=correct)
        self.assertNotEqual(self.choose(), 'accepted')
        recorder.current_handle.assert_called_once()
        self.assertEqual(self.choose(), 'unavailable')
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))

    def test_new_series_revision_after_setup_prevents_recorder_append(self):
        self.approve()
        recorder = self.case.source._local
        current = recorder.current_handle
        observations = []

        def replace_at_setup():
            observations.append(self.case.read.call_count)
            rows = [dict(row) for row in self.case.rows]
            rows[1].update(id='trakt:episode:999', trakt_id=999)
            self.case.read.return_value = replace(self.case.read.return_value, rows=rows)
            return current()

        recorder.current_handle = replace_at_setup
        self.assertNotEqual(self.choose(), 'accepted')
        self.assertEqual(observations, [2])
        self.assertEqual(self.case.read.call_count, 3)
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))
        self.assertEqual(self.choose(), 'unavailable')

    def _stop_at_final_guard(self, deliver):
        self.approve()
        guard = self.case.origin._guard
        probes = []

        def stop():
            if self.case.read.call_count == 3:
                probes.append(True)
                # Fresh series, then the two view checks around the startup clock.
                if len(probes) == 3:
                    event = self.case.source.local_callbacks.callback('onPlayBackStopped')
                    if deliver:
                        probes.append(event())
            return guard()

        self.case.origin._guard = stop
        status = self.choose()
        self.assertEqual(probes, [True] * 3 + ([EventResult.ACCEPTED] if deliver else []))
        self.assertNotEqual(status, 'accepted')
        self.assertEqual(self.case.source.recorded, (fixture.FILE,))
        self.assertEqual(self.choose(), 'unavailable')

    def test_stop_captured_in_last_guard_blocks_successor(self):
        self._stop_at_final_guard(False)

    def test_stop_delivered_in_last_guard_blocks_successor(self):
        self._stop_at_final_guard(True)
