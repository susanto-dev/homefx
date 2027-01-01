"""Reverse a successful Find without rescanning a Trakt response or opening a source."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_preview_find as preview
import test_skin_tab_jump as jump
import test_skin_trakt_find as trakt
from tools import skin_unified_search
from tools.skin_search_remote import SearchRemote, SearchView


class PreviousSearchTests(TestCase):
    def setUp(self):
        self.case = trakt.TraktFindTests()
        self.case.setUp()
        self.remote = self.case.remote

    def test_last_match_directly_then_return_from_video_and_reverse_again(self):
        case = self.case
        with patch.object(skin_unified_search, '_trakt_page', wraps=skin_unified_search._trakt_page) as scan:
            case.open()
            first = self.remote.find_title('Encore')
            last = self.remote.find_previous()
            self.assertEqual((last.page, last.card), (100, 18))
            case.flow.reader.assert_not_called()
            panel = self.remote.press('select').panel
            self.assertEqual(self.remote.find_previous(), SearchView('invalid'))
            self.assertEqual(case.flow.request(panel), 'accepted')
            handle = case.flow.source.local_callbacks
            self.assertEqual(self.remote.find_previous(), SearchView('busy'))
            handle.callback('onPlayBackStopped')()
            self.assertEqual(self.remote.take_focus(handle), last)
            middle = self.remote.find_previous()
            self.assertEqual((middle.page, middle.card), (2, 1))
            self.assertEqual(self.remote.find_next(), last)
            self.assertEqual(self.remote.find_next(), first)
            self.assertEqual(self.remote.press('back'), case.action)
            self.assertEqual(self.remote.find_previous(), SearchView('invalid'))
            case.read.assert_called_once()
            scan.assert_called_once()

    def test_miss_single_hit_and_withdrawal(self):
        self.case.open()
        only = self.remote.find_title('1999 Encore')
        self.assertEqual(self.remote.find_previous(), only)
        miss = self.remote.find_title('absent')
        self.assertEqual(self.remote.find_previous(), SearchView('invalid'))
        self.assertEqual(self.remote.press('select'), miss)
        self.remote.find_title('Night')
        self.case.flow.probe.return_value = ('other', 5)
        self.assertEqual(self.remote.find_previous(), SearchView('selection_lost'))
        self.assertEqual(self.remote.find_previous(), SearchView('invalid'))

    def test_local_results_wrap_in_one_action_and_keep_media_scope(self):
        flow = jump.TabJumpTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        press = flow.tabs.press
        for key in ('right', 'right', 'down'):
            press(key)
        flow.tabs.active.edit(402, 'Night')
        flow.tabs.active.flush()
        first = press('find', query='Night')
        last = press('find_previous', fixture=self.fail)
        self.assertEqual((last.page, last.card), (100, 2))
        self.assertEqual(press('find_next'), first)
        flow.preview.assert_not_called()

    def test_filtered_preview_does_not_borrow_the_search_cursor(self):
        flow = preview.PreviewFindTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        remote = SearchRemote(flow.rows)
        remote.edit(402, 'Night')
        card = remote.flush()
        header = remote.matching_lists()
        remote.press('select')
        first = remote.find_title('Night 198')
        flow.read.reset_mock()
        last = remote.find_previous()
        self.assertEqual(last.preview.cards[last.focus][:2], ('movie', 1982))
        flow.read.assert_called_once_with(21, 'movie', page=50)
        self.assertEqual(remote.find_next(), first)
        self.assertEqual(remote.press('back'), header)
        self.assertEqual(remote.press('back'), card)
        self.assertEqual(remote.find_previous(), SearchView('invalid'))
