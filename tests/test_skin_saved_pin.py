"""Explicitly choose a saved Home list containing the current Search title."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_restart import SavedHome
from tools.skin_saved_pin import choose_pin
from tools.skin_typing import TypingSearch


class SavedPinTests(TestCase):
    def open(self, total=1, *, public=False, pins=None, kind='movie'):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.scope = ('viewer', 4)
        rows = [Playlist(i, f'[B]$Pin {i}', 'viewer' if i == 1 else 'friend', i == 1,
                         (Title('movie', 9, 'Local' if i == 1 else 'Alias'),)) for i in range(1, total + 1)]
        self.catalogue = PlaylistCatalogue(*self.scope, rows, lambda: self.scope)
        self.home = SavedHome(self.path, self.catalogue)
        self.rows = self.home.rows
        for key in range(1, total + 1) if pins is None else pins:
            self.rows.pin(key)
        self.home.save()
        self.select(public, kind)

    def select(self, public=True, kind='movie'):
        self.tab = TypingSearch(self.rows)
        self.tab.edit(401, 'Public' if public else 'Local')
        page = self.tab.flush()
        if public:
            page = self.tab.search_trakt((Title(kind, 9, 'Public alias'),))
        self.details = page.select(self.rows, kind, 9)

    def choose(self, prompt):
        pin = choose_pin(self.home, self.details, prompt)
        return pin.list_id if pin is not None else None

    def test_single_match_requires_manual_choice_and_never_previews(self):
        self.open()
        with patch.object(self.catalogue, 'preview', side_effect=AssertionError):
            for answer in (None, -1, True, 1, '0'):
                self.assertIsNone(self.choose(lambda _: answer))
            self.assertIsNone(self.choose(Mock(side_effect=ValueError('private'))))
            prompt = Mock(return_value=0)
            self.assertEqual(self.choose(prompt), 1)
            prompt.assert_called_once_with(('1. (B)＄Pin 1 · viewer · Private',))

    def test_aliases_share_identity_but_the_same_numeric_show_id_does_not(self):
        self.open(3, public=True, pins=[2, 1])
        prompt = Mock(return_value=0)
        self.assertEqual(self.choose(prompt), 2)
        prompt.assert_called_once_with(('1. (B)＄Pin 2 · friend · Public', '2. (B)＄Pin 1 · viewer · Private'))
        self.select(kind='show')
        self.assertIsNone(self.choose(self.fail))

    def test_hidden_unsaved_and_staged_hidden_rows_are_absent(self):
        self.open(4, pins=[1, 2, 3])
        self.rows.hide(2)
        self.home.save()
        self.rows.pin(2)
        self.rows.pin(4)
        self.rows.hide(1)
        self.select()
        prompt = Mock(return_value=0)
        self.assertEqual(self.choose(prompt), 3)
        prompt.assert_called_once_with(('1. (B)＄Pin 3 · friend · Public',))

    def test_hundred_pins_need_two_replies_and_one_membership_scan(self):
        self.open(100)
        prompt = Mock(side_effect=[9, 9])
        with (patch.object(self.catalogue, 'preview', side_effect=AssertionError),
              patch.object(self.catalogue, '_containing_pins', wraps=self.catalogue._containing_pins) as scan):
            self.assertEqual(self.choose(prompt), 100)
            scan.assert_called_once()
        first, second = [call.args[0] for call in prompt.call_args_list]
        self.assertEqual((len(first), len(second), first[-1]), (10, 10, 'Lists 91–100'))
        self.assertEqual(second[-1], '100. (B)＄Pin 100 · friend · Public')
        self.assertIsNone(self.choose(Mock(side_effect=[-1])))
        self.assertIsNone(self.choose(Mock(side_effect=[9, -1])))

    def test_revocation_in_first_dialog_prevents_second_even_for_public_result(self):
        self.open(11, public=True)

        def withdraw(_):
            self.catalogue.revoke(11)
            return 1

        prompt = Mock(side_effect=withdraw)
        with self.assertRaises(PlaylistError):
            self.choose(prompt)
        prompt.assert_called_once()

    def test_profile_edit_or_navigation_during_back_drops_all_results(self):
        for action in (lambda: self.tab.cancel(), lambda: self.rows.hide(1),
                       lambda: setattr(self, 'scope', ('other', 4)), lambda: self.home.save()):
            with self.subTest(action=action):
                self.open(public=True)
                prompt = Mock(side_effect=lambda _: action())
                with self.assertRaises(PlaylistError):
                    self.choose(prompt)
                prompt.assert_called_once()

    def test_another_editor_rewriting_the_same_pins_invalidates_the_choice(self):
        self.open()
        other = SavedHome(self.path, self.catalogue)

        def rewrite(_):
            other.save()
            return 0

        with self.assertRaises(PlaylistError):
            self.choose(rewrite)
        prompt = Mock(return_value=0)
        with self.assertRaises(PlaylistError):
            self.choose(prompt)
        prompt.assert_not_called()

    def test_dialog_blocks_reentry_and_releases_after_back(self):
        self.open()
        nested = []

        def reenter(_):
            try:
                self.choose(self.fail)
            except PlaylistError as error:
                nested.append(str(error))
            return -1

        self.assertIsNone(self.choose(reenter))
        self.assertEqual(nested, ['busy'])
        self.assertEqual(self.choose(lambda _: 0), 1)
