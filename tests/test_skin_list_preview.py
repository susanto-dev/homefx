"""Read-only synthetic previews from My List and local playlist search."""
from dataclasses import FrozenInstanceError, replace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_list_preview import ListPreview, preview_list
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_view import playlist_view


class ListPreviewTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 7)
        self.current = Mock(return_value=self.scope)
        items = tuple(Title(kind, i, f'[B]$INFO[Title {i}]') for i in range(1, 24)
                      for kind in ('movie', 'show'))
        self.private = Playlist(1, '[B]$Personal', 'viewer', True, items)
        self.public = Playlist(2, 'Shared mix', 'guest', False, items)
        self.foreign = Playlist(3, 'Secret', 'guest', True, items)
        self.catalogue = self.snapshot()
        self.rows = HomeRows(self.catalogue)

    def snapshot(self):
        return PlaylistCatalogue(*self.scope, [self.private, self.public, self.foreign], self.current)

    def test_my_list_private_preview_is_sanitized_and_unpinned_until_requested(self):
        result = playlist_view(self.rows, 305)
        view = preview_list(self.rows, result.selected_id)
        self.assertEqual(view.header, '(B)＄Personal · viewer · Private')
        self.assertEqual(len(view.cards), 20)
        self.assertEqual(view.cards[:2], (('movie', 1, '(B)＄INFO(Title 1)'), ('show', 1, '(B)＄INFO(Title 1)')))
        self.assertNotRegex(repr(view), r'Personal|viewer|Title')
        with self.assertRaises(FrozenInstanceError):
            view.cards = ()
        self.assertEqual(self.rows.settings(), ())
        view.pin(self.rows)
        self.assertEqual([row.id for row in self.rows.home()], [1])

    def test_public_search_result_filters_before_paging_and_keeps_hidden_pin_in_place(self):
        self.rows.pin(2)
        self.rows.pin(1)
        self.rows.hide(2)
        result = playlist_view(self.rows, 403, query='GUEST')
        view = preview_list(self.rows, result.selected_id, 'show', page=2)
        self.assertEqual(view.header, 'Shared mix · guest · Public')
        self.assertEqual([(kind, key) for kind, key, _ in view.cards], [('show', i) for i in (21, 22, 23)])
        empty = preview_list(self.rows, 2, 'movie', page=3)
        self.assertEqual((empty.state, empty.header, empty.cards), ('empty', view.header, ()))
        self.assertEqual([row.id for row in self.rows.home()], [1])
        view.pin(self.rows)
        self.assertEqual([row.id for row in self.rows.home()], [2, 1])

    def test_invalid_selection_or_paging_never_reads_the_catalogue(self):
        for key, kind, page in ((True, 'all', 1), ('2', 'show', 1), (2, 'episode', 1),
                                (1, 'movie', True), (1, 'all', 0), (1, 'all', 101)):
            self.assertEqual(preview_list(self.rows, key, kind, page=page), ListPreview('invalid'))
        self.current.assert_not_called()

    def test_missing_revoked_and_foreign_private_lists_disclose_nothing(self):
        old = preview_list(self.rows, 1)
        self.catalogue.revoke(1)
        for key in (1, 3, 99):
            view = preview_list(self.rows, key)
            self.assertEqual(view, ListPreview('unavailable'))
            with self.assertRaises(PlaylistError):
                view.pin(self.rows)
        with self.assertRaises(PlaylistError):
            old.pin(self.rows)
        self.assertEqual(self.rows.settings(), ())

    def test_withdrawal_after_read_discards_both_cards_and_header(self):
        original = self.catalogue.preview

        def withdraw(*args, **kwargs):
            page = original(*args, **kwargs)
            self.catalogue.revoke(1)
            return page

        with patch.object(self.catalogue, 'preview', withdraw):
            self.assertEqual(preview_list(self.rows, 1), ListPreview('unavailable'))

    def test_id_reuse_identical_refresh_and_replacement_owner_require_fresh_preview(self):
        for creator in ('guest', 'replacement'):
            view = preview_list(self.rows, 2)
            self.public = replace(self.public, creator=creator)
            self.rows.refresh(self.snapshot())
            with self.assertRaises(PlaylistError):
                view.pin(self.rows)
            self.assertEqual(self.rows.settings(), ())

    def test_refresh_inside_final_pin_lookup_never_pins_replacement(self):
        view = preview_list(self.rows, 2)
        original = self.catalogue.find

        def refresh():
            self.public = replace(self.public, creator='replacement')
            with patch.object(self.catalogue, 'find', original):
                self.rows.refresh(self.snapshot())
            return original()

        with patch.object(self.catalogue, 'find', refresh):
            with self.assertRaises(PlaylistError):
                view.pin(self.rows)
        self.assertEqual(self.rows.settings(), ())

    def test_changed_profile_cannot_pin_or_redisplay_old_metadata(self):
        view = preview_list(self.rows, 1)
        self.current.return_value = ('other', 7)
        with self.assertRaises(PlaylistError):
            view.pin(self.rows)
        self.current.return_value = self.scope
        self.assertEqual(preview_list(self.rows, 1), ListPreview('unavailable'))
