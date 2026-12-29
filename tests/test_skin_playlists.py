"""Offline S02 catalogue across synthetic account and access changes."""
from copy import copy
from dataclasses import FrozenInstanceError, replace
import unittest
from unittest.mock import Mock

from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title


class SkinPlaylistTests(unittest.TestCase):
    def setUp(self):
        self.current = Mock(return_value=('personal', 3))
        self.titles = tuple(Title(kind, i, f'{kind} number {i}')
                            for i in range(1, 24) for kind in ('movie', 'show'))
        self.public = Playlist(21, 'Straße [HD]', 'Other_Creator', False, self.titles)
        self.personal = Playlist(32, 'Private queue', 'personal', True, self.titles[:3])
        self.hidden = Playlist(43, 'Secret picks', 'Personal', True, self.titles)
        self.empty = Playlist(54, 'Straße [HD]', 'personal', False, ())
        self.rows = [self.public, self.personal, self.hidden, self.empty]
        self.catalogue = PlaylistCatalogue('personal', 3, self.rows, self.current)

    def test_local_literal_search_preserves_order_ownership_and_kind_counts(self):
        self.rows.clear()
        rows = self.catalogue.find()
        self.assertEqual([row.id for row in rows], [21, 32, 54])
        self.assertEqual([(row.private, row.owned, row.movies, row.shows) for row in rows],
                         [(False, False, 23, 23), (True, True, 2, 1), (False, True, 0, 0)])
        self.assertEqual(self.catalogue.find(' STRASSE [hd] '), (rows[0], rows[2]))
        self.assertEqual(self.catalogue.find('other_CREATOR'), (rows[0],))
        self.assertEqual(self.catalogue.find('.*'), ())
        self.assertEqual(self.catalogue.get(32), rows[1])
        self.assertEqual(self.catalogue.preview(54), ())

    def test_mixed_preview_filters_before_paging_even_for_matching_numeric_ids(self):
        self.assertEqual(self.catalogue.preview(21), self.titles[:20])
        self.assertEqual(self.catalogue.preview(21, page=3), self.titles[40:])
        self.assertEqual(self.catalogue.preview(21, 'show'), self.titles[1:40:2])
        self.assertEqual(self.catalogue.preview(21, 'show', page=2), self.titles[41::2])
        self.assertEqual(self.catalogue.preview(21, 'movie', page=2), self.titles[40::2])
        self.assertEqual(self.catalogue.preview(21, 'movie', page=3), ())

    def test_foreign_private_and_revoked_are_indistinguishable_from_missing(self):
        self.assertEqual(self.catalogue.find('secret'), ())
        self.catalogue.revoke(21)
        self.catalogue.revoke(32)
        self.catalogue.revoke(32)
        self.assertEqual([row.id for row in self.catalogue.find()], [54])
        for key in (21, 32, 43, 99):
            self.assertIsNone(self.catalogue.get(key))
            self.assertIsNone(self.catalogue.preview(key))

    def test_revocation_inside_publication_probe_discards_result(self):
        def revoke():
            self.catalogue.revoke(21)
            return 'personal', 3

        for read, expected in ((lambda: self.catalogue.find('other'), ()),
                               (lambda: self.catalogue.get(21), None),
                               (lambda: self.catalogue.preview(21), None)):
            self.catalogue = PlaylistCatalogue('personal', 3, self.rows, self.current)
            self.current.side_effect = lambda: revoke() if self.current.call_count == 2 else ('personal', 3)
            self.current.reset_mock()
            self.assertEqual(read(), expected)
            self.assertEqual(self.current.call_count, 2)

    def test_account_replacement_during_preview_retires_the_catalogue(self):
        self.assertTrue(self.catalogue.belongs_to('personal', 3))
        self.assertFalse(self.catalogue.belongs_to('other', 3))
        self.assertFalse(self.catalogue.belongs_to('personal', 4))
        self.current.side_effect = [('personal', 3), ('other', 3)]
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.catalogue.preview(32)
        self.current.side_effect = None
        self.assertFalse(self.catalogue.current())
        with self.assertRaises(PlaylistError):
            self.catalogue.find()
        with self.assertRaises(PlaylistError):
            self.catalogue.get(32)

    def test_failed_or_malformed_profile_guard_exposes_no_metadata(self):
        for result in (('personal', 4), ('personal', True), ('personal', 3.0),
                       ['personal', 3], None, RuntimeError('private')):
            with self.subTest(result=type(result)):
                current = Mock(side_effect=[result])
                catalogue = PlaylistCatalogue('personal', 3, self.rows, current)
                with self.assertRaisesRegex(PlaylistError, '^stale$'):
                    catalogue.find()

    def test_no_names_in_reprs_and_no_mutable_selection_or_forked_catalogue(self):
        summary = self.catalogue.get(32)
        title = self.catalogue.preview(32)[0]
        text = repr((summary, title, self.personal, self.catalogue))
        for field in (summary.name, summary.creator, title.title):
            self.assertNotIn(field, text)
        with self.assertRaises(FrozenInstanceError):
            summary.private = False
        with self.assertRaises(FrozenInstanceError):
            title.id = 2
        with self.assertRaises(TypeError):
            copy(self.catalogue)

    def test_invalid_arguments_are_rejected_before_access(self):
        for query in (' ', 'x' * 129, 'private\nname', None, False):
            with self.assertRaisesRegex(PlaylistError, '^invalid_query$'):
                self.catalogue.find(query)
        for bad in (0, True, 1.0, '32', 2 ** 63):
            with self.assertRaises(PlaylistError):
                self.catalogue.get(bad)
            with self.assertRaises(PlaylistError):
                self.catalogue.preview(32, page=bad)
        with self.assertRaises(PlaylistError):
            self.catalogue.preview(32, 'episode')
        self.current.assert_not_called()

    def test_ambiguous_or_malformed_fixtures_are_rejected(self):
        for change in (dict(private=1), dict(creator=''), dict(name='hidden\nrow'),
                       dict(items=list(self.titles)), dict(items=self.titles * 2)):
            with self.assertRaises(PlaylistError):
                replace(self.public, **change)
        for change in (dict(kind='episode'), dict(id=True), dict(title='')):
            with self.assertRaises(PlaylistError):
                replace(self.titles[0], **change)
        with self.assertRaises(PlaylistError):
            PlaylistCatalogue('personal', 3, [self.public, replace(self.hidden, id=21)], self.current)

    def test_catalogue_limits_reject_overflow_without_partial_results(self):
        items = tuple(Title('show', i, 'Example') for i in range(1, 2002))
        with self.assertRaises(PlaylistError):
            replace(self.public, items=items)
        full = [replace(self.public, id=i, items=items[:-1]) for i in range(1, 6)]
        full += [replace(self.empty, id=i) for i in range(6, 101)]
        catalogue = PlaylistCatalogue('personal', 3, full, self.current)
        self.assertEqual(len(catalogue.find()), 100)
        self.assertEqual(catalogue.preview(5, page=100), items[-21:-1])
        for rows in (full + [replace(self.empty, id=101)], full[:-1] + [replace(self.personal, id=100)]):
            with self.assertRaises(PlaylistError):
                PlaylistCatalogue('personal', 3, rows, self.current)
