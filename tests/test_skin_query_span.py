"""Keep a local match while correcting text on either side of it."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_query_refinement as fixtures
from tools.skin_playlists import ListingInfo, Title


class QuerySpanTests(TestCase):
    def setUp(self):
        self.case = fixtures.QueryRefinementTests()
        self.addCleanup(self.case.doCleanups)
        self.search = self.case.search

    def test_delete_a_leading_word_one_key_at_a_time_on_ten_thousand_titles(self):
        title = 'Northern Glass'
        titles = tuple(Title('movie', i, title if i == 10000 else f'Signal {i}') for i in range(1, 10001))
        self.case.open(*(titles[i:i + 100] for i in range(0, len(titles), 100)))
        for query in ('Glass', *(title[i:] for i in range(10))):
            view = self.search(query)
            self.assertEqual((view.query, view.cards), (query, (('movie', 10000, title),)))
        self.assertEqual((self.case.scan.call_count, self.case.profile.call_count), (1, 22))

    def test_folded_offsets_survive_burst_but_cannot_match_an_unrelated_word(self):
        self.case.open((Title('movie', 1, 'Straße Park'), Title('show', 1, 'Straße Port')))
        self.search('Park')
        self.case.remote.edit(401, ' Straße Park ')
        self.case.remote.edit(401, 'ße Park')
        self.assertEqual(len(self.search('e PARK').cards), 1)
        self.case.scan.assert_called_once()
        self.assertEqual(len(self.search('e P').cards), 2)
        self.assertEqual(self.case.scan.call_count, 2)

    def test_miss_and_explicit_lookup_use_current_literal(self):
        self.case.open((Title('movie', 1, 'Cloud'),))
        self.search('Glass')
        self.search('Northern Glass')
        self.assertEqual(self.search(' Glass ').state, 'search_trakt')
        self.case.scan.assert_called_once()
        read = Mock(return_value=())
        self.case.remote.search_trakt(read=read, cancelled=lambda: False)
        read.assert_called_once_with(' Glass ', 401)

    def test_withdrawal_during_final_probe_reloads_surviving_alias(self):
        self.case.open((Title('movie', 1, 'Northern Glass', ListingInfo('Private')),),
                       (Title('movie', 1, 'Glass Bay', ListingInfo('Shared')),))
        self.search('Glass')
        self.search('Northern Glass')

        def check():
            if self.case.profile.call_count == 6:
                self.case.catalogue.revoke(1)
            return self.case.scope

        self.case.profile.side_effect = check
        self.assertEqual(self.search('Glass').cards, (('movie', 1, 'Glass Bay'),))
        self.assertEqual((self.case.scan.call_count, self.case.profile.call_count), (2, 8))
        self.assertEqual(self.case.remote.press('select').panel.description, 'Shared')
