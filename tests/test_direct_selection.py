"""Explicit title, permission and provider support checks for synthetic links."""
import unittest
from concurrent.futures import ThreadPoolExecutor

from tools.direct_selection import DirectSelection

MOVIE = {'kind': 'movie', 'trakt_id': 4}
EPISODE = {'kind': 'episode', 'show_trakt_id': 4, 'season': 1, 'episode': 2}
LINK = 'https://host.example/fixture-A_2'
YES = {'title_matches': True, 'authorized': True, 'host_supported': True}


class DirectSelectionTests(unittest.TestCase):
    def test_exact_choice_survives_caller_mutation_once(self):
        for title in (MOVIE, EPISODE):
            original = title.copy()
            choice = DirectSelection(original, LINK, 1)
            original.clear()
            self.assertNotIn(LINK, repr(choice))
            self.assertIs(choice.confirm(**YES), choice)
            self.assertEqual(choice.consume(title, 1), LINK)
            self.assertIsNone(choice.consume(title, 1))

    def test_reject_non_fixture_links_without_echoing_them(self):
        for link in (None, 1, 'http://host.example/source', 'https://host.example.evil/source',
                     'https://user@host.example/source', 'https://host.example:443/source',
                     'https://host.example/', 'https://host.example/' + 'x' * 65,
                     LINK + '?key=value', LINK + '#part', LINK + '%2F', LINK + '/other', LINK + '\n'):
            with self.assertRaisesRegex(ValueError, '^invalid_selection$'):
                DirectSelection(MOVIE, link, 1)

    def test_decision_requires_all_three_explicit_confirmations(self):
        for field in YES:
            for refusal in (False, None, 1, 'yes'):
                with self.subTest(field=field, refusal=refusal):
                    choice = DirectSelection(MOVIE, LINK, 1)
                    self.assertIsNone(choice.confirm(**dict(YES, **{field: refusal})))
                    self.assertIsNone(choice.confirm(**YES))
                    self.assertIsNone(choice.consume(MOVIE, 1))

    def test_unconfirmed_or_duplicate_decision_discards_link(self):
        choice = DirectSelection(MOVIE, LINK, 1)
        self.assertIsNone(choice.consume(MOVIE, 1))
        self.assertIsNone(choice.confirm(**YES))
        choice = DirectSelection(MOVIE, LINK, 1).confirm(**YES)
        self.assertIsNone(choice.confirm(**YES))
        self.assertIsNone(choice.consume(MOVIE, 1))

    def test_changed_title_or_account_discards_link(self):
        for title, generation in ((MOVIE, 1), (dict(EPISODE, episode=3), 1), (EPISODE, 2)):
            choice = DirectSelection(EPISODE, LINK, 1).confirm(**YES)
            self.assertIsNone(choice.consume(title, generation))
            self.assertIsNone(choice.consume(EPISODE, 1))

    def test_invalid_input_is_rejected_at_both_boundaries(self):
        for title, generation in ((None, 1), (dict(EPISODE, season=True), 1),
                                  (dict(EPISODE, link=LINK), 1), (EPISODE, True),
                                  (EPISODE, 1.0), (EPISODE, 0)):
            with self.assertRaisesRegex(ValueError, '^invalid_selection$'):
                DirectSelection(title, LINK, generation)
            choice = DirectSelection(EPISODE, LINK, 1).confirm(**YES)
            self.assertIsNone(choice.consume(title, generation))
            self.assertIsNone(choice.consume(EPISODE, 1))

    def test_parallel_consumers_receive_one_link_total(self):
        choice = DirectSelection(MOVIE, LINK, 1).confirm(**YES)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: choice.consume(MOVIE, 1), range(8)))
        self.assertCountEqual(results, [LINK] + [None] * 7)
