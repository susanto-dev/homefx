"""A tagged saved movie can select a local subtitle stream without a second play."""
from unittest import TestCase
from unittest.mock import Mock

from test_native_playback import FIXTURE
from test_native_selection import source
from widget_fixtures import WidgetDirectoryFixture

from tools.list_origin import ListOrigin
from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventResult, PlaybackResult


class EmbeddedTrackTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.view = self.library.widget_list(self.ref)
        self.record = Mock(return_value=None)
        self.read = Mock(return_value=['eng', 'private/file.srt', 'ENG'])
        self.select = Mock(return_value=None)
        self.adapter = self.recorder(read_tracks=self.read, record_track=self.select)

    def recorder(self, **options):
        return RecordingAdapter(4, lambda: False, lambda: 4, record=self.record,
                                playing_file=lambda: FIXTURE, position=lambda: 25, duration=lambda: 100,
                                **options)

    def start(self):
        row = ListOrigin(self.ref, self.view, 0)
        result = self.adapter.session.choose(row.identity, [source(identity=row.identity)], lambda _: 0, origin=row)
        self.assertEqual(result, PlaybackResult.ACCEPTED)
        tags = (self.record.call_args.args[1],)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=tags)(), EventResult.ACCEPTED)
        return tags

    def choose(self, tags, picker):
        return self.adapter.select_subtitle(picker, requested=True, preferred='eng', origins=tags)

    def test_cancel_then_choose_second_english_track_and_return_after_reorder(self):
        calls = list(self.calls)
        tags = self.start()
        cancel = Mock(return_value=-1)
        self.assertEqual(self.choose(tags, cancel), 'cancelled')
        cancel.assert_called_once_with(('1. eng (preferred)', '2. Unknown', '3. eng (preferred)'))
        self.select.assert_not_called()
        self.assertEqual(self.choose(tags, lambda _: 2), 'selected')
        self.select.assert_called_once_with(2, tags[0])
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
        self.assertEqual(self.calls, calls)
        self.items.reverse()
        fresh = self.reopen().widget_list(self.ref)
        self.assertEqual(self.adapter.return_index(self.ref, fresh, origins=tags), 1)
        self.record.assert_called_once_with(FIXTURE, tags[0])

    def test_only_explicit_replay_tag_reaches_track_reader(self):
        old = self.start()
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=old)(), EventResult.ACCEPTED)
        tags = self.start()
        picker = Mock(return_value=0)
        for origins in ((), old, tags + old):
            self.assertEqual(self.choose(origins, picker), 'stale')
        self.assertEqual(self.adapter.select_subtitle(picker, requested=False, origins=tags), 'ignored')
        self.read.assert_not_called()
        picker.assert_not_called()
        self.assertEqual(self.choose(tags, picker), 'selected')
        self.select.assert_called_once_with(0, tags[0])

    def test_visibility_is_optional_and_cannot_follow_the_same_file_into_a_replay(self):
        self.assertEqual(self.adapter.set_subtitle_visibility(True, requested=True, origins=self.start()),
                         'unavailable')
        visibility = Mock(return_value=None)
        self.adapter = self.recorder(record_visibility=visibility)
        previous = self.start()
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=previous)(), EventResult.ACCEPTED)
        tags = self.start()
        for origins in ((), previous, previous + tags, tags * 2):
            self.assertEqual(self.adapter.set_subtitle_visibility(True, requested=True, origins=origins), 'stale')
        visibility.assert_not_called()
        self.assertEqual(self.adapter.set_subtitle_visibility(False, requested=True, origins=tags), 'recorded')
        visibility.assert_called_once_with(False, tags[0])
        self.read.assert_not_called()
        self.select.assert_not_called()

    def test_no_streams_or_missing_fixtures_never_prompt(self):
        for kwargs in ({'read_tracks': self.read}, {'record_track': self.select}):
            with self.assertRaises(ValueError):
                self.recorder(**kwargs)
        self.read.return_value = []
        picker = Mock(return_value=0)
        self.assertEqual(self.choose(self.start(), picker), 'unavailable')
        self.adapter = self.recorder()
        self.assertEqual(self.choose(self.start(), picker), 'unavailable')
        picker.assert_not_called()
        self.select.assert_not_called()

    def test_withdrawing_saved_list_on_last_stream_read_vetoes_setter(self):
        tags = self.start()

        def read():
            if self.read.call_count == 4:
                self.preferences.save('synthetic-a', [])
            return ['eng']

        self.read.side_effect = read
        self.assertEqual(self.choose(tags, lambda _: 0), 'stale')
        self.assertEqual(self.read.call_count, 4)
        self.select.assert_not_called()

    def test_stop_captured_between_final_reads_prevents_selection(self):
        tags = self.start()
        pending = []

        def read():
            if self.read.call_count == 3:
                pending.append(self.adapter.capture('onPlayBackStopped', origins=tags))
            return ['eng']

        self.read.side_effect = read
        self.assertEqual(self.choose(tags, lambda _: 0), 'stale')
        self.select.assert_not_called()
        self.assertEqual(pending.pop()(), EventResult.ACCEPTED)

    def test_replaced_control_cannot_take_choice_or_leave_the_original_armed(self):
        tags = self.start()
        player = self.adapter._player
        original = player.setSubtitleStream
        replacement = Mock(return_value=None)

        def swap(_):
            player.setSubtitleStream = replacement
            return 0

        self.assertEqual(self.choose(tags, swap), 'stale')
        replacement.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'unrequested_track'):
            original(0)
        self.select.assert_not_called()

    def test_stop_inside_setter_leaves_single_uncertain_choice(self):
        tags = self.start()

        def stop(index, tag):
            self.adapter.capture('onPlayBackStopped', origins=(tag,))()

        self.select.side_effect = stop
        self.assertEqual(self.choose(tags, lambda _: 1), 'uncertain')
        self.select.assert_called_once_with(1, tags[0])

    def test_stream_reader_cannot_spend_an_armed_choice_before_revalidation(self):
        tags = self.start()

        def read():
            if self.read.call_count == 3:
                self.adapter._player.setSubtitleStream(0)
            return ['eng']

        self.read.side_effect = read
        self.assertEqual(self.choose(tags, lambda _: 0), 'unavailable')
        self.select.assert_not_called()

    def test_final_saved_row_check_cannot_change_the_selected_language(self):
        tags = self.start()
        origin = self.adapter.session._origin
        original = origin._guard

        def change_language():
            original()
            if self.read.call_count == 4 and not self.select.called:
                self.read.return_value[0] = 'esp'

        origin._guard = change_language
        self.assertEqual(self.choose(tags, lambda _: 0), 'stale')
        self.select.assert_not_called()

    def test_swapped_reader_during_initial_file_poll_never_runs(self):
        armed = False
        replacement = Mock(return_value=['eng'])

        def file():
            if armed:
                self.adapter._player.getAvailableSubtitleStreams = replacement
            return FIXTURE

        self.adapter = RecordingAdapter(4, lambda: False, lambda: 4, record=self.record,
                                        playing_file=file, position=lambda: 25, duration=lambda: 100,
                                        read_tracks=self.read, record_track=self.select)
        tags = self.start()
        armed = True
        self.assertEqual(self.choose(tags, lambda _: 0), 'stale')
        replacement.assert_not_called()
        self.select.assert_not_called()
