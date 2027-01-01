"""Reuse verified local matches across a burst of edits in one input turn."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_query_refinement as fixtures
from tools.skin_playlists import ListingInfo, Title


class BurstTests(TestCase):
    def setUp(self):
        self.case = fixtures.QueryRefinementTests()
        self.addCleanup(self.case.doCleanups)

    def burst(self, *texts, control=401):
        for text in texts:
            self.assertTrue(self.case.remote.edit(control, text))
        return self.case.remote.flush()

    def test_two_keys_per_turn_over_ten_thousand_titles(self):
        names = ['Northern Glass', 'Northern Light', 'Northern Coast'] + [f'Signal {i}' for i in range(3, 10000)]
        titles = tuple(Title('movie', i, name) for i, name in enumerate(names, 1))
        case = self.case
        case.open(*(titles[i:i + 100] for i in range(0, len(titles), 100)))
        text = names[0]
        for i in range(1, len(text), 2):
            result = self.burst(text[:i], text[:i + 1])
            self.assertEqual(result.query, text[:i + 1])
        self.assertEqual(result.cards, (('movie', 1, text),))
        self.assertEqual((case.scan.call_count, case.profile.call_count), (2, 14))
        self.assertEqual(self.burst('Northern Gla', 'Northern G', 'Northern Light').cards,
                         (('movie', 2, 'Northern Light'),))
        self.assertEqual(case.scan.call_count, 3)

    def test_no_query_after_blank_and_only_latest_literal_for_explicit_lookup(self):
        case = self.case
        case.open((Title('movie', 1, 'Shore'),))
        self.burst('x')
        result = self.burst('xy', 'xyz')
        self.assertEqual(result.state, 'search_trakt')
        case.scan.assert_called_once()
        read = Mock(return_value=())
        case.remote.search_trakt(read=read, cancelled=lambda: False)
        read.assert_called_once_with('xyz', 401)
        case.profile.reset_mock()
        self.assertEqual(self.burst('Sh', 'Sho', ' ').state, 'input')
        case.profile.assert_not_called()

    def test_withdrawal_during_last_probe_replaces_private_alias(self):
        case = self.case
        case.open((Title('movie', 1, 'Harbor', ListingInfo('Private')),),
                  (Title('movie', 1, 'Harbor', ListingInfo('Shared')),))
        self.burst('H')

        def check():
            if case.profile.call_count == 4:
                case.catalogue.revoke(1)
            return case.scope

        case.profile.side_effect = check
        self.burst('Ha', 'Har', 'Harb')
        self.assertEqual(case.scan.call_count, 2)
        self.assertEqual(case.remote.press('select').panel.description, 'Shared')

    def test_filter_change_and_prepend_cannot_reuse_wrong_page(self):
        case = self.case
        case.open((Title('movie', 1, 'Straße'), Title('show', 1, 'Stone')))
        self.burst('ß')
        self.assertEqual(len(self.burst('STRASSE', 'St').cards), 2)
        case.remote.edit(401, 'St')
        self.assertEqual(self.burst('St', 'Sto', control=403).cards, (('show', 1, 'Stone'),))
        self.assertEqual(case.scan.call_count, 3)
