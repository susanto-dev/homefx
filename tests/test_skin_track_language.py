"""Explicit language narrowing on the synthetic Home and Search recording."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_track_menu as menu
from tools import native_tracks


class TrackLanguageTests(TestCase):
    def open(self, streams, *, search=False):
        case = self.case = menu.TrackMenuTests()
        self.addCleanup(case.doCleanups)
        case.open(streams, search=search)

    def choose(self, picker, language, *, preferred=None, compact=True, requested=True):
        return self.case.video.track(self.case.handle, picker, requested=requested, compact=compact,
                                     preferred=preferred, language=language).state

    def test_duplicate_on_last_page_needs_one_reply_without_renumbering_streams(self):
        streams = ['ID'] + ['en'] * 61 + ['private.srt', 'id']
        for search in (False, True):
            with self.subTest(search=search):
                self.open(streams, search=search)
                ordinary = Mock(side_effect=[6, 3])
                narrowed = Mock(return_value=1)
                with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
                    self.assertEqual(self.case.track(ordinary, preferred='id'), 'selected')
                    self.assertEqual([len(call.args[0]) for call in ordinary.call_args_list], [7, 4])
                    self.assertEqual(reads.call_count, 6)
                    reads.reset_mock()
                    self.assertEqual(self.choose(narrowed, 'Id', preferred='id'), 'selected')
                    narrowed.assert_called_once_with(('1. id (preferred)', '64. id (preferred)'), 0)
                    self.assertEqual(reads.call_count, 6)
                self.assertEqual(self.case.flow.source.selected_tracks, (63, 63))
                self.case.flow.stop()

    def test_many_matches_still_have_bounded_ranges_and_keep_sparse_original_numbers(self):
        self.open(['fr', 'Eng'] * 21)
        picker = Mock(side_effect=[2, 0])
        self.assertEqual(self.choose(picker, 'ENG', preferred='fr'), 'selected')
        ranges, tracks = picker.call_args_list
        self.assertEqual(ranges.args, (('Matches 1–10 · eng', 'Matches 11–20 · eng', 'Match 21 · eng'), 0))
        self.assertEqual(tracks.args, (('42. eng',), 0))
        self.assertEqual(self.case.flow.source.selected_tracks, (41,))

    def test_missing_code_does_not_fall_back_to_hint_unknown_or_similar_code(self):
        self.open(['en', 'English', 'eng.srt', 'de'])
        picker = Mock(return_value=0)
        with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
            self.assertEqual(self.choose(picker, 'eng', preferred='de'), 'no_match')
            self.assertEqual(reads.call_count, 2)
            for invalid in (True, 'en-US', 'Eng ', '', 'åä', 'en.srt'):
                self.assertEqual(self.choose(picker, invalid), 'invalid')
            self.assertEqual(self.choose(picker, 'en', compact=False), 'invalid')
            self.assertEqual(self.choose(picker, 'en', requested=False), 'ignored')
            self.assertEqual(reads.call_count, 2)
        picker.assert_not_called()
        self.assertEqual(self.case.flow.source.selected_tracks, ())

    def test_even_a_single_match_requires_a_valid_visible_choice_and_unchanged_full_list(self):
        streams = ['en', 'other.srt', 'ID']
        self.open(streams)
        for reply, expected in ((None, 'cancelled'), (-1, 'cancelled'), (True, 'invalid'), (2, 'invalid')):
            picker = Mock(return_value=reply)
            self.assertEqual(self.choose(picker, 'id'), expected)
            picker.assert_called_once_with(('3. id',), 0)

        def replace_hidden(labels, focus):
            streams[1] = 'replacement.srt'
            return 0

        self.assertEqual(self.choose(replace_hidden, 'id'), 'stale')
        self.assertEqual(self.case.flow.source.selected_tracks, ())
