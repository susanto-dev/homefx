"""Narrow from numbered recording tracks without reopening the subtitle action."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_native_compact_tracks as native
import test_skin_track_language as skin
import test_widget_compact_tracks as widget
from tools import native_tracks


def streams():
    return ['ID'] + ['en'] * 61 + ['private.srt', 'id']


class PageLanguageTests(TestCase):
    def test_saved_video_correct_page_then_compare_distant_duplicates_on_one_recording(self):
        for route in ('local', 'supplied', 'cloud'):
            with self.subTest(route=route):
                flow = widget.SavedTrackMenuTests()
                self.addCleanup(flow.doCleanups)
                flow.open(streams(), route)
                with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
                    self.assertEqual(flow.choose(Mock(side_effect=[0, ('range', 6), None])), 'cancelled')
                    self.assertEqual(flow.choose(Mock(return_value=1), language='id'), 'selected')
                    self.assertEqual(reads.call_count, 8)
                    reads.reset_mock()
                    picker = Mock(side_effect=[0, ('range', 6), ('language', 'Id'), 1])
                    self.assertEqual(flow.choose(picker), 'selected')
                    self.assertEqual(reads.call_count, 6)
                self.assertEqual(picker.call_args.args, (('1. id', '64. id'), 0))
                self.assertNotIn('private.srt', repr(picker.call_args_list))
                self.assertEqual(flow.player.selected, [63, 63])

    def test_short_home_and_search_pages_keep_pause_and_require_a_singleton_pick(self):
        for search in (False, True):
            with self.subTest(search=search):
                flow = skin.TrackLanguageTests()
                self.addCleanup(flow.doCleanups)
                flow.open(['en', 'fr', 'ID'], search=search)
                handle = flow.case.handle
                handle.sample(125, 7200)()
                handle.callback('onPlayBackPaused')()
                for answer, result in ((-1, 'cancelled'), (('language', 'en'), 'invalid'), (0, 'selected')):
                    prompt = Mock(side_effect=[('language', 'id'), answer])
                    self.assertEqual(flow.choose(prompt, None, preferred='id'), result)
                    self.assertEqual(prompt.call_args.args, (('3. id (preferred)',), 0))
                self.assertEqual(flow.case.flow.source.selected_tracks, (2,))
                state = handle._selection.snapshot()
                self.assertEqual((state.state, state.position), ('paused', 125))
                flow.case.flow.stop()

    def test_post_correction_filter_never_restores_a_second_range_change(self):
        case = native.CompactTrackTests()
        case.setUp()
        prefix = [0, ('range', 1), ('language', 'eng'), 0]
        self.assertEqual(case.choose(Mock(side_effect=prefix + [('range', 1)])), 'invalid')
        case.selected.assert_not_called()
        self.assertEqual(case.choose(Mock(side_effect=prefix + [9])), 'selected')
        case.selected.assert_called_once_with(9, case.tags[0])

    def test_saved_rights_or_hidden_stream_change_blocks_the_filtered_dialog(self):
        for route in ('local', 'supplied', 'cloud'):
            with self.subTest(route=route):
                flow = widget.SavedTrackMenuTests()
                self.addCleanup(flow.doCleanups)
                case = flow.open(streams(), route)

                def narrow(labels, focus):
                    if len(labels) == 7:
                        return 6
                    if route == 'local':
                        case.preferences.save('synthetic-a', [])
                    elif route == 'cloud':
                        case.rights.return_value = False
                    else:
                        flow.player.tracks[12] = 'changed.srt'
                    return ('language', 'id')

                picker = Mock(side_effect=narrow)
                self.assertEqual(flow.choose(picker), 'stale')
                self.assertEqual(picker.call_count, 2)
                self.assertEqual(flow.player.selected, [])
