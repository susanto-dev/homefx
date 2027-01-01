"""Narrow an open subtitle range menu on the original synthetic recorder."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_native_compact_tracks as native
import test_skin_track_language as skin
import test_widget_compact_tracks as widget
from tools import native_tracks


class RangeLanguageTests(TestCase):
    def test_home_and_search_choose_track_64_without_reopening_controls(self):
        for search in (False, True):
            with self.subTest(search=search):
                flow = skin.TrackLanguageTests()
                self.addCleanup(flow.doCleanups)
                flow.open(['ID'] + ['en'] * 61 + ['private.srt', 'id'], search=search)
                handle = flow.case.handle
                handle.sample(125, 7200)()
                handle.callback('onPlayBackPaused')()
                with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
                    self.assertEqual(flow.choose(Mock(return_value=None), None), 'cancelled')
                    self.assertEqual(flow.choose(Mock(return_value=1), 'id'), 'selected')
                    self.assertEqual(reads.call_count, 8)
                    reads.reset_mock()
                    picker = Mock(side_effect=[('language', 'Id'), 1])
                    self.assertEqual(flow.choose(picker, None, preferred='ID'), 'selected')
                    self.assertEqual(reads.call_count, 6)
                self.assertEqual(len(picker.call_args_list[0].args[0]), 7)
                self.assertEqual(picker.call_args.args, (('1. id (preferred)', '64. id (preferred)'), 0))
                self.assertNotIn('private.srt', repr(picker.call_args_list))
                self.assertEqual(flow.case.flow.source.selected_tracks, (63, 63))
                state = handle._selection.snapshot()
                self.assertEqual((state.state, state.position), ('paused', 125))
                flow.case.flow.stop()

    def test_tagged_many_matches_keep_original_numbers_and_one_range_correction(self):
        case = native.CompactTrackTests()
        case.setUp()
        case.streams = ['en', 'FR'] * 21
        picker = Mock(side_effect=[('language', 'fr'), 0, ('range', 2), 0])
        self.assertEqual(case.choose(picker), 'selected')
        self.assertEqual(picker.call_args.args, (('42. fr',), 0))
        case.selected.assert_called_once_with(41, case.tags[0])

    def test_invalid_repeat_miss_or_back_cannot_choose_even_a_single_match(self):
        case = native.CompactTrackTests()
        case.setUp()
        for replies, expected in (
                ([('language', 'en-US')], 'invalid'),
                ([('language', True)], 'invalid'),
                ([('language', 'eng'), ('language', 'id')], 'invalid'),
                ([('language', 'fr')], 'no_match'),
                ([('language', 'en'), -1], 'cancelled'),
                ([('language', 'en'), 1], 'invalid')):
            with self.subTest(replies=replies):
                picker = Mock(side_effect=replies)
                self.assertEqual(case.choose(picker), expected)
                self.assertEqual(picker.call_count, len(replies))
                case.selected.assert_not_called()

    def test_tagged_detached_streams_are_checked_before_narrowing(self):
        case = native.CompactTrackTests()
        case.setUp()

        def narrow(labels, focus):
            case.streams[-4] = 'changed.srt'
            return ('language', 'en')

        picker = Mock(side_effect=narrow)
        self.assertEqual(case.choose(picker), 'stale')
        picker.assert_called_once()
        case.selected.assert_not_called()

    def test_saved_video_uses_one_pass_for_duplicate_language_on_each_route(self):
        for route in ('local', 'supplied', 'cloud'):
            with self.subTest(route=route):
                flow = widget.SavedTrackMenuTests()
                self.addCleanup(flow.doCleanups)
                flow.open(['ID'] + ['en'] * 61 + ['private.srt', 'id'], route)
                with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
                    self.assertEqual(flow.choose(Mock(return_value=None)), 'cancelled')
                    self.assertEqual(flow.choose(Mock(return_value=1), language='id'), 'selected')
                    self.assertEqual(reads.call_count, 8)
                    reads.reset_mock()
                    picker = Mock(side_effect=[('language', 'Id'), 1])
                    self.assertEqual(flow.choose(picker), 'selected')
                    self.assertEqual(reads.call_count, 6)
                self.assertEqual(picker.call_args.args, (('1. id', '64. id'), 0))
                self.assertEqual(flow.player.selected, [63, 63])

    def test_saved_video_loss_before_narrowing_never_discloses_the_new_menu(self):
        for route in ('local', 'supplied', 'cloud'):
            with self.subTest(route=route):
                flow = widget.SavedTrackMenuTests()
                self.addCleanup(flow.doCleanups)
                case = flow.open(['id'] * 10 + ['hidden.srt'], route)

                def narrow(labels, focus):
                    if route == 'local':
                        case.preferences.save('synthetic-a', [])
                    elif route == 'cloud':
                        case.rights.return_value = False
                    else:
                        flow.player.tracks[-1] = 'changed.srt'
                    return ('language', 'id')

                picker = Mock(side_effect=narrow)
                self.assertEqual(flow.choose(picker), 'stale')
                picker.assert_called_once()
                self.assertEqual(flow.player.selected, [])
