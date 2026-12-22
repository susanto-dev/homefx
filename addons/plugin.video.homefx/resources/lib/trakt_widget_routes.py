"""Private opaque read routes; the public preview does not dispatch these routes."""
import re
from urllib.parse import parse_qsl, urlencode

BASE = 'plugin://plugin.video.homefx/'
_FIELDS = {
    'trakt_widget_menu': set(),
    'trakt_show_sources': set(),
    'trakt_catalogue_sources': set(),
    'trakt_catalogue': {'feed', 'ref'},
    'trakt_catalogue_page': {'feed', 'ref', 'page'},
    'trakt_catalogue_details': {'feed', 'ref', 'item'},
    'trakt_catalogue_lists': {'feed', 'ref', 'item'},
    'trakt_dashboard_sources': set(),
    'trakt_dashboard_shows': {'feed', 'ref'},
    'trakt_dashboard_details': {'feed', 'ref', 'item'},
    'trakt_selected_sources': set(),
    'trakt_selected_episodes': {'feed', 'ref'},
    'trakt_selected_page': {'feed', 'ref', 'page'},
    'trakt_selected_details': {'feed', 'ref', 'item'},
    'trakt_next_sources': set(),
    'trakt_next': {'ref'},
    'trakt_next_details': {'ref', 'item'},
    'trakt_continue_sources': set(),
    'trakt_continue': {'ref'},
    'trakt_continue_details': {'ref', 'item'},
    'trakt_calendar_sources': set(),
    'trakt_calendar': {'ref'},
    'trakt_calendar_details': {'ref', 'item'},
    'trakt_shows': {'ref'},
    'trakt_show_views': {'ref', 'item'},
    'trakt_sources': set(),
    'trakt_browse_sources': set(),
    'trakt_list_page': {'ref', 'page'},
    'trakt_discovery_page': {'ref', 'item', 'mode', 'page'},
    'trakt_combined_sources': set(),
    'trakt_combined_movies': {'ref', 'filter'},
    'trakt_combined_page': {'ref', 'filter', 'page'},
    'trakt_combined_details': {'ref', 'filter', 'item'},
    'trakt_movie_sources': set(),
    'trakt_movie_views': {'ref'},
    'trakt_list': {'ref'},
    'trakt_discovery': {'ref', 'item', 'mode'},
    'trakt_discovery_details': {'ref', 'item', 'mode', 'result'},
    'trakt_discovery_seasons': {'ref', 'item', 'mode', 'result'},
    'trakt_discovery_episodes': {'ref', 'item', 'mode', 'result', 'season'},
    'trakt_discovery_episode_details': {'ref', 'item', 'mode', 'result', 'season', 'episode'},
    'trakt_feed_seasons': {'feed', 'ref', 'item'},
    'trakt_feed_episodes': {'feed', 'ref', 'item', 'season'},
    'trakt_feed_episode_details': {'feed', 'ref', 'item', 'season', 'episode'},
    'trakt_seasons': {'ref', 'item'},
    'trakt_show_unwatched': {'ref', 'item'},
    'trakt_show_progress': {'ref', 'item', 'view'},
    'trakt_episodes': {'ref', 'item', 'season'},
    'trakt_details': {'ref', 'item'},
    'trakt_episode_details': {'ref', 'item', 'season', 'episode'},
}


DETAIL_ROUTES = frozenset({
    'trakt_catalogue_details',
    'trakt_dashboard_details', 'trakt_selected_details', 'trakt_details', 'trakt_episode_details', 'trakt_continue_details',
    'trakt_calendar_details', 'trakt_discovery_details', 'trakt_next_details',
    'trakt_discovery_episode_details', 'trakt_feed_episode_details', 'trakt_combined_details',
})

MOVIE_FILTERS = {
    'all': 'All movies with progress',
    'unwatched': 'Unwatched movies',
    'released_unwatched': 'Released unwatched movies',
    'unfinished': 'Unfinished released movies',
    'upcoming': 'Upcoming movies',
    'watched': 'Watched movies',
    'released_no_pause': 'Released unwatched without a partial pause',
    'undated_unwatched': 'Undated unwatched movies',
}

CATALOGUE_FEEDS = {
    'catalogue_all': 'All',
    'catalogue_movies': 'Movies',
    'catalogue_shows': 'Shows',
    'catalogue_shared': 'Shared (in 2 or more lists)',
    'catalogue_released': 'Released — newest first',
    'catalogue_upcoming': 'Upcoming — soonest first',
    'catalogue_next_30': 'Next 30 days',
    'catalogue_undated': 'Date unknown',
    'catalogue_single': 'Only in one list',
    'catalogue_released_movies': 'Released movies — newest first',
    'catalogue_released_shows': 'Premiered shows — newest first',
    'catalogue_upcoming_movies': 'Upcoming movies — soonest first',
    'catalogue_upcoming_shows': 'Upcoming show premieres — soonest first',
}

DASHBOARD_FEEDS = {
    'dashboard_all': 'All',
    'dashboard_started': 'In progress',
    'dashboard_new': 'Not started',
    'dashboard_current': 'Caught up',
    'dashboard_upcoming': 'With upcoming episodes',
    'dashboard_paused': 'With paused episodes',
    'dashboard_unknown_watch': 'Unknown watch status',
    'dashboard_no_aired': 'No known aired episodes',
}

CALENDAR_FEEDS = {
    'calendar_selected': 'Personal calendar — selected shows only',
}
CONTINUE_FEEDS = {
    'continue_movies': 'Continue watching — movies only',
    'continue_episodes': 'Continue watching — episodes only',
}
SELECTED_FEEDS = {
    'selected_continue': 'Continue watching episodes',
    'next': 'Next aired unwatched episode',
    'selected_upcoming': 'Upcoming episodes',
    'selected_unwatched': 'Aired unwatched episodes',
    'selected_recent_7': 'Aired unwatched — last 7 days (rolling)',
    'selected_recent_30': 'Aired unwatched — last 30 days (rolling)',
    'selected_upcoming_7': 'Upcoming episodes — next 7 days (rolling)',
    'selected_today': 'Episodes airing today (UTC)',
}

SHOW_PROGRESS_VIEWS = {
    'continue': 'Continue watching episodes',
    'next': 'Next aired unwatched episode',
    'upcoming': 'Upcoming episodes',
}

def _validate(route, params):
    if type(route) is not str or route not in _FIELDS:
        raise ValueError('invalid_widget_route')
    expected = _FIELDS[route]
    if route in {'trakt_continue', 'trakt_continue_details', 'trakt_calendar', 'trakt_calendar_details'} and 'feed' in params:
        expected = expected | {'feed'}
    if route in {'trakt_episodes', 'trakt_discovery_episodes', 'trakt_feed_episodes', 'trakt_list', 'trakt_list_page', 'trakt_details'} and 'filter' in params:
        expected = expected | {'filter'}
    if set(params) != expected:
        raise ValueError('invalid_widget_route')
    filters = {'all', 'aired_unwatched'} if route in {'trakt_episodes', 'trakt_discovery_episodes', 'trakt_feed_episodes'} else MOVIE_FILTERS
    if 'filter' in params and (type(params['filter']) is not str or params['filter'] not in filters):
        raise ValueError('invalid_widget_route')
    if 'view' in params and (type(params['view']) is not str or params['view'] not in SHOW_PROGRESS_VIEWS):
        raise ValueError('invalid_widget_route')
    if 'mode' in params and (type(params['mode']) is not str or params['mode'] not in {'search', 'related'}):
        raise ValueError('invalid_widget_route')
    if 'feed' in params:
        if route in {'trakt_continue', 'trakt_continue_details'}:
            feeds = CONTINUE_FEEDS
        elif route in {'trakt_calendar', 'trakt_calendar_details'}:
            feeds = CALENDAR_FEEDS
        elif route in {'trakt_catalogue', 'trakt_catalogue_page', 'trakt_catalogue_details', 'trakt_catalogue_lists'}:
            feeds = CATALOGUE_FEEDS
        elif route in {'trakt_dashboard_shows', 'trakt_dashboard_details'}:
            feeds = DASHBOARD_FEEDS
        elif route in {'trakt_feed_seasons', 'trakt_feed_episodes', 'trakt_feed_episode_details'}:
            feeds = SELECTED_FEEDS.keys() | DASHBOARD_FEEDS.keys() | CALENDAR_FEEDS.keys() | {'continue', 'continue_episodes', 'calendar'}
        else:
            feeds = SELECTED_FEEDS
        if type(params['feed']) is not str or params['feed'] not in feeds:
            raise ValueError('invalid_widget_route')
    for key in ('ref', 'item', 'result'):
        if key in params and (type(params[key]) is not str or
                              not re.fullmatch(r'[0-9a-f]{64}', params[key])):
            raise ValueError('invalid_widget_route')
    if 'page' in params and (type(params['page']) is not int or not 1 <= params['page'] <= 500):
        raise ValueError('invalid_widget_route')
    regular = route in {'trakt_discovery_episodes', 'trakt_discovery_episode_details',
                        'trakt_feed_episodes', 'trakt_feed_episode_details'}
    for key, minimum in [('season', 1 if regular else 0), ('episode', 1)]:
        if key in params and (type(params[key]) is not int or not minimum <= params[key] <= 10000):
            raise ValueError('invalid_widget_route')


def url(route, *, addon_id='plugin.video.homefx', **params):
    if addon_id not in {'plugin.video.homefx', 'plugin.video.homefx.development'}:
        raise ValueError('invalid_widget_addon')
    _validate(route, params)
    return 'plugin://' + addon_id + '/' + '?' + urlencode(dict(route=route, **params))


def parse(query):
    if type(query) is not str or not 1 <= len(query) <= 512:
        raise ValueError('invalid_widget_route')
    try:
        pairs = parse_qsl(query[1:] if query.startswith('?') else query,
                          keep_blank_values=True, strict_parsing=True, max_num_fields=7)
        data = dict(pairs)
        if len(data) != len(pairs) or 'route' not in data:
            raise ValueError()
        route = data.pop('route')
        for key in ('season', 'episode', 'page'):
            if key in data:
                if not re.fullmatch(r'0|[1-9][0-9]{0,4}', data[key]):
                    raise ValueError()
                data[key] = int(data[key])
        _validate(route, data)
        return route, data
    except (ValueError, TypeError):
        raise ValueError('invalid_widget_route') from None
