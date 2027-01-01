"""A narrowed track picker still belongs to exactly one tagged recording."""
from unittest import TestCase
from unittest.mock import Mock

import test_native_adapter_tracks as saved
import test_native_compact_tracks as compact
from tools.native_playback import EventResult


class RecordingLanguageTests(TestCase):
    def recording(self):
        case = compact.CompactTrackTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def test_same_paused_bookmark_and_duplicate_index_with_one_less_prompt_and_sample_pair(self):
        for code, replies, menus, reads in ((None, [6, 3], [7, 4], 8), ('iD', [1], [2], 6)):
            with self.subTest(code=code):
                case = self.recording()
                self.assertEqual(case.resume(), ('resume', 25))
                self.assertTrue(case.adapter.observe_landing(1, origins=case.tags))
                case.event('onPlayBackPaused')
                picker = Mock(side_effect=replies)
                result = case.adapter.select_subtitle(picker, requested=True, origins=case.tags,
                                                       preferred='ID', compact=True, language=code)
                self.assertEqual(result, 'selected')
                self.assertEqual([len(call.args[0]) for call in picker.call_args_list], menus)
                if code:
                    picker.assert_called_once_with(('63. id (preferred)', '64. id (preferred)'), 0)
                case.selected.assert_called_once_with(63, case.tags[0])
                self.assertEqual(case.read.call_count, reads)
                case.event('onPlayBackStopped')
                self.assertEqual(case.adapter.session.current.stopped_bookmark()['position'], 25)
                case.record.assert_called_once()

    def test_wrong_origin_or_invalid_language_cannot_consume_startup_or_read_tracks(self):
        case = self.recording()
        picker = Mock(return_value=0)
        for origins in ((), (object(),), case.tags * 2):
            self.assertEqual(case.adapter.select_subtitle(picker, requested=True, origins=origins,
                                                           compact=True, language='en'), 'stale')
        for code, enabled in (('id', False), ('id-ID', True), (True, True), ('éé', True), ('', True)):
            self.assertEqual(case.adapter.select_subtitle(picker, requested=True, origins=case.tags,
                                                           compact=enabled, language=code), 'invalid')
        self.assertEqual(case.adapter.select_subtitle(picker, requested=False, origins=case.tags,
                                                       compact=True, language='id'), 'ignored')
        picker.assert_not_called()
        case.read.assert_not_called()
        case.selected.assert_not_called()
        self.assertEqual(case.resume(), ('resume', 25))

    def test_miss_and_back_close_startup_without_fallback_or_setter(self):
        for code, expected in (('fr', 'no_match'), ('en', 'cancelled')):
            case = self.recording()
            picker = Mock(return_value=None)
            self.assertEqual(case.adapter.select_subtitle(picker, requested=True, origins=case.tags,
                                                           compact=True, language=code), expected)
            if code == 'fr':
                picker.assert_not_called()
            else:
                picker.assert_called_once_with(('62. en',), 0)
            self.assertEqual(case.read.call_count, 2)
            case.selected.assert_not_called()
            self.assertEqual(case.resume(), ('stale', None))
            case.activity.assert_not_called()

    def test_hidden_stream_change_during_range_invalidates_filtered_choice(self):
        case = self.recording()

        def change(labels, focus):
            case.streams[-1] = 'en'
            return 0

        picker = Mock(side_effect=change)
        self.assertEqual(case.adapter.select_subtitle(picker, requested=True, origins=case.tags,
                                                       compact=True, language='eng'), 'stale')
        picker.assert_called_once()
        case.selected.assert_not_called()

    def test_saved_list_withdrawal_after_choice_vetoes_setter(self):
        case = saved.EmbeddedTrackTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        tags = case.start()

        def withdraw():
            if case.read.call_count == 4:
                case.preferences.save('synthetic-a', [])
            return ['eng', 'private.srt', 'ENG']

        case.read.side_effect = withdraw
        picker = Mock(return_value=1)
        self.assertEqual(case.adapter.select_subtitle(picker, requested=True, origins=tags,
                                                       compact=True, language='ENG'), 'stale')
        picker.assert_called_once_with(('1. eng', '3. eng'), 0)
        self.assertEqual(case.read.call_count, 4)
        case.select.assert_not_called()
