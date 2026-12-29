"""Card identity and dialog isolation across synthetic account and source actions."""
from copy import copy
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_native_playback import EPISODE
from test_native_series import row
from tools.skin_actions import CardTarget
from tools.skin_details import open_details
from tools.skin_episodes import SeriesSnapshot, choose_episode
from tools.skin_history import SkinHistory
from tools.skin_home import HomeRows
from tools.skin_lists import CardLists
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_source import SkinSource
from tools.skin_view import home_window


class TargetTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        key = EPISODE['show_trakt_id']
        titles = (Title('movie', key, 'Same'), Title('show', key, 'Same'))
        self.catalogue = PlaylistCatalogue(*self.scope, [Playlist(1, 'Home', 'viewer', True, titles)],
                                           lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(1)
        window = home_window(self.rows, 201)
        self.movie = open_details(self.rows, window, 1, 'movie', key)
        self.show = open_details(self.rows, window, 1, 'show', key)
        self.series = [row(EPISODE, False, 501)]

    def episode(self):
        snapshot = SeriesSnapshot(*self.scope, datetime(2026, 12, 1, tzinfo=timezone.utc), self.series)
        return choose_episode(self.rows, self.show, lambda: snapshot, lambda _: 0)

    def test_episode_requires_exact_show_card_and_episode_id(self):
        choice = self.episode()
        with self.assertRaises(PlaylistError):
            CardTarget(self.rows, self.movie, choice)
        target = CardTarget(self.rows, self.show, choice)
        self.assertEqual((target.kind, target.trakt_id), ('episode', 501))
        self.series[0]['trakt_id'] = 502
        self.assertIsNone(target.current())
        self.series[0]['trakt_id'] = 501
        self.assertIsNone(target.current())

    def test_guard_discards_answer_and_cannot_reopen_after_withdrawal(self):
        target = CardTarget(self.rows, self.movie)
        with self.assertRaises(TypeError):
            copy(target)
        answer = Mock(side_effect=lambda: self.catalogue.revoke(1))
        for _ in range(2):
            with self.assertRaises(PlaylistError):
                target.guard(answer)()
        answer.assert_called_once_with()

    def test_reentrant_list_dialog_cannot_open_history_or_sources(self):
        with TemporaryDirectory() as profile:
            movie = CardTarget(self.rows, self.movie)
            show = CardTarget(self.rows, self.show)
            record = Mock()
            history = SkinHistory(profile, movie, sole_reporter=lambda: True, read=self.fail, record=record)
            lists = CardLists(profile, show, read_lists=lambda *_: [], read_membership=self.fail, record=record)
            source = SkinSource(self.rows, lambda: False)
            results = []

            def pick(*_):
                results.append(history.check())
                results.append(source.choose(self.movie, {}, requested=True, local=[], picker=self.fail))
                return -1

            lists.prompt('add', pick=pick, confirm=self.fail)
            self.assertEqual(results, ['busy', 'busy'])
            record.assert_not_called()
            self.assertFalse(movie.dialog_lock.locked())
