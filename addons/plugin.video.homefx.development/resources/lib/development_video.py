"""Deliberate Development video wiring using shared read-only components."""
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import math
import sqlite3
import stat
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

from . import development_config, request_limits, service_runtime, storage_probe, trakt_tokens, trakt_views
from . import trakt_widget_routes as routes
from .trakt_video import SEARCH_ACTIONS as TRAKT_SEARCH_ACTIONS, TraktVideo
from .trakt_auth import AuthError
from .trakt_client import ApiError, metadata_id, search_arguments
from .trakt_list_ui import ListResult, TraktListUI, _error_state
from .trakt_preferences import CONTINUE_KINDS
from .trakt_search_ui import TraktSearchUI
from .trakt_widget_ui import WidgetDirectoryUI, _calendar_title, _continue_episode_title, _dashboard, _progress_text, _text
from .account_flow import FlowResult

ADDON_ID = 'plugin.video.homefx.development'
TITLE = 'HomeFX Development Video'
SEARCH_ACTIONS = {**TRAKT_SEARCH_ACTIONS, 'search_list': 'catalogue', 'find_list': 'lists',
                  'find_continue': 'continue'}
ACTIONS = {'probe', 'status', 'connect', 'choose', 'check_lists', 'disconnect', 'widget_help',
           'calendar_days', 'compare_shows', 'compare_movies', 'unwatched_by_show', 'device_info',
           'time_catalogue', 'time_list', *SEARCH_ACTIONS}
STATES = {
    'disconnected': ('disconnected', 'Check the Kodi profile and Device / build information (no network). '
                     'A different Trakt app can use separate storage.'),
    'ready': ('credentials stored', 'This does not verify your login.'),
    'refresh_required': ('refresh required', 'The next online read may need to refresh your login. Keep the saved row.'),
    'refreshing': ('refresh in progress', 'Wait for the refresh to finish, then check status once more.'),
    'reauth': ('login required', 'Stop here. Reopening the row cannot sign you in. Keep the row and check the Kodi profile.'),
}

WIDGET_HELP = (
    ('Set up a saved list row',
     '1. Open Widget folders (choose in your skin) > Selected lists > your saved list. '
     'If none are saved, use Choose personal or liked lists first.\n'
     '2. Keep your current skin. In a free widget slot, find Video add-ons > HomeFX Development Video '
     'and follow the same path.\n'
     '3. Choose Use as widget inside the folder with titles. Set up each row separately. '
     'Picker labels vary by skin.\n\n'
     'This help uses no network or account storage. HomeFX never edits your skin.'),
    ('Choose a folder and check history use',
     'Each refresh can contact Trakt.\n\n'
     'Selected lists shows one saved list. Titles across selected lists combines your current choices. '
     'Neither needs watch history for the row. Opening seasons can read history.\n\n'
     'Movie progress (reads Trakt history) covers one list. Under Shows and episodes, progress views can read '
     'every regular season. Continue watching reads history across the account, even outside your lists.'),
    ('Check a row after restart',
     'Keep your login, lists and skin after an update. Open one Selected lists row first.\n\n'
     '1. Fully restart Kodi. Time from Home opening until you can move along the row.\n'
     '2. Move past the first tile. If there is a movie, open its details and press Back. '
     'Did focus return to that tile? Titles do not play.\n'
     '3. Leave Home and return. Time the same row again. Both readings include skin loading.'),
    ('Fix a blank or stale row',
     'Keep the row and login. Open Local connection status (no network).\n'
     '• refresh in progress — wait, then check again.\n'
     '• login required — stop. Reopening the row cannot sign you in.\n'
     '• disconnected — check the Kodi profile and Device / build information (no network).\n'
     '• credentials stored — check Local Trakt wait first. If none active and any requested wait has passed, '
     'check the original folder once with the expected account. '
     'A blank row alone cannot confirm an empty list.\n\n'
     'If the heading won’t open the list, try Open full list on a title or a separate menu shortcut.'),
    ('Troubleshoot by symptom', None),
)

WIDGET_SYMPTOMS = (
    ('Missing list or blank row',
     'Keep the row and your saved choices. Check Local connection status (no network) first.\n\n'
     'After any wait ends, confirm the expected account before using Check saved lists (reads Trakt list names). '
     'A missing position does not prove deletion. If all lists are found, check the original folder once.'),
    ('Slow row or service wait',
     'Open Local connection status (no network). Check Local Trakt wait and follow any wait requested by Trakt. '
     'Pause online checks until it ends.\n\n'
     'For a slow list, Time one selected list (reads Trakt) makes fresh requests. '
     'Compare initial lookup and content load with the time until you can move along the Home row.'),
    ('Unexpected sign-in',
     'Stop before reconnecting or disconnecting. Keep the saved row. Check the Kodi profile and '
     'Device / build information (no network).\n\n'
     'Open Local connection status (no network). If a refresh is in progress, wait. '
     'Stored credentials alone cannot verify the current login.'),
    ('Wrong titles or progress',
     'Check which folder you saved. A combined row follows your current lists. '
     'Continue watching can include titles outside those lists.\n\n'
     'Only compare progress with permission to read history. Next follows story order. '
     'Continue follows dated pauses. Unknown watch status does not mean unwatched.'),
    ('Back loses focus',
     'Move past the first tile, open movie details and press Back once. '
     'Check whether focus returns to that tile, the first tile or another row.\n\n'
     'Keep the skin and row unchanged. Note where focus landed. '
     'Leave out titles, account details, screenshots and logs.'),
)


def _limit_file(path):
    # Check the parent chain again after the credential lookup. Refuse even
    # ordinary sidecars rather than recovering a pending transaction.
    for parent in reversed(path.parents):
        try:
            if not stat.S_ISDIR(parent.lstat().st_mode):
                raise ValueError()
        except FileNotFoundError:
            return None
    for suffix in ('-journal', '-wal', '-shm'):
        try:
            Path(str(path) + suffix).lstat()
        except FileNotFoundError:
            continue
        raise ValueError()
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= 1024 * 1024:
        raise ValueError()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _trakt_wait(profile):
    """Snapshot an existing cooldown without initializing or reserving a request."""
    path = profile / 'limits' / 'requests.sqlite3'
    before = _limit_file(path)
    if before is None:
        return None
    uri = path.as_uri() + '?mode=ro'
    # Even a read-only WAL connection can create sidecars. Check only the
    # header via SQLite first, avoiding a raw close that could release another
    # connection's POSIX locks. Never use the unlocked copy for status.
    with closing(sqlite3.connect(uri + '&immutable=1', uri=True, timeout=0)) as probe:
        size = probe.execute('PRAGMA page_size').fetchone()[0]
        pages = probe.execute('PRAGMA page_count').fetchone()[0]
        if size * pages != before[2] or probe.serialize()[18:20] != b'\x01\x01':
            raise ValueError()
    if before != _limit_file(path):
        raise ValueError()
    with closing(sqlite3.connect(uri, uri=True, timeout=0)) as db:
        db.execute('BEGIN')
        request_limits.RequestLimits._schema(db)
        states, _ = request_limits.RequestLimits._read(db)
        deadline, last = states['trakt']
        now = time.time()
        if (not request_limits._number(now, request_limits.MAX_CLOCK)
                or now < last or before != _limit_file(path)):
            raise ValueError()
        return max(0, math.ceil(deadline - now))


def _local_status(profile):
    status = trakt_tokens.TokenStore(profile).snapshot().state
    label, guidance = STATES.get(status, ('unavailable', 'Keep the row and note where the check failed.'))
    try:
        seconds = _trakt_wait(profile)
    except Exception:
        wait = 'unavailable. Keep the row and check local status later.'
    else:
        if seconds is None:
            wait = 'no record. Follow any wait requested by Trakt.'
        elif not seconds:
            wait = 'none active. Follow any wait requested by Trakt.'
            if status == 'ready':
                wait += ' If the account is correct and any wait has passed, check the original folder once.'
        elif seconds > request_limits.MAX_WAIT:
            wait = 'more than one hour. Pause online reads and check local status later.'
        else:
            unit = 'second' if seconds == 1 else 'seconds'
            wait = f'{seconds} {unit} remaining. Pause online reads until the wait ends.'
    return f'Local status: {label}. No network test was run.\n\n{guidance}\n\nLocal Trakt wait: {wait}'


class _CatalogueSearch(TraktSearchUI):
    """Group local matches by their release or premiere at the time of the read."""

    @staticmethod
    def _release(row):
        release = row['release_at']
        if release is None and row['release_status'] == 'unknown':
            return None
        if (type(release) is datetime and release.tzinfo is timezone.utc
                and row['release_status'] in {'aired', 'upcoming'}):
            return release
        raise ValueError('invalid_search_result')

    @staticmethod
    def _label(fields):
        release = fields.release
        date = 'Date unknown' if release is None else release.date().isoformat() + ' UTC'
        return TraktSearchUI._label(fields) + ' — ' + date

    @staticmethod
    def _filters(rows):
        return _CatalogueSearch._date_filters(rows, TraktSearchUI._filters(rows))

    @staticmethod
    def _date_filters(rows, filters):
        # Keep the original indices for folder actions. Stable sorting retains
        # catalogue order for ties and the unknown group stays alphabetical.
        groups = {'aired': [], 'upcoming': [], 'unknown': []}
        for index, row in enumerate(rows):
            groups[row.status].append(index)
        for status, label in (('aired', 'Released — newest first'),
                              ('upcoming', 'Upcoming — soonest first'),
                              ('unknown', 'Date unknown')):
            indices = groups[status]
            if indices:
                if status != 'unknown':
                    indices.sort(key=lambda i: rows[i].release, reverse=status == 'aired')
                filters.append((f'{label} ({len(indices)})', indices))
        # Split only mixed date groups. Their indices already have the right
        # chronology and still point into the original result for each action.
        for status, label in (('upcoming', 'Upcoming'), ('aired', 'Released')):
            movies, shows = [], []
            for index in groups[status]:
                target = movies if rows[index].kind == 'movie' else shows
                target.append(index)
            if movies and shows:
                filters.append((f'{label} movies ({len(movies)})', movies))
                filters.append((f'{label} shows ({len(shows)})', shows))
        return filters


class _SavedListFinder(TraktSearchUI):
    """Match the saved index locally, then open an existing folder by opaque reference."""

    _destinations = (
        ('Browse titles (20 per page)', 'trakt_list_page'),
        ('Browse shows', 'trakt_shows'),
        ('Movie progress views (reads Trakt history)', 'trakt_movie_views'),
    )

    def _search(self, factory, kind, open_folder):
        if kind != 'lists' or not callable(open_folder):
            raise ValueError('invalid_search_configuration')

        def read_query(guard=None):
            def stopped():
                return self.cancelled() if guard is None else self._view_cancelled(guard)

            if stopped():
                return None
            query = self._dialog.input('Find saved list by name (query stays local)')
            if stopped() or (type(query) is str and not query.strip()):
                return None
            if type(query) is not str:
                raise ValueError('invalid_search_input')
            return search_arguments(query)[0].casefold()

        needle = read_query()
        if needle is None:
            return ListResult('cancelled')
        if not self._start_progress('HomeFX — Find saved list', 'Loading list names from Trakt…'):
            return ListResult('cancelled')
        runtime = factory(cancelled=self.cancelled)
        if self.cancelled():
            return ListResult('cancelled')
        sources = runtime.library.widget_sources()
        cancelled = self.cancelled()
        self._close()
        if cancelled or self.cancelled():
            return ListResult('cancelled')
        rows, guard = sources['items'], sources['guard']
        if type(rows) is not list or len(rows) > 100:
            raise ValueError('invalid_search_result')
        if not rows:
            if self._view_cancelled(guard):
                return ListResult('cancelled')
            self._dialog.textviewer(TITLE, 'No saved lists. Use Choose personal or liked lists first.')
            return ListResult('cancelled' if self._view_cancelled(guard) else 'ready')

        def pick(heading, choices, focus=0):
            if self._view_cancelled(guard):
                return None
            index = self._dialog.select(heading, choices, preselect=focus)
            if self._view_cancelled(guard):
                return None
            if type(index) is not int or not -1 <= index < len(choices):
                raise ValueError('invalid_ui_result')
            return index

        index = [(row['name'].casefold(), f"List {i} — {_text(row['name'])}", row['ref'])
                 for i, row in enumerate(rows, 1)]
        actions = [label for label, _ in self._destinations]
        selected = 0
        while True:
            matches = [(label, ref) for name, label, ref in index if needle in name]
            labels = [label for label, _ in matches] + ['Change search']
            heading = 'Matching saved lists' if matches else 'No matching saved lists'
            selected = pick(heading, labels, selected)
            if selected is None or selected == -1:
                return ListResult('cancelled' if selected is None else 'ready')
            if selected == len(matches):
                needle = read_query(guard)
                if needle is None:
                    return ListResult('cancelled')
                selected = 0
                continue
            action = pick('Open saved list', actions)
            if action is None:
                return ListResult('cancelled')
            if action == -1:
                continue
            route = self._destinations[action][1]
            params = {'page': 1} if route == 'trakt_list_page' else {}
            open_folder(route, ref=matches[selected][1], **params)
            return ListResult('ready')


class _ContinueFinder(TraktSearchUI):
    """Match only the completed, newest-first pause snapshot for the chosen scope."""

    @staticmethod
    def _matches(rows, needle, feed):
        if type(rows) is not list or len(rows) > 50:
            raise ValueError('invalid_search_result')
        matches = []
        for row in rows:
            kind, title, watched = row['kind'], row['title'], row['watched']
            progress = _progress_text(row)
            if (kind not in CONTINUE_KINDS[feed]
                    or row['playable'] is not False or row['release_status'] != 'aired'
                    or (watched is not False and watched is not None) or not progress):
                raise ValueError('invalid_search_result')
            show = row.get('show_title') if kind == 'episode' else None
            if needle not in title.casefold() and not (show and needle in show.casefold()):
                continue
            if kind == 'movie':
                label = 'Movie — ' + _text(title)
            else:
                label = 'Episode — ' + _continue_episode_title(row)
            status = 'unknown' if watched is None else 'unwatched'
            paused = row['last_played'].astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
            detail = (f'{label}\nLast paused: {paused}\nWatch status: {status}\n{progress}\n'
                      'Metadata only. No playable source or playback action.')
            matches.append((label, detail))
        return matches

    def _search(self, factory, kind, open_folder):
        if kind != 'continue' or open_folder is not None:
            raise ValueError('invalid_search_configuration')
        if self.cancelled():
            return ListResult('cancelled')
        feeds = ('continue', 'continue_movies', 'continue_episodes')
        scope = self._dialog.select('Continue watching — account-wide Trakt history',
                                    ['Movies and episodes', 'Movies only', 'Episodes only'], preselect=0)
        if self.cancelled() or (type(scope) is int and scope == -1):
            return ListResult('cancelled')
        if type(scope) is not int or not 0 <= scope < len(feeds):
            raise ValueError('invalid_ui_result')
        feed = feeds[scope]
        query = self._dialog.input('Find by title (query stays local)')
        if self.cancelled() or (type(query) is str and not query.strip()):
            return ListResult('cancelled')
        needle = search_arguments(query)[0].casefold()
        if not self._start_progress(TITLE, 'Loading Continue watching from Trakt…'):
            return ListResult('cancelled')
        library = factory(cancelled=self.cancelled).library
        if self.cancelled():
            return ListResult('cancelled')
        sources = library.widget_continue_sources()
        source, = [row for row in sources['items'] if row.get('feed', 'continue') == feed]
        if self._view_cancelled(sources['guard']):
            return ListResult('cancelled')
        result = library.widget_continue(source['ref'], feed=feed)
        cancelled = self.cancelled()
        self._close()
        if cancelled or self.cancelled():
            return ListResult('cancelled')

        def guard():
            sources['guard']()
            result['guard']()

        rows = result['items']
        matches = self._matches(rows, needle, feed)
        if not rows:
            if self._view_cancelled(guard):
                return ListResult('cancelled')
            self._dialog.textviewer(TITLE, 'No eligible pauses in this view.')
            return ListResult('cancelled' if self._view_cancelled(guard) else 'ready')

        focus = 0
        while not self._view_cancelled(guard):
            heading = ('Continue watching — newest pauses first' if matches else
                       'No matching titles in Continue watching')
            labels = [label for label, _ in matches] + ['Change search']
            focus = self._dialog.select(heading, labels, preselect=focus)
            if self._view_cancelled(guard):
                return ListResult('cancelled')
            if type(focus) is not int or not -1 <= focus <= len(matches):
                raise ValueError('invalid_ui_result')
            if focus == -1:
                return ListResult('ready')
            if focus == len(matches):
                query = self._dialog.input('Find by title (query stays local)')
                if self._view_cancelled(guard) or (type(query) is str and not query.strip()):
                    return ListResult('cancelled')
                matches = self._matches(rows, search_arguments(query)[0].casefold(), feed)
                focus = 0
                continue
            self._dialog.textviewer('HomeFX — Continue watching', matches[focus][1])
        return ListResult('cancelled')


class _SingleListSearch(_CatalogueSearch):
    """Reuse the guarded local pager without implying cross-list membership."""

    _back = False

    def cancelled(self):
        return self._back or super().cancelled()

    def choose(self, sources):
        if self.cancelled():
            raise ValueError()
        self._close()
        choices = sources['items']
        if type(choices) is not list or len(choices) > 100:
            raise ValueError()
        labels = [f"List {i} — {_text(row['name'])}" for i, row in enumerate(choices, 1)]
        sources['guard']()
        if not choices or self.cancelled():
            return None
        choice = self._dialog.select('Search one saved list', labels)
        if type(choice) is not int or not -1 <= choice < len(choices):
            raise ValueError('invalid_ui_result')
        if choice == -1:
            self._back = True
        if self.cancelled():
            return None
        if not self._start_progress('HomeFX — Local search', 'Loading the chosen list from Trakt…'):
            return None
        sources['guard']()
        if self.cancelled():
            return None
        return choices[choice]['ref']

    _single_list = True

    @staticmethod
    def _filters(rows):
        filters = [(f'All ({len(rows)})', list(range(len(rows))))]
        for kind, label in (('movie', 'Movies'), ('show', 'Shows')):
            indices = [i for i, row in enumerate(rows) if row.kind == kind]
            if indices:
                filters.append((f'{label} ({len(indices)})', indices))
        return _CatalogueSearch._date_filters(rows, filters)


class _SingleListRead:
    """Keep both the saved selection and the chosen list pinned through paging."""

    def __init__(self, library, search):
        self._library, self._search = library, search

    def search_snapshot(self):
        sources = self._library.widget_sources()
        ref = self._search.choose(sources)
        if ref is None:
            return dict(sources, items=[])
        result = self._library.widget_list(ref)
        check_sources, check_list = sources['guard'], result['guard']

        def guard():
            check_sources()
            check_list()

        guard()
        rows = result['items']
        if type(rows) is not list or len(rows) > 10000:
            raise ValueError('invalid_search_result')
        ordered = sorted(rows, key=lambda row: (row['title'].casefold(), row['year'] or 10000,
                                                 row['kind'], row['trakt_id']))
        return dict(result, items=ordered, guard=guard)


class _ListFolders:
    """Disambiguate picker labels without changing guarded folder references."""

    def __init__(self, library):
        self._library = library

    def widget_sources(self):
        result = self._library.widget_sources()
        rows = result['items']
        names = {' '.join(_text(row['name']).split()).casefold() for row in rows}
        if len(names) == len(rows):
            return result
        # Number every row so an existing name like "List 1 — Movies" cannot
        # collide with a generated label. Kodi escapes the names when staging.
        items = [dict(row, name=f"List {index} — {row['name']}") for index, row in enumerate(rows, 1)]
        return dict(result, items=items)


class _ListChoices:
    """Label choices and confirm removals inside the existing guarded save."""
    def __init__(self, library, dialog, cancelled):
        self._library, self._dialog, self._cancelled = library, dialog, cancelled

    def capture_view_guard(self, *, selected=None):
        return self._library.capture_view_guard(selected=selected)

    def choose_lists(self, chooser, *, cancelled=None):
        def confirm(refs, selected):
            # Keep the index order and IDs. Only the picker sees these names,
            # which pass through its normal Kodi markup escaping.
            positions = {key: i for i, key in enumerate(selected, 1)}
            display = []
            for ref in refs:
                owner = 'Personal' if ref.writable else 'Liked'
                position = f'List {positions[ref.key]} — ' if ref.key in positions else ''
                display.append(replace(ref, name=f'{position}{owner} — {ref.name}'))
            guard = self.capture_view_guard(selected=selected)
            chosen = chooser(tuple(display), selected)
            if chosen is None or self._cancelled():
                return None
            missing = len(set(selected).difference(ref.key for ref in refs))
            if missing or (selected and not chosen):
                question = 'Replace saved list choices?' if chosen else 'Clear all saved list choices?'
                prompt = (f'{question}\nPreviously saved: {len(selected)}. Missing from this lookup: {missing}. '
                          f'New selection: {len(chosen)}.\nRows for removed lists may stop working. '
                          'Choose No to keep your saved choices. Trakt lists will not change.')
                # The last cancellation probe can replace the saved selection.
                guard()
                if self._dialog.yesno(TITLE, prompt) is not True or self._cancelled():
                    return None
            return chosen
        return self._library.choose_lists(confirm, cancelled=cancelled)


class _SnapshotBrowser(TraktListUI):
    """Load a complete read-only view before opening any result dialog."""

    _default_feed = None

    def _stopped(self, guard):
        # Kodi can switch profiles during the shutdown poll.
        if self.cancelled():
            return True
        if guard is not None:
            guard()
        return False

    def _pick(self, heading, labels, focus=0, *, guard=None):
        if self._stopped(guard):
            return None
        index = self._dialog.select(heading, labels, preselect=focus)
        if self._stopped(guard):
            return None
        if type(index) is not int or not -1 <= index < len(labels):
            raise ValueError('invalid_ui_result')
        return index

    def _load(self, factory, feed, message):
        try:
            try:
                if not self._start_progress(TITLE, message):
                    return False
                library = factory(cancelled=self.cancelled).library
                if self.cancelled():
                    return False
                sources = self._sources(library)
                source, = [row for row in sources['items'] if row.get('feed', self._default_feed) == feed]
                sources['guard']()
                if self.cancelled():
                    return False
                result = self._read(library, feed, source['ref'])
                if self.cancelled():
                    return False
            except Exception:
                if self.cancelled():
                    return False
                raise
            finally:
                self._close()
            if self.cancelled():
                return False
            sources['guard']()
            return self._browse(result, feed)
        except Exception as error:
            state = _error_state(error) if isinstance(error, (AuthError, ApiError)) else 'failed'
            if not self.cancelled():
                self._dialog.textviewer(TITLE, ListResult(state).message)
            return False

    def _local_query(self, prompt, guard):
        if self._stopped(guard):
            return None
        query = self._dialog.input(prompt)
        guard()
        if self._stopped(guard):
            return None
        if type(query) is str and not query.strip():
            return ''
        return search_arguments(query)[0].casefold()

    def _search_titles(self, key, name, rows, guard, *, prompt, no_match, match):
        def search():
            needle = self._local_query(prompt, guard)
            if not needle:
                return needle
            return [row for row in rows if match(row, needle)]

        matches = search()
        if matches is None or matches == '':
            return matches == ''
        return _SnapshotBrowser._titles(self, key, name, matches, guard, revise=search, no_match=no_match)

    def _titles(self, key, name, entries, guard, *, detail_prefix='', seasons=(), find=None,
                revise=None, no_match=None):
        page, focus = 0, 0
        ranges = TraktSearchUI._ranges(len(entries))
        while True:
            start = page * 20
            # Retain references to the filtered rows, formatting only this page.
            items = [self._format(row, key) for row in entries[start:start + 20]]
            labels = [label for label, _ in items]
            if not entries and revise is not None:
                labels.append(no_match)
            previous = len(labels) if page else None
            if previous is not None:
                labels.append('Previous page')
            following = len(labels) if start + len(items) < len(entries) else None
            if following is not None:
                labels.append('Next page')
            jump = len(labels) if ranges else None
            if jump is not None:
                labels.append('Go to page…')
            season_jump = len(labels) if len(seasons) > 1 else None
            if season_jump is not None:
                labels.append('Go to season…')
            search = len(labels) if find is not None else None
            if search is not None:
                labels.append('Find in this group…')
            change = len(labels) if revise is not None else None
            if change is not None:
                labels.append('Change search…')
            heading = name + f' — page {page + 1}' if self._paged or len(entries) > 20 else name
            guard()
            choice = self._pick(heading, labels, focus, guard=guard)
            guard()
            if choice is None or self._stopped(guard):
                return False
            if choice == change:
                replacement = revise()
                if replacement is None:
                    return False
                if replacement == '':
                    focus = change
                else:
                    entries = replacement
                    ranges = TraktSearchUI._ranges(len(entries))
                    page, focus = 0, 0
                continue
            if choice == -1 or not entries:
                return True
            if choice == previous:
                page, focus = page - 1, 0
            elif choice == following:
                page, focus = page + 1, 0
            elif choice == jump:
                destination = self._pick('Go to page', ranges, page, guard=guard)
                guard()
                if destination is None:
                    return False
                if destination == -1:
                    focus = jump
                else:
                    page, focus = destination, 0
            elif choice == season_jump:
                episode = start + (focus if focus < len(items) else 0)
                current = max(i for i, (offset, _) in enumerate(seasons) if offset <= episode)
                destination = self._pick('Go to season', [label for _, label in seasons], current, guard=guard)
                guard()
                if destination is None:
                    return False
                if destination == -1:
                    focus = season_jump
                else:
                    page, focus = divmod(seasons[destination][0], 20)
            elif choice == search:
                if not find(key, entries, guard):
                    return False
                focus = search
            else:
                focus = choice
                label, body = items[choice]
                self._dialog.textviewer('HomeFX — ' + self._heading, detail_prefix + label + '\n' + body)
                guard()


class _CalendarDays(_SnapshotBrowser):
    """Browse one authenticated calendar snapshot without rereading it on Back."""

    _default_feed = 'calendar'
    _heading = 'Episode metadata'
    _paged = False

    @staticmethod
    def _sources(library):
        return library.widget_calendar_sources()

    @staticmethod
    def _read(library, feed, ref):
        return library.widget_calendar(ref, feed=feed)

    @staticmethod
    def _week(result):
        start = date.fromisoformat(result['start_date'])
        rows, skipped = result['items'], result['unsupported_count']
        if (type(result['days']) is not int or result['days'] != 7
                or type(rows) is not list or len(rows) > 1000 or type(skipped) is not int or skipped < 0):
            raise ValueError()
        dates = [(start + timedelta(days=i)).isoformat() for i in range(7)]
        groups = [[] for _ in dates]
        # The widget projection has already removed past episodes, deduplicated
        # identities and sorted ties. Keep its order within each UTC date.
        for row in rows:
            stamp = row['release_at']
            if (type(stamp) is not datetime or stamp.tzinfo is not timezone.utc
                    or row['kind'] != 'episode' or row['release_status'] != 'upcoming'
                    or row['watched'] is not None or row['playable'] is not False):
                raise ValueError()
            offset = (stamp.date() - start).days
            if not 0 <= offset < 7:
                raise ValueError()
            groups[offset].append(row)
        return dates, groups

    @staticmethod
    def _format(row, include_date):
        stamp = row['release_at']
        prefix = stamp.date().isoformat() + ' ' if include_date else ''
        label = prefix + stamp.strftime('%H:%M UTC') + ' — ' + _calendar_title(row)
        return label, ('Watched status: unknown. No playable availability is established.'
                       '\nReopen the calendar to refresh this snapshot.')

    def _find(self, rows, guard):
        return self._search_titles(
            True, 'Matching episodes', rows, guard,
            prompt='Find show or episode in this week (query stays local)',
            no_match='No matching episodes in this calendar snapshot. Try another show or episode title.',
            match=lambda row, needle: needle in row['show_title'].casefold() or needle in row['title'].casefold())

    def _browse(self, result, feed):
        dates, groups = self._week(result)
        heading = 'Personal calendar' if feed == 'calendar' else 'Selected shows'
        heading += ' — UTC dates'
        if result['unsupported_count']:
            heading += ' (unsupported entries skipped)'
        labels = [f'{day} UTC ({len(entries)})' for day, entries in zip(dates, groups)]
        if result['items']:
            labels.append('Find in this week…')
        guard = result['guard']
        day = 0
        while True:
            day = self._pick(heading, labels, day, guard=guard)
            if day is None or self._stopped(guard):
                return False
            if day == -1:
                return True
            if day == len(dates):
                if not self._find(result['items'], guard):
                    return False
                continue
            title = dates[day] + ' UTC'
            episodes = groups[day]
            if not episodes:
                self._dialog.textviewer(title, 'No upcoming episodes in this calendar snapshot. '
                                        'The personal calendar is not a complete schedule.')
            elif not self._titles(False, title, episodes, guard, detail_prefix=dates[day] + ' '):
                return False

    def browse(self, factory):
        scope = self._pick('Trakt episode calendar — choose scope', [
            'Personal calendar', 'Personal calendar — selected shows only (reads lists)'])
        if scope is None or scope == -1:
            return False
        feed = ('calendar', 'calendar_selected')[scope]
        return self._load(factory, feed, 'Loading the Trakt episode calendar…')


class _ProgressComparison(_SnapshotBrowser):
    """Compare several views of the same data without opening more folders."""

    def _find(self, key, entries, guard):
        kind, subject = ('episodes', 'show or episode title') if self._episodes else ('movies', 'movie title')
        # Search the original group on every change, including raw show names
        # instead of their numbered labels for similarly named shows.
        return self._search_titles(
            key, f'Matching {kind}', entries, guard,
            prompt=f'Find {subject} in this group (query stays local)',
            no_match=f'No matching {kind} in this group. Try another {subject}.',
            match=lambda row, needle: (needle in row['title'].casefold()
                                       or (self._episodes and needle in row['show_title'].casefold())),
        )

    def _browse(self, result, feed):
        groups = self._groups(result['items'])
        skipped = result['unsupported_count']
        if type(skipped) is not int or skipped < 0:
            raise ValueError()
        heading = self._heading + (' (unsupported entries skipped)' if skipped else '')
        labels = [f'{name} ({len(entries)})' for _, name, entries in groups]
        guard = result['guard']
        group = 0
        while True:
            guard()
            group = self._pick(heading, labels, group, guard=guard)
            if group is None or self._stopped(guard):
                return False
            if group == -1:
                return True
            key, name, entries = groups[group]
            if not entries:
                self._dialog.textviewer(name, self._empty)
            elif not self._titles(key, name, entries, guard):
                return False


class _ShowProgress(_ProgressComparison):
    """Compare overlapping dashboard groups using one selected-show snapshot."""

    _heading = 'Show progress'
    _paged = False
    _format = staticmethod(_dashboard)
    _empty = 'No shows in this group. Only selected shows and regular seasons count.'

    def browse(self, factory):
        prompt = ('Read your selected lists, watch history and pauses from this Trakt account? '
                  'Looking up regular seasons can take many requests. '
                  'Compare up to 10 shows across up to 5 lists.')
        if self.cancelled() or self._dialog.yesno(TITLE, prompt) is not True or self.cancelled():
            return False
        return self._load(factory, 'dashboard_all', 'Loading show progress from Trakt…')

    @staticmethod
    def _sources(library):
        return library.widget_dashboard_sources()

    @staticmethod
    def _read(library, feed, ref):
        return library.widget_selected_episodes(feed, ref)

    @staticmethod
    def _groups(rows):
        if type(rows) is not list or len(rows) > 10 or any(row['playable'] is not False for row in rows):
            raise ValueError()
        for row in rows:
            _dashboard(row, 'dashboard_all')  # Validate all summaries before displaying group counts.
        groups = []
        # dashboard_all already sorts by title then identity. Stable time
        # ordering preserves those same tie-breakers in the two ranked views.
        for feed, name in routes.DASHBOARD_FEEDS.items():
            members = [row for row in rows if trakt_views.dashboard_matches(row, feed)]
            if feed == 'dashboard_upcoming':
                members.sort(key=lambda row: row['first_upcoming']['release_at'])
            elif feed == 'dashboard_paused':
                members.sort(key=lambda row: row['latest_pause']['last_played'], reverse=True)
            groups.append((feed, name, members))
        return groups


class _UnwatchedEpisodes(_ProgressComparison):
    """Reorder the aired unwatched snapshot without rereading watched history."""

    _heading = 'Aired unwatched episodes'
    _episodes = True
    _paged = True
    _empty = ('No known aired unwatched episodes in this group. '
              'Episodes with unknown dates or watch status are excluded.')

    def browse(self, factory):
        prompt = ('Read your selected lists, watch history and pauses from this Trakt account? '
                  'Looking up regular seasons can take many requests. '
                  'Browse up to 10 shows across up to 5 lists.')
        if self.cancelled() or self._dialog.yesno(TITLE, prompt) is not True or self.cancelled():
            return False
        return self._load(factory, 'selected_unwatched', 'Loading unwatched episodes from Trakt…')

    @staticmethod
    def _sources(library):
        return library.widget_selected_sources()

    @staticmethod
    def _read(library, feed, ref):
        return library.widget_selected_episodes(feed, ref)

    @staticmethod
    def _groups(rows):
        if type(rows) is not list or len(rows) > 5000:
            raise ValueError()
        by_show, names, seen = {}, {}, set()
        for row in rows:
            show = metadata_id(row['show_trakt_id'])
            ident = metadata_id(row['trakt_id'])
            if (show != row['show_id'] or ident in seen or row['season'] <= 0
                    or row['aired_unwatched'] is not True or row['release_status'] != 'aired'
                    or row['watched'] is not False or row['playable'] is not False
                    or row['release_at'].tzinfo is not timezone.utc
                    or names.setdefault(show, row['show_title']) != row['show_title']):
                raise ValueError()
            _progress_text(row)
            seen.add(ident)
            by_show.setdefault(show, []).append(row)
        if len(by_show) > 10:
            raise ValueError()

        # Use the verified show ID for grouping. If names render alike, number
        # every show so even a title like "Show 1 — All" remains unambiguous.
        names = {show: _text(title) for show, title in names.items()}
        normalized = {show: ' '.join(title.split()).casefold() for show, title in names.items()}
        order = sorted(names, key=lambda show: (normalized[show], show))
        unique = set(normalized.values())
        if len(unique) != len(order) or unique.intersection({'all', 'next', 'continue'}):
            names = {show: f'Show {i} — {names[show]}' for i, show in enumerate(order, 1)}

        # The three source widgets rank the same evidence differently. Take
        # each show's narrative Next before applying the cross-show ordering.
        next_rows, paused, shows = [], [], []
        for show in order:
            series = by_show[show]
            next_rows.extend(trakt_views.show_progress(series, 'next'))
            paused.extend(trakt_views.show_progress(series, 'continue'))
            shows.append(((names, show), names[show], trakt_views.episode_filter(series, 'all')))
        next_rows.sort(key=lambda row: (not (0 < row['progress'] < 100), -row['release_at'].timestamp(),
                                       row['show_trakt_id'], row['trakt_id']))
        paused.sort(key=lambda row: (-row['last_played'].timestamp(), row['show_trakt_id'],
                                     row['season'], row['episode']))
        # Pass one shared name map to the page formatter instead of copying rows.
        aggregate = (names, None)
        return [(aggregate, 'All', rows), (aggregate, 'Next', next_rows), (aggregate, 'Continue', paused), *shows]

    def _titles(self, key, name, entries, guard):
        names, show = key
        seasons = []
        if show is not None:
            # Individual shows are in story order. Index only seasons with
            # qualifying episodes, even if their first row is mid-page.
            starts = {}
            for index, row in enumerate(entries):
                starts.setdefault(row['season'], index)
            ends = list(starts.values())[1:] + [len(entries)]
            seasons = [(first, f'Season {number} ({end - first})')
                       for (number, first), end in zip(starts.items(), ends)]
        return super()._titles(names, name, entries, guard, seasons=seasons, find=self._find)

    @staticmethod
    def _format(row, names):
        label = _calendar_title(dict(row, show_title=names[row['show_trakt_id']]))
        body = row['release_at'].strftime('Aired %Y-%m-%d %H:%M UTC') + '\nWatch status: unwatched'
        progress = _progress_text(row)
        if progress:
            body += '\n' + progress
            if row['last_played'] is not None:
                body += row['last_played'].astimezone(timezone.utc).strftime('\nLast paused: %Y-%m-%d %H:%M UTC')
        return label, body + '\nMetadata only. No playable availability is established.'


class _MovieProgress(_ProgressComparison):
    """Compare the combined movie folders after one complete history read."""

    _default_feed = 'all'
    _heading = 'Movie progress'
    _episodes = False
    _empty = 'No movies in this group. Only movies in your selected lists count.'
    _paged = True

    def browse(self, factory):
        prompt = ('Read your selected lists, watch history and pauses from this Trakt account? '
                  'Loading these lists can take many requests. '
                  'Compare up to 10,000 movies across up to 5 lists.')
        if self.cancelled() or self._dialog.yesno(TITLE, prompt) is not True or self.cancelled():
            return False
        return self._load(factory, 'all', 'Loading movie progress from Trakt…')

    @staticmethod
    def _sources(library):
        return library.widget_combined_sources()

    @staticmethod
    def _read(library, feed, ref):
        return library.widget_combined_movies(ref, feed)

    @staticmethod
    def _groups(rows):
        if type(rows) is not list or len(rows) > 10000:
            raise ValueError()
        for row in rows:
            status, release = row['release_status'], row['release_at']
            if (row['kind'] != 'movie' or row['playable'] is not False or row.get('pause_checked') is not True
                    or type(row['watched']) is not bool or status not in ('aired', 'upcoming', 'unknown_date')
                    or row['aired_unwatched'] is not (status == 'aired' and not row['watched'])
                    or (release is None) != (status == 'unknown_date')
                    or (release is not None and (type(release) is not datetime or release.tzinfo is not timezone.utc))):
                raise ValueError()
            _progress_text(row)  # Validate even off-page partial pauses before presenting counts.
        # Each filter preserves the All widget's tie-breaks. Build the
        # overlapping groups in one walk of the validated, ordered snapshot.
        groups = {key: [] for key in routes.MOVIE_FILTERS}
        groups['all'] = trakt_views.widget_order(rows)
        for row in groups['all']:
            if row['release_status'] == 'upcoming':
                groups['upcoming'].append(row)
            if row['watched']:
                groups['watched'].append(row)
                continue
            groups['unwatched'].append(row)
            if row['aired_unwatched']:
                groups['released_unwatched'].append(row)
                groups['unfinished' if row['progress'] > 0 else 'released_no_pause'].append(row)
            elif row['release_status'] == 'unknown_date':
                groups['undated_unwatched'].append(row)
        return [(key, name, groups[key]) for key, name in routes.MOVIE_FILTERS.items()]

    def _titles(self, key, name, entries, guard):
        return super()._titles(key, name, entries, guard, find=self._find)

    @staticmethod
    def _format(row, key):
        label = _text(row['title'])
        if row['year'] is not None:
            label += f" ({row['year']})"
        watched = 'watched' if row['watched'] else 'unwatched'
        if row['release_status'] == 'unknown_date':
            release = 'Date unknown'
        else:
            prefix = {'aired': 'Released', 'upcoming': 'Upcoming'}[row['release_status']]
            release = prefix + ' ' + row['release_at'].date().isoformat() + ' UTC'
        body = f'Watch status: {watched}\n{release}'
        progress = _progress_text(row)
        if progress:
            body += '\n' + progress
        return label, body + '\nMetadata only. No playable availability is established.'


class _SavedListCheck(TraktListUI):
    """Inspect the selection even when missing lists prevent ordinary widget reads."""

    @staticmethod
    def _snapshot(library):
        snapshots = []

        def inspect(refs, selected):
            available = {ref.key: ref.writable for ref in refs}
            if (len(available) != len(refs) or any(type(flag) is not bool for flag in available.values())
                    or len(selected) > 100 or len(set(selected)) != len(selected)):
                raise ValueError()
            snapshots.append(tuple((key, available.get(key)) for key in selected))
            # None cancels the chooser. Even an empty selection must never be saved.
            return None

        if library.choose_lists(inspect) is not None or len(snapshots) != 1:
            raise ValueError()
        return snapshots[0]

    @staticmethod
    def _report(snapshot):
        missing = [str(i) for i, (_, flag) in enumerate(snapshot, 1) if flag is None]
        found = len(snapshot) - len(missing)
        personal = sum(flag is True for _, flag in snapshot)
        counts = (f'Saved lists: {len(snapshot)}\nFound: {found}\n'
                  f'Personal: {personal}\nLiked: {found - personal}\n')
        if not snapshot:
            return counts + 'No saved lists. Use Choose personal or liked lists first.'
        if missing:
            return (counts + 'Missing saved positions: ' + ', '.join(missing) +
                    '\nThis does not prove deletion. Keep your choices and retry later.')
        return counts + 'All saved lists found. This does not test titles or widget loading.'

    def check(self, factory):
        heading = TITLE + ' — Check saved lists'
        prompt = ('Read account and list names from Trakt to check your saved choices? '
                  'No titles or watch history. Your choices will not change.')
        if self.cancelled() or self._dialog.yesno(heading, prompt) is not True or self.cancelled():
            return False
        try:
            try:
                if not self._start_progress(heading, 'Checking saved lists…'):
                    return False
                library = factory(cancelled=self.cancelled).library
                if self.cancelled():
                    return False
                snapshot = self._snapshot(library)
                guard = library.capture_view_guard(selected=tuple(key for key, _ in snapshot))
                if self.cancelled():
                    return False
            except Exception:
                if self.cancelled():
                    return False
                raise
            finally:
                self._close()
            if self.cancelled():
                return False
            # Recheck saved positions on both sides of the final monitor poll.
            message = self._report(snapshot)
            if self._view_cancelled(guard):
                return False
        except Exception as error:
            state = _error_state(error) if isinstance(error, (AuthError, ApiError)) else 'failed'
            if not self.cancelled():
                self._dialog.textviewer(heading, ListResult(state).message)
            return False
        self._dialog.textviewer(heading, message)
        guard()
        return not self.cancelled()


def _widget_help(dialog, monitor):
    """Show fixed instructions without opening a profile or following a widget route."""
    menus = ((TITLE + ' — Widget setup', WIDGET_HELP),
             ('Widget setup — Troubleshoot by symptom', WIDGET_SYMPTOMS))
    focus = [0, 0]
    level = 0
    while monitor.abortRequested() is False:
        heading, entries = menus[level]
        labels = [label for label, _ in entries]
        choice = dialog.select(heading, labels, preselect=focus[level])
        if monitor.abortRequested() is not False or type(choice) is not int:
            return False
        if choice == -1:
            if level == 0:
                return True
            level = 0
            continue
        if not 0 <= choice < len(entries):
            return False
        focus[level] = choice
        label, text = entries[choice]
        if text is None:
            level = 1
            continue
        dialog.textviewer('Widget setup — ' + label, text)
    return False


def _timing_report(rows, skipped, elapsed, lookup, content, *, single):
    if (type(rows) is not list or len(rows) > 10000 or type(skipped) is not int
            or not 0 <= skipped <= 50000 or (single and len(rows) + skipped > 10000)
            or not math.isfinite(elapsed)):
        raise ValueError()
    dates = {kind: dict.fromkeys(('aired', 'upcoming', 'unknown'), 0) for kind in ('movie', 'show')}
    shared = 0
    for row in rows:
        kind, status = row['kind'], row['release_status']
        if (type(kind) is not str or kind not in dates
                or type(status) is not str or status not in dates[kind]):
            raise ValueError()
        dates[kind][status] += 1
        if not single:
            count = row['list_count']
            if type(count) is not int or not 1 <= count <= 5:
                raise ValueError()
            if count > 1:
                shared += 1
    movies, shows = dates['movie'], dates['show']
    outcome = 'Loaded' if rows else 'No supported titles'
    scope, titles = ('List', 'Titles') if single else ('Catalogue', 'Distinct titles')
    membership = '' if single else f'Shared (2+ lists): {shared}. Only in one list: {len(rows) - shared}.\n'
    exclusions = ('Includes list lookup. Excludes list choice, Kodi navigation and skin drawing.'
                  if single else 'Excludes Kodi navigation and skin drawing.')
    return (f'{outcome}. {scope} load: {elapsed:.2f} seconds.\n'
            f'Initial lookup: {lookup:.2f} seconds. Content load: {content:.2f} seconds.\n'
            f'{titles}: {len(rows)}. Movies: {sum(movies.values())}. Shows: {sum(shows.values())}.\n'
            f'{membership}'
            f"Movies: {movies['aired']} released, {movies['upcoming']} upcoming, {movies['unknown']} date unknown.\n"
            f"Shows: {shows['aired']} premiered, {shows['upcoming']} upcoming, {shows['unknown']} date unknown.\n"
            f'Unsupported entries skipped: {skipped}.\n'
            f'{exclusions} Run again manually for a repeat reading.')


def _timing_failure(stage, error):
    state = _error_state(error) if isinstance(error, (AuthError, ApiError)) else 'failed'
    message = f'{stage} failed. ' + ListResult(state).message
    if state == 'limited':
        return (message + ' Open Local connection status (no network) to check the shared wait. '
                'Do not retry while a wait is active.')
    if state in {'unavailable', 'changed'}:
        return message + ' Use Check saved lists before replacing any choices.'
    if state == 'failed':
        return message + ' Check Local connection status (no network) before trying again.'
    return message


def _time_load(factory, dialog, progress_factory, monitor, clock, *, single):
    """Run one confirmed load. Never send item or list data to the dialog."""
    if single:
        heading = TITLE + ' — List timing'
        prompt = ('Check your saved selections against Trakt, then load one list you choose? '
                  'No watch history. Shows counts by movie release and show premiere, '
                  'plus elapsed time including list lookup. '
                  'HomeFX does not save the measurement.')
    else:
        heading = TITLE + ' — Catalogue timing'
        prompt = ('Read your selected lists from Trakt once? Up to 5 lists and 10,000 distinct titles. '
                  'No watch history. Shows counts for list membership, movie releases and show premieres, '
                  'plus elapsed time excluding Kodi navigation and skin drawing. '
                  'HomeFX does not save the measurement.')
    if dialog.yesno(heading, prompt) is not True or monitor.abortRequested():
        return False

    progress = None
    previous = None
    stage = 'Initial lookup'
    boundary = None

    def cancelled():
        return monitor.abortRequested() is not False or (progress is not None and progress.iscanceled() is not False)

    def tick():
        nonlocal previous
        now = clock()
        if (type(now) not in (int, float) or not math.isfinite(now)
                or (previous is not None and (now < previous or not math.isfinite(now - previous)))):
            raise ValueError()
        previous = now
        return now

    def measure(label, read):
        nonlocal progress
        progress = progress_factory()
        try:
            if monitor.abortRequested() is not False:
                return None
            progress.create(heading, label)
            if cancelled():
                return None
            progress.update(0)
            if cancelled():
                return None
            start = tick()
            result = read()
            if cancelled():
                return None
            result['guard']()
            end = tick()
            if cancelled():
                return None
        except Exception:
            if cancelled():
                return None
            raise
        finally:
            active, progress = progress, None
            active.close()
        if cancelled():
            return None
        result['guard']()
        return result, start, end

    def load():
        nonlocal library, boundary, stage
        library = factory(cancelled=cancelled).library
        if cancelled():
            raise ValueError()
        if single:
            return library.widget_sources()
        sources = library.widget_catalogue_sources()
        source, = [row for row in sources['items'] if row['feed'] == 'catalogue_all']
        sources['guard']()
        if cancelled():
            raise ValueError()
        # Catalogue sources resolve the account and folder. Its actual list
        # index and item reads both belong to the content phase.
        boundary = tick()
        stage = 'Content load'
        return library.widget_catalogue('catalogue_all', source['ref'])

    library = None
    try:
        measured = measure('Looking up selected lists…' if single else 'Loading selected lists…', load)
        if measured is None or cancelled():
            return False
        result, start, end = measured
        elapsed = end - start
        if single:
            lookup = elapsed
            sources = result
            sources['guard']()
            choices = sources['items']
            if type(choices) is not list or len(choices) > 100:
                raise ValueError()
            if not choices:
                dialog.textviewer(heading, 'No selected lists. Use Choose personal or liked lists first.')
                return False
            choice = dialog.select('Choose a list in saved order', [f'List {i + 1}' for i in range(len(choices))])
            if cancelled() or type(choice) is not int or not 0 <= choice < len(choices):
                return False
            stage = 'Content load'
            sources['guard']()

            def load_list():
                sources['guard']()
                return library.widget_list(choices[choice]['ref'])

            measured = measure('Loading selected list…', load_list)
            if measured is None or cancelled():
                return False
            result, start, end = measured
            content = end - start
            elapsed += content
            sources['guard']()
        else:
            lookup, content = boundary - start, end - boundary
        message = _timing_report(result['items'], result['unsupported_count'], elapsed, lookup, content, single=single)
        result['guard']()
        if cancelled():
            return False
        # The shutdown poll can also disconnect or change the active view.
        result['guard']()
    except Exception as error:
        if not cancelled():
            dialog.textviewer(heading, _timing_failure(stage, error))
        return False
    dialog.textviewer(heading, message)
    return True


def run(argv, addon, dialog, progress_factory, monitor, plugin, item_factory, translate,
        *, runtime_factory=service_runtime.build_trakt, probe=storage_probe.report, clock=time.monotonic, local_info=None, update_container=None):
    """Menus open no stores. Account data belongs only to this add-on's own profile.

    Directory reads are deliberately silent, including skin widget refreshes.
    Kodi owns directory loading display; details are explicit nonfolder actions.
    No arbitrary endpoint, profile, identity, write or playback input is accepted.
    """
    handle, action, details = None, None, False

    def finish(succeeded):
        # Kodi can consume the handle before raising. Cleanup must never retry it.
        nonlocal handle
        if type(handle) is int and handle >= 0:
            current, handle = handle, None
            plugin.endOfDirectory(current, succeeded=succeeded, cacheToDisc=False)

    try:
        if (addon.getAddonInfo('id') != ADDON_ID or len(argv) < 2
                or argv[0] != 'plugin://' + ADDON_ID + '/'):
            raise ValueError()
        handle = int(argv[1])
        query = argv[2] if len(argv) > 2 else ''
        if type(query) is not str or len(query) > 512:
            raise ValueError()
        query = query[1:] if query.startswith('?') else query
        if not query:
            if handle < 0 or monitor.abortRequested():
                raise ValueError()
            plugin.setPluginCategory(handle, TITLE + ' — read-only; no playback')
            for label, menu_action in (
                ('Widget folders (choose in your skin)', 'widget_menu'),
                ('Widget setup help', 'widget_help'),
                ('Device / build information (no network)', 'device_info'),
                ('Test this video add-on\'s private storage', 'probe'),
                ('Local connection status (no network)', 'status'),
                ('Connect Development Trakt', 'connect'),
                ('Choose personal or liked lists', 'choose'),
                ('Check saved lists (reads Trakt list names)', 'check_lists'),
                ('Browse selected lists (20 per page)', 'browse_sources'),
                ('Find saved list by name (local match)', 'find_list'),
                ('Titles across selected lists', 'catalogue_sources'),
                ('Search movies (Trakt metadata)', 'search_movies'),
                ('Search shows (Trakt metadata)', 'search_shows'),
                ('Search selected lists (local match)', 'search_catalogue'),
                ('Search one saved list (local match)', 'search_list'),
                ('Selected lists / widget sources', 'sources'),
                ('Movie progress views / widgets (reads Trakt history)', 'movie_sources'),
                ('Find in Continue watching (reads Trakt history)', 'find_continue'),
                ('Browse episode calendar by day (UTC)', 'calendar_days'),
                ('Compare show progress (reads Trakt history)', 'compare_shows'),
                ('Compare movie progress (reads Trakt history)', 'compare_movies'),
                ('Browse unwatched episodes by show (reads Trakt history)', 'unwatched_by_show'),
                ('Disconnect this video add-on locally', 'disconnect'),
                ('Time one catalogue load (reads Trakt lists)', 'time_catalogue'),
                ('Time one selected list (reads Trakt)', 'time_list')):
                if monitor.abortRequested():
                    raise ValueError()
                folder = menu_action in {'sources', 'browse_sources', 'catalogue_sources', 'movie_sources', 'widget_menu'}
                target = (routes.url('trakt_' + menu_action, addon_id=ADDON_ID) if folder
                          else 'plugin://' + ADDON_ID + '/?' + urlencode({'action': menu_action}))
                item = item_factory(label=label)
                if monitor.abortRequested() or plugin.addDirectoryItem(handle, target, item, folder) is False:
                    raise ValueError()
            if monitor.abortRequested():
                raise ValueError()
            finish(True)
            return True
        pairs = parse_qsl(query, strict_parsing=True, keep_blank_values=True, max_num_fields=7)
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError()
        if 'action' in data:
            if set(data) != {'action'} or data['action'] not in ACTIONS:
                raise ValueError()
            action, route = data['action'], None
        else:
            route, _ = routes.parse(query)
            action = 'browse'
            details = route in routes.DETAIL_ROUTES
        if monitor.abortRequested():
            if not details and action not in SEARCH_ACTIONS:
                finish(False)
            return False

        if action == 'widget_help':
            success = _widget_help(dialog, monitor)
            finish(False)
            return success
        if action == 'device_info':
            message = local_info() if callable(local_info) else 'Local device/build information unavailable.'
            if monitor.abortRequested():
                finish(False)
                return False
            dialog.textviewer(TITLE + ' — Device / build information', message)
            finish(False)
            return True
        if route == 'trakt_widget_menu':
            result = WidgetDirectoryUI(plugin, item_factory, progress_factory, monitor,
                dialog=dialog, addon_id=ADDON_ID).render(None, handle, query, widget=True)
            return result.state == 'ready'

        def context():
            config = development_config.load_config(
                Path(addon.getAddonInfo('path')) / 'resources' / 'development.json')
            profile = development_config.scoped_profile(
                translate('special://profile/addon_data/' + ADDON_ID + '/'), config)
            return profile, config

        if action in {'probe', 'status'}:
            if (dialog.yesno(TITLE, 'Check this video add-on\'s own local storage? No network request. '
                             'Never share tokens, codes, profile paths or backups.') is not True
                    or monitor.abortRequested()):
                finish(False)
                return False
            profile, _ = context()
            if monitor.abortRequested():
                finish(False)
                return False
            if action == 'probe':
                message = probe(profile)
            else:
                message = _local_status(profile)
            if monitor.abortRequested():
                finish(False)
                return False
            dialog.textviewer(TITLE, message)
            finish(False)
            return True

        def factory(*, cancelled):
            if cancelled():
                raise ValueError()
            profile, config = context()
            if action == 'connect':
                if cancelled():
                    raise ValueError()
                report = probe(profile)
                if cancelled():
                    raise ValueError()
                if 'Overall: passed' not in report.splitlines():
                    dialog.textviewer(TITLE + ' — private storage', report)
                    raise ValueError()
            if cancelled():
                raise ValueError()
            runtime = runtime_factory(profile, config['client_id'], config['redirect_uri'], cancelled=cancelled)
            if action == 'choose':
                return replace(runtime, library=_ListChoices(runtime.library, dialog, cancelled))
            if route in {'trakt_sources', 'trakt_browse_sources', 'trakt_movie_sources', 'trakt_show_sources'}:
                return replace(runtime, library=_ListFolders(runtime.library))
            return runtime

        browsers = {'calendar_days': _CalendarDays, 'compare_shows': _ShowProgress,
                    'compare_movies': _MovieProgress, 'unwatched_by_show': _UnwatchedEpisodes}
        if action in browsers:
            success = browsers[action](dialog, progress_factory, monitor).browse(factory)
            finish(False)
            return success
        if action == 'check_lists':
            success = _SavedListCheck(dialog, progress_factory, monitor).check(factory)
            finish(False)
            return success
        if action in {'time_catalogue', 'time_list'}:
            success = _time_load(factory, dialog, progress_factory, monitor, clock, single=action == 'time_list')
            finish(False)
            return success

        def open_folder(route, **params):
            allowed = ({target for _, target in _SavedListFinder._destinations} if action == 'find_list'
                       else {'trakt_catalogue_lists', 'trakt_seasons'})
            if route not in allowed:
                raise ValueError()
            target = routes.url(route, addon_id=ADDON_ID, **params)
            update_container(target)

        navigate = open_folder if callable(update_container) else None
        app = TraktVideo(factory, dialog, progress_factory, monitor, plugin, item_factory,
                         clock=clock, addon_id=ADDON_ID, open_folder=navigate,
                         art_root=str(Path(addon.getAddonInfo('path')) / 'resources' / 'art') + '/')
        if action == 'browse':
            # Widget refresh must never open consent/progress/error dialogs.
            result = app.dispatch('browse', handle=handle, query=query, widget=not details)
            return result.state in {'ready', 'partial', 'empty'}
        if action == 'find_continue':
            search = _ContinueFinder(dialog, progress_factory, monitor)
            result = search.search(factory, SEARCH_ACTIONS[action])
        elif action == 'find_list':
            search = _SavedListFinder(dialog, progress_factory, monitor)
            result = search.search(factory, SEARCH_ACTIONS[action], open_folder=navigate)
        elif action == 'search_list':
            search = _SingleListSearch(dialog, progress_factory, monitor)

            def single_factory(*, cancelled):
                runtime = factory(cancelled=cancelled)
                return replace(runtime, library=_SingleListRead(runtime.library, search))

            result = search.search(single_factory, SEARCH_ACTIONS[action])
        elif action == 'search_catalogue':
            search = _CatalogueSearch(dialog, progress_factory, monitor)
            result = search.search(factory, SEARCH_ACTIONS[action], open_folder=navigate)
        else:
            result = app.dispatch(action)
        # Consent, a picker or progress cleanup may have processed Kodi shutdown.
        if monitor.abortRequested():
            if action not in SEARCH_ACTIONS:
                finish(False)
            return False
        if action in SEARCH_ACTIONS:
            # Only an explicit folder choice navigates away from the search dialog.
            if result.state not in {'ready', 'cancelled'}:
                dialog.textviewer(TITLE, result.message)
            return result.state in {'ready', 'empty'}
        message = ('Connection: ' + result.value + '.' if isinstance(result, FlowResult)
                   else result.message)
        dialog.textviewer(TITLE, message + '\nRead-only Development candidate. No playback or remote writes.')
        finish(False)
        return True
    except Exception:
        # Untrusted exceptions, service text and configuration never enter UI/logs.
        try:
            if not details and action not in SEARCH_ACTIONS:
                finish(False)
        except Exception:
            return False
        return False
