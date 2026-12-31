"""An explicit synthetic reference can be inspected and pinned from My List Public."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_reference import REFERENCE, SCOPE
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs, TabView


class RemoteReferenceTests(TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.probe = Mock(return_value=SCOPE)
        items = tuple(Title('movie' if i % 2 else 'show', i, f'[Clip {i}]') for i in range(1, 1984))
        self.public = Playlist(21, '[Night]', 'Guest_1-a', False, items)
        self.owned = Playlist(22, 'Morning', 'viewer', False, ())
        self.private = Playlist(23, 'Private', 'viewer', True, items[:2])
        self.catalogue = self.snapshot()
        self.editor = SavedHome(self.path, self.catalogue)
        self.tabs = SkinTabs(self.editor)
        self.keys('right', 'down', 'left', 'left')
        self.remote = self.tabs.active
        self.probe.reset_mock()

    def snapshot(self):
        return PlaylistCatalogue(*SCOPE, [self.public, self.owned, self.private], self.probe)

    def keys(self, *keys):
        for key in keys:
            result = self.tabs.press(key)
        return result

    def test_single_destination_read_and_explicit_pin_save_reopen(self):
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read, \
                patch.object(self.catalogue, 'find', wraps=self.catalogue.find) as headers:
            first = self.remote.open_reference(REFERENCE)
            self.assertEqual((first.control, first.preview.header, first.preview.owned),
                             (304, '(Night) · Guest_1-a · Public', False))
            self.assertEqual(first.preview.cards[:2], (('movie', 1, '(Clip 1)'), ('show', 2, '(Clip 2)')))
            self.assertEqual(self.probe.call_count, 4)
            choose = Mock(side_effect=[9, 9])
            last = self.tabs.press('jump', prompt=choose)
            self.assertEqual([len(call.args[0]) for call in choose.call_args_list], [10, 10])
            self.assertEqual((last.page, last.preview.cards[-1]), (100, ('movie', 1983, '(Clip 1983)')))
            self.assertEqual([call.kwargs['page'] for call in read.call_args_list], [1, 100])
            headers.assert_not_called()
            self.assertEqual(self.probe.call_count, 14)
            self.assertEqual(self.remote.pin(first.preview).state, 'invalid')
            self.assertEqual(self.editor.rows.settings(), ())
            self.assertEqual(self.remote.pin(last.preview), ListView('pinned', 304))
            self.assertEqual(self.remote.pin(last.preview).state, 'invalid')
            self.assertEqual(self.keys('back'), ListView('filter', 304))
            self.assertEqual(read.call_count, 2)
        self.assertEqual(SavedHome(self.path, self.snapshot()).rows.settings(), ())
        self.assertEqual(self.keys('back', 'right', 'right', 'down'), TabView('settings', 501))
        self.assertTrue(self.tabs.save())
        self.assertEqual([row.id for row in SavedHome(self.path, self.snapshot()).rows.home()], [21])
        for path in self.path.iterdir():
            data = path.read_bytes()
            for label in (REFERENCE, 'Guest_1-a', 'Night', 'Clip'):
                self.assertNotIn(label.encode(), data)

    def test_arrows_revalidate_and_cancel_retains_the_same_page_before_back(self):
        first = self.remote.open_reference(REFERENCE)
        second = self.keys('right')
        self.assertEqual(second.preview.cards[0], ('movie', 21, '(Clip 21)'))
        nested = []

        def cancel(labels, focus):
            nested.append((self.remote.open_reference(REFERENCE).state, self.remote.pin(second.preview).state,
                           self.remote.close()))
            return 9 if labels[0].startswith('Pages') else None

        with patch.object(self.catalogue, 'preview', side_effect=AssertionError):
            self.assertEqual(self.remote.pick_page(cancel), second)
        self.assertEqual(nested, [('busy', 'busy', False)] * 2)
        self.assertEqual(self.keys('left'), first)
        self.assertEqual(self.keys('back'), ListView('filter', 304))
        self.assertEqual(self.remote.pin(first.preview).state, 'invalid')
        self.assertEqual(self.editor.rows.settings(), ())
        self.assertEqual(len(self.keys('down').labels), 2)

    def test_owned_public_empty_list_is_distinct_from_private_or_wrong_creator(self):
        own = REFERENCE.replace('Guest_1-a', 'viewer')
        with patch.object(self.catalogue, 'preview', side_effect=AssertionError):
            for reference in (own, own.replace('21', '23'), REFERENCE.replace('Guest', 'guest')):
                self.assertEqual(self.remote.open_reference(reference), ListView('unavailable', 304))
        empty = self.remote.open_reference(own.replace('21', '22'))
        self.assertEqual((empty.preview.header, empty.preview.cards, empty.preview.owned),
                         ('Morning · viewer · Public', (), True))
        self.assertEqual(self.remote.pin(empty.preview).state, 'pinned')
        self.assertEqual([(row.id, shown) for row, shown in self.editor.rows.settings()], [(22, True)])
        self.assertEqual(self.editor.rows.home(), ())

    def test_only_from_public_filter_and_never_over_an_existing_selection(self):
        for value in (None, REFERENCE + '?private', REFERENCE + '#fragment'):
            self.assertEqual(self.remote.open_reference(value), ListView('invalid', 304))
        self.keys('right')
        self.assertEqual(self.remote.open_reference(REFERENCE).state, 'invalid')
        search = ListRemote.for_search(self.editor.rows, 'Night', 401)
        self.assertEqual(search.open_reference(REFERENCE).state, 'invalid')
        self.probe.assert_not_called()
        header = self.keys('left', 'down')
        self.assertEqual(self.remote.open_reference(REFERENCE).state, 'invalid')
        page = self.keys('select')
        self.assertEqual(self.remote.open_reference(REFERENCE).state, 'invalid')
        self.assertEqual(self.keys('back'), header)
        self.assertEqual(self.keys('select'), page)
        self.keys('back', 'back')
        self.remote.open_reference(REFERENCE)
        self.assertEqual(self.remote.open_reference(REFERENCE).state, 'invalid')
        self.keys('back', 'back')
        self.assertEqual(self.remote.open_reference(REFERENCE).state, 'closed')

    def test_revocation_during_jump_clears_every_label_and_pin_authority(self):
        page = self.remote.open_reference(REFERENCE)

        def revoke(labels, focus):
            self.catalogue.revoke(21)
            return 9

        prompt = Mock(side_effect=revoke)
        self.assertEqual(self.tabs.press('jump', prompt=prompt), ListView('selection_lost', 304))
        prompt.assert_called_once()
        self.assertEqual(self.remote.pin(page.preview).state, 'invalid')
        self.assertEqual(self.editor.rows.settings(), ())

    def test_reassignment_between_pages_or_before_pin_requires_fresh_reference(self):
        page = self.remote.open_reference(REFERENCE)
        self.public = replace(self.public, creator='other')
        self.editor.refresh(self.snapshot())
        self.assertEqual(self.keys('right'), ListView('selection_lost', 304))
        self.assertEqual(self.remote.pin(page.preview).state, 'invalid')
        self.assertEqual(self.remote.open_reference(REFERENCE).state, 'unavailable')
        current = self.remote.open_reference(REFERENCE.replace('Guest_1-a', 'other'))
        self.public = replace(self.public, creator='viewer', private=True)
        self.editor.refresh(self.snapshot())
        self.assertEqual(self.remote.pin(current.preview), ListView('selection_lost', 304))
        self.assertEqual(self.editor.rows.settings(), ())

    def test_final_page_probe_may_still_withdraw_access(self):
        self.remote.open_reference(REFERENCE)
        self.probe.reset_mock()

        def withdraw():
            if self.probe.call_count == 4:
                self.catalogue.revoke(21)
            return SCOPE

        self.probe.side_effect = withdraw
        self.assertEqual(self.keys('right'), ListView('selection_lost', 304))
        self.assertEqual(self.editor.rows.settings(), ())
