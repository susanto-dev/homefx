"""Confirm the current Search hit in the title picker without restarting Find."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_trakt_find as trakt
from tools.skin_playlists import ListingInfo
from tools.skin_search_remote import SearchView


class SearchPickerReturnTests(TestCase):
    def setUp(self):
        self.case = case = trakt.TraktFindTests()
        case.setUp()
        self.remote = case.remote
        info = ListingInfo('Overview [22]', 7.1, 9)
        case.read.return_value = tuple(replace(item, info=info) if item.id == 22 else item
                                       for item in case.fixture)

    def test_confirm_same_match_through_details_and_recording_keeps_both_directions(self):
        case, remote = self.case, self.remote
        case.open()
        with patch.object(remote, 'find_title', wraps=remote.find_title) as keyboard:
            first = remote.find_title('Encore')
            second = remote.find_next()
            panel = remote.pick_title(Mock(side_effect=[0, 1])).panel
            self.assertEqual((panel.title_id, panel.title), (22, 'Night 22 Encore'))
            self.assertIn('Overview (22)', panel.description)
            case.flow.reader.assert_not_called()
            self.assertEqual(remote.press('back'), second)
            case.flow.probe.reset_mock()
            last = remote.find_next()
            self.assertEqual((last.page, last.card, case.flow.probe.call_count), (100, 18, 4))
            panel = remote.pick_title(Mock(side_effect=[0, ('range', 1), 8])).panel
            self.assertEqual(panel.title_id, 1999)
            self.assertEqual(case.flow.request(panel), 'accepted')
            handle = case.flow.source.local_callbacks
            self.assertEqual(remote.find_previous(), SearchView('busy'))
            handle.callback('onPlayBackStopped')()
            self.assertEqual(remote.take_focus(handle), last)
            self.assertEqual(remote.find_previous(), second)
            self.assertEqual(remote.find_next(), last)
            self.assertEqual(remote.find_next(), first)
            keyboard.assert_called_once()
        self.assertEqual(remote.press('back'), case.action)
        self.assertEqual(remote.press('up'), case.local)
        case.read.assert_called_once()

    def test_another_slot_clears_the_find_even_on_the_same_page(self):
        self.case.open()
        self.remote.find_title('Encore')
        panel = self.remote.pick_title(Mock(side_effect=[0, 1])).panel
        self.assertEqual(panel.title_id, 2)
        returned = self.remote.press('back')
        self.assertEqual((returned.card, returned.matched), (1, None))
        self.assertEqual(self.remote.find_next(), SearchView('invalid'))

    def test_local_hit_survives_same_choice_until_withdrawal(self):
        self.remote.press('up')
        first = self.remote.find_title('Night 2')
        self.assertEqual(self.remote.pick_title(Mock(side_effect=[0, 1])).panel.title_id, 2)
        self.assertEqual(self.remote.press('back'), first)
        self.assertEqual(self.remote.find_next().card, 19)
        self.case.flow.catalogue.revoke(5)
        self.assertEqual(self.remote.find_next(), SearchView('selection_lost'))
        self.case.read.assert_not_called()
