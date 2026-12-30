"""Return from a simulated subtitle dialog to the original saved movie row."""
from unittest import TestCase
from unittest.mock import Mock

from test_native_playback import FIXTURE
from test_native_selection import source
from widget_fixtures import WidgetDirectoryFixture

from tools.list_origin import ListOrigin
from tools.native_adapter import RecordingAdapter
from tools.native_playback import EventResult, PlaybackResult


class AdapterReturnTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.view = self.library.widget_list(self.ref)
        self.record = Mock(return_value=None)
        self.adapter = RecordingAdapter(4, lambda: False, lambda: 4, record=self.record,
                                        playing_file=lambda: FIXTURE, position=lambda: 25, duration=lambda: 100)

    def start(self):
        row = ListOrigin(self.ref, self.view, 0)
        result = self.adapter.session.choose(row.identity, [source(identity=row.identity)], lambda _: 0, origin=row)
        self.assertEqual(result, PlaybackResult.ACCEPTED)
        tags = (self.record.call_args.args[1],)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=tags)(), EventResult.ACCEPTED)
        return tags

    def test_cancelled_search_keeps_position_and_delivered_stop_finds_reordered_movie_once(self):
        calls = list(self.calls)
        tags = self.start()
        self.assertEqual(self.adapter.sample(origins=tags), EventResult.ACCEPTED)

        def cancel():
            self.assertEqual(self.adapter.capture('onPlayBackPaused', origins=tags)(), EventResult.ACCEPTED)
            self.assertEqual(self.adapter.capture('onPlayBackResumed', origins=tags)(), EventResult.ACCEPTED)
            return 'cancelled'

        dialog = Mock(side_effect=cancel)
        self.assertEqual(self.adapter.search_subtitles(dialog, requested=True, origins=tags), 'cancelled')
        dialog.assert_called_once_with()
        state = self.adapter.session.current.snapshot()
        self.assertEqual((state.state, state.position), ('playing', 25))
        stop = self.adapter.capture('onPlayBackStopped', origins=tags)
        self.assertEqual(self.adapter.search_subtitles(dialog, requested=True, origins=tags), 'stale')
        dialog.assert_called_once_with()
        self.assertIsNone(self.adapter.return_index(self.ref, self.view, origins=tags))
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(self.calls, calls)
        self.items.reverse()
        fresh = self.reopen().widget_list(self.ref)
        calls = list(self.calls)
        self.assertEqual(self.adapter.return_index(self.ref, fresh, origins=tags), 1)
        self.assertIsNone(self.adapter.return_index(self.ref, fresh, origins=tags))
        self.assertEqual(self.calls, calls)
        self.record.assert_called_once_with(FIXTURE, tags[0])

    def test_delayed_controls_cannot_open_dialog_or_consume_same_file_replay_return(self):
        old = self.start()
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=old)(), EventResult.ACCEPTED)
        replay = self.start()
        dialog = Mock(return_value='selected')
        self.assertEqual(self.adapter.search_subtitles(dialog, requested=False, origins=replay), 'ignored')
        for tags in ((), old, old + replay):
            self.assertEqual(self.adapter.search_subtitles(dialog, requested=True, origins=tags), 'stale')
        dialog.assert_not_called()

        def stop_during_dialog():
            self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=replay)(), EventResult.ACCEPTED)
            self.assertIsNone(self.adapter.return_index(self.ref, self.view, origins=replay))
            return 'selected'

        self.assertEqual(self.adapter.search_subtitles(stop_during_dialog, requested=True, origins=replay), 'stale')
        fresh = self.reopen().widget_list(self.ref)
        for tags in ((), old, old + replay):
            self.assertIsNone(self.adapter.return_index(self.ref, fresh, origins=tags))
        self.assertEqual(self.adapter.return_index(self.ref, fresh, origins=replay), 0)
        self.assertEqual(self.record.call_count, 2)

    def test_detached_callbacks_at_dialog_entry_or_exit_veto_search(self):
        armed = False

        def file():
            if armed:
                self.adapter.session._callbacks = None
            return FIXTURE

        self.adapter = RecordingAdapter(4, lambda: False, lambda: 4, record=self.record,
                                        playing_file=file, position=lambda: 25, duration=lambda: 100)
        tags = self.start()
        armed = True
        dialog = Mock(return_value='selected')
        self.assertEqual(self.adapter.search_subtitles(dialog, requested=True, origins=tags), 'stale')
        dialog.assert_not_called()

    def test_detached_controls_discard_selection(self):
        tags = self.start()

        def dialog():
            self.adapter.session._controls = None
            return 'selected'

        self.assertEqual(self.adapter.search_subtitles(dialog, requested=True, origins=tags), 'stale')

    def test_saved_list_withdrawal_blocks_search(self):
        tags = self.start()
        self.preferences.save('synthetic-a', [])
        dialog = Mock(return_value='selected')
        self.assertEqual(self.adapter.search_subtitles(dialog, requested=True, origins=tags), 'stale')
        dialog.assert_not_called()

    def test_interactive_view_switch_before_dialog_vetoes_search(self):
        generation = 4
        self.adapter = RecordingAdapter(4, lambda: False, lambda: generation, record=self.record,
                                        playing_file=lambda: FIXTURE, position=lambda: 25, duration=lambda: 100)
        tags = self.start()
        row = self.adapter.session._origin
        original = row._guard

        def probe():
            nonlocal generation
            original()
            if guard.call_count == 2:
                generation = 5

        guard = Mock(side_effect=probe)
        row._guard = guard
        dialog = Mock(return_value='selected')
        self.assertEqual(self.adapter.search_subtitles(dialog, requested=True, origins=tags), 'stale')
        dialog.assert_not_called()

    def test_view_change_on_return_blocks_old_profile_focus(self):
        generation = 4
        self.adapter = RecordingAdapter(4, lambda: False, lambda: generation, record=self.record,
                                        playing_file=lambda: FIXTURE, position=lambda: 25, duration=lambda: 100)
        tags = self.start()
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
        fresh = self.reopen().widget_list(self.ref)
        original = fresh['guard']

        def switch():
            nonlocal generation
            original()
            generation = 5

        fresh['guard'] = switch
        self.assertIsNone(self.adapter.return_index(self.ref, fresh, origins=tags))
