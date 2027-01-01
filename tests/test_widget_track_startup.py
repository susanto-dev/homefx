"""Saved Video subtitle actions on changing and immutable recording fixtures."""
from functools import partial
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_provider_resume as resume
from tools import native_tracks
from tools.widget_resume import resume_local, resume_provider
from tools.widget_source import WidgetSource
from tools.widget_subtitles import select_subtitle


class SavedTrackStartupTests(TestCase):
    def start(self, route, streams):
        flow = resume.WidgetProviderResumeTests()
        self.addCleanup(flow.doCleanups)
        recorder = partial(WidgetSource, tracks=streams, media_tracks=streams, cloud_tracks=streams)
        with patch.object(resume, 'WidgetSource', recorder):
            flow.setUp()
        self.addCleanup(flow.tearDown)
        flow.start(route)
        self.flow = flow
        self.player = flow.source.track_player(flow.handle)
        self.offer = resume_local if route == 'local' else resume_provider

    def choose(self, picker, *, requested=True):
        return select_subtitle(self.flow.source, self.flow.handle, picker, requested=requested, compact=True)

    def test_invalid_refresh_ends_startup_but_allows_a_fresh_manual_pick_after_repair(self):
        for route, invalid in (('local', ['en'] * 65), ('direct', [None]), ('cloud', ['x' * 257])):
            with self.subTest(route=route):
                streams = ['en', 'id']
                self.start(route, streams)
                streams[:] = invalid
                picker = Mock(return_value=1)
                self.assertEqual(self.choose(picker), 'unavailable')
                picker.assert_not_called()
                self.assertEqual(self.player.selected, [])
                streams[:] = ['en', 'id']
                self.assertEqual(self.flow.decide(self.offer), resume.STALE)
                self.flow.read.assert_not_called()
                self.flow.prompt.assert_not_called()
                self.assertEqual(self.choose(picker), 'selected')
                picker.assert_called_once_with(('1. en', '2. id'), 0)
                self.assertEqual(self.player.selected, [1])

    def test_ignored_or_busy_request_leaves_the_original_offer_available(self):
        streams = ['en']
        self.start('local', streams)
        streams[:] = [None]
        picker = Mock()
        self.assertEqual(self.choose(picker, requested=1), 'ignored')
        with self.flow.source._menu._lock:
            self.assertEqual(self.choose(picker), 'busy')
        picker.assert_not_called()
        streams[:] = ['en']
        self.assertEqual(self.flow.decide(self.offer), ('resume', 2400))
        self.flow.prompt.assert_called_once()

    def test_full_immutable_menu_validates_once_outside_the_native_reader(self):
        self.start('direct', ('en',) * 63 + ('id',))
        picker = Mock(side_effect=[6, 3])
        with (patch('tools.widget_subtitles._snapshot', wraps=native_tracks._snapshot) as snapshots,
              patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads):
            self.assertEqual(self.choose(picker), 'selected')
        self.assertEqual([len(call.args[0]) for call in picker.call_args_list], [7, 4])
        self.assertEqual(self.player.selected, [63])
        self.assertEqual(reads.call_count, 6)
        self.assertEqual(snapshots.call_count, 1)

    def test_replacement_tuple_with_changed_hidden_name_blocks_the_track_page(self):
        self.start('local', ('en',) * 10 + ('first.srt',))

        def replace(labels, focus):
            self.player.tracks = ('en',) * 10 + ('second.srt',)
            return 1

        picker = Mock(side_effect=replace)
        self.assertEqual(self.choose(picker), 'stale')
        picker.assert_called_once_with(('Tracks 1–10 · en', 'Track 11 · Unknown'), 0)
        self.assertEqual(self.player.selected, [])
