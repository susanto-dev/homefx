"""Correct the current local search without retaining earlier queries."""
from unittest import TestCase

import test_skin_query_refinement as fixtures
from tools.skin_playlists import ListingInfo, Title


class QueryCorrectionTests(TestCase):
    def setUp(self):
        self.case = fixtures.QueryRefinementTests()
        self.addCleanup(self.case.doCleanups)
        self.search = self.case.search

    def test_replace_last_word_on_ten_thousand_movies(self):
        names = ['Northern Glass', 'Northern Light', 'Northern Coast'] + [f'Signal {i}' for i in range(3, 10000)]
        titles = tuple(Title('movie', i, name) for i, name in enumerate(names, 1))
        self.case.open(*(titles[i:i + 100] for i in range(0, len(titles), 100)))
        for i in range(1, 15):
            view = self.search('Northern Glass'[:i])
        self.assertEqual(view.cards, (('movie', 1, 'Northern Glass'),))
        for i in range(13, 8, -1):
            view = self.search('Northern Glass'[:i])
            self.assertEqual(len(view.cards), 1 if i > 9 else 3)
        for i in range(10, 15):
            view = self.search('Northern Light'[:i])
        self.assertEqual(view.cards, (('movie', 2, 'Northern Light'),))
        self.assertEqual((self.case.scan.call_count, self.case.profile.call_count), (5, 48))

    def test_full_first_page_survives_but_the_tail_uses_the_corrected_literal(self):
        first = tuple(Title('movie', i, f'Glass Theme {i}') for i in range(1, 21))
        self.case.open(first, (Title('show', 1, 'Glass Scene'),))
        initial = self.search('Glass')
        self.search('Glass Theme')
        self.assertEqual(self.search('Glass'), initial)
        self.case.scan.assert_called_once()
        self.assertEqual(self.case.remote.jump(2).cards, (('show', 1, 'Glass Scene'),))

    def test_prepend_does_not_transfer_prefix_length_to_an_unrelated_word(self):
        self.case.open((Title('movie', 1, 'Straße'), Title('show', 1, 'Stone')))
        self.search('ß')
        self.assertEqual(self.search('STRASSE').cards, (('movie', 1, 'Straße'),))
        self.assertEqual(len(self.search('St').cards), 2)
        self.assertEqual(self.case.scan.call_count, 2)

    def test_backspace_after_a_miss_recovers_the_earlier_alias(self):
        self.case.open((Title('movie', 1, 'Harbor'),), (Title('movie', 1, 'Harbour'),))
        self.search('Harbo')
        self.assertEqual(self.search('Harbou').cards[0][2], 'Harbour')
        self.assertEqual(self.search('Harboux').state, 'search_trakt')
        self.assertEqual(self.search('Harbo').cards[0][2], 'Harbor')

    def test_last_probe_withdrawal_replaces_private_details_and_resets_prefix(self):
        self.case.open((Title('movie', 1, 'Dunes', ListingInfo('Private')),),
                       (Title('movie', 1, 'Dusk'),),
                       (Title('movie', 1, 'Dunes', ListingInfo('Shared')),))
        self.search('Du')
        self.search('Dunes')
        self.case.profile.reset_mock()

        def revoke():
            if self.case.profile.call_count == 2:
                self.case.catalogue.revoke(1)
            return self.case.scope

        self.case.profile.side_effect = revoke
        self.search('Dun')
        self.assertEqual(self.case.profile.call_count, 4)
        self.assertEqual(self.case.remote.press('select').panel.description, 'Shared')
        self.case.remote.press('back')
        self.assertEqual(self.search('Du').cards[0][2], 'Dusk')
