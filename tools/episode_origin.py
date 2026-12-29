"""Return to an explicit episode in a selected-list season with synthetic data."""
from tools.list_origin import _GuardedOrigin
from tools.native_origin import _reference
from resources.lib.playback_events import _integer
from resources.lib.trakt_views import _series_rows


def _source(value):
    return (type(value) is tuple and len(value) == 4 and _reference(value[0]) and _reference(value[1])
            and type(value[2]) is int and 0 <= value[2] <= 999
            and type(value[3]) is str and value[3] in ('all', 'aired_unwatched'))


def _snapshot(source_ref, view):
    """Bind coordinates and Trakt ID together, ignoring mutable title and progress."""
    if (type(view) is not dict or type(view.get('items')) is not list
            or type(view.get('unsupported_count')) is not int or view['unsupported_count'] != 0
            or len(view['items']) > 5000 or any(type(item) is not dict for item in view['items'])):
        raise ValueError
    season, selection = source_ref[2:]
    rows = []
    for item in _series_rows(view['items']):
        show, number = item['show_trakt_id'], item['trakt_id']
        eligible = item['release_status'] == 'aired' and item['watched'] is False
        if (type(item['kind']) is not str or type(item['release_status']) is not str
                or not _integer(show, 1) or show != item['show_id'] or not _integer(number, 1)
                or type(item['id']) is not str or item['id'] != f'trakt:episode:{number}'
                or item['season'] != season or item.get('playable', False) is not False
                or item['aired_unwatched'] is not eligible or selection == 'aired_unwatched' and not eligible):
            raise ValueError
        rows.append(('episode', show, season, item['episode'], number))
    return None, len(rows), rows


class EpisodeOrigin(_GuardedOrigin):
    """Use the exact (list ref, show ref, season, filter) supplied to widget_episodes.

    The trusted fixture must pair those arguments with the fresh library result.
    A saved locator grants no permission to access or play media.
    """

    _kind = 'episode'
    _error = 'invalid_episode_origin'
    _valid_source = staticmethod(_source)
    _snapshot = staticmethod(_snapshot)

    @property
    def identity(self):
        _, show, season, episode, _ = self._item
        return dict(kind='episode', show_trakt_id=show, season=season, episode=episode)
