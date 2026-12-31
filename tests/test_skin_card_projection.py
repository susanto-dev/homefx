"""Local Search can stop once the visible cards are known."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search import title_search
from tools.skin_unified_search import local_search


class CardProjectionTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        self.probe = Mock(return_value=self.scope)
        first = (Title('movie', 1, 'Other'), Title('show', 1, 'Night'))
        rest = tuple(Title('movie', i, f'Night {i}') for i in range(2, 42))
        self.catalogue = PlaylistCatalogue(*self.scope, [
            Playlist(1, 'Owned', 'viewer', True, first + rest),
            Playlist(2, 'Shared', 'creator', False, (Title('movie', 1, 'Night alias'),) + rest),
        ], self.probe)
        self.rows = HomeRows(self.catalogue)

    def test_filtered_pages_agree_with_memberships_including_late_alias_and_short_tail(self):
        for control in (401, 402, 403):
            for page in range(1, 5):
                local = local_search(self.rows, control, ' NIGHT ', page=page)
                full = title_search(self.rows, control, ' NIGHT ', page=page)
                self.assertEqual(local.cards, full.cards)
        self.assertEqual(local_search(self.rows, 401, 'night').cards[0], ('movie', 1, 'Night alias'))
        self.assertEqual(len(title_search(self.rows, 401, 'night').containing(self.rows, 'movie', 1)), 2)

    def test_withdrawal_on_second_probe_reprojects_before_display(self):
        def probe():
            if self.probe.call_count == 2:
                self.catalogue.revoke(2)
            return self.scope

        self.probe.side_effect = probe
        result = local_search(self.rows, 401, 'night')
        self.assertEqual(self.probe.call_count, 2)
        self.assertEqual(result.cards[0], ('show', 1, 'Night'))
        self.assertEqual(result.cards[-1][1], 20)

    def test_card_limit_and_profile_checks_are_independent(self):
        with patch.object(self.catalogue, '_cards_only', wraps=self.catalogue._cards_only) as project:
            self.probe.side_effect = [self.scope, ('viewer', 2)]
            with self.assertRaises(PlaylistError):
                local_search(self.rows, 401, 'night')
            self.assertEqual(project.call_args.args[1:], (0, 20))
