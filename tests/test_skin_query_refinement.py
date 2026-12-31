"""One guarded local title page can answer a narrower literal while typing."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import ListingInfo, Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_remote import SearchRemote, SearchView


class QueryRefinementTests(TestCase):
    def open(self, *groups):
        self.scope = 'viewer', 1
        self.profile = Mock(return_value=self.scope)
        lists = [Playlist(i, 'Row', 'viewer', True, group) for i, group in enumerate(groups, 1)]
        self.catalogue = PlaylistCatalogue(*self.scope, lists, self.profile)
        self.scan = self.enterContext(patch.object(self.catalogue, '_title_matches',
                                                   wraps=self.catalogue._title_matches))
        self.rows = HomeRows(self.catalogue)
        self.remote = SearchRemote(self.rows)

    def search(self, query, control=401):
        self.assertTrue(self.remote.edit(control, query))
        return self.remote.flush()

    def test_ten_thousand_titles_keep_profile_checks_and_live_query_for_explicit_lookup(self):
        names = ['Northern Glass', 'Northern Light', 'Northern Coast'] + [f'Signal {i}' for i in range(3, 10000)]
        titles = tuple(Title('movie', i, name) for i, name in enumerate(names, 1))
        self.open(*(titles[i:i + 100] for i in range(0, len(titles), 100)))
        text = 'Northern Glass'
        for i in range(1, len(text) + 1):
            view = self.search(text[:i])
            self.assertEqual(view.query, text[:i])
        self.assertEqual(view.cards, (('movie', 1, text),))
        self.assertEqual((self.scan.call_count, self.profile.call_count), (3, 28))
        self.assertEqual(self.remote.press('select').panel.title, text)
        self.assertEqual(self.remote.press('back'), view)
        self.scan.reset_mock()
        self.profile.reset_mock()
        for letter in 'work':
            text += letter
            self.assertEqual(self.search(text).state, 'search_trakt')
        self.assertEqual((self.scan.call_count, self.profile.call_count), (1, 8))
        read = Mock(return_value=(Title('movie', 8, text),))
        result = self.remote.search_trakt(read=read, cancelled=lambda: False)
        read.assert_called_once_with(text, 401)
        self.assertEqual(result.cards, (('movie', 8, text),))

    def test_full_prefix_can_survive_but_must_refill_from_later_alias_and_tail(self):
        first = (Title('movie', 1, 'Sky'),) + tuple(Title('movie', i, 'Skylight') for i in range(2, 23))
        self.open(first, (Title('movie', 1, 'Skylit'),))
        self.search('s')
        self.assertEqual(self.search(' SKY ').cards[0][2], 'Sky')
        self.assertEqual(self.scan.call_count, 1)
        self.assertEqual(self.search('skyli').cards[0], ('movie', 1, 'Skylit'))
        self.assertEqual(self.search('skylight').cards[-1][1], 21)
        self.assertEqual(self.scan.call_count, 3)
        self.assertEqual(self.remote.jump(2).cards[0][1], 22)
        self.assertEqual(self.search('skylight ').cards[0][1], 2)

    def test_withdrawal_during_second_probe_replaces_private_description(self):
        self.open((Title('movie', 1, 'Harbor', ListingInfo('Private')),),
                  (Title('movie', 1, 'Harbor', ListingInfo('Remaining')),))
        self.search('H')
        old = self.remote.press('select').panel
        self.assertEqual(old.description, 'Private')

        def check():
            if self.profile.call_count == 2:
                self.catalogue.revoke(1)
            return self.scope

        self.profile.reset_mock()
        self.profile.side_effect = check
        self.search('Ha')
        self.assertEqual((self.scan.call_count, self.profile.call_count), (2, 4))
        self.assertEqual(self.remote.press('select').panel.description, 'Remaining')

    def test_superseding_edit_during_probe_discards_prefix_and_retires_old_selection(self):
        self.open((Title('movie', 1, 'Harbor'), Title('show', 1, 'Sky')))
        tab = self.remote._typing
        tab.edit(401, 'Ha')
        selected = tab.flush().select(self.rows, 'movie', 1)
        tab.edit(401, 'Har')

        def replace():
            self.profile.side_effect = None
            tab.edit(403, 'Sky')
            return self.scope

        self.profile.side_effect = replace
        self.assertIsNone(tab.flush())
        with self.assertRaisesRegex(PlaylistError, 'stale'):
            selected.card(self.rows)
        self.assertEqual(tab.flush().cards, (('show', 1, 'Sky'),))

    def test_shorter_text_filter_exit_and_account_change_never_reuse_old_answer(self):
        self.open((Title('movie', 1, 'Straße'), Title('show', 1, 'Strand')))
        self.search('straß', 402)
        self.assertEqual(self.search('STRASSE', 402).cards[0][2], 'Straße')
        self.assertEqual(self.scan.call_count, 1)
        self.assertEqual(len(self.search('stra', 401).cards), 2)
        self.assertEqual(self.search('strand', 403).cards[0][0], 'show')
        self.assertEqual(self.remote.press('back').state, 'input')
        self.search('strand', 403)
        self.assertEqual(self.scan.call_count, 4)
        self.profile.side_effect = [self.scope, ('viewer', 2)]
        self.assertEqual(self.search('Strand', 403), SearchView('selection_lost'))
