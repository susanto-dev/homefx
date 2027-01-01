"""A saved Video stream fixture belongs to one accepted title and file."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_replay as episodes
import test_widget_next_choice as following
import test_widget_provider_tracks as provider
from tools.native_playback import EventResult
from tools.widget_resume import resume_local
from tools.widget_source import WidgetSource
from tools.widget_subtitles import select_subtitle


class WidgetTrackReplacementTests(TestCase):
    def setUp(self):
        flow = self.flow = episodes.EpisodeReplayTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.source = self.source_with_tracks()

    @staticmethod
    def source_with_tracks():
        return WidgetSource(4, lambda: False, lambda: 4, tracks=['en', 'id'], media_tracks=['fr', 'de'],
                            account='synthetic-account')

    def start(self, episode, *, direct=False, name='one', cancel=False):
        origin = self.flow.reopen(episode)
        path = ('https://media.example/' if direct else '/homefx-rehearsal/') + name + '.mkv'
        reader = Mock(return_value=[dict(identity=origin.identity, authorized=True, generation=4, fixture=path)])
        status = self.source.discover(origin, requested=True, scope='supplied' if direct else 'local',
                                      local=reader, supplied=reader, cloud=self.fail,
                                      picker=lambda *_: -1 if cancel else 0)
        reader.assert_called_once_with(origin.identity)
        if cancel:
            self.assertEqual(status, 'cancelled')
            return
        self.assertEqual(status, 'accepted')
        handle = self.source.media_callbacks if direct else self.source.local_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        return handle

    def stop(self, handle):
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

    def unavailable(self, source, handle):
        picker = Mock(return_value=1)
        player = source.track_player(handle)
        with patch.object(player, 'getAvailableSubtitleStreams') as streams:
            result = select_subtitle(source, handle, picker, requested=True)
        self.assertEqual(result, 'unavailable')
        streams.assert_not_called()
        picker.assert_not_called()
        self.assertEqual(player.getAvailableSubtitleStreams(), ())

    def test_unopened_tracks_do_not_follow_episode_correction_or_changed_file(self):
        for direct in (False, True):
            with self.subTest(direct=direct):
                self.stop(self.start(103, direct=direct))
                for episode, name in ((501, 'one'), (103, 'two')):
                    handle = self.start(episode, direct=direct, name=name)
                    self.unavailable(self.source, handle)
                    self.stop(handle)
                handle = self.start(103, direct=direct)
                picker = Mock(return_value=1)
                self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'selected')
                labels = ('1. fr', '2. de') if direct else ('1. en', '2. id')
                picker.assert_called_once_with(labels)
                self.assertEqual(self.source.track_player(handle).selected, [1])
                self.stop(handle)

    def test_cancelled_choice_cannot_bind_tracks_and_fresh_recorder_can_use_correction(self):
        self.start(103, cancel=True)
        handle = self.start(501)
        self.assertEqual(select_subtitle(self.source, handle, lambda _: 1, requested=True), 'selected')
        self.stop(handle)
        handle = self.start(103)
        self.unavailable(self.source, handle)
        self.stop(handle)
        self.source = self.source_with_tracks()
        handle = self.start(103)
        self.assertEqual(select_subtitle(self.source, handle, lambda _: 0, requested=True), 'selected')

    def test_next_cannot_present_the_finished_episode_tracks_or_reopen_startup(self):
        flow = following.WidgetNextChoiceTests()
        self.addCleanup(flow.doCleanups)
        with patch.object(following.fixture, 'WidgetSource', return_value=self.source):
            flow.setUp()
        flow.approve()
        self.assertEqual(flow.choose(), 'accepted')
        handle = self.source.local_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.unavailable(self.source, handle)
        self.assertEqual(self.source._local.selected, [])
        read = Mock()
        self.assertEqual(resume_local(self.source, handle, started_ns=0, as_of=flow.case.read.return_value.as_of,
                                      read=read, prompt=self.fail), ('stale', None))
        read.assert_not_called()
        self.assertEqual(flow.case.read.call_count, 3)

    def test_cloud_tracks_cannot_transfer_to_another_title_at_the_same_download(self):
        flow = provider.WidgetProviderTrackTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.addCleanup(flow.tearDown)
        self.stop(flow.choose(cloud=True))
        flow.movie = self.flow.reopen(103)
        handle = flow.choose(cloud=True)
        self.unavailable(flow.source, handle)
        self.assertEqual(flow.source._sink.selected, [])
