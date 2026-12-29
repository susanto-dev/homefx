"""Offline S05 public reference previews, access loss and private metadata boundaries."""
from dataclasses import replace
import unittest
from unittest.mock import Mock

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_reference import ReferencePreview, preview_reference


REFERENCE = 'https://trakt.tv/users/Guest_1-a/lists/21'
SCOPE = ('viewer', 4)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.probe = Mock(return_value=SCOPE)
        items = tuple(Title(kind, n, f'$INFO[Sample {n}]') for n in range(1, 24) for kind in ('movie', 'show'))
        self.public = Playlist(21, '[B]Harbor', 'Guest_1-a', False, items)
        self.catalogue = self.snapshot(self.public)
        self.rows = HomeRows(self.catalogue)

    def snapshot(self, row):
        return PlaylistCatalogue(*SCOPE, [row], self.probe)

    def test_preview_mixed_order_safe_labels_and_explicit_pin_only(self):
        rows = self.rows
        view = preview_reference(self.rows, REFERENCE)
        self.assertEqual(view.state, 'ready')
        self.assertEqual(view.header, '(B)Harbor · Guest_1-a · Public')
        self.assertEqual(len(view.cards), 20)
        self.assertEqual(view.cards[:2], (Title('movie', 1, '＄INFO(Sample 1)'), Title('show', 1, '＄INFO(Sample 1)')))
        self.assertNotRegex(repr((view, view.cards)), r'Harbor|Guest|Sample|trakt')
        self.assertEqual(rows.settings(), ())
        view.pin(rows)
        self.assertEqual([row.id for row in rows.home()], [21])

    def test_filter_then_page_and_distinguish_empty_from_access_loss(self):
        page = preview_reference(self.rows, REFERENCE, 'show', page=2)
        self.assertEqual([(item.kind, item.id) for item in page.cards], [('show', n) for n in (21, 22, 23)])
        empty = preview_reference(self.rows, REFERENCE, 'movie', page=3)
        self.assertEqual((empty.state, empty.header, empty.cards), ('empty', page.header, ()))
        self.catalogue.revoke(21)
        self.assertEqual(preview_reference(self.rows, REFERENCE, 'movie', page=3), ReferencePreview('unavailable'))

    def test_refresh_creator_visibility_or_account_change_never_reuses_old_cards(self):
        self.assertEqual(preview_reference(self.rows, REFERENCE).state, 'ready')
        for change in ({'creator': 'guest_1-a'}, {'private': True}, {'id': 22}):
            snapshot = self.snapshot(replace(self.public, **change))
            self.assertEqual(preview_reference(HomeRows(snapshot), REFERENCE), ReferencePreview('unavailable'))
        owned = replace(self.public, creator='viewer')
        link = REFERENCE.replace('Guest_1-a', 'viewer')
        self.assertEqual(preview_reference(HomeRows(self.snapshot(owned)), link).state, 'ready')
        private = self.snapshot(replace(owned, private=True))
        self.assertIsNotNone(private.get(21))
        self.assertEqual(preview_reference(HomeRows(private), link), ReferencePreview('unavailable'))
        self.probe.return_value = ('viewer', 5)
        self.assertEqual(preview_reference(self.rows, REFERENCE), ReferencePreview('unavailable'))

    def test_withdrawal_during_card_projection_hides_even_the_public_header(self):
        def revoke():
            self.catalogue.revoke(21)
            return SCOPE

        self.probe.side_effect = lambda: revoke() if self.probe.call_count == 4 else SCOPE
        self.assertEqual(preview_reference(self.rows, REFERENCE), ReferencePreview('unavailable'))
        self.assertEqual(self.probe.call_count, 4)

    def test_invalid_references_and_page_inputs_never_probe_catalogue(self):
        replacements = [('https:', 'http:'), ('trakt.tv', 'trakt.tv.invalid'), ('trakt.tv', 'user@trakt.tv'),
                        ('trakt.tv', 'trakt.tv:443'), ('Guest_1-a', 'me'), ('Guest_1-a', 'ME'),
                        ('Guest_1-a', 'x' * 129), ('Guest_1-a', '..'), ('Guest_1-a', 'a%2Fb'),
                        ('Guest_1-a', 'a/b'), ('Guest_1-a', 'a\\b'), ('21', '021'), ('21', '２１'),
                        ('21', '0'), ('21', str(2 ** 63)), ('21', '9' * 5000)]
        links = [REFERENCE.replace(old, new) for old, new in replacements]
        links += [REFERENCE + suffix for suffix in ('/', '?token=private', '#fragment', ' ', '\n', '/more')]
        for link in links + [None, 21, '', ' ' + REFERENCE, 'plugin://fixture']:
            self.assertEqual(preview_reference(self.rows, link), ReferencePreview('invalid'))
        for options in ({'kind': 'episode'}, {'page': True}, {'page': 0}, {'page': 101}):
            self.assertEqual(preview_reference(self.rows, REFERENCE, **options), ReferencePreview('invalid'))
        self.probe.assert_not_called()

    def test_refresh_during_preview_discards_withdrawn_cards(self):
        def refresh():
            if self.probe.call_count == 4:
                self.rows.refresh(self.snapshot(replace(self.public, private=True)))
            return SCOPE

        self.probe.side_effect = refresh
        self.assertEqual(preview_reference(self.rows, REFERENCE), ReferencePreview('unavailable'))
        self.assertEqual(self.rows.playlists(), ())

    def test_reassigned_list_cannot_be_pinned_from_a_previous_preview(self):
        view = preview_reference(self.rows, REFERENCE)
        self.rows.refresh(self.snapshot(replace(self.public, creator='other')))
        with self.assertRaises(PlaylistError):
            view.pin(self.rows)
        self.assertEqual(self.rows.settings(), ())

    def test_refresh_during_pin_cannot_add_another_creator(self):
        view = preview_reference(self.rows, REFERENCE)
        self.probe.reset_mock()

        def refresh():
            if self.probe.call_count == 4:
                self.rows.refresh(self.snapshot(replace(self.public, creator='other')))
            return SCOPE

        self.probe.side_effect = refresh
        with self.assertRaises(PlaylistError):
            view.pin(self.rows)
        self.assertEqual(self.rows.settings(), ())
