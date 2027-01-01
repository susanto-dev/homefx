"""Standalone Search details still verify access without redrawing a hidden results page."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_source import local
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_details import request_sources
from tools.skin_source import SkinSource
from tools.skin_subtitles import select_subtitle
from tools.skin_unified_search import local_search


class LocalSourceProjectionTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 4))
        lists = [Playlist(i, f'List {i}', 'viewer', True,
                          tuple(Title('movie', j, f'Film [{j}]') for j in range(i * 2000 - 1999, i * 2000 + 1)))
                 for i in range(1, 6)]
        self.catalogue = PlaylistCatalogue('viewer', 4, lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.page = local_search(self.rows, 402, 'Film', page=500)
        self.detail = self.page.select(self.rows, 'movie', 10000)
        self.source = SkinSource(self.rows, lambda: False, tracks=['en', 'id'])
        self.read = Mock(side_effect=lambda title: [local(title)])
        self.probe.reset_mock()

    def start(self, picker=lambda *_: 0):
        return request_sources(self.source, self.detail, requested=True, scope='local', local=self.read,
                               supplied=None, cloud=None, picker=picker)

    def test_last_page_movie_and_track_prompt_reuse_only_a_checked_selection(self):
        with patch.object(self.catalogue, '_title_matches', wraps=self.catalogue._title_matches) as scan:
            self.assertEqual(self.start(), 'accepted')
            self.read.assert_called_once_with(dict(kind='movie', trakt_id=10000))
            handle = self.source.local_callbacks
            handle.callback('onAVStarted')()
            picker = Mock(return_value=1)
            self.assertEqual(select_subtitle(self.source, handle, picker, requested=True).state, 'selected')
            picker.assert_called_once_with(('1. en', '2. id'))
            self.assertEqual(self.source.selected_tracks, (1,))
            self.assertEqual((scan.call_count, self.probe.call_count), (1, 158))
            handle.callback('onPlayBackStopped')()
            self.assertEqual(self.source.take_focus(handle), (self.page, 19))
            self.assertEqual(scan.call_count, 2)

    def test_withdrawal_of_an_earlier_page_inside_source_picker_blocks_recording(self):
        def withdraw(*_):
            self.catalogue.revoke(1)
            return 0

        self.assertNotEqual(self.start(withdraw), 'accepted')
        self.assertEqual(self.source.recorded, ())

    def test_withdrawal_on_profile_check_after_track_reply_blocks_the_setter(self):
        self.assertEqual(self.start(), 'accepted')
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()

        def withdraw():
            self.catalogue.revoke(1)
            return 'viewer', 4

        def pick(_):
            self.probe.side_effect = withdraw
            return 1

        self.assertEqual(select_subtitle(self.source, handle, pick, requested=True).state, 'stale')
        self.assertEqual(self.source.selected_tracks, ())

    def test_changed_label_before_request_never_reaches_a_reader(self):
        self.detail = replace(self.detail, _label='Another title')
        self.assertNotEqual(self.start(), 'accepted')
        self.read.assert_not_called()
