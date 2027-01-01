"""Change track range once within the original recorded Home, Search or Video session."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_track_language as skin
import test_widget_compact_tracks as widget
from tools import native_tracks


class RecordingCorrectionTests(TestCase):
    def test_home_and_search_keep_pause_and_focus_without_reopening(self):
        for search in (False, True):
            flow = skin.TrackLanguageTests()
            self.addCleanup(flow.doCleanups)
            flow.open(['fr', 'id'] * 21, search=search)
            case = flow.case
            case.handle.sample(125, 7200)()
            case.handle.callback('onPlayBackPaused')()
            with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
                self.assertEqual(flow.choose(Mock(side_effect=[0, None]), 'id'), 'cancelled')
                self.assertEqual(flow.choose(Mock(side_effect=[2, 0]), 'id'), 'selected')
                reopened = reads.call_count
                reads.reset_mock()
                prompt = Mock(side_effect=[0, ('range', 2), 0])
                self.assertEqual(flow.choose(prompt, 'id'), 'selected')
                self.assertEqual((reopened, reads.call_count), (8, 6))
            self.assertEqual(prompt.call_args.args, (('42. id',), 0))
            self.assertEqual(case.flow.source.selected_tracks, (41, 41))
            state = case.handle._selection.snapshot()
            self.assertEqual((state.state, state.position), ('paused', 125))
            case.flow.stop()

    def test_saved_video_correction_rechecks_hidden_streams_and_cloud_rights(self):
        for route in ('local', 'supplied', 'cloud'):
            with self.subTest(route=route):
                flow = widget.SavedTrackMenuTests()
                self.addCleanup(flow.doCleanups)
                case = flow.open(['en'] * 11 + ['private.srt'], route)
                self.assertEqual(flow.choose(Mock(side_effect=[0, ('range', 1), None]), language='en'), 'cancelled')

                def correct(labels, focus):
                    if len(labels) == 2:
                        return 0
                    if route == 'cloud':
                        case.rights.return_value = False
                    elif route == 'supplied':
                        flow.player.tracks[-1] = 'changed.srt'
                    else:
                        case.preferences.save('synthetic-a', [])
                    return ('range', 1)

                prompt = Mock(side_effect=correct)
                self.assertEqual(flow.choose(prompt, language='en'), 'stale')
                self.assertEqual(prompt.call_count, 2)
                self.assertEqual(flow.player.selected, [])
