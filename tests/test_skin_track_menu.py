"""Remote effort and manual track choice on the original synthetic local recording."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_visibility_video as visibility
from test_skin_resume import NOW, REMOTE
from test_skin_source import MOVIE
from tools import native_tracks
from tools.native_playback import EventResult
from tools.skin_progress import ProgressSnapshot


class TrackMenuTests(TestCase):
    def open(self, tracks, *, search=False):
        flow = self.flow = visibility.VisibilityTests()
        self.addCleanup(flow.doCleanups)
        flow.open(search=search, tracks=tracks)
        self.video, self.handle = flow.video, flow.handle
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)

    def track(self, picker, *, preferred=None, requested=True):
        return self.video.track(self.handle, picker, preferred=preferred, requested=requested, compact=True).state

    def test_after_measured_landing_focus_the_preferred_range_then_choose_a_duplicate_while_paused(self):
        for search in (False, True):
            with self.subTest(search=search):
                self.open(['en'] * 60 + ['private.srt', 'EN', 'ID', 'id'], search=search)
                view = ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, trakt=REMOTE)
                self.assertEqual(self.video.startup(self.handle, started_ns=0, as_of=NOW, read=lambda: view,
                                                    picker=lambda _: 0), ('resume', 2400))
                self.assertEqual(self.handle.sample(2400, 7200)(), EventResult.ACCEPTED)
                self.assertTrue(self.video.landing(self.handle, 1))
                self.assertEqual(self.handle.callback('onPlayBackPaused')(), EventResult.ACCEPTED)
                picker = Mock(side_effect=[6, 3])
                with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
                    self.assertEqual(self.track(picker, preferred='ID'), 'selected')
                    self.assertEqual(reads.call_count, 6)
                ranges, tracks = picker.call_args_list
                groups, focus = ranges.args
                self.assertEqual((len(groups), focus, groups[-1]), (7, 6, 'Tracks 61–64 · Unknown, en, id'))
                self.assertEqual(tracks.args, (('61. Unknown', '62. en', '63. id (preferred)',
                                                '64. id (preferred)'), 2))
                self.assertEqual(self.flow.source.selected_tracks, (63,))
                state = self.handle._selection.snapshot()
                self.assertEqual((state.state, state.position), ('paused', 2400))
                self.flow.stop()

    def test_short_menu_and_single_preferred_track_still_need_a_reply(self):
        self.open(['fr', 'EN'])
        picker = Mock(return_value=None)
        self.assertEqual(self.track(picker, requested=False), 'ignored')
        picker.assert_not_called()
        self.assertEqual(self.track(picker, preferred='en'), 'cancelled')
        picker.assert_called_once_with(('1. fr', '2. en (preferred)'), 1)
        self.assertEqual(self.flow.source.selected_tracks, ())

    def test_focus_uses_the_chosen_group_and_still_offers_the_last_single_track(self):
        self.open(['en'] * 10 + ['fr'])
        picker = Mock(side_effect=[1, 0])
        self.assertEqual(self.track(picker, preferred='en'), 'selected')
        first, second = picker.call_args_list
        self.assertEqual(first.args, (('Tracks 1–10 · en', 'Track 11 · fr'), 0))
        self.assertEqual(second.args, (('11. fr',), 0))
        self.assertEqual(self.flow.source.selected_tracks, (10,))

    def test_back_and_invalid_visible_indices_never_select_another_track(self):
        self.open(['en'] * 11)
        for answers, state in (([None], 'cancelled'), ([1, -1], 'cancelled'), ([True], 'invalid'),
                               ([2], 'invalid'), ([1, 1], 'invalid'), ([1, False], 'invalid')):
            with self.subTest(answers=answers):
                picker = Mock(side_effect=answers)
                self.assertEqual(self.track(picker), state)
                self.assertEqual(picker.call_count, len(answers))
                self.assertEqual(self.flow.source.selected_tracks, ())

    def test_stop_during_range_closes_the_menu_and_defers_search_return_until_delivery(self):
        self.open(['fr'] * 40, search=True)
        queued, nested = [], []

        def stop(labels, focus):
            nested.append(self.flow.change(False).state)
            queued.append(self.handle.callback('onPlayBackStopped'))
            return focus

        picker = Mock(side_effect=stop)
        self.assertEqual(self.track(picker), 'stale')
        picker.assert_called_once()
        self.assertEqual(nested, ['busy'])
        self.assertEqual(self.flow.source.selected_tracks, ())
        self.assertIsNone(self.video.take_focus(self.handle))
        self.assertEqual(queued[0](), EventResult.ACCEPTED)
        self.assertEqual(self.video.take_focus(self.handle), self.flow.card)
        self.assertIsNone(self.video.take_focus(self.handle))

    def test_changed_hidden_stream_name_blocks_the_second_prompt_before_disclosing_tracks(self):
        streams = ['en'] * 10 + ['one.srt']
        self.open(streams)

        def change(labels, focus):
            streams[-1] = 'other.srt'
            return 1

        picker = Mock(side_effect=change)
        self.assertEqual(self.track(picker), 'stale')
        picker.assert_called_once_with(('Tracks 1–10 · en', 'Track 11 · Unknown'), 0)
        self.assertEqual(self.flow.source.selected_tracks, ())
