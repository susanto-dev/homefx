"""Select an embedded track by remote after a tagged recording has started."""
from unittest import TestCase
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE
from test_native_selection import source
from test_resume_prompt import NOW

from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventResult, PlaybackResult
from tools.resume_choice import Activity
from tools.resume_prompt import ResumeView


class CompactTrackTests(TestCase):
    def setUp(self):
        self.streams = ['eng'] * 60 + ['private/title.srt', 'en', 'ID', 'id']
        self.read = Mock(side_effect=lambda: self.streams.copy())
        self.selected = Mock(return_value=None)
        self.record = Mock(return_value=None)
        self.adapter = RecordingAdapter(4, lambda: False, lambda: 4, record=self.record,
                                        playing_file=lambda: FIXTURE, position=lambda: 25, duration=lambda: 100,
                                        read_tracks=self.read, record_track=self.selected, resume_account='synthetic-a')
        self.assertEqual(self.adapter.session.choose(MOVIE, [source()], lambda _: 0), PlaybackResult.ACCEPTED)
        self.tags = (self.record.call_args.args[1],)
        self.event('onAVStarted')
        pause = Activity('synthetic-a', 4, MOVIE, 'cut', 100, NOW, 25, True)
        self.activity = Mock(return_value=ResumeView('synthetic-a', FIXTURE, 'cut', 100, None, pause))

    def event(self, name):
        self.assertEqual(self.adapter.capture(name, origins=self.tags)(), EventResult.ACCEPTED)

    def resume(self):
        return self.adapter.resume(started_ns=0, as_of=NOW, read=self.activity, prompt=lambda *_: 0, origins=self.tags)

    def choose(self, picker, *, compact=True):
        return self.adapter.select_subtitle(picker, requested=True, preferred='ID', origins=self.tags, compact=compact)

    def test_duplicate_in_last_range_preserves_measured_resume_while_paused(self):
        self.assertEqual(self.resume(), ('resume', 25))
        self.assertTrue(self.adapter.observe_landing(1, origins=self.tags))
        self.event('onPlayBackPaused')
        picker = Mock(side_effect=[6, 3])
        self.assertEqual(self.choose(picker), 'selected')
        ranges, page = picker.call_args_list
        labels, focus = ranges.args
        self.assertEqual((len(labels), focus, labels[6]), (7, 6, 'Tracks 61–64 · Unknown, en, id'))
        self.assertEqual(page.args, (('61. Unknown', '62. en', '63. id (preferred)', '64. id (preferred)'), 2))
        self.selected.assert_called_once_with(63, self.tags[0])
        self.assertEqual(self.read.call_count, 8)
        self.event('onPlayBackStopped')
        self.assertEqual(self.adapter.session.current.stopped_bookmark()['position'], 25)
        self.record.assert_called_once_with(FIXTURE, self.tags[0])

    def test_back_closes_startup_resume_and_bad_visible_indices_never_reach_setter(self):
        for answers, result in (([None], 'cancelled'), ([6, -1], 'cancelled'),
                                ([7], 'invalid'), ([6, 4], 'invalid'), ([6, False], 'invalid')):
            with self.subTest(answers=answers):
                picker = Mock(side_effect=answers)
                self.assertEqual(self.choose(picker), result)
                self.assertEqual(picker.call_count, len(answers))
        self.selected.assert_not_called()
        self.assertEqual(self.resume(), ('stale', None))
        self.activity.assert_not_called()

    def test_detached_reader_change_between_ranges_is_private_even_for_same_display_label(self):
        def change(labels, focus):
            self.streams[60] = 'another/file.srt'
            return focus

        picker = Mock(side_effect=change)
        self.assertEqual(self.choose(picker), 'stale')
        picker.assert_called_once()
        self.assertNotIn('.srt', repr(picker.call_args))
        self.selected.assert_not_called()

    def test_stop_during_range_does_not_reopen_the_player_or_read_the_next_page(self):
        pending = []

        def stop(labels, focus):
            pending.append(self.adapter.capture('onPlayBackStopped', origins=self.tags))
            return focus

        picker = Mock(side_effect=stop)
        self.assertEqual(self.choose(picker), 'stale')
        picker.assert_called_once()
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)
        self.selected.assert_not_called()

    def test_flat_picker_still_takes_one_reply_for_all_64_tracks(self):
        picker = Mock(return_value=63)
        self.assertEqual(self.choose(picker, compact=False), 'selected')
        picker.assert_called_once()
        (labels,) = picker.call_args.args
        self.assertEqual(len(labels), 64)
        self.selected.assert_called_once_with(63, self.tags[0])
        self.assertEqual(self.read.call_count, 6)

    def test_ten_tracks_need_one_prompt_and_no_additional_reads(self):
        self.streams = ['eng'] * 9 + ['id']
        picker = Mock(return_value=9)
        self.assertEqual(self.choose(picker), 'selected')
        picker.assert_called_once()
        labels, focus = picker.call_args.args
        self.assertEqual((len(labels), focus), (10, 9))
        self.selected.assert_called_once_with(9, self.tags[0])
        self.assertEqual(self.read.call_count, 6)
