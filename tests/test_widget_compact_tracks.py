"""Select a numbered embedded stream from a still-authorized saved Video recording."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_provider_tracks as provider
import test_widget_subtitles as local
from tools import native_tracks
from tools.widget_subtitles import select_subtitle


class SavedTrackMenuTests(TestCase):
    def open(self, tracks, route='local'):
        case = local.WidgetSubtitleTests() if route == 'local' else provider.WidgetProviderTrackTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.addCleanup(case.tearDown)
        self.source = case.source
        self.handle = case.start() if route == 'local' else case.choose(cloud=route == 'cloud')
        self.player = self.source.track_player(self.handle)
        self.player.tracks[:] = tracks
        return case

    def choose(self, picker, **options):
        options = {'requested': True, 'compact': True, **options}
        return select_subtitle(self.source, self.handle, picker, **options)

    def test_local_paused_last_duplicate_in_one_reply_then_restore_reordered_row(self):
        case = self.open(['ID'] + ['en'] * 61 + ['private.srt', 'id'])
        self.handle.callback('onPlayBackPaused')()
        browse = Mock(side_effect=[6, 3])
        filtered = Mock(return_value=1)
        with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
            self.assertEqual(self.choose(browse), 'selected')
            self.assertEqual([len(call.args[0]) for call in browse.call_args_list], [7, 4])
            self.assertEqual(reads.call_count, 6)
            reads.reset_mock()
            self.assertEqual(self.choose(filtered, language='Id', preferred='ID'), 'selected')
            filtered.assert_called_once_with(('1. id (preferred)', '64. id (preferred)'), 0)
            self.assertEqual(reads.call_count, 6)
        self.assertEqual(self.player.selected, [63, 63])
        self.assertEqual(case.calls, [])
        stop = self.handle.callback('onPlayBackStopped')
        case.items.reverse()
        fresh = case.reopen().widget_list(case.ref)
        self.assertIsNone(self.source.take_focus(self.handle, case.ref, fresh))
        stop()
        self.assertEqual(self.source.take_focus(self.handle, case.ref, fresh), 1)
        self.assertIsNone(self.source.take_focus(self.handle, case.ref, fresh))

    def test_supplied_sparse_matches_keep_original_numbers_and_require_final_reply(self):
        self.open(['fr', 'ENG'] * 21, 'supplied')
        for reply, expected in ((None, 'cancelled'), (1, 'invalid'), (0, 'selected')):
            picker = Mock(side_effect=[2, reply])
            self.assertEqual(self.choose(picker, language='eng', preferred='fr'), expected)
            groups, final = picker.call_args_list
            self.assertEqual(groups.args, (('Matches 1–10 · eng', 'Matches 11–20 · eng', 'Match 21 · eng'), 0))
            self.assertEqual(final.args, (('42. eng',), 0))
        self.assertEqual(self.player.selected, [41])

    def test_no_match_or_invalid_filter_never_falls_back_to_a_preference_or_search(self):
        self.open(['private.srt', 'en', 'eng.srt'])
        picker = Mock(return_value=0)
        with patch.object(native_tracks, '_read_streams', wraps=native_tracks._read_streams) as reads:
            self.assertEqual(self.choose(picker, language='ENG', preferred='en'), 'no_match')
            self.assertEqual(self.choose(picker, language='en', compact=False), 'invalid')
            self.assertEqual(self.choose(picker, language='en', compact=1), 'invalid')
            for language in ('en-US', 'en.srt', True, ' å', ''):
                self.assertEqual(self.choose(picker, language=language), 'invalid')
            self.assertEqual(self.choose(picker, requested=1, language=True), 'ignored')
            self.assertEqual(reads.call_count, 2)
        picker.assert_not_called()
        self.assertEqual(self.player.selected, [])

    def test_withdrawal_during_range_blocks_the_final_menu(self):
        for route in ('local', 'supplied', 'cloud'):
            with self.subTest(route=route):
                case = self.open(['id'] * 11 + ['hidden.srt'], route)

                def revoke(labels, focus):
                    if route == 'local':
                        case.preferences.save('synthetic-a', [])
                    elif route == 'supplied':
                        self.player.tracks[-1] = 'different.srt'
                    else:
                        case.rights.return_value = False
                    return 1

                picker = Mock(side_effect=revoke)
                self.assertEqual(self.choose(picker, language='id'), 'stale')
                picker.assert_called_once_with(('Matches 1–10 · id', 'Match 11 · id'), 0)
                self.assertEqual(self.player.selected, [])

    def test_cloud_stop_captured_during_final_menu_vetoes_the_setter(self):
        self.open(['fr'] * 63 + ['ID'], 'cloud')
        menus = []
        stops = []

        def pick(labels, focus):
            menus.append((len(labels), focus))
            if len(menus) == 2:
                stops.append(self.handle.callback('onPlayBackStopped'))
            return focus

        self.assertEqual(self.choose(pick, preferred='id'), 'stale')
        self.assertEqual(menus, [(7, 6), (4, 3)])
        self.assertEqual(self.player.selected, [])
        stops[0]()
