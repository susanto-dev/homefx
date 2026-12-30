"""Local title discovery over a single synthetic, access-checked catalogue."""
from unittest import TestCase
from unittest.mock import Mock

from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title


SCOPE = ('viewer', 1)


class TitleSearchTests(TestCase):
    def setUp(self):
        self.current = Mock(return_value=SCOPE)
        self.movie = Title('movie', 42, 'Straße [HD]')
        self.show = Title('show', 42, 'Straße [HD]')
        self.alias = Title('movie', 42, 'Alternate')
        self.catalogue = PlaylistCatalogue(*SCOPE, [
            Playlist(1, 'Owned', 'viewer', True, (self.alias, self.show)),
            Playlist(2, 'Shared', 'creator', False, (self.movie, self.show)),
            Playlist(3, 'Hidden', 'creator', True, (self.movie, Title('show', 10, 'Secret'))),
        ], self.current)

    def test_literal_search_keeps_media_kinds_separate_and_includes_all_alias_memberships(self):
        query = '  STRASSE [hd]  '
        results = self.catalogue.search_titles(query)
        self.assertEqual(self.current.call_count, 2)
        lists = self.catalogue.find()
        self.assertEqual(results, ((self.movie, lists), (self.show, lists)))
        self.assertEqual(self.catalogue.search_titles(query, 'movie'), results[:1])
        self.assertEqual(self.catalogue.search_titles(query, 'show'), results[1:])
        self.assertEqual(self.catalogue.search_titles('alternate'), ((self.alias, lists),))
        self.assertNotRegex(repr(results), 'Straße|Owned|creator|Hidden')
        for text in ('.*', 'creator', 'Shared', 'Secret'):
            self.assertEqual(self.catalogue.search_titles(text), ())

    def test_filter_and_deduplicate_before_paginating(self):
        titles = tuple(Title(kind, i, f'Part {i}') for i in range(1, 22) for kind in ('movie', 'show'))
        catalogue = PlaylistCatalogue(*SCOPE, [
            Playlist(1, 'Short', 'creator', False, titles[:20]),
            Playlist(2, 'Full', 'viewer', True, titles),
        ], self.current)
        for kind, expected in (('all', titles), ('movie', titles[::2]), ('show', titles[1::2])):
            with self.subTest(kind=kind):
                for page in (1, 2, 3, 4):
                    results = catalogue.search_titles('part', kind, page=page)
                    self.assertEqual(tuple(item for item, _ in results), expected[(page - 1) * 20:page * 20])
                    for item, lists in results:
                        self.assertEqual([row.id for row in lists], [1, 2] if item.id <= 10 else [2])

    def test_late_alias_changes_first_page_and_displaces_last_match(self):
        alias = Title('show', 100, 'Other')
        match = Title('show', 100, 'Find later')
        titles = tuple(Title('movie', n, 'Find') for n in range(1, 21))
        catalogue = PlaylistCatalogue(*SCOPE, [
            Playlist(1, 'First', 'viewer', True, (alias, *titles)),
            Playlist(2, 'Later', 'viewer', True, (match, titles[-1])),
        ], self.current)
        first = catalogue.search_titles('find')
        self.assertEqual(tuple(item for item, _ in first), (match, *titles[:-1]))
        self.assertEqual(first[0][1], catalogue.find())
        self.assertEqual(catalogue.search_titles('find', page=2), ((titles[-1], catalogue.find()),))
        catalogue.revoke(2)
        self.assertEqual(tuple(item for item, _ in catalogue.search_titles('find')), titles)
        self.assertEqual(catalogue.search_titles('find', page=2), ())

    def test_full_page_inside_a_list_keeps_later_memberships_and_distinct_kinds(self):
        limit = 2 ** 63 - 1
        titles = tuple(Title(kind, i, 'Match') for i in (*range(1, 10), limit)
                       for kind in ('movie', 'show'))
        other = Title('movie', 10, 'Other')
        later = Title('movie', 10, 'Match too')
        catalogue = PlaylistCatalogue(*SCOPE, [
            Playlist(1, 'First', 'viewer', True, (*titles, other)),
            Playlist(2, 'Later', 'creator', False, (Title('show', limit, 'Alias'), later)),
        ], self.current)
        first, second = catalogue.find()
        expected = tuple((item, (first,)) for item in titles[:-1]) + ((titles[-1], (first, second)),)
        self.assertEqual(catalogue.search_titles('match'), expected)
        self.assertEqual(catalogue.search_titles('match', page=2), ((later, (first, second)),))

        def withdraw():
            if self.current.call_count == 2:
                catalogue.revoke(1)
            return SCOPE

        self.current.reset_mock()
        self.current.side_effect = withdraw
        self.assertEqual(catalogue.search_titles('match'), ((later, (second,)),))
        self.assertEqual(self.current.call_count, 2)

    def test_last_page_of_full_catalogue_is_reachable(self):
        entries = [Playlist(i + 1, 'Synthetic', 'viewer', True,
                            tuple(Title('movie', n, 'Sample') for n in range(i * 2000 + 1, i * 2000 + 2001)))
                   for i in range(5)]
        catalogue = PlaylistCatalogue(*SCOPE, entries, self.current)
        result = catalogue.search_titles('sample', page=500)
        self.assertEqual([item.id for item, _ in result], list(range(9981, 10001)))
        self.assertEqual(self.current.call_count, 2)

    def test_revocation_on_final_probe_removes_matching_alias_and_membership(self):
        def revoke():
            if self.current.call_count == 2:
                self.catalogue.revoke(2)
            return SCOPE

        self.current.side_effect = revoke
        result = self.catalogue.search_titles('straße')
        self.assertEqual(result, ((self.show, (self.catalogue.get(1),)),))
        self.assertEqual(self.catalogue.search_titles('straße', 'movie'), ())

    def test_profile_switch_expires_every_result_even_after_restoring_the_probe(self):
        self.current.side_effect = [SCOPE, ('viewer', 2), SCOPE]
        for _ in range(2):
            with self.assertRaisesRegex(PlaylistError, '^stale$'):
                self.catalogue.search_titles('straße')

    def test_invalid_search_is_rejected_before_profile_access(self):
        for text in (None, False, '', ' ', 'secret\nname', 'x' * 129):
            with self.assertRaisesRegex(PlaylistError, '^invalid_search$'):
                self.catalogue.search_titles(text)
        for options in ({'page': True}, {'page': 501}, {'page': 0}, {'page': 1.0}, {'kind': 'episode'}):
            with self.assertRaisesRegex(PlaylistError, '^invalid_search$'):
                self.catalogue.search_titles('secret', **options)
        self.current.assert_not_called()
