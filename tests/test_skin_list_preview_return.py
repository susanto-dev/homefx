"""Reopen one My List preview from its own header without retaining a Find."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import test_skin_list_page_picker as pages
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import PlaylistCatalogue


class PreviewReturnTests(TestCase):
    def setUp(self):
        self.case = pages.ListPagePickerTests()
        self.case.open_preview(movies_only=True)
        self.remote = self.case.remote
        self.last = self.remote.find_title('Night 1983')
        self.assertEqual((self.last.page, self.last.focus), (100, 2))
        self.assertEqual(self.remote.press('back'), self.case.headers)
        self.case.probe.reset_mock()

    def test_one_fresh_filtered_page_instead_of_finding_the_title_again(self):
        case = self.case
        with patch.object(case.catalogue, 'preview', wraps=case.catalogue.preview) as read:
            restored = self.remote.press('select')
            self.assertEqual(restored, replace(self.last, matched=None))
            self.assertIsNot(restored.preview, self.last.preview)
            read.assert_called_once_with(2, 'movie', page=100)
            self.assertEqual(case.probe.call_count, 4)
            self.assertEqual(self.remote.find_next(), ListView('invalid'))
            self.assertEqual(self.remote.pin(self.last.preview), ListView('invalid'))
            self.assertEqual(case.rows.settings(), ())
            self.assertEqual(self.remote.pin(restored.preview).state, 'pinned')
            self.remote.press('back')
            self.assertEqual(self.remote.press('select').page, 1)

    def test_cancelled_header_picker_keeps_position_even_if_an_earlier_list_disappears(self):
        self.assertEqual(self.remote.jump_menu(lambda *_: None), self.case.headers)
        self.case.catalogue.revoke(1)
        restored = self.remote.press('select')
        self.assertEqual(restored, replace(self.last, matched=None))
        header = self.remote.press('back')
        self.assertEqual((header.focus, len(header.labels)), (0, 1))
        self.assertEqual(self.remote.press('select'), restored)

    def test_moving_to_another_header_or_a_missed_find_clears_the_return(self):
        self.remote.press('up')
        self.remote.press('down')
        first = self.remote.press('select')
        self.assertEqual((first.page, first.focus), (1, None))
        self.remote.find_title('Night 1983')
        self.assertFalse(self.remote.find_title('absent').matched)
        self.remote.press('back')
        self.assertEqual(self.remote.press('select'), first)

    def test_unfocused_page_returns_without_guessing_a_title_or_trusting_display_data(self):
        object.__setattr__(self.last.preview, 'cards', (('show', 77, 'Replacement'),))
        restored = self.remote.press('select')
        self.assertEqual(restored.preview.cards[restored.focus], ('movie', 1983, 'Night 1983'))
        previous = self.remote.press('left')
        self.assertEqual((previous.page, previous.focus), (99, None))
        self.remote.press('back')
        self.assertEqual(self.remote.press('select'), previous)

    def test_revoke_during_final_probe_or_same_size_refresh_cannot_redirect_the_slot(self):
        case = self.case

        def withdraw():
            if case.probe.call_count == 4:
                case.catalogue.revoke(2)
            return 'viewer', 1

        case.probe.side_effect = withdraw
        self.assertEqual(self.remote.press('select'), ListView('selection_lost', 302))
        self.assertEqual(self.remote.pin(self.last.preview), ListView('invalid'))

        case.open_preview(movies_only=True)
        case.remote.find_title('Night 1983')
        case.remote.press('back')
        case.rows.refresh(PlaylistCatalogue('viewer', 1, case.lists, case.probe))
        self.assertEqual(case.remote.press('select'), ListView('selection_lost', 302))

    def test_search_list_previews_still_require_an_explicit_new_choice(self):
        remote = ListRemote.for_search(self.case.rows, 'Stories', 402)
        remote.press('down')
        first = remote.press('select')
        self.assertTrue(remote.find_title('Night 1983').matched)
        remote.press('back')
        self.assertEqual(remote.press('select'), first)
