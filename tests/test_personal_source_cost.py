"""Full personal menus validate every grant against one canonical title."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import direct_selection, native_playback
from tools.personal_sources import choose_source


MOVIE = dict(kind='movie', trakt_id=17)
EPISODE = dict(kind='episode', show_trakt_id=17, season=0, episode=1)


def group(title, pattern):
    return [dict(identity=title.copy(), generation=2, authorized=True, fixture=pattern.format(i))
            for i in range(20)]


class PersonalMenuCostTests(TestCase):
    def choose(self, title, local, supplied, cloud):
        self.picker = Mock(return_value=-1)
        self.selected = Mock()
        self.search = Mock(return_value=[])
        status = choose_source(title, 2, local=local, supplied=supplied, cloud=cloud,
                               picker=self.picker, selected=self.selected, cancelled=lambda: False,
                               current_generation=lambda: 2, reviewed=True, configured=True,
                               enabled=True, search=self.search)
        self.assertEqual(status, 'cancelled')
        self.selected.assert_not_called()
        self.search.assert_not_called()

    def test_full_movie_and_episode_menus_do_not_rebuild_titles_for_each_candidate(self):
        for title in (MOVIE, EPISODE):
            with self.subTest(title=title), \
                    patch.object(direct_selection, '_metadata', wraps=direct_selection._metadata) as canonical, \
                    patch.object(native_playback, '_metadata', wraps=native_playback._metadata) as startup:
                self.choose(title, group(title, '/homefx-rehearsal/title{}.mkv'),
                            group(title, 'https://host.example/link{}'), group(title, 'cloud:item{}'))
                expected = tuple((origin, route, offset + i)
                                 for origin, route, offset in (('local', 'local', 0), ('supplied', 'host', 20),
                                                               ('cloud', 'cloud', 40)) for i in range(20))
                self.picker.assert_called_once_with(expected, (), True)
                canonical.assert_called_once_with(title)
                startup.assert_not_called()

    def test_bad_final_grant_invalidates_whole_group_without_automatic_search(self):
        for origin, pattern in (('local', '/homefx-rehearsal/title{}.mkv'),
                                ('supplied', 'https://host.example/link{}'),
                                ('supplied', 'https://media.example/video{}.mp4'),
                                ('cloud', 'cloud:item{}')):
            for change in (dict(authorized=False), dict(generation=True), dict(fixture=pattern.format('bad value')),
                           dict(identity=dict(EPISODE, season=False)), dict(identity=dict(EPISODE, episode=2))):
                with self.subTest(origin=origin, change=change):
                    rows = group(EPISODE, pattern)
                    rows[-1].update(change)
                    sources = dict(local=[], supplied=[], cloud=[])
                    sources[origin] = rows
                    self.choose(EPISODE, **sources)
                    self.picker.assert_called_once_with((), (origin,), True)
