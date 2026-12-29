"""Inactive Kodi-shaped read directory renderer with no imports or activation of Kodi."""
from datetime import date, timedelta
import math
import re
import unicodedata

from .trakt_auth import AuthError
from .trakt_client import ApiError
from .trakt_preferences import CATALOGUE_DATE_FEEDS, EPISODE_WINDOWS
from .trakt_list_ui import ListResult, _error_state
from . import trakt_widget_routes as routes


_PAGED_VIEWS = {
    'trakt_list_page': 'trakt_list',
    'trakt_discovery_page': 'trakt_discovery',
    'trakt_combined_page': 'trakt_combined_movies',
    'trakt_selected_page': 'trakt_selected_episodes',
    'trakt_catalogue_page': 'trakt_catalogue',
}


class _StagingCancelled(Exception):
    """Stop staging or delivery when cancellation arrives."""


def _catalogue_date(row):
    event = 'Movie release' if row['kind'] == 'movie' else 'Show premiere'
    instant = row['release_at']
    return event + ' ' + (instant.date().isoformat() + ' UTC' if instant is not None else 'date unknown')


def _catalogue_info(row):
    count = row['list_count']
    if row['kind'] not in {'movie', 'show'} or type(count) is not int or not 1 <= count <= 5:
        raise ValueError('invalid_catalogue_item')
    return ('Movie' if row['kind'] == 'movie' else 'Show') + ' — Selected lists: ' + str(count)


def _text(value):
    if type(value) is not str or len(value) > 4096:
        raise ValueError('invalid_display_text')
    # Printable labels need only Kodi markup escaping. Keep nonprinting
    # separators intact in the category-aware path below.
    if value.isprintable():
        return value.replace('[', '(').replace(']', ')')
    return ''.join(' ' if unicodedata.category(char).startswith('C') else
                   '(' if char == '[' else ')' if char == ']' else char for char in value)


def _description(row):
    parts = []
    overview = row.get('overview')
    if overview:
        parts.append(_text(overview))
    rating, votes = row.get('trakt_rating'), row.get('trakt_votes')
    if (type(rating) in (int, float) and 0 <= rating <= 10 and math.isfinite(rating)
            and type(votes) is int and 0 < votes <= 2147483647):
        parts.append('Trakt rating: ' + format(rating, '.1f') + '/10 (' + str(votes) + ' votes).')
    return '\n\n'.join(parts)


def _progress_text(row):
    if row.get('kind') not in {'movie', 'episode'} or row.get('watched') is True:
        return ''
    value = row.get('progress', 0)
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value < 100:
        raise ValueError('invalid_progress')
    if value == 0:
        return ''
    # Percentage is not a resume timestamp. Avoid rounding an unfinished value to 100.
    text = str(value)
    if text.endswith('.0'):
        text = text[:-2]
    return 'Unfinished progress: ' + text + '%.'


def _season_plot(row):
    fields = [('total', 'Total episodes'), ('watched', 'Watched'),
              ('aired_unwatched', 'Aired unwatched'), ('upcoming', 'Upcoming dates'),
              ('unknown_watched', 'Unknown watched status'), ('unknown_date', 'Unknown dates')]
    values = []
    for key, label in fields:
        count = row[key]
        if type(count) is not int or not 0 <= count <= 5000:
            raise ValueError('invalid_season_count')
        values.append(label + ': ' + str(count))
    return '. '.join(values) + '. Counts overlap; dates do not establish playable availability.'


def _media_identity(tag, row):
    """Expose public metadata IDs through Kodi's native typed interface only."""
    fields = [('trakt_id', 'trakt')]
    if row.get('kind') in {'movie', 'show'}:
        fields.append(('tmdb_id', 'tmdb'))
    fields.extend([('show_trakt_id', 'tvshow.trakt'), ('show_tmdb_id', 'tvshow.tmdb')])
    ids = {name: str(row[key]) for key, name in fields
           if type(row.get(key)) is int and 1 <= row[key] < 2**63}
    if ids:
        tag.setUniqueIDs(ids, 'trakt' if 'trakt' in ids else 'tvshow.trakt')
    if 'show_title' in row:
        tag.setTvShowTitle(_text(row['show_title']))


def _dashboard(row, feed):
    counts = [row[key] for key in ('aired_count', 'watched_count', 'remaining_count',
                                   'paused_count', 'upcoming_count')]
    aired, watched, remaining, paused, upcoming = counts
    state, code = row['progress_state'], row['next_code']
    if (row['kind'] != 'show' or any(type(value) is not int or not 0 <= value <= 5000 for value in counts)
            or watched + remaining > aired or paused > remaining
            or state not in {'started', 'new', 'current', 'unknown'}
            or type(code) is not str or (code and not re.fullmatch(r'S[0-9]{2,5}E[0-9]{2,5}', code))):
        raise ValueError('invalid_dashboard')
    progress = 'Unknown' if state == 'unknown' else routes.DASHBOARD_FEEDS['dashboard_' + state]
    next_text = 'Next ' + code if code else ('Next unknown' if state == 'unknown' else 'No next aired episode')
    unknown = aired - watched - remaining
    uncertainty = f" ({unknown} unknown)" if unknown else ""
    label = f"{_text(row['title'])} — {watched}/{aired} aired watched{uncertainty} — {next_text}"
    body = (f"Progress: {progress}\nWatched: {watched}/{aired} aired\nRemaining: {remaining}\n"
            f"Paused: {paused}\nUpcoming: {upcoming}\nUnknown watch status: {unknown}\n"
            f"{next_text}\nRegular seasons only. Remaining counts only known unwatched aired episodes.")
    if upcoming:
        future = row['first_upcoming']
        date_text = future['release_at'].strftime('%Y-%m-%d %H:%M UTC')
        future_text = f"Upcoming S{future['season']:02d}E{future['episode']:02d} — {date_text}"
        body += '\n' + future_text
        if feed == 'dashboard_upcoming':
            label = f"{_text(row['title'])} — {future_text}"
    if paused:
        latest = row['latest_pause']
        pause_text = f"Latest pause S{latest['season']:02d}E{latest['episode']:02d} — {latest['progress']}%"
        body += '\n' + pause_text
        if feed == 'dashboard_paused':
            label = f"{_text(row['title'])} — {pause_text}"
    if feed == 'dashboard_no_aired':
        label = f"{_text(row['title'])} — No known aired episodes"
    return label, body


def _numbered_episode_title(row):
    return f"S{row['season']}E{row['episode']} — {_text(row['title'])}"


def _calendar_title(row):
    return _text(row['show_title']) + ' — ' + _numbered_episode_title(row)


def _continue_episode_title(row):
    if 'show_title' in row:
        return _calendar_title(row)
    return _numbered_episode_title(row)


def _personal_calendar_title(row):
    # The calendar projection has already normalized the occurrence to UTC.
    return row['release_at'].strftime('%Y-%m-%d %H:%M UTC') + ' — ' + _calendar_title(row)


def _calendar_window(payload):
    start, days = payload['start_date'], payload['days']
    if type(start) is not str or len(start) != 10 or type(days) is not int or days != 7:
        raise ValueError('invalid_calendar_window')
    begin = date.fromisoformat(start)
    return begin.isoformat() + ' through ' + (begin + timedelta(days=days - 1)).isoformat()


def _episode_actions(params, season, addon_id, discovery=False):
    route = 'trakt_discovery_episodes' if discovery else 'trakt_episodes'
    fields = ('ref', 'item', 'mode', 'result') if discovery else ('ref', 'item')
    if 'feed' in params:
        route, fields = 'trakt_feed_episodes', ('feed', 'ref', 'item')
    scope = {key: params[key] for key in fields}
    return [(label, 'Container.Update(' + routes.url(route, addon_id=addon_id, **scope,
             season=season, filter=selection) + ')')
            for label, selection in [('All episodes in this season', 'all'),
                                     ('Aired unwatched episodes in this season', 'aired_unwatched')]]


class WidgetDirectoryUI:
    """Stage a complete read before submission; private Kodi disk caching is disabled.

    Inject xbmcplugin, xbmcgui.ListItem, DialogProgress and Monitor objects. Pass
    cancelled to the service factory before explicit reads. Constructor has no I/O.
    Kodi submission/finalization is not a transaction: final guard failures end the
    directory unsuccessfully, but actual skin retention/clearing needs device tests.
    """
    def __init__(self, plugin, list_item_factory, progress_factory, monitor, dialog=None, art_root=None, addon_id='plugin.video.homefx'):
        self._plugin, self._item = plugin, list_item_factory
        self._progress_factory, self._monitor = progress_factory, monitor
        self._progress = None
        routes.url('trakt_sources', addon_id=addon_id)
        self._addon_id = addon_id
        self._dialog = dialog
        # The caller supplies the installed add-on's local original-art directory.
        if art_root is not None and (type(art_root) is not str or not art_root.startswith('/')
                or not art_root.endswith('/') or '://' in art_root or '..' in art_root.split('/')
                or any(unicodedata.category(c).startswith('C') for c in art_root)):
            raise ValueError('invalid_art_root')
        self._art = {} if art_root is None else {
            'thumb': art_root + 'poster.png', 'poster': art_root + 'poster.png',
            'icon': art_root + 'icon.png', 'fanart': art_root + 'fanart.png'}

    def _url(self, route, **params):
        return routes.url(route, addon_id=self._addon_id, **params)

    def __repr__(self):
        return 'WidgetDirectoryUI(<private interaction>)'

    def _aborted(self):
        aborted = self._monitor.abortRequested()
        if type(aborted) is not bool:
            raise ValueError('invalid_ui_result')
        return aborted

    def cancelled(self):
        if self._aborted():
            return True
        if self._progress is not None:
            cancelled = self._progress.iscanceled()
            if type(cancelled) is not bool:
                raise ValueError('invalid_ui_result')
            return cancelled
        return False

    def _close(self):
        progress, self._progress = self._progress, None
        if progress is not None:
            progress.close()

    @staticmethod
    def _read(library, route, params):
        if route == 'trakt_widget_menu':
            return {'items': [
                {'name': 'Selected lists', 'route': 'trakt_sources'},
                {'name': 'Movie progress (reads Trakt history)', 'route': 'trakt_movie_sources'},
                {'name': 'Shows and episodes (progress views read Trakt history)', 'route': 'trakt_show_sources'},
                {'name': 'Continue watching (account-wide; reads history)', 'route': 'trakt_continue_sources'},
                {'name': 'Next aired episodes (selected lists; reads history)', 'route': 'trakt_next_sources'},
                {'name': 'Upcoming episodes (personal calendar)', 'route': 'trakt_calendar_sources'},
                {'name': 'Movies across selected lists (reads Trakt history)', 'route': 'trakt_combined_sources'},
                {'name': 'Episodes across selected lists (reads Trakt history)', 'route': 'trakt_selected_sources'},
                {'name': 'Show progress across selected lists (reads Trakt history)', 'route': 'trakt_dashboard_sources'},
                {'name': 'Titles across selected lists', 'route': 'trakt_catalogue_sources'},
            ], 'unsupported_count': 0, 'guard': lambda: None}
        if route == 'trakt_catalogue_sources':
            return library.widget_catalogue_sources()
        if route == 'trakt_catalogue':
            return library.widget_catalogue(params['feed'], params['ref'])
        if route == 'trakt_catalogue_page':
            return library.widget_catalogue_page(params['feed'], params['ref'], params['page'])
        if route == 'trakt_catalogue_lists':
            return library.widget_catalogue_lists(params['feed'], params['ref'], params['item'])
        if route == 'trakt_catalogue_details':
            return library.widget_catalogue_details(params['feed'], params['ref'], params['item'])
        if route == 'trakt_dashboard_sources':
            return library.widget_dashboard_sources()
        if route == 'trakt_selected_sources':
            return library.widget_selected_sources()
        if route in {'trakt_selected_episodes', 'trakt_dashboard_shows'}:
            return library.widget_selected_episodes(params['feed'], params['ref'])
        if route == 'trakt_selected_page':
            return library.widget_selected_page(params['feed'], params['ref'], params['page'])
        if route in {'trakt_selected_details', 'trakt_dashboard_details'}:
            return library.widget_selected_details(params['feed'], params['ref'], params['item'])
        if route == 'trakt_combined_sources':
            result = library.widget_combined_sources()
            source, = result['items']
            return dict(result, items=[{'filter': value, 'name': label, 'ref': source['ref']}
                                       for value, label in routes.MOVIE_FILTERS.items()])
        if route == 'trakt_combined_movies':
            return library.widget_combined_movies(params['ref'], params['filter'])
        if route == 'trakt_combined_page':
            return library.widget_combined_page(params['ref'], params['filter'], params['page'])
        if route == 'trakt_combined_details':
            return library.widget_combined_details(params['ref'], params['filter'], params['item'])
        if route == 'trakt_next_sources':
            return library.widget_next_sources()
        if route == 'trakt_next':
            return library.widget_next(params['ref'])
        if route == 'trakt_next_details':
            return library.widget_next_details(params['ref'], params['item'])
        if route == 'trakt_calendar_sources':
            return library.widget_calendar_sources()
        if route == 'trakt_calendar':
            return library.widget_calendar(**params)
        if route == 'trakt_calendar_details':
            return library.widget_calendar_details(params['ref'], params['item'], feed=params.get('feed', 'calendar'))
        if route == 'trakt_continue_sources':
            return library.widget_continue_sources()
        if route == 'trakt_continue':
            return library.widget_continue(**params)
        if route == 'trakt_continue_details':
            return library.widget_continue_details(params['ref'], params['item'], params.get('feed', 'continue'))
        if route in {'trakt_sources', 'trakt_browse_sources', 'trakt_movie_sources', 'trakt_show_sources'}:
            return library.widget_sources()
        if route == 'trakt_shows':
            return library.widget_shows(params['ref'])
        if route == 'trakt_show_views':
            result = library.widget_details(params['ref'], params['item'])
            if len(result['items']) != 1 or result['items'][0]['kind'] != 'show':
                raise ApiError('unavailable_selection')
            return dict(result, items=[
                {'name': 'Seasons and episodes (reads Trakt history)', 'route': 'trakt_seasons'},
                {'name': 'Aired unwatched episodes — all regular seasons', 'route': 'trakt_show_unwatched'},
            ] + [{'name': label + ' — this show, regular seasons',
                  'route': 'trakt_show_progress', 'view': view}
                 for view, label in routes.SHOW_PROGRESS_VIEWS.items()])
        if route == 'trakt_movie_views':
            result = library.widget_sources()
            if not any(row['ref'] == params['ref'] for row in result['items']):
                raise ApiError('unavailable_selection')
            return dict(result, items=[{'filter': value, 'name': label}
                        for value, label in routes.MOVIE_FILTERS.items()])
        if route == 'trakt_list_page':
            return library.widget_list_page(params['ref'], params['page'], movie_filter=params.get('filter'))
        if route == 'trakt_discovery_page':
            return library.widget_discovery_page(params['ref'], params['item'], params['mode'], params['page'])
        if route == 'trakt_list':
            return (library.widget_list(params['ref'], movie_filter=params['filter'])
                    if 'filter' in params else library.widget_list(params['ref']))
        if route == 'trakt_discovery':
            return library.widget_discovery(params['ref'], params['item'], params['mode'])
        if route == 'trakt_discovery_seasons':
            return library.widget_discovery_seasons(params['ref'], params['item'], params['mode'], params['result'])
        if route == 'trakt_discovery_episodes':
            return library.widget_discovery_episodes(params['ref'], params['item'], params['mode'], params['result'],
                                                    params['season'], episode_filter=params.get('filter', 'all'))
        if route == 'trakt_discovery_episode_details':
            return library.widget_discovery_episode_details(params['ref'], params['item'], params['mode'],
                                                           params['result'], params['season'], params['episode'])
        if route == 'trakt_discovery_details':
            return library.widget_discovery_details(params['ref'], params['item'], params['mode'], params['result'])
        if route == 'trakt_feed_seasons':
            return library.widget_feed_seasons(params['feed'], params['ref'], params['item'])
        if route == 'trakt_feed_episodes':
            return library.widget_feed_episodes(params['feed'], params['ref'], params['item'], params['season'],
                                                 episode_filter=params.get('filter', 'all'))
        if route == 'trakt_feed_episode_details':
            return library.widget_feed_episode_details(params['feed'], params['ref'], params['item'],
                                                        params['season'], params['episode'])
        if route == 'trakt_seasons':
            return library.widget_seasons(params['ref'], params['item'])
        if route == 'trakt_show_unwatched':
            return library.widget_show_unwatched(params['ref'], params['item'])
        if route == 'trakt_show_progress':
            return library.widget_show_progress(params['ref'], params['item'], params['view'])
        if route == 'trakt_episodes':
            return library.widget_episodes(params['ref'], params['item'], params['season'],
                                           episode_filter=params.get('filter', 'all'))
        if route == 'trakt_episode_details':
            return library.widget_episode_details(params['ref'], params['item'], params['season'], params['episode'])
        return (library.widget_details(params['ref'], params['item'], movie_filter=params['filter'])
                if 'filter' in params else library.widget_details(params['ref'], params['item']))

    def _new_item(self, label):
        item = self._item(label=label)
        if self.cancelled():
            raise _StagingCancelled()
        if self._art:
            item.setArt(dict(self._art))
        return item

    def _stage(self, route, params, rows):
        route = _PAGED_VIEWS.get(route, route)
        # Only these list shortcuts are identical across every title. Keep
        # their immutable commands local to this render and each menu separate.
        paged_command = full_command = None
        staged = []
        for row in rows:
            if self.cancelled():
                raise _StagingCancelled()
            target, folder = '', False
            if route == 'trakt_widget_menu':
                label = _text(row['name'])
                target, folder = self._url(row['route']), True
            elif route == 'trakt_show_views':
                label = _text(row['name'])
                target, folder = self._url(row['route'], ref=params['ref'], item=params['item'],
                    **({'view': row['view']} if 'view' in row else {})), True
            elif route in {'trakt_continue_sources', 'trakt_calendar_sources', 'trakt_next_sources'}:
                labels = routes.CALENDAR_FEEDS if route == 'trakt_calendar_sources' else routes.CONTINUE_FEEDS
                label = labels[row['feed']] if 'feed' in row else _text(row['name'])
                destination = {'trakt_calendar_sources': 'trakt_calendar', 'trakt_next_sources': 'trakt_next',
                               'trakt_continue_sources': 'trakt_continue'}[route]
                scope = {'feed': row['feed']} if 'feed' in row else {}
                target, folder = self._url(destination, ref=row['ref'], **scope), True
            elif route in {'trakt_sources', 'trakt_browse_sources', 'trakt_movie_sources', 'trakt_show_sources'}:
                label = _text(row['name'])
                destination = {'trakt_movie_sources': 'trakt_movie_views',
                               'trakt_show_sources': 'trakt_shows', 'trakt_browse_sources': 'trakt_list_page'}.get(route, 'trakt_list')
                target, folder = self._url(destination, ref=row['ref'],
                    **({'page': 1} if route == 'trakt_browse_sources' else {})), True
            elif route == 'trakt_catalogue_lists':
                owner = 'Personal' if row['personal'] else 'Liked'
                label = f"{row['position']}. {owner} — " + _text(row['name'])
                target, folder = self._url('trakt_list', ref=row['ref']), True
            elif route == 'trakt_catalogue_sources':
                label = routes.CATALOGUE_FEEDS[row['feed']]
                target, folder = self._url('trakt_catalogue', feed=row['feed'], ref=row['ref']), True
            elif route == 'trakt_dashboard_sources':
                label = routes.DASHBOARD_FEEDS[row['feed']]
                target, folder = self._url('trakt_dashboard_shows', feed=row['feed'], ref=row['ref']), True
            elif route == 'trakt_selected_sources':
                label = routes.SELECTED_FEEDS[row['feed']]
                target, folder = self._url('trakt_selected_episodes', feed=row['feed'], ref=row['ref']), True
            elif route == 'trakt_combined_sources':
                label = _text(row['name'])
                target, folder = self._url('trakt_combined_movies', ref=row['ref'], filter=row['filter']), True
            elif route == 'trakt_movie_views':
                label = _text(row['name'])
                target, folder = self._url('trakt_list', ref=params['ref'], filter=row['filter']), True
            elif route in {'trakt_seasons', 'trakt_discovery_seasons', 'trakt_feed_seasons'}:
                label = 'Season ' + str(row['season'])
                if route == 'trakt_feed_seasons':
                    scope = {key: params[key] for key in ('feed', 'ref', 'item')}
                    target = self._url('trakt_feed_episodes', **scope, season=row['season'])
                elif route == 'trakt_discovery_seasons':
                    scope = {key: params[key] for key in ('ref', 'item', 'mode', 'result')}
                    target = self._url('trakt_discovery_episodes', **scope, season=row['season'])
                else:
                    target = self._url('trakt_episodes', ref=params['ref'], item=params['item'], season=row['season'])
                folder = True
            else:
                label = _text(row['title'])
                if route == 'trakt_discovery':
                    target = self._url('trakt_discovery_details', ref=params['ref'], item=params['item'],
                                       mode=params['mode'], result=row['result_ref'])
                elif route == 'trakt_catalogue':
                    if params['feed'] in CATALOGUE_DATE_FEEDS:
                        label = _catalogue_date(row) + ' — ' + label
                    target = self._url('trakt_catalogue_details', feed=params['feed'], ref=params['ref'],
                                       item=row['item_ref'])
                elif route == 'trakt_dashboard_shows':
                    label, summary = _dashboard(row, params['feed'])
                    target = self._url('trakt_dashboard_details', feed=params['feed'], ref=params['ref'],
                                       item=row['item_ref'])
                elif route == 'trakt_selected_episodes':
                    if row['kind'] != 'episode':
                        raise ValueError('invalid_episode')
                    label = _calendar_title(row)
                    if params['feed'] in EPISODE_WINDOWS:
                        label = row['release_at'].strftime('%Y-%m-%d %H:%M UTC') + ' — ' + label
                    target = self._url('trakt_selected_details', feed=params['feed'], ref=params['ref'],
                                       item=row['item_ref'])
                elif route in {'trakt_calendar', 'trakt_next'}:
                    label = _personal_calendar_title(row) if route == 'trakt_calendar' else _calendar_title(row)
                    destination = 'trakt_next_details' if route == 'trakt_next' else 'trakt_calendar_details'
                    target = self._url(destination, **params, item=row['item_ref'])
                elif route == 'trakt_continue':
                    target = self._url('trakt_continue_details', **params, item=row['item_ref'])
                    if row['kind'] == 'episode':
                        label = _continue_episode_title(row)
                elif route == 'trakt_shows':
                    target, folder = self._url('trakt_show_views', ref=params['ref'], item=row['item_ref']), True
                elif route == 'trakt_combined_movies':
                    if row['kind'] != 'movie':
                        raise ValueError('invalid_movie')
                    target = self._url('trakt_combined_details', ref=params['ref'], filter=params['filter'],
                                       item=row['item_ref'])
                elif route == 'trakt_list':
                    destination = 'trakt_seasons' if row['kind'] == 'show' else 'trakt_details'
                    target = self._url(destination, ref=params['ref'], item=row['item_ref'],
                                       **({'filter': params['filter']} if 'filter' in params else {}))
                    folder = row['kind'] == 'show'
                elif route == 'trakt_feed_episodes':
                    label = _continue_episode_title(row)
                    scope = {key: params[key] for key in ('feed', 'ref', 'item')}
                    target = self._url('trakt_feed_episode_details', **scope,
                                       season=row['season'], episode=row['episode'])
                elif route == 'trakt_discovery_episodes':
                    label = _continue_episode_title(row)
                    scope = {key: params[key] for key in ('ref', 'item', 'mode', 'result')}
                    target = self._url('trakt_discovery_episode_details', **scope,
                                       season=row['season'], episode=row['episode'])
                elif route in {'trakt_episodes', 'trakt_show_unwatched', 'trakt_show_progress'}:
                    target = self._url('trakt_episode_details', ref=params['ref'], item=params['item'],
                                        season=row['season'], episode=row['episode'])
                    label = _numbered_episode_title(row)
            item = self._new_item(label)
            if route in {'trakt_seasons', 'trakt_discovery_seasons', 'trakt_feed_seasons'}:
                tag = item.getVideoInfoTag()
                tag.setTitle(label)
                tag.setMediaType('season')
                _media_identity(tag, row)
                tag.setSeason(row['season'])
                tag.setPlot(_season_plot(row))
                item.addContextMenuItems(_episode_actions(params, row['season'], self._addon_id,
                    discovery=route == 'trakt_discovery_seasons'))
            if route not in {'trakt_widget_menu', 'trakt_catalogue_lists', 'trakt_catalogue_sources', 'trakt_dashboard_sources', 'trakt_selected_sources', 'trakt_combined_sources', 'trakt_sources', 'trakt_browse_sources', 'trakt_movie_sources', 'trakt_movie_views',
                             'trakt_show_sources', 'trakt_show_views', 'trakt_seasons', 'trakt_discovery_seasons', 'trakt_feed_seasons', 'trakt_continue_sources', 'trakt_calendar_sources', 'trakt_next_sources'}:
                tag = item.getVideoInfoTag()
                tag.setTitle(label)
                tag.setMediaType('tvshow' if row['kind'] == 'show' else row['kind'])
                _media_identity(tag, row)
                year = row.get('year')
                if type(year) is int and 1 <= year <= 9999:
                    tag.setYear(year)
                watched = row.get('watched')
                if type(watched) is bool:
                    tag.setPlaycount(1 if watched else 0)
                status = 'watched' if watched is True else 'unwatched' if watched is False else 'unknown'
                release = row.get('release_at')
                date_text = release.isoformat() if release is not None else 'unknown'
                description = _description(row)
                if route == 'trakt_catalogue':
                    description = (_catalogue_info(row) + '\n' + description).strip()
                if 'trakt_rating' in row and 'trakt_votes' in row:
                    tag.setRating(row['trakt_rating'], row['trakt_votes'], 'trakt', True)
                if route == 'trakt_dashboard_shows':
                    tag.setPlot(summary)
                else:
                    tag.setPlot((description + '\n\n' if description else '') + 'Watch status: ' + status + '. Release/air date: ' + _text(date_text)
                                + '. ' + _progress_text(row)
                                + ' Date metadata does not establish a playable source.')
                if row['kind'] == 'episode':
                    tag.setSeason(row['season'])
                    tag.setEpisode(row['episode'])
                    if route not in {'trakt_continue', 'trakt_calendar', 'trakt_next', 'trakt_selected_episodes'}:
                        item.addContextMenuItems(_episode_actions(params, row['season'], self._addon_id,
                            discovery=route == 'trakt_discovery_episodes'))
            if route in {'trakt_continue', 'trakt_next', 'trakt_calendar', 'trakt_selected_episodes'} and row.get('kind') == 'episode':
                seasons = self._url('trakt_feed_seasons', feed=params.get('feed', route.removeprefix('trakt_')),
                                    ref=params['ref'], item=row['item_ref'])
                item.addContextMenuItems([('Browse seasons (reads Trakt history)', 'Container.Update(' + seasons + ')')])
            if route == 'trakt_discovery' and row.get('kind') == 'show':
                seasons = self._url('trakt_discovery_seasons', ref=params['ref'], item=params['item'],
                                    mode=params['mode'], result=row['result_ref'])
                item.addContextMenuItems([('Browse seasons (reads Trakt history)', 'Container.Update(' + seasons + ')')])
            if route in {'trakt_list', 'trakt_shows', 'trakt_catalogue'} and row.get('kind') in {'movie', 'show'}:
                source = (dict(ref=row['source_ref'], item=row['source_item']) if route == 'trakt_catalogue'
                          else dict(ref=params['ref'], item=row['item_ref']))
                search = self._url('trakt_discovery_page', **source, mode='search', page=1)
                item.addContextMenuItems([('Search this title (Trakt)', 'Container.Update(' + search + ')')])
                if row['kind'] == 'movie':
                    related = self._url('trakt_discovery_page', **source, mode='related', page=1)
                    item.addContextMenuItems([('Find related movies (Trakt)', 'Container.Update(' + related + ')')])
                elif route == 'trakt_catalogue':
                    seasons = self._url('trakt_seasons', **source)
                    item.addContextMenuItems([('Browse seasons (reads Trakt history)', 'Container.Update(' + seasons + ')')])
            if route == 'trakt_catalogue':
                lists = self._url('trakt_catalogue_lists', feed=params['feed'], ref=params['ref'],
                                  item=row['item_ref'])
                item.addContextMenuItems([('Show containing lists', 'Container.Update(' + lists + ')')])
            if route == 'trakt_list':
                if paged_command is None:
                    paged = self._url('trakt_list_page', ref=params['ref'], page=1,
                                      **({'filter': params['filter']} if 'filter' in params else {}))
                    paged_command = 'Container.Update(' + paged + ')'
                item.addContextMenuItems([('Open paged list', paged_command)])
            if route == 'trakt_list' and row.get('kind') == 'show':
                show_view = self._url('trakt_show_unwatched', ref=params['ref'], item=row['item_ref'])
                item.addContextMenuItems([('Aired unwatched episodes — all regular seasons',
                                          'Container.Update(' + show_view + ')')])
            elif route in {'trakt_seasons', 'trakt_episodes', 'trakt_show_unwatched', 'trakt_show_progress'}:
                show_view = self._url('trakt_show_unwatched', ref=params['ref'], item=params['item'])
                item.addContextMenuItems([('Aired unwatched episodes — all regular seasons',
                                          'Container.Update(' + show_view + ')')])
            if route in {'trakt_feed_seasons', 'trakt_feed_episodes'}:
                feed = params['feed']
                if feed in {'continue', 'next', 'calendar'}:
                    label = {'continue': 'Open Continue watching', 'next': 'Open Next aired',
                             'calendar': 'Open personal calendar'}[feed]
                    full_feed = self._url('trakt_' + feed, ref=params['ref'])
                elif feed in routes.CALENDAR_FEEDS:
                    label = 'Open ' + routes.CALENDAR_FEEDS[feed]
                    full_feed = self._url('trakt_calendar', ref=params['ref'], feed=feed)
                elif feed == 'continue_episodes':
                    label = 'Open ' + routes.CONTINUE_FEEDS[feed]
                    full_feed = self._url('trakt_continue', ref=params['ref'], feed=feed)
                elif feed in routes.DASHBOARD_FEEDS:
                    label = 'Open show progress (' + routes.DASHBOARD_FEEDS[feed] + ')'
                    full_feed = self._url('trakt_dashboard_shows', feed=feed, ref=params['ref'])
                else:
                    label = 'Open ' + routes.SELECTED_FEEDS[feed] + ' across selected lists'
                    full_feed = self._url('trakt_selected_episodes', feed=feed, ref=params['ref'])
                item.addContextMenuItems([(label, 'Container.Update(' + full_feed + ')')])
            elif route in {'trakt_discovery_seasons', 'trakt_discovery_episodes'}:
                search = self._url('trakt_discovery_page', ref=params['ref'], item=params['item'],
                                   mode=params['mode'], page=1)
                item.addContextMenuItems([('Open search results', 'Container.Update(' + search + ')')])
            elif route == 'trakt_next':
                full_feed = self._url('trakt_next', ref=params['ref'])
                item.addContextMenuItems([('Open Next aired', 'Container.Update(' + full_feed + ')')])
            elif route == 'trakt_calendar':
                full_feed = self._url('trakt_calendar', **params)
                label = 'Open ' + routes.CALENDAR_FEEDS.get(params.get('feed'), 'personal calendar')
                item.addContextMenuItems([(label, 'Container.Update(' + full_feed + ')')])
            elif route == 'trakt_continue':
                full_feed = self._url('trakt_continue', **params)
                label = 'Open ' + routes.CONTINUE_FEEDS.get(params.get('feed'), 'Continue watching')
                item.addContextMenuItems([(label, 'Container.Update(' + full_feed + ')')])
            elif route == 'trakt_dashboard_shows':
                seasons = self._url('trakt_feed_seasons', feed=params['feed'], ref=params['ref'], item=row['item_ref'])
                item.addContextMenuItems([('Browse seasons (reads Trakt history)', 'Container.Update(' + seasons + ')')])
                if params['feed'] in {'dashboard_upcoming', 'dashboard_paused'}:
                    key = 'first_upcoming' if params['feed'] == 'dashboard_upcoming' else 'latest_pause'
                    number = row[key]['season']
                    link = self._url('trakt_feed_episodes', feed=params['feed'], ref=params['ref'],
                                     item=row['item_ref'], season=number)
                    item.addContextMenuItems([(f'Open season {number} (reads Trakt history)',
                                               'Container.Update(' + link + ')')])
            elif route == 'trakt_catalogue_lists':
                paged = self._url('trakt_list_page', ref=row['ref'], page=1)
                catalogue = self._url('trakt_catalogue', feed=params['feed'], ref=params['ref'])
                item.addContextMenuItems([('Open paged list', 'Container.Update(' + paged + ')'),
                                          ('Return to catalogue', 'Container.Update(' + catalogue + ')')])
            elif route in {'trakt_selected_sources', 'trakt_selected_episodes', 'trakt_catalogue_sources', 'trakt_catalogue'}:
                scope = row if route.endswith('_sources') else params
                destination = 'trakt_catalogue_page' if route.startswith('trakt_catalogue') else 'trakt_selected_page'
                paged = self._url(destination, feed=scope['feed'], ref=scope['ref'], page=1)
                item.addContextMenuItems([('Open paged list', 'Container.Update(' + paged + ')')])
            elif route == 'trakt_movie_views':
                paged = self._url('trakt_list_page', ref=params['ref'], filter=row['filter'], page=1)
                full_list = self._url('trakt_list', ref=params['ref'])
                item.addContextMenuItems([('Open paged list', 'Container.Update(' + paged + ')'),
                                          ('Open full list', 'Container.Update(' + full_list + ')')])
            elif route in {'trakt_combined_sources', 'trakt_combined_movies'}:
                scope = row if route == 'trakt_combined_sources' else params
                paged = self._url('trakt_combined_page', ref=scope['ref'], filter=scope['filter'], page=1)
                item.addContextMenuItems([('Open paged list', 'Container.Update(' + paged + ')')])
            elif route == 'trakt_list':
                if full_command is None:
                    full_command = 'Container.Update(' + self._url('trakt_list', ref=params['ref']) + ')'
                item.addContextMenuItems([('Open full list', full_command)])
            elif 'ref' in params:
                full_list = self._url('trakt_list', ref=params['ref'])
                item.addContextMenuItems([('Open source list' if route == 'trakt_discovery' else 'Open full list',
                                          'Container.Update(' + full_list + ')')])
            # No IsPlayable flag, player call, arbitrary service URL or mutation action.
            staged.append((target, item, folder))
        return staged

    def _page_navigation(self, route, params, payload, staged):
        """Validate presentation metadata before staging opaque navigation links."""
        page, count, total, size = (payload[key] for key in ('page', 'page_count', 'total_items', 'page_size'))
        if (any(type(value) is not int for value in (page, count, total, size))
                or page != params['page'] or size != 20 or not 0 <= total <= 10000
                or count != max(1, (total + size - 1) // size) or not 1 <= page <= count
                or len(payload['items']) != max(0, min(size, total - (page - 1) * size))):
            raise ValueError('invalid_page')
        def target(number):
            return self._url(route, **dict(params, page=number))

        def link(label, step, end, end_label, jump_label):
            if self.cancelled():
                raise _StagingCancelled()
            item = self._new_item(label)
            distance = abs(end - page)
            actions = []
            if distance > 5:
                actions.append((jump_label, 'Container.Update(' + target(page + 5 * step) + ')'))
            if distance > 1:
                actions.append((end_label, 'Container.Update(' + target(end) + ')'))
            if actions:
                item.addContextMenuItems(actions)
            return target(page + step), item, True
        if page > 1:
            staged.insert(0, link('Previous page', -1, 1, 'First page', 'Back 5 pages'))
        if page < count:
            staged.append(link('Next page', 1, count, 'Last page', 'Forward 5 pages'))
        return staged

    def _check_delivery(self, guard):
        # Reading account and selection state can itself take us into shutdown.
        guard()
        if self.cancelled():
            raise _StagingCancelled()

    def render(self, library, handle, query, widget=False):
        result, staged, guard = ListResult('failed'), [], None
        details, detail_rows = False, []
        cleanup_failed = progress_opened = False
        try:
            if type(handle) is not int or handle < 0 or type(widget) is not bool:
                raise ValueError('invalid_ui_configuration')
            route, params = routes.parse(query)
            details = route in routes.DETAIL_ROUTES
            if details and widget:
                raise ValueError('invalid_widget_action')
            if self.cancelled():
                result = ListResult('cancelled')
            else:
                if not widget:
                    self._progress = self._progress_factory()
                    # The dialog cannot report cancellation until it is open.
                    if self._aborted():
                        raise _StagingCancelled()
                    self._progress.create('HomeFX — Trakt lists', 'Loading read-only account data…')
                    progress_opened = True
                    if self.cancelled():
                        raise _StagingCancelled()
                    self._progress.update(0)
                if self.cancelled():
                    result = ListResult('cancelled')
                else:
                    payload = self._read(library, route, params)
                    guard = payload['guard']
                    guard()
                    rows, unsupported = payload['items'], payload['unsupported_count']
                    if details:
                        if len(rows) != 1:
                            raise ValueError('invalid_details')
                        detail_rows = rows
                    else:
                        staged = self._stage(route, params, rows)
                        if route in _PAGED_VIEWS:
                            staged = self._page_navigation(route, params, payload, staged)
                    result = ListResult('partial' if unsupported else 'ready' if rows else 'empty',
                                        unsupported_count=unsupported)
        except _StagingCancelled:
            result = ListResult('cancelled')
        except (AuthError, ApiError) as error:
            result = ListResult(_error_state(error))
        except Exception:
            result = ListResult('failed')
        finally:
            # Closing releases the progress object and its cancellation flag.
            # Preserve cancellation on read errors, but never poll an unopened dialog.
            try:
                if (widget or progress_opened) and self.cancelled():
                    result = ListResult('cancelled')
            except Exception:
                cleanup_failed = True
                result = ListResult('failed')
            try:
                self._close()
            except Exception:
                cleanup_failed = True
                result = ListResult('failed')
        try:
            if not cleanup_failed and self.cancelled():
                result = ListResult('cancelled')
            successful = result.state in {'ready', 'empty', 'partial'}
            if successful:
                self._check_delivery(guard)
            if details:
                if successful:
                    row = detail_rows[0]
                    title = _text(row['title'])
                    if route == 'trakt_feed_episode_details':
                        title = _calendar_title(dict(row, show_title=row.get('show_title', 'Show title unavailable')))
                    elif route == 'trakt_episode_details':
                        title = _numbered_episode_title(row)
                    elif route == 'trakt_calendar_details':
                        title = _personal_calendar_title(row)
                    elif route == 'trakt_discovery_episode_details':
                        title = _continue_episode_title(row)
                    elif route in {'trakt_next_details', 'trakt_selected_details'}:
                        title = _calendar_title(row)
                    elif route == 'trakt_continue_details' and row['kind'] == 'episode':
                        title = _continue_episode_title(row)
                    if route == 'trakt_dashboard_details':
                        _, body = _dashboard(row, params['feed'])
                    else:
                        watched = row.get('watched')
                        status = 'watched' if watched is True else 'unwatched' if watched is False else 'unknown'
                        release = row.get('release_at')
                        date_text = release.isoformat() if release is not None else 'unknown'
                        description = _description(row)
                        body = (description + '\n\n' if description else '') + 'Watch status: ' + status + '\nRelease/air date: ' + _text(date_text)
                        progress = _progress_text(row)
                        if progress:
                            body += '\n' + progress
                    if route == 'trakt_catalogue_details':
                        if params['feed'] in CATALOGUE_DATE_FEEDS:
                            title = _catalogue_date(row) + ' — ' + title
                        body = _catalogue_info(row) + '\n' + body
                    body += '\nMetadata only. No playable source or playback action.'
                    self._check_delivery(guard)
                    self._dialog.textviewer(title, body)
                    self._check_delivery(guard)
                elif not widget and result.state != 'cancelled':
                    if not self._detail_failure(result):
                        result = ListResult('failed')
                return result
            category = result.message
            if successful and route in {'trakt_list', 'trakt_list_page'} and 'filter' in params:
                category = routes.MOVIE_FILTERS[params['filter']] + ' — this selected list only. ' + category
            if successful and route == 'trakt_catalogue_lists':
                category = 'Selected lists containing this title — ' + routes.CATALOGUE_FEEDS[params['feed']]
            if successful and route in {'trakt_catalogue', 'trakt_catalogue_page'}:
                category = ('Titles across selected lists — ' + routes.CATALOGUE_FEEDS[params['feed']] +
                            '. Watch history is not read. ' + category)
            if successful and route == 'trakt_dashboard_shows':
                category = ('Show progress — ' + routes.DASHBOARD_FEEDS[params['feed']] +
                            ' across selected lists. Regular seasons only. ' + category)
            if successful and route in {'trakt_selected_episodes', 'trakt_selected_page'}:
                category = routes.SELECTED_FEEDS[params['feed']] + ' — across selected lists. ' + category
            if successful and route in {'trakt_combined_movies', 'trakt_combined_page'}:
                category = routes.MOVIE_FILTERS[params['filter']] + ' — across selected lists. ' + category
            if successful and route in {'trakt_discovery', 'trakt_discovery_page'}:
                category = ('Title search' if params['mode'] == 'search' else 'Related movies') + (
                    ' — Trakt relevance order. Metadata only; watched status and playable availability unknown. ' + category)
            if successful and route in {'trakt_discovery_seasons', 'trakt_discovery_episodes'}:
                category = ('Discovered show — regular seasons; reads watched progress. ' + category)
                if route == 'trakt_discovery_episodes' and params.get('filter') == 'aired_unwatched':
                    category = 'Aired unwatched episodes — this season only. ' + category
            if successful and route in {'trakt_feed_seasons', 'trakt_feed_episodes'}:
                category = 'Feed show — regular seasons; reads watched progress. ' + category
                if route == 'trakt_feed_episodes' and params.get('filter') == 'aired_unwatched':
                    category = 'Aired unwatched episodes — this season only. ' + category
            if successful and route == 'trakt_show_unwatched':
                category = 'Aired unwatched — this show, regular seasons only. ' + category
            if successful and route == 'trakt_show_progress':
                category = routes.SHOW_PROGRESS_VIEWS[params['view']] + ' — this show, regular seasons only. ' + category
                if params['view'] == 'upcoming':
                    category += ' Dates are not playable availability or a complete personal calendar.'
            if successful and route in {'trakt_next_sources', 'trakt_next'}:
                category = ('Next aired — one earliest aired unwatched regular episode per unique show in selected lists. '
                            'Not Continue watching or Upcoming; dates do not establish playable availability. ' + category)
            if successful and route in {'trakt_continue_sources', 'trakt_continue'}:
                scope = routes.CONTINUE_FEEDS.get(params.get('feed'), 'Continue watching — this account')
                category = (scope + ', not limited to selected lists. '
                            'Reads paused titles, details and watched history; unknown watched status remains unknown. ' + category)
            if successful and route in {'trakt_calendar_sources', 'trakt_calendar'}:
                scope = routes.CALENDAR_FEEDS.get(params.get('feed'), 'Upcoming episodes — personal calendar')
                category = (scope + ', next 7 UTC dates. '
                            'Watched/collected/watchlisted scope; not every selected-list show. '
                            'Watched status unknown; dates do not establish playable availability. ' + category)
                if route == 'trakt_calendar':
                    category += ' UTC dates: ' + _calendar_window(payload) + '.'
            if successful and route in _PAGED_VIEWS:
                category = ('Page ' + str(payload['page']) + ' of ' + str(payload['page_count']) +
                            ' — ' + str(payload['total_items']) + ' supported titles. ' + category)
            self._plugin.setPluginCategory(handle, category)
            self._plugin.setContent(handle, 'videos')
            # Kodi setup can pump shutdown. Keep the account guard after
            # the monitor probe so a switch there also blocks submission.
            if successful and self.cancelled():
                raise _StagingCancelled()
            if successful:
                self._check_delivery(guard)
                if staged and self._plugin.addDirectoryItems(handle, staged, totalItems=len(staged)) is not True:
                    raise ValueError('directory_submission_failed')
                # Recheck ownership after submission and again after the
                # monitor probe, which can also pump account changes.
                guard()
                if self.cancelled():
                    raise _StagingCancelled()
                self._check_delivery(guard)
            if not self._finish_directory(handle, successful):
                return ListResult('failed')
        except _StagingCancelled:
            result = ListResult('cancelled')
            if not details and not self._fail_directory(handle, result):
                result = ListResult('failed')
        except (AuthError, ApiError) as error:
            result = ListResult(_error_state(error))
            if details and not widget:
                if not self._detail_failure(result):
                    result = ListResult('failed')
            elif not details:
                if not self._fail_directory(handle, result):
                    result = ListResult('failed')
        except Exception:
            result = ListResult('failed')
            if details and not widget:
                if not self._detail_failure(result):
                    result = ListResult('failed')
            elif not details:
                if not self._fail_directory(handle, result):
                    result = ListResult('failed')
        return result

    def _detail_failure(self, result):
        try:
            # A failed guard still reports its cause, but shutdown precludes a modal.
            if not self.cancelled():
                self._dialog.textviewer('HomeFX', result.message)
            return True
        except Exception:
            return False

    def _fail_directory(self, handle, result):
        reported = True
        try:
            self._plugin.setPluginCategory(handle, result.message)
        except Exception:
            reported = False
        # A failed status display must not prevent best-effort failed finalization.
        return self._finish_directory(handle, False) and reported

    def _finish_directory(self, handle, succeeded):
        # Kodi may have consumed the handle before raising. Never issue a
        # second completion for the same directory, even on an empty view.
        try:
            self._plugin.endOfDirectory(handle, succeeded=succeeded, cacheToDisc=False)
        except Exception:
            return False
        return True
