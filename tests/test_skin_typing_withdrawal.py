"""Recover the surviving Search card once after membership changes."""
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_resume import NOW
from test_skin_seasons import aired
from test_skin_source import EPISODE, local
from tools.skin_episodes import SeriesSnapshot
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_remote import SearchRemote
from tools.skin_source import SkinSource
from tools.skin_typing import TypingSearch


class TypingWithdrawalTests(TestCase):
    def open(self, lists):
        self.probe = Mock(return_value=('viewer', 4))
        self.catalogue = PlaylistCatalogue('viewer', 4, lists, self.probe)
        self.rows = HomeRows(self.catalogue)

    def test_relocated_page_500_show_keeps_episode_and_source_checks_without_rescanning(self):
        titles = tuple(Title('show', n, f'Show {n}') for n in range(1, 10001))
        lists = [Playlist(1, 'First', 'viewer', True, titles[:1])]
        lists.extend(Playlist(i + 1, 'Series', 'viewer', True, titles[i:i + 2000])
                     for i in range(1, len(titles), 2000))
        self.open(lists)
        remote = SearchRemote(self.rows)
        remote.edit(403, 'Show')
        remote.flush()
        remote.jump(500)
        remote.press('right')
        self.assertEqual(remote.press('select').panel.title, 'Show 9982')
        self.catalogue.revoke(1)
        self.probe.reset_mock()
        source = SkinSource(self.rows, lambda: False)
        series = Mock(return_value=SeriesSnapshot('viewer', 4, NOW, [dict(aired(2, 3), show_id=9982, title='Orbit')]))
        reader = Mock(side_effect=lambda title: [local(title)])
        with patch.object(self.catalogue, '_title_matches', wraps=self.catalogue._title_matches) as scan:
            card = remote.press('back')
            self.assertEqual((card.page, card.card, card.cards[0]), (500, 0, ('show', 9982, 'Show 9982')))
            panel = remote.press('select').panel
            self.assertTrue(remote.choose_episode(panel, series, lambda _: 0, episode_key=(2, 3), show_titles=True))
            panel = remote.refresh_details(remote.panel).panel
            self.assertEqual(panel.episode_title, 'Orbit')
            self.assertEqual(remote.request_sources(panel, source, requested=True, scope='local', local=reader,
                                                    picker=lambda *_: 0), 'accepted')
            reader.assert_called_once_with(dict(EPISODE, show_trakt_id=9982))
            handle = source.local_callbacks
            handle.callback('onAVStarted')()
            handle.callback('onPlayBackStopped')()
            self.assertEqual(remote.take_focus(handle), card)
            self.assertEqual((scan.call_count, self.probe.call_count, series.call_count), (1, 132, 8))

    def refine(self):
        first = tuple(Title('show', i, f'Moon {i}') for i in range(1, 20))
        rest = Title('show', 20, 'Moon 20'), Title('show', 21, 'Mirror')
        self.open([Playlist(1, 'One', 'viewer', True, first), Playlist(2, 'Two', 'viewer', True, rest)])
        self.tab = TypingSearch(self.rows)
        self.tab.edit(403, 'M')
        self.tab.flush()
        self.tab.edit(403, 'Moon')
        self.details = self.tab.flush().select(self.rows, 'show', 20)
        self.catalogue.revoke(1)

    def test_recovery_discards_backspace_proof(self):
        self.refine()
        page, slot = self.details.return_focus(self.rows)
        self.assertEqual((page.cards, slot), ((('show', 20, 'Moon 20'),), 0))
        self.tab.edit(403, 'M')
        page = self.tab.flush()
        self.assertEqual(page.cards[-1], ('show', 21, 'Mirror'))

    def test_back_from_explicit_results_reuses_recovered_page_until_next_withdrawal(self):
        self.refine()
        recovered, _ = self.details.return_focus(self.rows)
        self.tab.search_trakt((Title('movie', 1, 'Moon'),))
        with patch.object(self.catalogue, '_title_matches', wraps=self.catalogue._title_matches) as scan:
            page = self.tab.back()
            self.assertEqual(page.cards, recovered.cards)
            selected = page.select(self.rows, 'show', 20)
            scan.assert_not_called()
            self.probe.reset_mock()

            def withdraw():
                if self.probe.call_count == 2:
                    self.catalogue.revoke(2)
                return 'viewer', 4

            self.probe.side_effect = withdraw
            with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
                selected.return_focus(self.rows)
            scan.assert_called_once()

    def test_edit_inside_reprojection_cannot_restore_old_results(self):
        self.refine()
        self.probe.reset_mock()

        def edit():
            if self.probe.call_count == 4:
                self.tab.edit(403, 'Mirror')
            return 'viewer', 4

        self.probe.side_effect = edit
        with self.assertRaises(PlaylistError):
            self.details.return_focus(self.rows)
        self.assertEqual(self.tab.flush().cards, (('show', 21, 'Mirror'),))
