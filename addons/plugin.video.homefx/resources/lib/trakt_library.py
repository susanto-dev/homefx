"""Invocation-memory reads with optional account-bound saved list choices."""
from collections import OrderedDict
from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
import json
import hmac
import re
import time

from .trakt_auth import AuthError, _number
from .trakt_client import ApiError, ListRef, _metadata_text, search_arguments, metadata_id, metadata_identities, metadata_rows, season_arguments, episode_arguments, calendar_arguments
from . import trakt_views, trakt_calendar
from .trakt_preferences import CALENDAR_KINDS, CATALOGUE_FEEDS, CATALOGUE_TYPED_DATES, CONTINUE_KINDS, DASHBOARD_FEEDS, EPISODE_WINDOWS, SELECTED_FEEDS, PreferencesError, account_uuid


_PAGE_SIZE = 20


def _page_window(page):
    if page is None:
        return None
    return range((page - 1) * _PAGE_SIZE, page * _PAGE_SIZE)


def _plain_list_ref(value):
    """Only the client's flat list records can safely copy fields directly."""
    return (type(value) is ListRef and len(vars(value)) == 4
            and type(value.trakt_id) is int and type(value.owner) is str
            and type(value.name) is str and type(value.writable) is bool)


def _cache_copy(value, memo):
    """Copy validated, acyclic JSON containers without dispatching every scalar to deepcopy."""
    kind = type(value)
    if kind is str or kind is int or kind is float or kind is bool or value is None:
        return value
    key = id(value)
    if key in memo:
        return memo[key]
    if kind is list:
        result = [_cache_copy(item, memo) for item in value]
    elif kind is dict:
        result = {k if type(k) is str else deepcopy(k, memo): _cache_copy(v, memo)
                  for k, v in value.items()}
    elif _plain_list_ref(value):
        result = ListRef(value.trakt_id, value.owner, value.name, value.writable)
    else:
        # Preserve tuples and subclasses, including nested shared data.
        return deepcopy(value, memo)
    memo[key] = result
    return result


class _EpisodeCandidate:
    """Keep one snapshot per episode until a saved locator identifies its show."""
    __slots__ = ('identity', 'fields', 'values')

    def __init__(self, row, layouts):
        self.identity = (row['kind'], row['trakt_id'])
        # Share identical key layouts within this request only. Optional metadata
        # (such as title_unknown) must survive exactly when supplied.
        fields = tuple(row)
        self.fields = layouts.setdefault(fields, fields)
        self.values = tuple(row.values())

    def restore(self):
        return dict(zip(self.fields, self.values, strict=True))


class MemoryCache:
    """Bounded TTL cache. Entries are copies, never aliases of caller data.

    Bounds apply to serialized payloads, not Python heap overhead. Oversized
    successful responses may be returned to the caller but are not retained.
    """
    def __init__(self, clock=time.monotonic, ttl=30, max_entries=32,
                 max_bytes=1024 * 1024, max_rows=2000):
        if (not _number(ttl, 0, 300) or type(max_entries) is not int or
                not 1 <= max_entries <= 128 or type(max_bytes) is not int or
                not 1 <= max_bytes <= 4 * 1024 * 1024 or type(max_rows) is not int or
                not 1 <= max_rows <= 10000):
            raise ApiError("invalid_cache_configuration")
        self._clock, self._ttl = clock, ttl
        self._max_entries, self._max_bytes, self._max_rows = max_entries, max_bytes, max_rows
        self._entries = OrderedDict()
        self.clear()

    def __repr__(self):
        return "MemoryCache(<private invocation data>)"

    def clear(self):
        self._entries.clear()
        self._bytes = 0
        self._last_time = 0

    def _remove(self, key):
        _, size, _ = self._entries.pop(key)
        self._bytes -= size

    def _now(self):
        try:
            now = self._clock()
            if not _number(now, self._last_time, 10 ** 12):
                raise ValueError()
        except Exception:
            self.clear()
            raise ApiError("invalid_clock") from None
        self._last_time = now
        return now

    def _prune(self):
        now = self._now()
        for key in list(self._entries):
            if self._entries[key][0] <= now:
                self._remove(key)

    def get(self, key):
        self._prune()
        if key not in self._entries:
            return False, None
        return True, _cache_copy(self._entries[key][2], {})

    def put(self, key, value):
        self._prune()
        if key in self._entries:
            self._remove(key)
        if self._ttl == 0 or (isinstance(value, (list, tuple)) and len(value) > self._max_rows):
            return

        def encode(obj):
            if _plain_list_ref(obj):
                return vars(obj)
            if isinstance(obj, ListRef):
                return asdict(obj)
            raise TypeError("unsupported cache value")

        try:
            # ASCII output occupies one UTF-8 byte per character.
            # Size large result sets a page at a time and stop once over budget.
            # Each adjacent pair of "][" costs the same as the separating ", ".
            if type(value) is list and len(value) > 100:
                chunks = (value[i:i + 100] for i in range(0, len(value), 100))
            else:
                chunks = (value,)
            size = 0
            for chunk in chunks:
                size += len(json.dumps(chunk, default=encode, allow_nan=False, ensure_ascii=True))
                if size > self._max_bytes:
                    return
            copied = _cache_copy(value, {})
        except (ValueError, TypeError, OverflowError, RecursionError):
            return
        while self._entries and (len(self._entries) >= self._max_entries or
                                 self._bytes + size > self._max_bytes):
            self._remove(next(iter(self._entries)))
        self._entries[key] = (self._now() + self._ttl, size, copied)
        self._bytes += size


class Library:
    """Read through an account session and isolate cache/selection by generation.

    Selected keys optionally persist through a private AccountPreferences store.
    Only verified user.ids.uuid binds that store; no slug fallback is permitted.
    Every read checks current shared account state after cache lookup or insertion.
    External account changes clear memory on the next access, not in a background
    observer. Local disconnect clears memory and all locally saved profile choices.
    Token rotation restores choices only after rechecking the stable account identity.
    No write, playback or availability claim is made by these reads.
    """
    def __init__(self, session, cache=None, preferences=None):
        self._session = session
        self._cache = cache if cache is not None else MemoryCache()
        # A caller may reuse a cache across profiles whose generations coincide.
        # An opaque per-library namespace keeps their private entries distinct.
        self._cache_namespace = object()
        self._generation = None
        self._revision = None
        self._account = None
        self._preferences = preferences
        self._preferences_epoch = None
        self._selected = ()

    def __repr__(self):
        return "Library(<private account views>)"

    def clear(self):
        self._cache.clear()
        self._generation, self._revision, self._account, self._selected = None, None, None, ()
        self._preferences_epoch = None

    def disconnect(self, expected_generation=None):
        """Clear local credentials and all choices, optionally pinning confirmation."""
        if expected_generation is not None:
            if not self._session.disconnect(expected_generation=expected_generation):
                return False
            self.clear()
            if self._preferences is not None:
                self._preferences.clear_all()
            return True
        self.clear()
        try:
            # Stop new authenticated loads before invalidating pending preference saves.
            self._session.disconnect()
        finally:
            if self._preferences is not None:
                self._preferences.clear_all()
        return True

    def _data_revision(self):
        return getattr(self._session, 'data_revision', 0)

    def _assert_view(self, generation, revision):
        self._session.assert_current(generation)
        if self._data_revision() != revision:
            raise ApiError('data_changed')

    def _read_for_view(self, generation, revision, operation, *args, cache_key=None):
        pinned = getattr(self._session, "read_for_view", None)
        if pinned is not None:
            # The session checks the completed result immediately before returning.
            value = pinned(generation, revision, operation, *args)
        else:
            # Positional adapters need both checks here before caching the result.
            self._assert_view(generation, revision)
            value = self._session.read(operation, *args)
            if cache_key is not None:
                self._assert_view(generation, revision)
        if cache_key is not None:
            self._cache.put(cache_key, value)
        return value

    def _activate(self, generation, revision):
        self.clear()
        if self._preferences is not None:
            settings = self._read_for_view(generation, revision, 'settings')
            self._assert_view(generation, revision)
            account = account_uuid(settings)
            epoch, selected = self._preferences.snapshot(account)
            self._assert_view(generation, revision)
            self._account, self._selected = account, tuple(selected)
            self._preferences_epoch = epoch
        self._generation = generation

    def _read(self, operation, *args, expected_generation, expected_revision):
        try:
            # A failed nested open can clear a pending widget's account. Never
            # treat a missing generation as permission to prepare a new one.
            generation, revision = expected_generation, expected_revision
            if generation is None or revision is None:
                raise AuthError("session_changed")
            if self._data_revision() != revision:
                raise ApiError("data_changed")
            if generation != self._generation:
                self._activate(generation, revision)
            key = (self._cache_namespace, generation, revision, operation) + args
            found, value = self._cache.get(key)
            if not found:
                value = self._read_for_view(generation, revision, operation, *args, cache_key=key)
            # Copying or sizing the payload can outlast the original view.
            self._assert_view(generation, revision)
            self._revision = revision
            return value
        except (AuthError, ApiError):
            self.clear()
            raise

    def _prepare_list_view(self):
        try:
            return self._session.cache_key(), self._data_revision()
        except (AuthError, ApiError):
            self.clear()
            raise

    def lists(self, *, _expected_view=None):
        generation, revision = self._prepare_list_view() if _expected_view is None else _expected_view
        return self._read("lists", expected_generation=generation, expected_revision=revision)

    def _list_choices(self):
        """Bind list names and saved preferences to the view that requested them."""
        try:
            view = self._session.cache_key(), self._data_revision()
            refs = tuple(self.lists(_expected_view=view))
            # A reentrant read can replace the active account before lists()
            # returns. Never attach its preferences to the previous names.
            account, epoch, selected = self._account, self._preferences_epoch, self._selected
            self._assert_view(*view)
            return refs, view, account, epoch, selected
        except (AuthError, ApiError):
            self.clear()
            raise

    def select_lists(self, keys):
        if not isinstance(keys, (list, tuple)) or len(keys) > 100 or any(
                not isinstance(key, str) or len(key) > 128 for key in keys):
            raise ApiError("invalid_selection")
        refs, view, account, epoch, _ = self._list_choices()
        available = {ref.key: ref for ref in refs}
        if len(set(keys)) != len(keys) or any(key not in available for key in keys):
            raise ApiError("unavailable_selection")
        try:
            self._assert_view(*view)
            if self._preferences is not None:
                if not self._preferences.save(account, keys, expected_epoch=epoch):
                    raise PreferencesError('preferences_changed')
                self._assert_view(*view)
            self._selected = tuple(keys)
            return [available[key] for key in self._selected]
        except (AuthError, ApiError):
            self.clear()
            raise

    def capture_view_guard(self, *, selected=None):
        """Pin the loaded view and, for list pickers, the displayed order of saved keys."""
        generation, revision = self._generation, self._revision
        account, epoch = self._account, self._preferences_epoch
        expected = tuple(selected) if selected is not None else None
        if generation is None or revision is None:
            raise AuthError("session_changed")

        def check():
            try:
                self._assert_view(generation, revision)
                if expected is not None:
                    current_epoch, keys = ((epoch, self._selected) if self._preferences is None
                                           else self._preferences.snapshot(account))
                    if current_epoch != epoch or tuple(keys) != expected:
                        raise PreferencesError('preferences_changed')
                    self._assert_view(generation, revision)
            except (AuthError, ApiError):
                self.clear()
                raise

        check()
        return check

    def assert_current_view(self):
        """Recheck the currently loaded view, not a previously returned payload."""
        self.capture_view_guard()()

    def choose_lists(self, chooser, *, cancelled=None):
        """Confirm local choices against the account shown when the dialog opened.

        The callback receives immutable list references and selected keys. None
        cancels without writing. Recheck shutdown just before committing the
        local choice. A successful save cannot be cancelled retroactively.
        """
        if not callable(chooser):
            raise ApiError("invalid_selection")
        try:
            refs, (generation, revision), account, epoch, selected = self._list_choices()
            if self._preferences is not None:
                current_epoch, current_keys = self._preferences.snapshot(account)
                if current_epoch != epoch:
                    raise PreferencesError("preferences_changed")
                selected = tuple(current_keys)
            self._assert_view(generation, revision)
            chosen = chooser(refs, selected)
            if chosen is None:
                return None
            self._assert_view(generation, revision)
            if (self._generation, self._revision, self._account) != (generation, revision, account):
                raise AuthError("session_changed")
            available = {ref.key: ref for ref in refs}
            if (not isinstance(chosen, (list, tuple)) or len(chosen) > 100 or any(
                    not isinstance(key, str) or len(key) > 128 for key in chosen)):
                raise ApiError("invalid_selection")
            if len(set(chosen)) != len(chosen) or any(key not in available for key in chosen):
                raise ApiError("unavailable_selection")
            if self._preferences is not None:
                current_epoch, current_keys = self._preferences.snapshot(account)
                if current_epoch != epoch or tuple(current_keys) != selected:
                    raise PreferencesError("preferences_changed")
            if cancelled is not None and cancelled() is not False:
                return None
            # Both the preference snapshot and shutdown probe can process a switch.
            self._assert_view(generation, revision)
            if self._preferences is not None:
                if not self._preferences.save(account, chosen, expected_epoch=epoch, expected_keys=selected):
                    raise PreferencesError("preferences_changed")
                self._assert_view(generation, revision)
            self._selected = tuple(chosen)
            return [available[key] for key in self._selected]
        except (AuthError, ApiError):
            self.clear()
            raise

    def browse_list(self, key, now=None):
        """Read ordered movie/show metadata, reporting unsupported item counts.

        This is the full-list metadata path, separate from filtered watch joins.
        Unsupported list entry types are never silently presented as an empty or
        complete list. No playable availability or watched evidence is inferred.
        """
        now = trakt_views._now(now)
        try:
            source, generation, revision = self._list_snapshot(key)
            result = trakt_views.browse_list(source, now)
            self._assert_view(generation, revision)
            return result
        except (AuthError, ApiError):
            self.clear()
            raise

    @staticmethod
    def _widget_reference(value):
        if type(value) is not str or not re.fullmatch(r'[a-f0-9]{64}', value):
            raise ApiError('invalid_widget_reference')
        return value

    def _widget_context(self):
        if self._preferences is None:
            raise PreferencesError('widget_storage_required')
        lists, (generation, revision), account, expected_epoch, _ = self._list_choices()
        available = {ref.key: ref for ref in lists}
        epoch, selected, refs = self._preferences.widget_snapshot(account)
        selected = tuple(selected)
        if epoch != expected_epoch:
            self.clear()
            raise PreferencesError('preferences_changed')

        def guard():
            try:
                self._assert_view(generation, revision)
                current_epoch, current_selected, current_refs = self._preferences.widget_snapshot(account)
                if (current_epoch != epoch or tuple(current_selected) != selected
                        or current_refs != refs):
                    raise PreferencesError('preferences_changed')
                self._assert_view(generation, revision)
            except (AuthError, ApiError):
                self.clear()
                raise

        guard()
        if any(key not in available for key in selected):
            raise ApiError('unavailable_selection')
        return account, epoch, selected, refs, available, guard

    def widget_sources(self):
        """Private selected folders with restart-stable opaque, account-bound refs."""
        try:
            _, _, selected, refs, available, guard = self._widget_context()
            result = [{'name': available[key].name, 'ref': ref}
                      for key, ref in zip(selected, refs)]
            guard()
            return {'items': result, 'unsupported_count': 0, 'guard': guard}
        except (AuthError, ApiError):
            self.clear()
            raise

    def _account_widget_context(self, feed='continue'):
        account, epoch, refs, guard, view = self._account_feed_context((feed,))
        return account, epoch, refs[0], guard, view

    def _account_feed_context(self, feeds):
        """Pin account feeds without enumerating or requiring saved lists."""
        if self._preferences is None:
            raise PreferencesError('widget_storage_required')
        generation = self._session.cache_key()
        revision = self._data_revision()
        if generation != self._generation:
            self._activate(generation, revision)
        self._assert_view(generation, revision)
        self._revision = revision
        account = self._account
        epoch, refs = self._preferences.widget_feeds_snapshot(account, feeds)
        if epoch != self._preferences_epoch:
            raise PreferencesError('preferences_changed')

        def guard():
            try:
                self._assert_view(generation, revision)
                # All refs share one key and epoch. The first detects either changing.
                current_epoch, current_ref = self._preferences.widget_feed_snapshot(account, feeds[0])
                if current_epoch != epoch or not hmac.compare_digest(current_ref, refs[0]):
                    raise PreferencesError('preferences_changed')
                self._assert_view(generation, revision)
            except (AuthError, ApiError):
                self.clear()
                raise

        guard()
        return account, epoch, refs, guard, (generation, revision)

    def _selected_feed_context(self, feed, ref, *, early_limit):
        """Pin the account and ordered selection before enumerating available lists."""
        account, epoch, current, _, (generation, revision) = self._account_widget_context(feed)
        if ref is not None and not hmac.compare_digest(ref, current):
            raise ApiError('unavailable_selection')

        def snapshot():
            self._assert_view(generation, revision)
            stamp, keys, refs, locator = self._preferences.widget_selection_snapshot(account, feed)
            if stamp != epoch or not hmac.compare_digest(locator, current):
                raise PreferencesError('preferences_changed')
            self._assert_view(generation, revision)
            return tuple(keys), refs

        selected, refs = snapshot()
        if len(selected) > 5:
            raise ApiError(early_limit)

        def guard():
            try:
                if snapshot() != (selected, refs):
                    raise PreferencesError('preferences_changed')
            except (AuthError, ApiError):
                self.clear()
                raise

        # No saved keys need remote discovery, but the empty view still owns a guard.
        lists = (self._read('lists', expected_generation=generation, expected_revision=revision)
                 if selected else ())
        guard()
        available = {source.key: source for source in lists}
        if any(key not in available for key in selected):
            raise ApiError('unavailable_selection')
        return account, epoch, current, selected, refs, available, guard, (generation, revision)

    def _guarded_reader(self, guard):
        """Pin the session and recheck the selection around each list or progress read."""
        generation, revision = self._generation, self._revision

        def read(operation, *args):
            guard()
            value = self._read(operation, *args, expected_generation=generation,
                               expected_revision=revision)
            guard()
            return value
        return read

    def widget_continue_sources(self):
        """The original mixed feed keeps its saved URL and item namespace."""
        result = self._selected_sources(tuple(CONTINUE_KINDS))
        mixed = result['items'][0]
        mixed['name'] = 'Continue watching — this account'
        del mixed['feed']
        return result

    def widget_continue(self, ref, feed='continue'):
        """Complete account-wide pause enrichment, with opaque current item refs."""
        return self._continue_feed(ref, feed)

    def widget_continue_details(self, ref, item_ref, feed='continue'):
        """Revalidate current feed membership, never trust a caller media ID."""
        self._widget_reference(item_ref)
        return self._continue_feed(ref, feed, item_ref)

    def _continue_feed(self, ref, feed, item_ref=None, source_episodes=None, *, now=None):
        self._widget_reference(ref)
        if type(feed) is not str or feed not in CONTINUE_KINDS:
            raise ApiError('invalid_feed')
        try:
            account, epoch, current_ref, guard, _ = self._account_widget_context(feed)
            if not hmac.compare_digest(ref, current_ref):
                raise ApiError('unavailable_selection')

            def references(keys):
                return self._preferences.widget_feed_item_refs(account, feed, keys, expected_epoch=epoch)

            def locate(keys):
                matches = [key for key, token in zip(keys, references(keys))
                           if hmac.compare_digest(token, item_ref)]
                if len(matches) != 1:
                    raise ApiError('unavailable_selection')
                return matches[0]

            rows = self.enriched_continue_view(now=now, feed=feed, _guard=guard,
                                               _locate=locate if item_ref is not None else None,
                                               _source_episodes=source_episodes)
            guard()
            if item_ref is None:
                refs = references([(row['kind'], row['trakt_id']) for row in rows])
            else:
                # A matching pause can still be watched, unaired or undated.
                if len(rows) != 1:
                    raise ApiError('unavailable_selection')
                refs = [item_ref]
            rows = [dict(row, item_ref=token,
                         **({'show_trakt_id': row['show_id']} if row['kind'] == 'episode' else {}))
                    for row, token in zip(rows, refs)]
            guard()
            return {'items': rows, 'unsupported_count': 0, 'guard': guard}
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_catalogue_sources(self):
        return self._selected_sources(CATALOGUE_FEEDS)

    def widget_catalogue(self, feed, ref):
        return self._catalogue(feed, ref)

    def widget_catalogue_page(self, feed, ref, page):
        return self._catalogue(feed, ref, page=self._page_number(page))

    def widget_catalogue_details(self, feed, ref, item_ref):
        self._widget_reference(item_ref)
        return self._catalogue(feed, ref, item_ref=item_ref)

    def widget_catalogue_lists(self, feed, ref, item_ref):
        """Resolve current selected folders only on explicit title membership requests."""
        self._widget_reference(item_ref)
        return self._catalogue(feed, ref, item_ref=item_ref, containing_lists=True)

    def search_catalogue(self, query):
        """Search locally after validating input. Only list reads reach the service."""
        text, _ = search_arguments(query)
        return self._catalogue('catalogue_all', None, query=text.casefold())

    def _catalogue(self, feed, ref, *, page=None, item_ref=None, query=None, containing_lists=False):
        if type(feed) is not str or feed not in CATALOGUE_FEEDS:
            raise ApiError('invalid_feed')
        if query is None:
            self._widget_reference(ref)
        try:
            account, epoch, current, selected, refs, available, guard, view = self._selected_feed_context(
                feed, ref, early_limit='catalogue_limit')
            generation, revision = view

            now = trakt_views._now(None)
            titles, members = {}, {}
            unsupported = 0
            for key in selected:
                guard()
                source = available[key]
                entries = self._read('list_items', source.owner, source.trakt_id,
                                     expected_generation=generation, expected_revision=revision)
                guard()
                view = trakt_views.browse_list(entries, now, compact=True)
                unsupported += view['unsupported_count']
                # At most five selected lists give just 31 nonempty combinations.
                # Share ordered tuples across titles with the same membership.
                extensions = {(): (key,)}
                for row in view['items']:
                    identity = (row.kind, row.trakt_id)
                    if identity in titles:
                        if titles[identity] != row:
                            raise ApiError('conflicting_metadata')
                    else:
                        if len(titles) >= 10000:
                            raise ApiError('catalogue_limit')
                        titles[identity] = row
                    prior = members.get(identity, ())
                    if prior not in extensions:
                        extensions[prior] = prior + (key,)
                    members[identity] = extensions[prior]
                # Keep only the validated rows across reads. The previous raw
                # response can otherwise overlap the next full list in memory.
                del entries, view

            date_view, kind = CATALOGUE_TYPED_DATES.get(feed, (feed, None))
            if kind is None:
                kind = {'catalogue_movies': 'movie', 'catalogue_shows': 'show'}.get(feed)
            # Work on complete normalized records until the view and page are known.
            visible = [row for identity, row in titles.items()
                       if (kind is None or row.kind == kind)
                       and (feed != 'catalogue_shared' or len(members[identity]) >= 2)
                       and (feed != 'catalogue_single' or len(members[identity]) == 1)
                       and (query is None or query in row.title.casefold())]
            if date_view == 'catalogue_released':
                visible = [row for row in visible if row.release_status == 'aired']
            elif date_view in {'catalogue_upcoming', 'catalogue_next_30'}:
                window = timedelta(days=30)
                visible = [row for row in visible if row.release_status == 'upcoming'
                           and (date_view == 'catalogue_upcoming' or row.release_at - now <= window)]
            elif date_view == 'catalogue_undated':
                visible = [row for row in visible if row.release_at is None]

            # Release the full index before sorting or deriving up to 10,000 locators.
            del titles
            # A detail or membership lookup checks every eligible identity regardless
            # of order. For display, stable date sorting keeps title order for ties.
            if item_ref is None:
                visible.sort(key=lambda row: (row.title.casefold(), row.year or 10000,
                                              row.kind, row.trakt_id))
                if date_view in {'catalogue_released', 'catalogue_upcoming', 'catalogue_next_30'}:
                    visible.sort(key=lambda row: row.release_at, reverse=date_view == 'catalogue_released')
            result = self._page_result({'items': visible, 'guard': guard,
                                        'unsupported_count': unsupported}, page)
            sources = dict(zip(selected, refs, strict=True))
            if query is not None:
                # Capture only matching identities and their first selected sources.
                # A dialog action can resolve one existing folder without a query URL.
                matches = tuple((row.kind, row.trakt_id, members[(row.kind, row.trakt_id)][0]) for row in visible)
                # Replace private records as we go so a broad search never holds
                # a second complete set of title rows.
                for index, title in enumerate(visible):
                    visible[index] = title.display()

                def folder(index, seasons=False):
                    if type(index) is not int or not 0 <= index < len(matches) or type(seasons) is not bool:
                        raise ApiError('unavailable_selection')
                    kind, ident, key = matches[index]
                    guard()
                    if seasons:
                        if kind != 'show':
                            raise ApiError('unavailable_selection')
                        item, = self._preferences.widget_item_refs(account, key, [(kind, ident)], epoch)
                        target = 'trakt_seasons', {'ref': sources[key], 'item': item}
                    else:
                        item, = self._preferences.widget_feed_item_refs(account, feed, [(kind, ident)], epoch)
                        target = 'trakt_catalogue_lists', {'feed': feed, 'ref': current, 'item': item}
                    guard()
                    return target

                result['folder'] = folder
            elif containing_lists:
                # Match the complete filtered identity set. The normalized titles
                # are no longer needed when deriving the private references.
                identities = result['items']
                for index, title in enumerate(identities):
                    identities[index] = (title.kind, title.trakt_id)
                locators = self._preferences.widget_feed_item_refs(account, feed, identities, epoch)
                keys = members[self._matched_entry(identities, locators, item_ref)]
                result['items'] = [{'name': available[key].name, 'personal': available[key].writable,
                                    'ref': sources[key], 'position': selected.index(key) + 1}
                                   for key in keys]
            else:
                result['items'] = self._catalogue_links(account, epoch, feed, result['items'],
                                                        item_ref, members, sources, guard)
            if not containing_lists:
                for row in result['items']:
                    row['list_count'] = len(members[(row['kind'], row['trakt_id'])])
            guard()
            return result
        except (AuthError, ApiError):
            self.clear()
            raise

    def _catalogue_matches(self, account, epoch, feed, rows, item_ref):
        """Compare only against current members of the requested view."""
        identities = [(row.kind, row.trakt_id) for row in rows]
        locators = self._preferences.widget_feed_item_refs(account, feed, identities, epoch)
        if item_ref is not None:
            return [self._matched_entry(rows, locators, item_ref)], [item_ref]
        return rows, locators

    def _catalogue_links(self, account, epoch, feed, rows, item_ref, members, sources, guard):
        """Bind visible titles to the first selected list currently containing them."""
        matched, locators = self._catalogue_matches(account, epoch, feed, rows, item_ref)
        groups = {}
        # A full view owns its compact results. Replace each record as soon as
        # its display row is ready. Detail links need only their unique match.
        for index, (title, locator) in enumerate(zip(matched, locators, strict=True)):
            row = title.display()
            row['item_ref'] = locator
            matched[index] = row
            identity = (row['kind'], row['trakt_id'])
            groups.setdefault(members[identity][0], []).append(row)
        for key, group in groups.items():
            guard()
            items = self._preferences.widget_item_refs(account, key,
                [(row['kind'], row['trakt_id']) for row in group], expected_epoch=epoch)
            for row, source_item in zip(group, items, strict=True):
                row.update(source_ref=sources[key], source_item=source_item)
        return matched

    def widget_combined_sources(self):
        """Offer a stable account folder without fetching list or history data."""
        try:
            _, _, ref, guard, _ = self._account_widget_context('combined_movies')
            return {'items': [{'name': 'Movies across selected lists', 'ref': ref}],
                    'unsupported_count': 0, 'guard': guard}
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_combined_movies(self, ref, movie_filter):
        return self._combined_movies(ref, movie_filter, None)

    def widget_combined_page(self, ref, movie_filter, page):
        return self._combined_movies(ref, movie_filter, self._page_number(page))

    def _combined_movies(self, ref, movie_filter, page, *, target=None):
        self._widget_reference(ref)
        if type(movie_filter) is not str or movie_filter not in trakt_views.MOVIE_FILTERS:
            raise ApiError('invalid_filter')
        try:
            account, epoch, _, selected, _, available, guard, _ = self._selected_feed_context(
                'combined_movies', ref, early_limit='combined_movies_limit')
            read = self._guarded_reader(guard)
            now = trakt_views._now(None)
            normalized, unsupported = {}, 0
            for key in selected:
                source = available[key]
                entries = read('list_items', source.owner, source.trakt_id)
                view = trakt_views.browse_list(entries, now, only_kind='movie', compact=True)
                unsupported += view['unsupported_count']
                # Compare only normalized movie fields, ignoring per-list rank and notes.
                for row in view['items']:
                    ident = row.trakt_id
                    if ident in normalized:
                        if normalized[ident] != row:
                            raise ApiError('conflicting_metadata')
                        continue
                    if len(normalized) >= 10000:
                        raise ApiError('combined_movies_limit')
                    normalized[ident] = row
                del entries, view  # Discard the previous response before the next read.

            def issue(identities):
                return self._preferences.widget_feed_item_refs(account, 'combined_movies',
                                                                identities, expected_epoch=epoch)

            view = {'items': normalized.values(), 'unsupported_count': unsupported, 'guard': guard}
            del normalized
            return self._movie_widget(view, read, now, movie_filter, page, target, issue)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_combined_details(self, ref, movie_filter, item_ref):
        self._widget_reference(item_ref)
        try:
            return self._combined_movies(ref, movie_filter, None, target=item_ref)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_next_sources(self):
        """Expose a stable selected-show feed without reading watched progress."""
        try:
            _, _, ref, guard, _ = self._account_widget_context('next')
            return {'items': [{'name': 'Next aired unwatched — selected shows', 'ref': ref}],
                    'unsupported_count': 0, 'guard': guard}
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_next(self, ref):
        """One narrative-next episode per selected show, or fail the whole view."""
        return self.widget_selected_episodes('next', ref)

    def widget_selected_sources(self):
        return self._selected_sources(SELECTED_FEEDS)

    def widget_dashboard_sources(self):
        return self._selected_sources(DASHBOARD_FEEDS)

    def _selected_sources(self, feeds):
        """Resolve account-bound folders without reading saved lists or progress."""
        try:
            _, _, refs, guard, _ = self._account_feed_context(feeds)
            items = [{'feed': feed, 'ref': ref} for feed, ref in zip(feeds, refs, strict=True)]
            return {'items': items, 'unsupported_count': 0, 'guard': guard}
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_selected_episodes(self, feed, ref):
        return self._selected_view(feed, ref, None)

    def widget_selected_page(self, feed, ref, page):
        return self._selected_view(feed, ref, self._page_number(page))

    @staticmethod
    def _selected_shows(selected, available, read, now, max_shows, limit_error):
        """Keep one validated show per Trakt ID across the complete selected lists."""
        shows, unsupported = {}, 0
        for key in selected:
            source = available[key]
            result = trakt_views.browse_list(read('list_items', source.owner, source.trakt_id), now, only_kind='show')
            unsupported += result['unsupported_count']
            for row in result['items']:
                ident = row['trakt_id']
                if ident in shows and shows[ident] != row:
                    raise ApiError('conflicting_metadata')
                shows[ident] = row
                if len(shows) > max_shows:
                    raise ApiError(limit_error)
        return shows, unsupported

    @staticmethod
    def _sort_selected_rows(feed, rows):
        if feed in DASHBOARD_FEEDS:
            rows.sort(key=lambda row: (row['title'].casefold(), row['trakt_id']))
            if feed == 'dashboard_upcoming':
                rows.sort(key=lambda row: row['first_upcoming']['release_at'])
            elif feed == 'dashboard_paused':
                rows.sort(key=lambda row: row['latest_pause']['last_played'], reverse=True)
        elif feed == 'selected_continue':
            rows.sort(key=lambda row: (-row['last_played'].timestamp(), row['show_id'],
                                       row['season'], row['episode']))
        elif feed in ('selected_upcoming', 'selected_upcoming_7', 'selected_today'):
            rows.sort(key=lambda row: (row['release_at'], row['show_id'],
                                       row['season'], row['episode']))
        elif feed in ('selected_recent_7', 'selected_recent_30'):
            rows.sort(key=lambda row: (row['show_id'], row['season'], row['episode']))
            rows.sort(key=lambda row: row['release_at'], reverse=True)
        else:
            rows.sort(key=lambda row: (not (0 < row['progress'] < 100),
                -row['release_at'].timestamp(), row['show_id'], row['trakt_id']))

    def _selected_view(self, feed, ref, page, series_by_show=None, target=None):
        """Join selected shows once. Nested season requests reuse the same evidence."""
        if type(feed) is not str or feed not in SELECTED_FEEDS + DASHBOARD_FEEDS:
            raise ApiError('invalid_feed')
        self._widget_reference(ref)
        limit_error = 'selected_next_limit' if feed == 'next' else 'selected_series_limit'
        now = trakt_views._now(None)
        try:
            account, epoch, _, selected, _, available, guard, _ = self._selected_feed_context(
                feed, ref, early_limit=limit_error)
            read = self._guarded_reader(guard)
            shows, unsupported = self._selected_shows(selected, available, read, now, 10, limit_error)
            # Pages and details still need all series to check the shared limits,
            # feed eligibility and cross-show episode IDs. Delay copying show
            # metadata until we know which episodes will actually be returned.
            scoped = page is not None or target is not None
            window = _page_window(page) if feed not in DASHBOARD_FEEDS else None
            total = 0
            # As in the series join, a dictionary of IDs uses less space than
            # a sparse set at the 5,000-episode limit.
            rows, seen = [], {}
            # A single show is already materialized in full during validation.
            # Packing it cannot lower that peak and adds needless work.
            compact = target is not None and len(shows) > 1
            episode_candidates = compact and feed not in DASHBOARD_FEEDS
            layouts = {}
            budget = {'seasons': 0, 'episodes': 0, 'limit_error': limit_error}
            pauses = read('paused') if shows else []
            if not isinstance(pauses, list):
                raise ApiError('invalid_progress')
            pauses, partial_ids = trakt_views.selected_pauses(pauses, now)
            for ident, show in shows.items():
                guard()
                series = self._series_view(ident, now=now, _budget=budget, _pauses=pauses, _guard=guard)
                # Check the entire join before filtering, even for off-page episodes.
                for episode in series:
                    episode_id = metadata_id(episode['trakt_id'])
                    if episode_id in seen:
                        raise ApiError('duplicate_metadata')
                    seen[episode_id] = None
                candidates = None
                if series_by_show is not None:
                    # Nested folders need the entire matched show in narrative
                    # order, including episodes outside the saved feed.
                    if compact:
                        candidates = {row['trakt_id']: _EpisodeCandidate(row, layouts) for row in series}
                        series_by_show[ident] = (show, map(_EpisodeCandidate.restore, list(candidates.values())))
                    else:
                        series_by_show[ident] = (show, series)
                if feed in DASHBOARD_FEEDS:
                    summary = trakt_views.show_dashboard(series, partial_ids)
                    if trakt_views.dashboard_matches(summary, feed):
                        rows.append(dict(show, **summary))
                else:
                    if feed in EPISODE_WINDOWS:
                        visible = trakt_views.episode_window(series, feed, now)
                    elif feed == 'selected_unwatched':
                        # The combined feed orders unfinished episodes by air time,
                        # whereas a single show's folder orders them by last pause.
                        visible = [row for row in series if row['aired_unwatched']]
                    else:
                        visible = trakt_views.show_progress(series, feed.removeprefix('selected_'))
                    if window is not None:
                        total += len(visible)
                        # An episode below the requested prefix in its own show
                        # cannot enter that prefix when other shows are merged.
                        if len(visible) > window.stop:
                            self._sort_selected_rows(feed, visible)
                            del visible[window.stop:]
                    if candidates is not None:
                        rows.extend(candidates[row['trakt_id']] for row in visible)
                    elif episode_candidates:
                        rows.extend(_EpisodeCandidate(row, layouts) for row in visible)
                    else:
                        rows.extend(visible if scoped else self._with_show_identity(visible, show))
                    del visible
                del candidates, series
                guard()
            del seen, pauses, partial_ids
            if target is None:
                self._sort_selected_rows(feed, rows)
            result = {'items': rows, 'unsupported_count': unsupported, 'guard': guard}
            if window is not None:
                result.update(items=rows[window.start:window.stop], total_items=total)
            result = self._page_result(result, page)
            if episode_candidates:
                identities = [row.identity for row in result['items']]
            else:
                identities = [(row['kind'], row['trakt_id']) for row in result['items']]
            item_refs = self._preferences.widget_feed_item_refs(account, feed, identities, expected_epoch=epoch)
            del identities
            if target is not None:
                matches = [row for row, token in zip(result['items'], item_refs, strict=True)
                           if hmac.compare_digest(token, target)]
                if len(matches) != 1:
                    guard()
                    raise ApiError('unavailable_selection')
                result['items'] = [matches[0].restore()] if episode_candidates else matches
                item_refs = [target]
            if scoped and feed not in DASHBOARD_FEEDS:
                result['items'] = [self._with_show_identity([row], shows[row['show_id']])[0]
                                   for row in result['items']]
            for row, item_ref in zip(result['items'], item_refs, strict=True):
                row.update(item_ref=item_ref, playable=False)
            guard()
            return result
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_next_details(self, ref, item_ref):
        """Revalidate current selected-show and candidate membership."""
        return self.widget_selected_details('next', ref, item_ref)

    def widget_selected_details(self, feed, ref, item_ref):
        return self._selected_details(feed, ref, item_ref, None)

    def _selected_details(self, feed, ref, item_ref, series_by_show):
        self._widget_reference(item_ref)
        try:
            return self._selected_view(feed, ref, None, series_by_show, target=item_ref)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_calendar_sources(self):
        """Keep the unfiltered folder's saved URL, without reading lists or dates."""
        result = self._selected_sources(CALENDAR_KINDS)
        personal = result['items'][0]
        personal['name'] = 'Upcoming episodes — personal calendar, next 7 UTC dates'
        del personal['feed']
        return result

    def widget_calendar(self, ref, now=None, feed='calendar'):
        """Future personal-calendar metadata, optionally narrowed to selected shows."""
        self._widget_reference(ref)
        if type(feed) is not str or feed not in CALENDAR_KINDS:
            raise ApiError('invalid_feed')
        # Fix and validate the UTC window before account activation or refresh.
        try:
            current = trakt_views._now(now)
        except (ValueError, OverflowError):
            raise ApiError('invalid_clock') from None
        start, days = calendar_arguments(current.date().isoformat(), 7)
        try:
            allowed, unsupported = None, 0
            if feed == 'calendar_selected':
                account, epoch, _, selected, _, available, guard, view = self._selected_feed_context(
                    feed, ref, early_limit='selected_calendar_limit')
                read = self._guarded_reader(guard)
                shows, unsupported = self._selected_shows(
                    selected, available, read, current, 100, 'selected_calendar_limit')
                allowed = set(shows)
                guard()
            else:
                account, epoch, current_ref, guard, view = self._account_widget_context(feed)
                if not hmac.compare_digest(ref, current_ref):
                    raise ApiError('unavailable_selection')
            rows = trakt_calendar.upcoming(self._session, start, days, now=current, allowed_show_ids=allowed,
                                           expected_view=view)
            guard()
            refs = self._preferences.widget_feed_item_refs(account, feed,
                [('episode', row['trakt_id']) for row in rows], expected_epoch=epoch)
            rows = [dict(row, item_ref=item_ref, show_trakt_id=row['show_id'])
                    for row, item_ref in zip(rows, refs)]
            guard()
            return {'items': rows, 'unsupported_count': unsupported, 'guard': guard,
                    'start_date': start, 'days': days}
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_calendar_details(self, ref, item_ref, now=None, feed='calendar'):
        """Recheck current future-window membership, including across midnight."""
        self._widget_reference(item_ref)
        return self._calendar_details(ref, item_ref, now, feed)

    def _calendar_details(self, ref, item_ref, now, feed, source_episodes=None):
        try:
            result = self.widget_calendar(ref, now=now, feed=feed)
            matches = [row for row in result['items'] if hmac.compare_digest(row['item_ref'], item_ref)]
            if len(matches) != 1:
                raise ApiError('unavailable_selection')
            if source_episodes is not None:
                for row in result['items']:
                    source_episodes.identify(row['show_id'], row['trakt_id'],
                                             {'season': row['season'], 'number': row['episode']})
            result['guard']()
            return dict(result, items=matches)
        except (AuthError, ApiError):
            self.clear()
            raise

    def _widget_feed_show(self, feed, ref, item_ref, now):
        """Resolve a current episode feed member, never a caller-supplied show ID."""
        self._widget_reference(ref)
        self._widget_reference(item_ref)
        if type(feed) is not str:
            raise ApiError('invalid_feed')
        source_episodes = trakt_views._FeedEpisodes()
        if feed in ('continue', 'continue_episodes'):
            result = self._continue_feed(ref, feed, item_ref, source_episodes, now=now)
        elif feed in CALENDAR_KINDS:
            result = self._calendar_details(ref, item_ref, now, feed, source_episodes)
        else:
            raise ApiError('invalid_feed')
        row = result['items'][0]
        if row['kind'] != 'episode':
            raise ApiError('unavailable_selection')
        if feed in ('continue', 'continue_episodes'):
            source_episodes.continue_id = row['trakt_id']
        show = {'trakt_id': metadata_id(row.get('show_trakt_id'))}
        # Continue Watching may know the show ID without its title. Do not use the
        # episode title as the show's name or fetch an unrelated metadata source.
        if 'show_title' in row:
            show['title'] = row['show_title']
        if 'show_tmdb_id' in row:
            show['tmdb_id'] = row['show_tmdb_id']
        result['guard']()
        return show, result['guard'], source_episodes

    def _selected_directory(self, feed, ref, item_ref, season=None, episode_filter='all'):
        series_by_show = {}
        result = self._selected_details(feed, ref, item_ref, series_by_show)
        member = result['items'][0]
        ident = member['trakt_id'] if feed in DASHBOARD_FEEDS else member['show_trakt_id']
        show, matched = series_by_show[ident]
        series_by_show.clear()
        episodes = list(matched)
        if season is None:
            rows = self._with_show_identity(trakt_views.season_summaries(episodes), show)
        else:
            members = [row for row in episodes if row['season'] == season]
            if not members:
                raise ApiError('unavailable_selection')
            rows = self._episode_directory(members, show, episode_filter)
        result['guard']()
        return dict(result, items=rows, unsupported_count=0)

    def widget_feed_seasons(self, feed, ref, item_ref):
        try:
            if type(feed) is str and feed in DASHBOARD_FEEDS + SELECTED_FEEDS:
                return self._selected_directory(feed, ref, item_ref)
            # An episode can air while we load the feed. Evaluate its membership
            # and the resulting season counts at the same instant.
            now = trakt_views._now(None)
            show, guard, source_episodes = self._widget_feed_show(feed, ref, item_ref, now)
            return self._scoped_seasons(show, guard, source_episodes, now=now)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_feed_episodes(self, feed, ref, item_ref, season, episode_filter='all'):
        self._regular_season_filter(season, episode_filter)
        try:
            if type(feed) is str and feed in DASHBOARD_FEEDS + SELECTED_FEEDS:
                return self._selected_directory(feed, ref, item_ref, season, episode_filter)
            now = trakt_views._now(None)
            show, guard, source_episodes = self._widget_feed_show(feed, ref, item_ref, now)
            return self._scoped_episodes(show, guard, season, episode_filter, now, source_episodes)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_feed_episode_details(self, feed, ref, item_ref, season, episode):
        episode_arguments(1, season, episode)
        if season == 0:
            raise ApiError('invalid_identifier')
        try:
            result = self.widget_feed_episodes(feed, ref, item_ref, season)
            rows = [row for row in result['items'] if row['episode'] == episode]
            if len(rows) != 1:
                raise ApiError('unavailable_selection')
            result['guard']()
            return dict(result, items=rows)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_list(self, ref, movie_filter=None):
        """Resolve selected membership before reading; never accept a caller list ID."""
        return self._widget_list(ref, movie_filter, page=None)[0]

    def _widget_list(self, ref, movie_filter, page, *, target=None, shows_only=False):
        """Keep account, epoch and selected key private for nested discovery reads."""
        self._widget_reference(ref)
        if movie_filter is not None and (type(movie_filter) is not str or movie_filter not in trakt_views.MOVIE_FILTERS):
            raise ApiError("invalid_filter")
        try:
            account, epoch, selected, refs, available, guard = self._widget_context()
            key = next((key for key, candidate in zip(selected, refs)
                        if hmac.compare_digest(ref, candidate)), None)
            if key is None:
                raise ApiError('unavailable_selection')
            # Use the resolved folder directly. Rediscovery could activate a
            # replacement account and read its same-numbered list.
            read = self._guarded_reader(guard)
            source = available[key]
            now = trakt_views._now(None)
            if movie_filter is not None:
                def issue(identities):
                    return self._preferences.widget_item_refs(account, key, identities, expected_epoch=epoch)

                movies = trakt_views.browse_list(read('list_items', source.owner, source.trakt_id), now,
                                                 only_kind='movie', compact=True)
                movies.update(unsupported_count=0, guard=guard)
                result = self._movie_widget(movies, read, now, movie_filter, page, target, issue)
                return result, account, epoch, key
            if target is not None:
                entries = trakt_views.list_members(read('list_items', source.owner, source.trakt_id))
                guard()
                item_refs = self._preferences.widget_item_refs(account, key,
                    [(entry['type'], entry[entry['type']]['ids']['trakt']) for entry in entries],
                    expected_epoch=epoch)
                guard()
                entry = self._matched_entry(entries, item_refs, target)
                result = trakt_views.browse_list([entry], now)
                result['items'][0]['item_ref'] = target
                guard()
                return dict(result, guard=guard), account, epoch, key
            result = trakt_views.browse_list(read('list_items', source.owner, source.trakt_id), now,
                                             only_kind='show' if shows_only else None, window=_page_window(page))
            if shows_only:
                result['unsupported_count'] = 0
            # Validate the complete view, but issue locators only for visible titles.
            result = self._page_result(dict(result, guard=guard), page)
            rows = result['items']
            item_refs = self._preferences.widget_item_refs(account, key,
                [(row['kind'], row['trakt_id']) for row in rows], expected_epoch=epoch)
            for row, item_ref in zip(rows, item_refs):
                row['item_ref'] = item_ref
            guard()
            return result, account, epoch, key
        except (AuthError, ApiError):
            self.clear()
            raise

    @staticmethod
    def _page_number(page):
        if type(page) is not int or not 1 <= page <= 500:
            raise ApiError('invalid_page')
        return page

    @staticmethod
    def _page_result(result, page):
        """Finish a guarded page after every source row has been validated."""
        result['guard']()
        if page is None:
            return result
        rows = result['items']
        # A pre-sliced projection supplies the full count with its visible
        # rows. Other views supply the entire list.
        total = result.get('total_items', len(rows))
        if total > 10000:
            raise ApiError('result_limit')
        page_count = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
        if page > page_count:
            raise ApiError('page_unavailable')
        window = _page_window(page)
        if 'total_items' not in result:
            rows = rows[window.start:window.stop]
        elif len(rows) != min(_PAGE_SIZE, total - window.start):
            raise ApiError('invalid_metadata')
        return dict(result, items=rows, page=page, page_count=page_count,
                    total_items=total, page_size=_PAGE_SIZE)

    def widget_list_page(self, ref, page, movie_filter=None):
        """Browse twenty titles at a time without changing existing widget rows."""
        return self._widget_list(ref, movie_filter, self._page_number(page))[0]

    def widget_discovery_page(self, ref, item_ref, mode, page):
        """Keep discovery relevance and opaque detail references across pages."""
        return self._widget_discovery(ref, item_ref, mode, self._page_number(page))

    def widget_shows(self, ref):
        """Selected-list show folders only; no watched or playback reads."""
        result = self._widget_list(ref, movie_filter=None, page=None, shows_only=True)[0]
        result['guard']()
        return result

    @staticmethod
    def _matched_entry(entries, locators, target):
        matches = [entry for entry, locator in zip(entries, locators, strict=True)
                   if hmac.compare_digest(locator, target)]
        if len(matches) != 1:
            raise ApiError('unavailable_selection')
        return matches[0]

    def widget_details(self, ref, item_ref, movie_filter=None):
        """Return one list member's metadata; no source lookup or remote mutation."""
        self._widget_reference(item_ref)
        try:
            return self._widget_list(ref, movie_filter, page=None, target=item_ref)[0]
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_discovery(self, ref, item_ref, mode):
        """Search a selected title or find related movies, never playable sources."""
        return self._widget_discovery(ref, item_ref, mode, page=None)

    def _widget_discovery(self, ref, item_ref, mode, page, *, target=None):
        self._widget_reference(ref)
        self._widget_reference(item_ref)
        if type(mode) is not str or mode not in {'search', 'related'}:
            raise ApiError('invalid_discovery')
        try:
            source, account, epoch, key = self._widget_list(ref, movie_filter=None, page=None, target=item_ref)
            title, = source['items']
            guard = source['guard']
            del source  # Keep just the verified title across the discovery read.
            read = self._guarded_reader(guard)
            if mode == 'search':
                query, kind = search_arguments(title['title'], title['kind'])
                entries = read('search_titles', query, kind)
            else:
                if title['kind'] != 'movie':
                    raise ApiError('invalid_discovery')
                entries = read('related_movies', metadata_id(title['trakt_id']))
            if target is not None:
                identities = metadata_identities(entries, title['kind'], wrapped=mode == 'search')
                guard()
                locators = self._preferences.widget_discovery_refs(account, key,
                    (title['kind'], title['trakt_id']), mode, identities, expected_epoch=epoch)
                guard()
                entry = self._matched_entry(entries, locators, target)
                row, = metadata_rows([entry], title['kind'], wrapped=mode == 'search')
                row['result_ref'] = target
                guard()
                return {'items': [row], 'unsupported_count': 0, 'guard': guard}
            rows = metadata_rows(entries, title['kind'], wrapped=mode == 'search', window=_page_window(page))
            result = {'items': rows, 'unsupported_count': 0, 'guard': guard}
            if page is not None:
                result['total_items'] = len(entries)
            del entries
            result = self._page_result(result, page)
            rows = result['items']
            result_refs = self._preferences.widget_discovery_refs(account, key,
                (title['kind'], title['trakt_id']), mode,
                [(row['kind'], row['trakt_id']) for row in rows], expected_epoch=epoch)
            result['items'] = [dict(row, result_ref=locator) for row, locator in zip(rows, result_refs)]
            guard()
            return result
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_discovery_details(self, ref, item_ref, mode, result_ref):
        """Recheck current result membership instead of accepting a raw media ID."""
        self._widget_reference(result_ref)
        try:
            return self._widget_discovery(ref, item_ref, mode, page=None, target=result_ref)
        except (AuthError, ApiError):
            self.clear()
            raise

    def _widget_discovery_show(self, ref, item_ref, mode, result_ref):
        result = self.widget_discovery_details(ref, item_ref, mode, result_ref)
        show = result['items'][0]
        if show['kind'] != 'show':
            raise ApiError('unavailable_selection')
        return show, result['guard']

    @staticmethod
    def _check_source_episodes(source, show_id, entries):
        # A folder can open a different episode from the link that led to it.
        # Check all known identities before another history read can replace
        # the source evidence. Future episodes need not be listed yet.
        if source is not None:
            for entry in entries:
                ident, number = trakt_views._id(entry), entry.get('number')
                if ident is None or type(number) is not int or not 1 <= number <= 10000:
                    raise ApiError('invalid_metadata')
                source.check(show_id, ident, (entry['season'], number))

    def _scoped_seasons(self, show, guard, source_episodes=None, *, now=None):
        episodes = self._series_view(show['trakt_id'], now=now, _guard=guard, _source_episodes=source_episodes)
        rows = self._with_show_identity(trakt_views.season_summaries(episodes), show)
        guard()
        return {'items': rows, 'unsupported_count': 0, 'guard': guard}

    @staticmethod
    def _regular_season_filter(season, episode_filter):
        season_arguments(1, season)
        if season == 0:
            raise ApiError('invalid_identifier')
        if type(episode_filter) is not str or episode_filter not in {'all', 'aired_unwatched'}:
            raise ApiError('invalid_filter')

    def _episode_directory(self, rows, show, episode_filter):
        # Bind the verified parent once. Only these fresh copies get directory flags.
        items = self._with_show_identity(trakt_views.episode_filter(rows, episode_filter), show)
        for row in items:
            row['playable'] = False
        return items

    def _scoped_episodes(self, show, guard, season, episode_filter, now, source_episodes=None):
        guard()
        snapshot = self._read('show_seasons', show['trakt_id'],
            expected_generation=self._generation, expected_revision=self._revision)
        guard()
        counts = self._series_season_counts(snapshot, show['trakt_id'], False)
        if len(counts) > 50 or sum(count or 0 for count in counts.values()) > 5000:
            raise ApiError('series_limit_exceeded')
        if season not in counts:
            raise ApiError('unavailable_selection')
        rows = self._episode_view(show['trakt_id'], season, now=now,
                                 _guard=guard, _expected_count=counts[season],
                                 _source_episodes=source_episodes)
        rows = self._episode_directory(rows, show, episode_filter)
        guard()
        return {'items': rows, 'unsupported_count': 0, 'guard': guard}

    def widget_discovery_seasons(self, ref, item_ref, mode, result_ref):
        """Browse a currently discovered show without selecting or saving it."""
        try:
            show, guard = self._widget_discovery_show(ref, item_ref, mode, result_ref)
            return self._scoped_seasons(show, guard)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_discovery_episodes(self, ref, item_ref, mode, result_ref, season,
                                  episode_filter='all'):
        self._regular_season_filter(season, episode_filter)
        now = trakt_views._now(None)
        try:
            show, guard = self._widget_discovery_show(ref, item_ref, mode, result_ref)
            return self._scoped_episodes(show, guard, season, episode_filter, now)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_discovery_episode_details(self, ref, item_ref, mode, result_ref, season, episode):
        episode_arguments(1, season, episode)
        if season == 0:
            raise ApiError('invalid_identifier')
        try:
            result = self.widget_discovery_episodes(ref, item_ref, mode, result_ref, season)
            rows = [row for row in result['items'] if row['episode'] == episode]
            if len(rows) != 1:
                raise ApiError('unavailable_selection')
            result['guard']()
            return dict(result, items=rows)
        except (AuthError, ApiError):
            self.clear()
            raise

    def _widget_show(self, ref, item_ref):
        result = self.widget_details(ref, item_ref)
        row = result['items'][0]
        if row['kind'] != 'show':
            raise ApiError('unavailable_selection')
        return row, result['guard']

    @staticmethod
    def _with_show_identity(rows, show):
        # Parent identity comes from a verified bound show, never an unbound title lookup.
        identity = {'show_trakt_id': show['trakt_id']}
        if 'title' in show:
            identity['show_title'] = show['title']
        if 'tmdb_id' in show:
            identity['show_tmdb_id'] = show['tmdb_id']
        return [dict(row, **identity) for row in rows]

    def widget_seasons(self, ref, item_ref):
        try:
            show, guard = self._widget_show(ref, item_ref)
            return self._scoped_seasons(show, guard)
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_show_unwatched(self, ref, item_ref):
        """Complete regular-season view for one selected show, never playback."""
        try:
            show, guard = self._widget_show(ref, item_ref)
            rows = self._series_view(show['trakt_id'], episode_filter='aired_unwatched', _guard=guard)
            rows = self._with_show_identity(rows, show)
            guard()
            return {'items': rows, 'unsupported_count': 0, 'guard': guard}
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_show_progress(self, ref, item_ref, view):
        """Read-only progress rows for one selected show, never automatic playback."""
        if type(view) is not str or view not in {"continue", "next", "upcoming"}:
            raise ApiError("invalid_filter")
        try:
            show, guard = self._widget_show(ref, item_ref)
            rows = self._series_view(show['trakt_id'], _guard=guard)
            rows = trakt_views.show_progress(rows, view)
            rows = self._with_show_identity(rows, show)
            guard()
            return {'items': rows, 'unsupported_count': 0, 'guard': guard}
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_episodes(self, ref, item_ref, season, episode_filter="all"):
        # Validate local choices before authenticated work.
        if not isinstance(episode_filter, str) or episode_filter not in {"all", "aired_unwatched"}:
            raise ApiError("invalid_filter")
        season_arguments(1, season)
        try:
            show, guard = self._widget_show(ref, item_ref)
            rows = self._episode_view(show['trakt_id'], season, _guard=guard)
            rows = self._with_show_identity(rows, show)
            rows = trakt_views.episode_filter(rows, episode_filter)
            guard()
            return {'items': rows, 'unsupported_count': 0, 'guard': guard}
        except (AuthError, ApiError):
            self.clear()
            raise

    def widget_episode_details(self, ref, item_ref, season, episode):
        """Resolve one episode inside the bound list's selected show/season."""
        episode_arguments(1, season, episode)
        try:
            result = self.widget_episodes(ref, item_ref, season)
            rows = [row for row in result['items'] if row['episode'] == episode]
            if len(rows) != 1:
                raise ApiError('unavailable_selection')
            result['guard']()
            return {'items': rows, 'unsupported_count': 0, 'guard': result['guard']}
        except (AuthError, ApiError):
            self.clear()
            raise

    def selected_lists(self):
        refs, _, _, _, selected = self._list_choices()
        available = {ref.key: ref for ref in refs}
        if any(key not in available for key in selected):
            raise ApiError("unavailable_selection")
        return [available[key] for key in selected]

    def _list_view(self, key, expected=None):
        if not isinstance(key, str) or len(key) > 128:
            raise ApiError("invalid_selection")
        return self._prepare_list_view() if expected is None else expected

    def _list_snapshot(self, key):
        # Keep the original view even if a reentrant read replaces the
        # library's current account while returning the list contents.
        generation, revision = self._list_view(key)
        source = self.list_items(key, _expected_view=(generation, revision))
        self._assert_view(generation, revision)
        return source, generation, revision

    def list_items(self, key, *, _expected_view=None):
        generation, revision = self._list_view(key, _expected_view)
        refs = self.lists(_expected_view=(generation, revision))
        available = {ref.key: ref for ref in refs}
        if key not in available:
            raise ApiError("unavailable_selection")
        ref = available[key]
        return self._read("list_items", ref.owner, ref.trakt_id,
                          expected_generation=generation, expected_revision=revision)

    def _series_reader(self, guard):
        """A nested show read belongs to the existing widget, even during refresh."""
        if guard is not None:
            return self._generation, self._revision, self._guarded_reader(guard)
        generation, revision = self._session.cache_key(), self._data_revision()

        def read(operation, *args):
            return self._read(operation, *args, expected_generation=generation,
                              expected_revision=revision)

        return generation, revision, read

    def episode_view(self, show_id, season, now=None, episode_filter="all"):
        return self._episode_view(show_id, season, now, episode_filter)

    def _episode_view(self, show_id, season, now=None, episode_filter="all",
                      _guard=None, _expected_count=None, _source_episodes=None):
        if not isinstance(episode_filter, str) or episode_filter not in {"all", "aired_unwatched"}:
            raise ApiError("invalid_filter")
        season_arguments(show_id, season)
        # Guard the whole join as well as each component: mixing account snapshots
        # could otherwise attribute one account's history to another's metadata.
        try:
            generation, revision, read = self._series_reader(_guard)
            metadata = read("season_episodes", show_id, season)
            # Both direct and bound reads must match the requested season before
            # joining history, even when the local filter would hide a wrong row.
            if (not isinstance(metadata, dict) or metadata.get('show_id') != show_id
                    or not isinstance(metadata.get('episodes'), list)):
                raise ApiError('invalid_metadata')
            entries = metadata['episodes']
            if _expected_count is not None and len(entries) != _expected_count:
                raise ApiError('incomplete_series')
            if _guard is not None and len(entries) > 5000:
                raise ApiError('series_limit_exceeded')
            if any(not isinstance(row, dict) or type(row.get('season')) is not int
                   or row['season'] != season for row in entries):
                raise ApiError('mismatched_season')
            self._check_source_episodes(_source_episodes, show_id, entries)
            progress = read("show_progress", show_id, season == 0)
            pauses = read("paused")
            rows = trakt_views.episodes(metadata, progress, pauses, now, _feed=_source_episodes)
            if episode_filter == "aired_unwatched":
                rows = [row for row in rows if row["aired_unwatched"]]
            self._assert_view(generation, revision)
            return rows
        except (AuthError, ApiError):
            self.clear()
            raise


    @staticmethod
    def _series_season_counts(snapshot, show_id, include_specials):
        """Validate the complete season index without reading watched history."""
        if (not isinstance(snapshot, dict) or snapshot.get("show_id") != show_id
                or not isinstance(snapshot.get("seasons"), list)
                or len(snapshot["seasons"]) > 1000):
            raise ApiError("invalid_metadata")
        numbers, identifiers, counts = set(), set(), {}
        for season in snapshot["seasons"]:
            if not isinstance(season, dict):
                raise ApiError("invalid_metadata")
            number = season.get("number")
            ident = trakt_views._id(season)
            if (type(number) is not int or not 0 <= number <= 10000
                    or ident is None or number in numbers or ident in identifiers):
                raise ApiError("invalid_metadata")
            numbers.add(number)
            identifiers.add(ident)
            count = season.get("episode_count")
            if count is not None and (type(count) is not int or not 0 <= count <= 10000):
                raise ApiError("invalid_metadata")
            if number != 0 or include_specials:
                counts[number] = count
        return counts

    def series_view(self, show_id, now=None, episode_filter="all", include_specials=False):
        return self._series_view(show_id, now, episode_filter, include_specials)

    def _series_view(self, show_id, now=None, episode_filter="all", include_specials=False,
                     _budget=None, _pauses=None, _guard=None, _source_episodes=None):
        """Enumerate bounded season metadata under one account/revision guard.

        Regular seasons are the default; specials require an explicit opt-in for
        both metadata and watched progress. This is a metadata view, never a
        source catalogue. Responses are not truncated to fit the request budget.
        """
        show_id = metadata_id(show_id)
        if (type(include_specials) is not bool or not isinstance(episode_filter, str)
                or episode_filter not in {"all", "aired_unwatched"}):
            raise ApiError("invalid_filter")
        # Validate time before an account refresh or any authenticated read.
        now = trakt_views._now(now)
        try:
            generation, revision, read = self._series_reader(_guard)
            snapshot = read("show_seasons", show_id)
            counts = self._series_season_counts(snapshot, show_id, include_specials)
            seasons = list(counts)
            if _budget is not None:
                _budget['seasons'] += len(seasons)
                if (_budget['seasons'] > 50 or _budget['episodes'] +
                        sum(count or 0 for count in counts.values()) > 5000):
                    raise ApiError(_budget['limit_error'])
            if len(seasons) > 50 or sum(count or 0 for count in counts.values()) > 5000:
                raise ApiError("series_limit_exceeded")
            episodes = []
            for season in sorted(seasons):
                response = read("season_episodes", show_id, season)
                if (not isinstance(response, dict) or response.get("show_id") != show_id
                        or not isinstance(response.get("episodes"), list)):
                    raise ApiError("invalid_metadata")
                entries = response["episodes"]
                if counts[season] is not None and len(entries) != counts[season]:
                    # Metadata can change between requests. Do not present a
                    # truncated or inconsistent enumeration as a complete view.
                    raise ApiError("incomplete_series")
                if _budget is not None:
                    _budget['episodes'] += len(entries)
                    if _budget['episodes'] > 5000:
                        raise ApiError(_budget['limit_error'])
                if len(episodes) + len(entries) > 5000:
                    raise ApiError("series_limit_exceeded")
                if any(not isinstance(row, dict) or type(row.get("season")) is not int
                       or row["season"] != season for row in entries):
                    raise ApiError("mismatched_season")
                self._check_source_episodes(_source_episodes, show_id, entries)
                episodes.extend(entries)
            progress = read("show_progress", show_id, include_specials)
            pauses = read("paused") if _pauses is None else _pauses
            rows = trakt_views.episodes({"show_id": show_id, "episodes": episodes},
                                        progress, pauses, now, _feed=_source_episodes)
            # episodes() already returns narrative order.
            if episode_filter != 'all':
                rows = trakt_views.episode_filter(rows, episode_filter)
            self._assert_view(generation, revision)
            return rows
        except (AuthError, ApiError):
            self.clear()
            raise

    def series_seasons(self, show_id, now=None, include_specials=False):
        """Counts from enumerated episode rows, not from guessed watched totals."""
        try:
            rows = self.series_view(show_id, now=now, include_specials=include_specials)
            generation, revision = self._generation, self._revision
            result = trakt_views.season_summaries(rows)
            self._assert_view(generation, revision)
            return result
        except (AuthError, ApiError):
            self.clear()
            raise

    @staticmethod
    def _list_movies(titles, read, now, movie_filter, *, detail=False):
        pauses = read('paused') if titles else []
        watched = read('watched_movies') if titles else ()
        return trakt_views._list_movie_progress(titles, watched, pauses, now, movie_filter, detail=detail)

    def _movie_widget(self, view, read, now, movie_filter, page, target, issue):
        """Expand a private compact view using the caller's reference namespace."""
        view['items'], display = self._list_movies(view['items'], read, now, movie_filter,
                                                   detail=target is not None)
        result = self._page_result(view, page)
        visible = result['items']
        if target is None:
            # Release history before deriving up to 10,000 opaque references.
            for index, title in enumerate(visible):
                visible[index] = display(title)
            del display
            refs = issue([('movie', row['trakt_id']) for row in visible])
            for row, item_ref in zip(visible, refs, strict=True):
                row['item_ref'] = item_ref
        else:
            # A saved detail must still match exactly one eligible movie.
            refs = issue([('movie', title.trakt_id) for title in visible])
            result['guard']()
            row = display(self._matched_entry(visible, refs, target))
            row['item_ref'] = target
            result['items'], result['unsupported_count'] = [row], 0
        result['guard']()
        return result

    def movie_view(self, key, now=None, movie_filter="all"):
        """Join list metadata, complete watched IDs and pauses for one account.

        Snapshot failures propagate; absence means unwatched only after a complete
        authenticated response. These are metadata views, not playable catalogues.
        """
        if type(movie_filter) is not str or movie_filter not in trakt_views.MOVIE_FILTERS:
            raise ApiError("invalid_filter")
        try:
            # Validate an explicit clock before account work. When omitted,
            # filtering and display use the instant of the completed history join.
            if now is not None:
                now = trakt_views._now(now)
            source, generation, revision = self._list_snapshot(key)
            view = trakt_views.browse_list(source, now, only_kind='movie', compact=True)
            del source

            def read(operation):
                return self._read(operation, expected_generation=generation, expected_revision=revision)

            rows, display = self._list_movies(view['items'], read, now, movie_filter)
            del view
            for index, title in enumerate(rows):
                rows[index] = display(title)
            self._assert_view(generation, revision)
            return rows
        except (AuthError, ApiError):
            self.clear()
            raise

    def continue_view(self, now=None):
        """Dated aired pauses only; missing dates and watched state remain unverified.

        The current playback endpoint need not supply extended metadata, so this
        conservative view can be empty/incomplete. No implicit metadata requests.
        """
        try:
            generation = self._session.cache_key()
            revision = self._data_revision()
            pauses = self._read("paused", expected_generation=generation,
                                expected_revision=revision)
            rows = trakt_views.continued(pauses, now)
            self._assert_view(generation, revision)
            return rows
        except (AuthError, ApiError):
            self.clear()
            raise

    def enriched_continue_view(self, now=None, *, feed='continue', _guard=None, _locate=None,
                               _source_episodes=None):
        """Explicit bounded metadata/history enrichment of paused playback.

        At most 100 pause rows and 50 distinct candidates are accepted. Read
        history once per applicable movie account or show. Skip detail reads
        for known watched movies. Unknown episode watched state stays unknown. This
        method never converts progress percentages into resume seconds.
        """
        if type(feed) is not str or feed not in CONTINUE_KINDS:
            raise ApiError('invalid_feed')
        now = trakt_views._now(now)
        try:
            if _guard is None:
                generation, revision = self._session.cache_key(), self._data_revision()
            else:
                generation, revision = self._generation, self._revision

            def read(operation, *args):
                if _guard is not None:
                    _guard()
                return self._read(operation, *args, expected_generation=generation,
                                  expected_revision=revision)

            paused = read("paused")
            if not isinstance(paused, list):
                raise ApiError("invalid_progress")
            if len(paused) > 100:
                raise ApiError("continue_limit_exceeded")
            candidates, events = {}, {}
            if _source_episodes is None:
                _source_episodes = trakt_views._EpisodeIdentities()
            for row in paused:
                if (not isinstance(row, dict) or type(row.get("type")) is not str
                        or row["type"] not in {"movie", "episode"}):
                    raise ApiError("invalid_progress")
                kind = row["type"]
                item = row.get(kind)
                ident = trakt_views._id(item)
                if ident is None or ident >= 2 ** 63:
                    raise ApiError("invalid_progress")
                progress, when = row.get("progress"), trakt_views._stamp(row.get("paused_at"))
                if (type(progress) not in (int, float) or not 0 <= progress <= 100
                        or when is None or when > now):
                    raise ApiError("invalid_progress")
                coordinates = None
                if kind == "episode":
                    show_id = trakt_views._id(row.get("show"))
                    season, episode = item.get("season"), item.get("number")
                    if (show_id is None or show_id >= 2 ** 63
                            or type(season) is not int or not 0 <= season <= 10000
                            or type(episode) is not int or not 1 <= episode <= 10000):
                        raise ApiError("invalid_progress")
                    coordinates = (show_id, season, episode)
                    _source_episodes.identify(show_id, ident, item)
                key = (kind, ident)
                previous = candidates.get(key)
                if events.setdefault((key, when), progress) != progress:
                    raise ApiError("conflicting_progress")
                if previous is None or when > previous[1]:
                    candidates[key] = (row, when, coordinates)
            # A more recent zero/complete pause supersedes an older unfinished one.
            candidates = {key: value for key, value in candidates.items()
                          if 0 < value[0]["progress"] < 100}
            if len(candidates) > 50:
                raise ApiError("continue_limit_exceeded")
            # Check the full pause snapshot and its bounds before narrowing network reads.
            candidates = {key: value for key, value in candidates.items() if key[0] in CONTINUE_KINDS[feed]}
            if _locate is not None:
                # Details and nested series opens need only one current member.
                key = _locate(list(candidates))
                candidates = {key: candidates[key]}
            watched_movies = None
            if any(kind == "movie" for kind, _ in candidates):
                watched_movies = read("watched_movies")
                if (not isinstance(watched_movies, (list, tuple)) or any(
                        type(ident) is not int or not 1 <= ident < 2 ** 63
                        for ident in watched_movies)):
                    raise ApiError("invalid_progress")
                watched_movies = frozenset(watched_movies)
            scopes = {}
            for _, _, coordinates in candidates.values():
                if coordinates is not None:
                    show_id, season, _ = coordinates
                    scopes[show_id] = scopes.get(show_id, False) or season == 0
            watched_shows = {
                show_id: trakt_views._episode_progress(show_id, read("show_progress", show_id, specials))
                for show_id, specials in scopes.items()
            }
            result = []
            for (kind, ident), (pause, _, coordinates) in candidates.items():
                if kind == "movie":
                    if ident in watched_movies:
                        continue
                    item = read("movie_details", ident)
                    if trakt_views._id(item) != ident:
                        raise ApiError("mismatched_metadata")
                    # The full snapshot was validated above and this movie is absent.
                    rows = trakt_views.movies([item], frozenset(), [pause], now)
                else:
                    show_id, season, episode = coordinates
                    detail = read("episode_details", show_id, season, episode)
                    item = detail.get("episode") if isinstance(detail, dict) else None
                    if (not isinstance(detail, dict) or type(detail.get("show_id")) is not int
                            or detail["show_id"] != show_id
                            or not isinstance(item, dict) or trakt_views._id(item) != ident
                            or type(item.get("season")) is not int or item["season"] != season
                            or type(item.get("number")) is not int or item["number"] != episode):
                        raise ApiError("mismatched_metadata")
                    untitled = item.get("title") is None
                    if untitled:
                        item = dict(item, title="Episode S%02dE%02d" % (season, episode))
                    rows = trakt_views._episode_rows(show_id, [item], watched_shows[show_id], [pause], now)
                    rows[0]["title_unknown"] = untitled
                    # Only the winning pause can supply this display hint. An
                    # unusable name must not hide a verified episode.
                    try:
                        name = _metadata_text(pause["show"].get("title"), nullable=True)
                    except ApiError:
                        name = None
                    if name is not None:
                        rows[0]["show_title"] = name
                row = rows[0]
                if row["watched"] is not True and row["release_status"] == "aired" and row["progress"] > 0:
                    row["playable"] = False
                    result.append(row)
            result.sort(key=lambda row: row["id"])
            result.sort(key=lambda row: row["last_played"], reverse=True)
            self._assert_view(generation, revision)
            return result
        except (AuthError, ApiError):
            self.clear()
            raise

    def search_titles(self, query, kind="movie"):
        """Literal title metadata in server relevance order; never widget-sorted."""
        query, kind = search_arguments(query, kind)
        return self._metadata_view("search_titles", (query, kind), kind, wrapped=True)

    def related_movies(self, trakt_id):
        """Default related titles, without personalized ranking or playback claims."""
        return self._metadata_view("related_movies", (metadata_id(trakt_id),), "movie")

    def _metadata_view(self, operation, args, kind, wrapped=False):
        try:
            generation = self._session.cache_key()
            revision = self._data_revision()
            source = self._read(operation, *args, expected_generation=generation,
                                expected_revision=revision)
            rows = metadata_rows(source, kind, wrapped=wrapped)
            self._assert_view(generation, revision)
            return rows
        except (AuthError, ApiError):
            self.clear()
            raise
