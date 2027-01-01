"""Compact track choices on validated and changing local recordings."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_track_fixtures as tracks
import test_skin_tracks as single
from test_skin_resume import NOW, REMOTE
from test_skin_source import FILE, MOVIE, local
from tools import native_tracks
from tools.skin_progress import ProgressSnapshot
from tools.skin_resume import resume_local
from tools.skin_source import SkinSource
from tools.skin_subtitles import select_subtitle
from tools.skin_tabs import SkinTabs
from tools.skin_tracks import LocalTracks


class TrackSnapshotTests(TestCase):
    def open(self, streams):
        flow = tracks.TrackFixtureTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        fixture = LocalTracks(MOVIE.copy(), FILE, streams)
        tabs = SkinTabs(flow.editor, cancelled=lambda: False, track_fixtures=(fixture,))
        self.card = tabs.press('down')
        panel = tabs.press('select').panel
        self.video = tabs.video
        state, self.handle = self.video.request(panel, requested=True, scope='local',
                                                local=lambda title: [local(title)], prompt=lambda _: 0)
        self.assertEqual(state, 'accepted')
        self.handle.callback('onAVStarted')()

    def choose(self, picker):
        return self.video.track(self.handle, picker, requested=True, compact=True).state

    def test_correct_range_without_rescanning_the_same_frozen_streams_in_each_card_guard(self):
        self.open(('en',) * 62 + ('ID', 'id'))
        picker = Mock(side_effect=[0, ('range', 6), 3])
        with (patch('tools.skin_tracks._snapshot', wraps=native_tracks._snapshot) as catalogue,
              patch('tools.skin_subtitles._snapshot', wraps=native_tracks._snapshot) as player,
              patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads):
            self.assertEqual(self.choose(picker), 'selected')
        self.assertEqual([len(call.args[0]) for call in picker.call_args_list], [7, 10, 4])
        self.assertEqual(self.video._source.selected_tracks, (63,))
        self.assertEqual(reads.call_count, 6)
        self.assertLessEqual(catalogue.call_count + player.call_count, 1)
        self.handle.callback('onPlayBackStopped')()
        self.assertEqual(self.video.take_focus(self.handle), self.card)

    def test_changing_a_hidden_stream_during_correction_blocks_the_last_page(self):
        streams = ['en'] * 63 + ['first.srt']
        self.open(streams)

        def change(labels, focus):
            if len(labels) == 7:
                return 0
            streams[-1] = 'second.srt'
            return 'range', 6

        picker = Mock(side_effect=change)
        self.assertEqual(self.choose(picker), 'stale')
        self.assertEqual(picker.call_count, 2)
        self.assertEqual(self.video._source.selected_tracks, ())

    def test_replacing_a_tuple_with_identical_labels_blocks_the_next_menu(self):
        flow = single.SkinTrackTests()
        flow.setUp()
        flow.source = SkinSource(flow.rows, lambda: False, tracks=('en',) * 10 + ('one.srt',))
        handle = flow.start()

        def replace(labels, focus):
            flow.source._recorder.tracks = ('en',) * 10 + ('two.srt',)
            return 1

        picker = Mock(side_effect=replace)
        result = select_subtitle(flow.source, handle, picker, requested=True, compact=True)
        self.assertEqual(result.state, 'stale')
        picker.assert_called_once_with(('Tracks 1–10 · en', 'Track 11 · Unknown'), 0)
        self.assertEqual(flow.source.selected_tracks, ())

    def test_unavailable_oversized_list_closes_startup_even_after_repair(self):
        flow = single.SkinTrackTests()
        flow.setUp()
        handle = flow.start()
        flow.tracks[:] = ['en'] * 65
        picker = Mock(return_value=0)
        self.assertEqual(flow.select(handle, picker).state, 'unavailable')
        picker.assert_not_called()
        flow.tracks.pop()
        read = Mock(return_value=ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, trakt=REMOTE))
        self.assertEqual(resume_local(flow.source, handle, started_ns=0, as_of=NOW, read=read,
                                      prompt=picker), ('stale', None))
        read.assert_not_called()
        picker.assert_not_called()
        self.assertEqual(flow.source.selected_tracks, ())

    def test_changed_catalogue_closes_startup_even_after_repair(self):
        for replacement in (['id'] * 64, ['en'] * 64 + ['id']):
            with self.subTest(size=len(replacement)):
                streams = ['en'] * 64
                self.open(streams)
                streams[:] = replacement
                picker = Mock(return_value=0)
                self.assertEqual(self.choose(picker), 'stale')
                streams[:] = ['en'] * 64
                read = Mock(return_value=ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, trakt=REMOTE))
                self.assertEqual(resume_local(self.video._source, self.handle, started_ns=0, as_of=NOW,
                                              read=read, prompt=picker), ('stale', None))
                read.assert_not_called()
                picker.assert_not_called()
                self.assertEqual(self.video._source.selected_tracks, ())
