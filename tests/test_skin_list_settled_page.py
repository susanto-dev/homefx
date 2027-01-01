"""Stay on a verified My List or Search page without trusting its display."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_list_remote as lists
import test_skin_remote_reference as public
from tools.skin_list_remote import ListRemote


class SettledPageTests(TestCase):
    def setUp(self):
        self.case = lists.ListRemoteTests()
        self.case.setUp()

    def test_last_movie_page_keeps_find_and_ignores_held_right(self):
        case = self.case
        movies = tuple(lists.Title('movie', i, f'Night {i}') for i in range(1, 2001))
        case.open_lists([lists.Playlist(1, 'Test', 'viewer', True, movies)])
        case.keys('down', 'right', 'down', 'select')
        last = case.remote.find_title('Night 2000')
        self.assertEqual((last.page, last.focus), (100, 19))
        case.probe.reset_mock()
        with patch.object(case.catalogue, 'preview', wraps=case.catalogue.preview) as read:
            kept = case.keys(*['right'] * 10)
            self.assertEqual(kept, last)
            self.assertEqual(case.probe.call_count, 20)
            read.assert_not_called()
            self.assertEqual(case.remote.pin(last.preview).state, 'invalid')
            self.assertEqual(case.keys('left').page, 99)
            read.assert_called_once_with(1, 'movie', page=99)

    def test_picker_uses_private_labels_and_restores_replaced_display(self):
        case = self.case
        old = case.keys('down', 'down', 'select').preview
        expected = old.cards
        object.__setattr__(old, 'cards', (('movie', 555, 'Wrong'),))
        object.__setattr__(old, 'header', 'Substitute')
        prompt = Mock(return_value=1)
        chosen = case.remote.pick_title(prompt)
        self.assertEqual(chosen.focus, 1)
        self.assertEqual(prompt.call_args.args[0][1], '2 · Series · Cove')
        self.assertEqual(chosen.preview.cards, expected)
        self.assertEqual(chosen.preview.header, 'Stories · guest · Public')
        self.assertEqual(case.remote.pin(old).state, 'invalid')
        self.assertEqual(case.remote.pin(chosen.preview).state, 'pinned')

    def test_search_list_cannot_retain_withdrawal_on_last_probe(self):
        case = self.case
        remote = ListRemote.for_search(case.rows, 'Stories', 401)
        remote.press('down')
        self.assertEqual(remote.press('select').state, 'preview')
        case.probe.reset_mock()

        def withdraw():
            if case.probe.call_count == 2:
                case.catalogue.revoke(1)
            return 'viewer', 1

        case.probe.side_effect = withdraw
        self.assertEqual(remote.press('left').state, 'selection_lost')
        self.assertEqual(remote.press('select').state, 'closed')

    def test_public_reference_rechecks_ownership_and_retires_the_previous_pin(self):
        case = public.RemoteReferenceTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        view = case.remote.open_reference(public.REFERENCE)
        with patch.object(case.catalogue, 'preview', wraps=case.catalogue.preview) as read:
            same = case.keys('left')
            self.assertEqual(same, view)
            read.assert_not_called()
            self.assertEqual(case.remote.pin(view.preview).state, 'invalid')
            case.catalogue.revoke(21)
            self.assertEqual(case.keys('left').state, 'selection_lost')
            self.assertEqual(case.remote.pin(same.preview).state, 'invalid')
