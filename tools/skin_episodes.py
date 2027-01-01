"""Explicit regular-episode choices for a synthetic Home or Search show card."""
from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial
from types import MappingProxyType
from weakref import ref

from tools.native_next import next_identity
from tools.native_series import _identity
from tools.skin_details import CardDetails, _poll_card, _standalone_local
from tools.skin_home import HomeRows
from tools.skin_list_remote import _valid_query
from tools.skin_playlists import _identifier, _name, _scope
from tools.skin_view import _plain
from tools.skin_unified_search import SearchDetails
from tools.widget_episode_picker import _narrow, _narrow_pages, _range_label, _range_width, _replacement_page
from resources.lib import trakt_views


@dataclass(frozen=True, slots=True, repr=False)
class SeriesSnapshot:
    """A complete, unfiltered synthetic series view for one profile."""
    account: str
    generation: int
    as_of: datetime
    series: list


@dataclass(frozen=True, slots=True, repr=False)
class _EpisodeRevision:
    owner: object
    account: str
    generation: int
    show: int
    as_of: datetime
    options: tuple
    first_unwatched: tuple | None
    titles: MappingProxyType

    def next_pair(self, snapshot):
        """Veto a supplied relationship without replaying the full series scan."""
        owner = self.owner() if type(self.owner) is ref else None
        if (type(owner) is not EpisodeIndex or owner() is not self or self.first_unwatched is None
                or (snapshot.account, snapshot.generation, snapshot.as_of)
                != (self.account, self.generation, self.as_of)):
            return None
        completed, successor = snapshot.identity, snapshot.successor
        pair = dict(completed=completed, next=successor, generation=self.generation, aired=True, watched=False)
        if (type(successor) is not dict or type(successor.get('kind')) is not str
                or next_identity(completed, pair, self.generation) is None
                or completed['show_trakt_id'] != self.show
                or self.first_unwatched[:2] != (successor['season'], successor['episode'])):
            return None
        key = completed['season'], completed['episode']
        index = bisect_left(self.options, key)
        if index == len(self.options):
            return None
        previous = self.options[index]
        if previous[:2] != key or not previous[3]:
            return None
        return previous, self.first_unwatched

    def __reduce__(self):
        raise TypeError('private_series')


class EpisodeIndex:
    """One local, replace-only series source for explicit selection and saved Next.

    Publish a complete synthetic snapshot on refresh. Never use this with
    in-place updates. The index owns detached options, not the input list.
    Failed refreshes withdraw the published revision, including during a
    card or cancellation callback. Use the ordinary reader for mutable data.
    """

    def __init__(self, account, generation, show):
        if not _scope(account, generation) or not _identifier(show):
            raise ValueError('invalid_series_scope')
        self._scope = account, generation, show
        self._latest = self._revision = None

    def __reduce__(self):
        raise TypeError('private_series')

    def __call__(self):
        return self._revision

    def withdraw(self):
        self._revision = None

    def publish(self, view):
        self.withdraw()
        account, generation, show = self._scope
        if (type(view) is not SeriesSnapshot or not _scope(view.account, view.generation)
                or (view.account, view.generation) != (account, generation)
                or type(view.as_of) is not datetime or view.as_of.tzinfo is not timezone.utc
                or type(view.series) is not list
                or self._latest is not None and view.as_of < self._latest):
            return False
        try:
            titles = {}
            options = tuple(sorted(_episodes(view, show, titles)))
        except Exception:
            return False
        if not options:
            return False
        self._latest = view.as_of
        # Options are validated, aired regular episodes in story order.
        # Seasons beyond the selectable range can only follow a valid pair.
        first = next((item for item in options if not item[3]), None)
        self._revision = _EpisodeRevision(ref(self), account, generation, show, view.as_of, options, first,
                                          MappingProxyType(titles))
        return True


def _valid_airing(item, as_of):
    """A series observation cannot grant playback or report a future pause."""
    release, pause = item.get('release_at'), item.get('last_played')
    return (item.get('playable', False) is False
            and type(release) is datetime and release.tzinfo is timezone.utc
            and item.get('release_status') == ('aired' if release <= as_of else 'upcoming')
            and (pause is None or type(pause) is datetime and pause.tzinfo is timezone.utc and pause <= as_of))


def _read_series(rows, details, read, *, resolved):
    """Read once and ensure the card and account still own the snapshot."""
    if resolved:
        kind, _, _ = _poll_card(rows, details)
    else:
        # Check the complete page once before trusting a standalone selection.
        # Session and preview origins retain their own per-read checks.
        kind, _, _ = details.card(rows)
        if (_standalone_local(details)
                and (type(details._remaining) is not int or not details._retained(rows))):
            return None
    if kind != 'show':
        return None
    view = read()
    if (type(view) not in (SeriesSnapshot, _EpisodeRevision) or type(view.as_of) is not datetime
            or view.as_of.tzinfo is not timezone.utc
            or type(view) is SeriesSnapshot and type(view.series) is not list
            or not rows._read(lambda source: source.belongs_to(view.account, view.generation))):
        return None
    # Reading series or probing the profile may withdraw the original card.
    _poll_card(rows, details)
    return view


def _option(item):
    return item['season'], item['episode'], item['trakt_id'], item['watched'], item['release_at']


def _episodes(view, show, titles=None, *, episode_key=None):
    """Validate the whole series before projecting all options or one coordinate."""
    if type(view) is _EpisodeRevision:
        owner = view.owner()
        if owner is None or owner() is not view or view.show != show:
            return ()
        if episode_key is None:
            return view.options
        index = bisect_left(view.options, episode_key)
        if index < len(view.options) and view.options[index][:2] == episode_key:
            return (view.options[index],)
        return ()
    if view is None or len(view.series) > 5000:
        return ()
    for item in view.series:
        if (type(item) is not dict or type(item.get('kind')) is not str
                or not _identifier(item.get('show_id')) or item['show_id'] != show
                or not _identifier(item.get('trakt_id'))
                or ('show_trakt_id' in item and (
                    not _identifier(item['show_trakt_id']) or item['show_trakt_id'] != show))
                or ('id' in item and (type(item['id']) is not str
                                      or item['id'] != f"trakt:episode:{item['trakt_id']}"))
                or type(item.get('watched')) is not bool or type(item.get('release_status')) is not str
                or not _valid_airing(item, view.as_of)
                or item.get('aired_unwatched') is not (item['release_status'] == 'aired' and not item['watched'])):
            return ()
    # Reuse the series validator for duplicate IDs, ambiguous numbering and
    # invalid progress, then filter by the playback model's season range.
    def selectable(regular):
        for item in regular:
            # Even an exact choice requires complete validation above. Only
            # the selected row needs a label or an option tuple afterwards.
            if episode_key is not None and (item['season'] != episode_key[0] or item['episode'] != episode_key[1]):
                continue
            if item['release_status'] == 'aired' and item['season'] <= 999:
                if (titles is not None and item.get('title_unknown', False) is False
                        and _name(item.get('title'))):
                    titles[item['trakt_id']] = item['title']
                yield _option(item)

    return selectable(trakt_views._regular_progress(view.series))


class EpisodeChoice:
    """Recheck a selected episode, never infer a successor or grant playback."""

    __slots__ = ('_checking', '_details', '_episode', '_read', '_verify', '_menu_title')

    def __init__(self):
        raise TypeError('use_choose_episode')

    def __reduce__(self):
        raise TypeError('noncopyable_episode_choice')

    def _title_label(self):
        """Project only after the current redraw has verified this exact choice."""
        return _plain(self._menu_title) if self._read is not None and self._menu_title is not None else ''

    def identity(self, rows, details, *, final_check=None):
        """Return detached playback metadata only while the exact choice remains valid."""
        result = self._checked_identity(rows, details, final_check=final_check)
        return result[0] if result is not None else None

    def _checked_identity(self, rows, details, *, final_check):
        """Also expose the retained snapshot check for a late local veto."""
        if (type(rows) is not HomeRows or details is not self._details
                or self._checking or self._read is None):
            return None
        self._checking = True
        try:
            read, chosen = self._read, self._episode
            check = self._verify(rows, details, read, chosen)
            if check is not None and (final_check is None or final_check() is True and check()):
                season, episode = chosen[:2]
                identity = _identity(dict(show_id=details._title_id, season=season, episode=episode))

                def retained(revision=None):
                    return (not self._checking and self._details is details and self._read is read
                            and self._episode is chosen and (check() if revision is None else check(revision)))

                return identity, retained
        except Exception:  # Omit private fixture errors.
            self._read = None
            return None
        finally:
            self._checking = False
        self._read = None
        return None


def _bind_episode(rows, details, read, episode, verify, *, menu_title=None):
    """Keep the original selection rule active through source dispatch."""
    choice = object.__new__(EpisodeChoice)
    choice._details, choice._episode = details, episode
    choice._menu_title = menu_title
    choice._read, choice._checking, choice._verify = read, False, verify
    return choice if choice.identity(rows, details) is not None else None


def _still_listed(rows, details, read, episode, *, title=None):
    view = _read_series(rows, details, read, resolved=True)

    def retained():
        # A late card or cancellation check can change the retained series.
        # Recheck it locally without invoking the reader again.
        titles = {} if title is not None else None
        options = _episodes(view, details._title_id, titles, episode_key=episode[:2])
        if type(view) is _EpisodeRevision:
            titles = view.titles
        return (episode in options
                and (title is None or titles.get(episode[2]) == title))

    return retained if retained() else None


def _story_options(view, details, season, *, needle, episode_key, show_titles):
    titles = {} if needle is not None or show_titles else None
    options = _episodes(view, details._title_id, titles, episode_key=episode_key)
    if type(view) is _EpisodeRevision:
        # A published revision is already sorted. Retain only the chosen
        # season when comparing its scope after a further range choice.
        titles = view.titles if titles is not None else None
        if season is not None:
            options = _season_slice(options, season)
    elif episode_key is None:
        options = tuple(sorted(item for item in options if season is None or item[0] == season))
    if episode_key is not None:
        return tuple(options), titles
    if needle is None:
        return options, titles
    # Keep the title for menu freshness only. It never becomes an identity.
    return tuple(item + (titles[item[2]],) for item in options
                 if needle in titles.get(item[2], '').casefold()), titles


def _season_slice(options, season):
    return options[bisect_left(options, (season,)):bisect_left(options, (season + 1,))]


def _season_options(story, picker, options, ranges):
    """Return the fixed choice and only the explicitly displayed compact seasons."""
    seasons = tuple(dict.fromkeys(item[0] for item in options))
    if len(seasons) == 1:
        return options, ()
    if ranges is not None:
        seasons = _narrow(seasons, ranges, 10, _season_label,
                          lambda: story() == options)
        if not seasons:
            return (), ()
        if len(seasons) == 1:
            # The range was labelled with that exact season and just
            # rechecked. Skip a duplicate menu, never the episode choice.
            return _season_slice(options, seasons[0]), ()
    index = picker(tuple(f'Season {number}' for number in seasons))
    if type(index) is not int or not 0 <= index < len(seasons):
        return (), ()
    season = seasons[index]
    selected = _season_slice(options, season)
    if selected != story(season):
        return (), ()
    return selected, seasons if ranges is not None else ()


def _replacement_season(answer, seasons, current):
    if (type(answer) is tuple and len(answer) == 2 and type(answer[0]) is str and answer[0] == 'season'
            and type(answer[1]) is int and 0 <= answer[1] < len(seasons) and seasons[answer[1]] != current):
        return seasons[answer[1]]
    return None


def _season_label(first, last):
    return f'Season {first}' if first == last else f'Seasons {first}–{last}'


def _ordered_reader(read):
    """Reject a rollback between dialogs or during subsequent source selection."""
    latest = None

    def current():
        nonlocal latest
        view = read()
        if type(view) not in (SeriesSnapshot, _EpisodeRevision) or latest is not None and view.as_of < latest:
            return None
        latest = view.as_of
        return view

    return current


def choose_episode(rows, details, read, picker, *, season_picker=None, range_picker=None, compact=False,
                   title_query=None, episode_key=None, show_titles=False):
    """Present known aired episodes in story order. Back or stale data returns None.

    Unlike a Next offer, an explicit choice can revisit watched episodes.
    Supply season_picker to narrow multiple aired seasons before choosing
    an episode. The optional range_picker narrows the resulting list to
    at most 25 entries. With compact=True, supply range_picker to keep
    season and episode menus to ten rows. Choosing a range never chooses
    the final episode, even when only one remains. In compact mode the
    nested range or first episode page accepts one ('range', index)
    correction from the preceding range menu. Alternatively, the first
    episode page can use that correction for ('season', index) for another
    entry in the last explicit season menu. Confirm the episode separately.
    An explicit title_query narrows known aired names before any menus.
    Alternatively supply episode_key=(season, episode) for a single confirmation.
    With range_picker or episode_key, show_titles adds available names only
    to the final menu. Missing names never hide an aired episode.
    A miss never falls back to an unfiltered choice.
    Read and picker are synchronous offline fixture callbacks only.
    """
    if (type(rows) is not HomeRows or type(details) not in (CardDetails, SearchDetails)
            or not callable(read) or not callable(picker)
            or title_query is not None and not _valid_query(title_query)
            or episode_key is not None and (title_query is not None or type(episode_key) is not tuple
                                            or len(episode_key) != 2 or not all(map(_identifier, episode_key))
                                            or episode_key[0] > 999 or episode_key[1] > 10000)
            or type(compact) is not bool or type(show_titles) is not bool
            or (compact or show_titles) and range_picker is None and episode_key is None
            or season_picker is not None and not callable(season_picker)
            or range_picker is not None and not callable(range_picker)
            or not rows._dialog_lock.acquire(blocking=False)):
        return None
    try:
        needle = title_query.strip().casefold() if title_query is not None else None
        if episode_key is not None or season_picker is not None or range_picker is not None or needle is not None:
            read = _ordered_reader(read)
        titles = None
        previous = None
        resolved = False

        def story(season=None):
            # The last validated scope supplies the final labels, without
            # fetching another snapshot or decorating entire indexed seasons.
            nonlocal titles, previous, resolved
            view = _read_series(rows, details, read, resolved=resolved)
            resolved = view is not None
            # Recheck the card, account and publisher on every dialog. Only a
            # still-current immutable publication can reuse a matching scope.
            if previous is not None and previous[0] is view and _episodes(view, details._title_id):
                _, scope, matches = previous
                if scope == season:
                    return matches
                if scope is None and season is not None:
                    return _season_slice(matches, season)
            items, titles = _story_options(view, details, season, needle=needle,
                                           episode_key=episode_key, show_titles=show_titles)
            previous = (view, season, items) if type(view) is _EpisodeRevision and needle is not None else None
            return items

        def pages(scope, *, correct_parent=False):
            if not scope or range_picker is None or episode_key is not None:
                return scope, (), None
            season = scope[0][0] if season_picker is not None else None
            return _narrow_pages(scope, range_picker, 10 if compact else 25,
                                 _range_label, lambda: story(season) == scope, correct_parent=correct_parent)

        scope = story()
        if episode_key is not None and len(scope) != 1:
            return None
        seasons = original = ()
        if scope and season_picker is not None and episode_key is None:
            selected, seasons = _season_options(story, season_picker, scope, range_picker if compact else None)
            if seasons:
                original = scope
            scope = selected
        options, siblings, page = pages(scope, correct_parent=compact)
        if not options:
            return None

        if compact and len(scope) > 10 and not siblings:
            # A nested range correction already spent the one allowed change.
            seasons = ()

        def label(item):
            number = f"S{item[0]}E{item[1]} · {'Watched' if item[3] else 'Unwatched'}"
            title = titles.get(item[2]) if titles is not None else None
            return f"{number} · {_plain(title)}" if title is not None else number

        index = picker(tuple(map(label, options)))
        replacement = _replacement_page(index, siblings, page, _range_width(len(siblings), 10)) if compact else ()
        target = _replacement_season(index, seasons, options[0][0])
        if replacement or target is not None:
            # Recheck all range boundaries and the raw names already shown.
            # A refreshed snapshot can replace the title map in story().
            def names():
                return tuple(titles.get(item[2]) for item in options) if titles is not None else ()

            shown = names()
            if target is not None:
                if story() != original or names() != shown:
                    return None
                options, _, _ = pages(_season_slice(original, target))
                if not options:
                    return None
            else:
                season = scope[0][0] if season_picker is not None else None
                if story(season) != scope or names() != shown:
                    return None
                # A short tail can have full-sized siblings. Keep checking
                # the original boundaries while narrowing the corrected group.
                options = _narrow(replacement, range_picker, 10, _range_label, lambda: story(season) == scope)
                if not options:
                    return None
            index = picker(tuple(map(label, options)))
        if type(index) is not int or not 0 <= index < len(options):
            return None
        chosen = options[index]
        title = titles.get(chosen[2]) if titles is not None else None
        verify = _still_listed if title is None else partial(_still_listed, title=title)
        return _bind_episode(rows, details, read, chosen[:5], verify, menu_title=title if show_titles else None)
    except Exception:  # Omit private fixture errors.
        return None
    finally:
        rows._dialog_lock.release()
