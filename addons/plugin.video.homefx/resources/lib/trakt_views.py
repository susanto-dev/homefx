"""Join separate metadata, watched and paused snapshots without playable claims.

All inputs are fabricated in tests. Metadata wrappers bind an episode collection
and watched-progress snapshot to the requested show ID. Missing watched evidence
stays unknown; it is never silently treated as unwatched.
"""
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
import math

from .trakt_client import (ApiError, _metadata_stamp, _metadata_text, _validate_title,
                           episode_arguments, metadata_id, metadata_rows)

UTC = timezone.utc
MIN_TIME = datetime.min.replace(tzinfo=UTC)


def _id(row):
    ids = row.get("ids") if isinstance(row, dict) else None
    value = ids.get("trakt") if isinstance(ids, dict) else None
    return value if type(value) is int and value > 0 else None


def _stamp(value, date_only=False):
    if not isinstance(value, str):
        return None
    try:
        if date_only and len(value) == 10:
            return datetime.combine(_metadata_stamp(value, date_only=True), time(), UTC)
        return _metadata_stamp(value)
    except ApiError:
        return None


def _now(value):
    value = datetime.now(UTC) if value is None else value
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ApiError("invalid_clock")
    return value.astimezone(UTC)


def _pause_event(row, key, now, events):
    progress, when = row.get("progress"), _stamp(row.get("paused_at"))
    if (type(progress) not in (int, float) or not 0 <= progress <= 100 or
            not math.isfinite(progress) or when is None or when > now):
        return None
    if events.setdefault((key, when), progress) != progress:
        raise ApiError("conflicting_progress")
    return progress, when


class _EpisodeIdentities:
    """Check both directions of episode identity within one read."""

    def __init__(self):
        self.parents, self.positions, self.episode_at = {}, {}, {}

    @staticmethod
    def _coordinate(previous, supplied):
        if type(supplied) is not int:
            return previous
        if previous is not None and previous != supplied:
            raise ApiError("mismatched_show")
        return supplied

    def identify(self, show_id, ident, item):
        if self.parents.setdefault(ident, show_id) != show_id:
            raise ApiError("mismatched_show")
        # An ID-only event must not erase an earlier coordinate. Check each
        # supplied number separately, even when the other one is absent.
        season, number = self.positions.get(ident, (None, None))
        season = self._coordinate(season, item.get("season"))
        number = self._coordinate(number, item.get("number"))
        if season is not None or number is not None:
            self.positions[ident] = season, number
        if season is not None and number is not None:
            if self.episode_at.setdefault((show_id, season, number), ident) != ident:
                raise ApiError("mismatched_show")

    def check(self, show_id, ident, key):
        season, number = self.positions.get(ident, (None, None))
        if (self.parents.get(ident, show_id) != show_id
                or (season is not None and season != key[0])
                or (number is not None and number != key[1])
                or self.episode_at.get((show_id, *key), ident) != ident):
            raise ApiError("mismatched_show")


class _FeedEpisodes(_EpisodeIdentities):
    """Evidence carried from a source feed into a nested season read."""
    continue_id = None

    def check_continue(self, show_id, watched, pauses, by_number):
        # Season loading can outlast the original history cache. A second
        # snapshot must still support the pause, even in another season.
        ident = self.continue_id
        if ident is None:
            return
        key = self.positions[ident]
        source = by_number.get(key)
        if (not pauses.match(show_id, ident, key) or watched.get(key) is True
                or (source is not None and source["release_status"] != "aired")):
            raise ApiError("unavailable_selection")


class _EpisodePauses(_EpisodeIdentities):
    """Keep supplied episode coordinates even when a newer event lacks them."""

    def __init__(self):
        super().__init__()
        self.latest = {}

    def match(self, show_id, ident, key):
        self.check(show_id, ident, key)
        return self.latest.get(ident)


def _pause_map(rows, kind, now, *, show_id=None, episode_index=None):
    """Resolve dated progress before deciding which titles are resumable."""
    result, events = {}, {}
    for row in rows:
        if not isinstance(row, dict) or row.get("type") != kind:
            continue
        if kind == "episode" and _id(row.get("show")) != show_id:
            continue
        ident = _id(row.get(kind))
        if ident is None:
            continue
        event = _pause_event(row, ident, now, events)
        if event is None:
            continue
        if episode_index is not None:
            episode_index.identify(show_id, ident, row[kind])
        if ident not in result or event[1] > result[ident][1]:
            result[ident] = event
    # A newer reset or completion clears the pause, never the watch history.
    return {ident: value for ident, value in result.items() if 0 < value[0] < 100}


def _row(item, kind, watched, pause, now):
    ident = _id(item)
    if not isinstance(item, dict) or ident is None or not isinstance(item.get("title"), str):
        raise ApiError("invalid_metadata")
    release = _stamp(item.get("first_aired" if kind == "episode" else "released"),
                     date_only=kind == "movie")
    row = {"id": "trakt:" + kind + ":" + str(ident), "trakt_id": ident,
           "kind": kind, "title": item["title"], "release_at": release}
    return _with_progress(row, watched, pause, now)


def _progress_status(release, now):
    return "unknown_date" if release is None else "upcoming" if release > now else "aired"


def _with_progress(row, watched, pause, now):
    """Add progress to a private row, with the release status at the time of the join."""
    release = row["release_at"]
    progress, last_played = pause or (0, None)
    if watched is True:
        progress, last_played = 0, None
    status = _progress_status(release, now)
    row.update(release_status=status, watched=watched, progress=progress, last_played=last_played,
               aired_unwatched=status == "aired" and watched is False)
    return row


def _list_description(media):
    """Optional display data must not make an otherwise valid title unavailable.

    Only list responses already requesting extended=full supply these fields.
    Scores retain their Trakt identity and require a positive vote count.
    """
    result = {}
    tmdb_id = media.get("ids", {}).get("tmdb")
    if type(tmdb_id) is int and 1 <= tmdb_id < 2**63:
        result["tmdb_id"] = tmdb_id
    overview = media.get("overview")
    if type(overview) is str and len(overview) <= 4096 and overview.strip():
        result["overview"] = overview
    rating, votes = media.get("rating"), media.get("votes")
    if (type(rating) in (int, float) and 0 <= rating <= 10 and math.isfinite(rating)
            and type(votes) is int and 0 < votes <= 2147483647):
        result.update(trakt_rating=float(rating), trakt_votes=votes)
    return result


def _supported_titles(items):
    if not isinstance(items, list) or len(items) > 10000:
        raise ApiError("invalid_metadata")
    for item in items:
        if not isinstance(item, dict):
            raise ApiError("invalid_metadata")
        kind = item.get("type")
        if not isinstance(kind, str) or kind not in {"movie", "show", "season", "episode", "person"}:
            raise ApiError("invalid_metadata")
        if kind in {"season", "episode", "person"}:
            if _id(item.get(kind)) is None:
                raise ApiError("invalid_metadata")
            continue
        yield item


def list_members(items):
    """Validate the entire list and retain supported entries in source order."""
    seen, members = {"movie": set(), "show": set()}, []
    for item in _supported_titles(items):
        kind = item["type"]
        _validate_title(item.get(kind), kind, seen[kind], project=False)
        members.append(item)
    return members


@dataclass(slots=True, repr=False)
class _ListTitle:
    """All variable display fields participate in cross-list conflict checks."""
    kind: str
    trakt_id: int
    title: str
    year: int | None
    release_at: datetime | None
    release_status: str
    description: dict | None

    def display(self):
        row = {"kind": self.kind, "trakt_id": self.trakt_id, "title": self.title, "year": self.year,
               "watched": None, "release_status": self.release_status, "playable": False,
               "id": "trakt:" + self.kind + ":" + str(self.trakt_id), "release_at": self.release_at}
        if self.description:
            row.update(self.description)
        return row


def browse_list(items, now=None, *, only_kind=None, window=None, compact=False):
    """Normalize movie/show entries in list order without inventing watch state.

    Season, episode and person entries are explicitly counted as unsupported in
    this browser. Unknown types and malformed supported rows fail the whole read.
    only_kind and window limit display work, never validation or duplicate detection.
    Catalogues and combined movie feeds can retain compact records until
    they know which rows to display.
    """
    now = _now(now)
    if only_kind not in (None, "movie", "show"):
        raise ApiError("invalid_filter")
    rows, seen = [], {"movie": set(), "show": set()}
    total = 0
    for item in _supported_titles(items):
        kind = item["type"]
        media = item.get(kind)
        project = only_kind is None or kind == only_kind
        if window is not None and project:
            # Unsupported entries do not consume a position on a title page.
            project = total in window
            total += 1
        _validate_title(media, kind, seen[kind], project=False)
        if not project:
            continue
        release = _stamp(media.get("released" if kind == "movie" else "first_aired"),
                         date_only=kind == "movie")
        status = "unknown" if release is None else "upcoming" if release > now else "aired"
        title = _ListTitle(kind, media["ids"]["trakt"], media["title"], media.get("year"),
                           release, status, _list_description(media) or None)
        rows.append(title if compact else title.display())
    result = {"items": rows, "unsupported_count": len(items) - len(seen["movie"]) - len(seen["show"])}
    if window is not None:
        result["total_items"] = total
    return result


def episodes(metadata, watched_snapshot, paused=(), now=None, *, _feed=None, _summaries=False):
    """Return season/episode order; watched progress uses show+season+number.

    Pauses join by episode Trakt ID and parent show ID. Supplied coordinates
    must agree with the metadata. Watched progress overrides stale pauses.
    Season folders can count the same validated rows without retaining them.
"""
    now = _now(now)
    if not isinstance(metadata, dict) or not isinstance(watched_snapshot, dict):
        raise ApiError("invalid_metadata")
    show_id = metadata.get("show_id")
    watched = _episode_progress(show_id, watched_snapshot)
    return _episode_rows(show_id, metadata.get("episodes"), watched, paused, now,
                         _feed=_feed, _summaries=_summaries)


def _episode_progress(show_id, watched_snapshot):
    """Validate and index one show's progress once across all its pause candidates."""
    if not isinstance(watched_snapshot, dict):
        raise ApiError("invalid_metadata")
    if (type(show_id) is not int or show_id <= 0 or type(watched_snapshot.get("show_id")) is not int
            or watched_snapshot["show_id"] != show_id):
        raise ApiError("mismatched_show")
    snapshot = watched_snapshot.get("progress")
    if not isinstance(snapshot, dict):
        raise ApiError("invalid_metadata")
    seasons = snapshot.get("seasons")
    if not isinstance(seasons, list):
        raise ApiError("invalid_progress")
    watched = {}
    for season in seasons:
        if not isinstance(season, dict) or type(season.get("number")) is not int:
            raise ApiError("invalid_progress")
        entries = season.get("episodes")
        if not isinstance(entries, list):
            raise ApiError("invalid_progress")
        for entry in entries:
            if (not isinstance(entry, dict) or type(entry.get("number")) is not int or
                    type(entry.get("completed")) is not bool):
                raise ApiError("invalid_progress")
            key = (season["number"], entry["number"])
            if key in watched:
                raise ApiError("invalid_progress")
            watched[key] = entry["completed"]
    return watched


def _episode_rows(show_id, source, watched, paused, now, *, _feed=None, _summaries=False):
    if not isinstance(source, list) or (_summaries and (_feed is not None or len(source) > 5000)):
        raise ApiError("invalid_metadata")
    if isinstance(paused, _EpisodePauses):
        pauses = paused
    elif _feed is not None and _feed.continue_id is not None:
        # A refreshed Continue snapshot still has account-wide limits and
        # identity checks. Filtering to this show first can hide a moved ID.
        pauses = _EpisodePauses()
        candidates = continue_candidates(paused, now, pauses)
        pauses.latest = {ident: (row["progress"], when)
                         for (kind, ident), (row, when, _) in candidates.items() if kind == "episode"}
    else:
        pauses = _EpisodePauses()
        pauses.latest = _pause_map(paused, "episode", now, show_id=show_id, episode_index=pauses)
    # Reuse the validated season/episode keys for ordering. At the 5,000-row
    # series limit these dictionaries also use less space than two sparse sets.
    identifiers, by_number = {}, {}
    summaries = {} if _summaries else None
    for item in source:
        if (not isinstance(item, dict) or type(item.get("season")) is not int or
                type(item.get("number")) is not int or not 0 <= item["season"] <= 10000 or not 1 <= item["number"] <= 10000):
            raise ApiError("invalid_metadata")
        key, ident = (item["season"], item["number"]), _id(item)
        if ident in identifiers or key in by_number:
            raise ApiError("duplicate_metadata")
        identifiers[ident] = None
        # Season responses may explicitly lack a name. The UI supplies the
        # episode coordinates. Keep missing fields invalid and cached rows intact.
        untitled = "title" in item and item["title"] is None
        if untitled:
            item = dict(item, title="Title unavailable")
        row = _row(item, "episode", watched.get(key), pauses.match(show_id, ident, key), now)
        if summaries is not None:
            # Keep both uniqueness checks through the final episode. The
            # validated watched and release fields are all the counts need.
            by_number[key] = None
            _count_season(summaries, key[0], row)
            continue
        if untitled:
            row["title_unknown"] = True
        row.update(show_id=show_id, season=key[0], episode=key[1])
        by_number[key] = row
    if summaries is not None:
        return [summaries[number] for number in sorted(summaries)]
    if _feed is not None:
        _feed.check_continue(show_id, watched, pauses, by_number)
    return [by_number[key] for key in sorted(by_number)]


def episode_filter(rows, selection="all"):
    """Narrative browsing or unfinished-first aired/unwatched widget ordering."""
    if not isinstance(selection, str) or selection not in {"all", "aired_unwatched"}:
        raise ApiError("invalid_filter")
    if selection == "all":
        return sorted(rows, key=lambda row: (row["season"], row["episode"]))
    return widget_order([row for row in rows if row["aired_unwatched"]])


def _series_rows(rows):
    """Validate the identity boundary of normalized rows for one series."""
    if not isinstance(rows, list) or len(rows) > 5000:
        raise ApiError("invalid_metadata")
    show_id, identifiers, numbers = None, {}, {}
    for row in rows:
        if (not isinstance(row, dict) or row.get("kind") != "episode"
                or type(row.get("show_id")) is not int or row["show_id"] <= 0
                or type(row.get("trakt_id")) is not int or row["trakt_id"] <= 0
                or type(row.get("season")) is not int or not 0 <= row["season"] <= 10000
                or type(row.get("episode")) is not int or not 1 <= row["episode"] <= 10000
                or not (row.get("watched") is None or type(row["watched"]) is bool)
                or not isinstance(row.get("release_status"), str)
                or row["release_status"] not in {"aired", "upcoming", "unknown_date"}):
            raise ApiError("invalid_metadata")
        if show_id is not None and row["show_id"] != show_id:
            raise ApiError("mismatched_show")
        show_id = row["show_id"]
        number = (row["season"], row["episode"])
        if row["trakt_id"] in identifiers or number in numbers:
            raise ApiError("duplicate_metadata")
        identifiers[row["trakt_id"]] = None
        numbers[number] = None
    return rows


def show_progress(rows, selection):
    """Separate pause, narrative-next and future metadata for one regular show.

    Upcoming preserves unknown watched state instead of claiming unwatched. A
    date or pause is metadata, never evidence of a playable source.
    """
    if type(selection) is not str or selection not in {"continue", "next", "upcoming"}:
        raise ApiError("invalid_filter")
    regular = _regular_progress(rows)
    if selection == "upcoming":
        return sorted(_upcoming(regular), key=_air_order)
    unwatched = _aired_unwatched(regular)
    if selection == "next":
        return [min(unwatched, key=_story_order)] if unwatched else []
    unfinished = sorted(_paused(unwatched), key=_story_order)
    return sorted(unfinished, key=lambda row: row["last_played"], reverse=True)


def _regular_progress(rows):
    """Validate the entire series before excluding specials from progress."""
    regular = []
    for row in _series_rows(rows):
        release, paused = row.get("release_at"), row.get("last_played")
        progress = row.get("progress")
        if (row["release_status"] != "unknown_date" and
                (not isinstance(release, datetime) or release.tzinfo is None)):
            raise ApiError("invalid_metadata")
        if (type(progress) not in (int, float) or not math.isfinite(progress)
                or not 0 <= progress <= 100 or
                (paused is not None and (not isinstance(paused, datetime) or paused.tzinfo is None))):
            raise ApiError("invalid_progress")
        if row["season"] > 0:
            regular.append(row)
    return regular


def _story_order(row):
    return row["season"], row["episode"]


def _air_order(row):
    return row["release_at"], row["season"], row["episode"]


def _upcoming(regular):
    return [row for row in regular if row["release_status"] == "upcoming" and row["watched"] is not True]


def _aired_unwatched(regular):
    return [row for row in regular if row["release_status"] == "aired" and row["watched"] is False]


def _paused(unwatched):
    return [row for row in unwatched if 0 < row["progress"] < 100 and row["last_played"] is not None]


def episode_window(rows, feed, now):
    """Use elapsed UTC time for rolling windows, and a calendar date for today."""
    regular = [row for row in _series_rows(rows) if row['season'] > 0]
    if feed in ('selected_recent_7', 'selected_recent_30'):
        span = timedelta(days=7 if feed == 'selected_recent_7' else 30)
        return [row for row in regular if row['aired_unwatched'] and now - row['release_at'] < span]
    future = [row for row in regular if row['release_status'] == 'upcoming' and row['watched'] is not True]
    if feed == 'selected_upcoming_7':
        return [row for row in future if row['release_at'] - now <= timedelta(days=7)]
    if feed == 'selected_today':
        aired = [row for row in regular if row['aired_unwatched']]
        return [row for row in aired + future if row['release_at'].date() == now.date()]
    raise ApiError('invalid_feed')


def continue_candidates(paused, now, episodes=None):
    """Validate a complete Continue snapshot before narrowing to a feed or episode."""
    if not isinstance(paused, list):
        raise ApiError("invalid_progress")
    if len(paused) > 100:
        raise ApiError("continue_limit_exceeded")
    candidates, events = {}, {}
    if episodes is None:
        episodes = _EpisodeIdentities()
    for row in paused:
        if (not isinstance(row, dict) or type(row.get("type")) is not str
                or row["type"] not in {"movie", "episode"}):
            raise ApiError("invalid_progress")
        kind = row["type"]
        item = row.get(kind)
        ident = _id(item)
        if ident is None or ident >= 2 ** 63:
            raise ApiError("invalid_progress")
        progress, when = row.get("progress"), _stamp(row.get("paused_at"))
        if (type(progress) not in (int, float) or not 0 <= progress <= 100
                or when is None or when > now):
            raise ApiError("invalid_progress")
        coordinates = None
        if kind == "episode":
            show_id = _id(row.get("show"))
            season, episode = item.get("season"), item.get("number")
            if (show_id is None or show_id >= 2 ** 63
                    or type(season) is not int or not 0 <= season <= 10000
                    or type(episode) is not int or not 1 <= episode <= 10000):
                raise ApiError("invalid_progress")
            coordinates = (show_id, season, episode)
            episodes.identify(show_id, ident, item)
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
    return candidates


def selected_pauses(pauses, now):
    """Resolve dated events before the episode join. Undated partials cannot rank."""
    latest, partial, events = {}, set(), {}
    index = _EpisodePauses()
    for row in pauses:
        if not isinstance(row, dict) or row.get('type') not in ('episode', 'movie'):
            raise ApiError('invalid_progress')
        if row['type'] == 'movie':
            continue
        key = _id(row.get('show')), _id(row.get('episode'))
        progress = row.get('progress')
        if (None in key or type(progress) not in (int, float)
                or not 0 <= progress <= 100 or not math.isfinite(progress)):
            raise ApiError('invalid_progress')
        # Check identity before a completed or undated event drops out.
        index.identify(*key, row['episode'])
        if row.get('paused_at') is None:
            if 0 < progress < 100:
                partial.add(key)
            continue
        when = _stamp(row['paused_at'])
        if when is None or when > now:
            raise ApiError('invalid_progress')
        if events.setdefault((key, when), progress) != progress:
            raise ApiError('conflicting_progress')
        previous = latest.get(key)
        if previous is None or when > previous[1]:
            latest[key] = progress, when
    # Episode IDs are globally unique and their parent was verified above.
    index.latest = {ident: event for (_, ident), event in latest.items() if 0 < event[0] < 100}
    return index, partial


def show_dashboard(rows, partial_ids=()):
    """Summarize regular episodes without inferring missing watch evidence."""
    regular = _regular_progress(rows)
    unwatched = _aired_unwatched(regular)
    paused = _paused(unwatched)
    upcoming = _upcoming(regular)
    # The tile needs only the first item in each view. For equally recent
    # pauses, prefer the earliest season and episode in story order.
    latest = max(paused, key=lambda row: (row['last_played'], -row['season'], -row['episode']), default=None)
    first = min(upcoming, key=_air_order, default=None)
    candidate = min(unwatched, key=_story_order, default=None)
    next_code = f"S{candidate['season']:02d}E{candidate['episode']:02d}" if candidate else ''
    aired = [row for row in regular if row['release_status'] == 'aired']
    watched = sum(row['watched'] is True for row in aired)
    remaining = len(unwatched)
    partial = any(0 < row['progress'] < 100 or (row['show_id'], row['trakt_id']) in partial_ids
                  for row in aired)
    if remaining and (watched or partial):
        state = 'started'
    elif remaining and remaining == len(aired):
        state = 'new'
    elif aired and watched == len(aired):
        state = 'current'
    else:
        state = 'unknown'
    def highlight(episode, *fields):
        if episode:
            return {key: episode[key] for key in ('season', 'episode', *fields)}
        return None
    return dict(aired_count=len(aired), watched_count=watched, remaining_count=remaining,
                paused_count=len(paused), upcoming_count=len(upcoming), next_code=next_code, progress_state=state,
                first_upcoming=highlight(first, 'release_at'), latest_pause=highlight(latest, 'last_played', 'progress'))


def dashboard_matches(summary, feed):
    if feed == 'dashboard_upcoming':
        return summary['upcoming_count'] > 0
    if feed == 'dashboard_paused':
        return summary['paused_count'] > 0
    if feed == 'dashboard_unknown_watch':
        return summary['aired_count'] > summary['watched_count'] + summary['remaining_count']
    if feed == 'dashboard_no_aired':
        return summary['aired_count'] == 0
    return feed == 'dashboard_all' or feed == 'dashboard_' + summary['progress_state']


def _count_season(seasons, number, row):
    if number not in seasons:
        seasons[number] = dict(season=number, total=0, watched=0, unwatched=0,
                               unknown_watched=0, aired_unwatched=0, upcoming=0, unknown_date=0)
    summary = seasons[number]
    summary["total"] += 1
    state = row["watched"]
    summary["watched" if state is True else "unwatched" if state is False else "unknown_watched"] += 1
    status = row["release_status"]
    if status in {"upcoming", "unknown_date"}:
        summary[status] += 1
    elif state is False:
        summary["aired_unwatched"] += 1


def season_summaries(rows):
    """Count actual normalized rows, preserving unknown watched/date evidence."""
    seasons = {}
    for row in _series_rows(rows):
        _count_season(seasons, row["season"], row)
    return [seasons[number] for number in sorted(seasons)]


def continuation(rows, current_id, include_specials=False):
    """Return immediate aired and next known-unwatched candidates, never play.

    Narrative season/episode order defines successors, including cross-season
    boundaries. Specials are excluded unless explicitly requested. An immediate
    candidate with unknown watched state remains unknown: callers must not infer
    automatic-play permission or a watched result from its presence.
    """
    if (type(current_id) is not int or not 1 <= current_id <= 2 ** 63 - 1
            or type(include_specials) is not bool):
        raise ApiError("invalid_identifier")
    source = _series_rows(rows)
    ordered = sorted((row for row in source if include_specials or row["season"] != 0),
                     key=lambda row: (row["season"], row["episode"]))
    matches = [index for index, row in enumerate(ordered) if row["trakt_id"] == current_id]
    if not matches:
        raise ApiError("episode_not_in_scope")
    following = [row for row in ordered[matches[0] + 1:] if row["release_status"] == "aired"]
    immediate = dict(following[0]) if following else None
    unwatched = next((dict(row) for row in following if row["watched"] is False), None)
    return immediate, unwatched


def _movie_pauses(rows, now):
    if not isinstance(rows, list):
        raise ApiError("invalid_progress")
    latest, events = {}, {}
    for row in rows:
        if not isinstance(row, dict) or row.get("type") not in ("movie", "episode"):
            raise ApiError("invalid_progress")
        if row["type"] == "episode":
            continue
        ident = _id(row.get("movie"))
        progress, when = row.get("progress"), _stamp(row.get("paused_at"))
        if (ident is None or ident >= 2**63 or type(progress) not in (int, float)
                or not 0 <= progress <= 100 or not math.isfinite(progress)
                or when is None or when > now):
            raise ApiError("invalid_progress")
        # Overlapping pages can disagree on an older event even when the
        # latest pause arrived first. Validate each UTC instant independently.
        if events.setdefault((ident, when), progress) != progress:
            raise ApiError("conflicting_progress")
        previous = latest.get(ident)
        if previous is None or when > previous[1]:
            latest[ident] = progress, when
    # A newer zero/complete event supersedes an older unfinished pause.
    return {ident: value for ident, value in latest.items() if 0 < value[0] < 100}


def _movie_history(watched, paused, now):
    """Validate both complete snapshots before filtering any title."""
    if (not isinstance(watched, (list, tuple))
            or any(type(i) is not int or not 1 <= i < 2**63 for i in watched)):
        raise ApiError("invalid_progress")
    watched_ids = frozenset(watched)
    if len(watched_ids) != len(watched):
        raise ApiError("invalid_progress")
    return watched_ids, _movie_pauses(paused, now)


def movies(metadata, watched_ids=None, paused=(), now=None, *, strict_pauses=False):
    """watched_ids is a complete watched snapshot, or None if not fetched.

The supplied movie release date is metadata, not regional streaming availability.
"""
    now = _now(now)
    if watched_ids is not None and (not isinstance(watched_ids, (set, frozenset)) or
                                   any(type(i) is not int or i <= 0 for i in watched_ids)):
        raise ApiError("invalid_progress")
    if type(strict_pauses) is not bool:
        raise ApiError("invalid_progress")
    pauses = _movie_pauses(paused, now) if strict_pauses else _pause_map(paused, "movie", now)
    basics = metadata_rows(metadata, "movie")
    result, seen = [], set()
    for item, basic in zip(metadata, basics):
        ident = _id(item)
        if ident in seen:
            raise ApiError("duplicate_metadata")
        seen.add(ident)
        watched = ident in watched_ids if watched_ids is not None else None
        row = dict(basic, **_row(item, "movie", watched, pauses.get(ident), now))
        if strict_pauses:
            row["pause_checked"] = True
        row.update(_list_description(item))
        result.append(row)
    return result


def _newest_key(group, instant, ident):
    return (group, -instant.toordinal(), -instant.hour, -instant.minute,
            -instant.second, -instant.microsecond, ident)


def _widget_key(ident, release_at, status, watched, progress, last_played):
    release = release_at or MIN_TIME
    if watched is True:
        return _newest_key(5, release, ident) if release_at is not None else (6, ident)
    if status == "upcoming":
        return (2, release, ident)
    if status == "unknown_date":
        return (3, MIN_TIME, ident)
    if watched is None:
        return (4, MIN_TIME, ident)
    if progress > 0:
        return _newest_key(0, last_played or MIN_TIME, ident)
    return _newest_key(1, release, ident)


def widget_order(rows):
    """Unfinished, aired unwatched, upcoming, unknown date/status, then watched."""
    def key(row):
        return _widget_key(row["id"], row["release_at"], row["release_status"],
                           row["watched"], row["progress"], row["last_played"])
    return sorted(rows, key=key)


MOVIE_FILTERS = frozenset({"all", "unwatched", "released_unwatched", "unfinished", "upcoming",
                           "watched", "released_no_pause", "undated_unwatched"})


def movie_filter(rows, selection="all"):
    """Order the eligible movies for display."""
    return widget_order(movie_subset(rows, selection))


def movie_subset(rows, selection):
    """Require complete evidence before inferring absence of a watch or pause."""
    if type(selection) is not str or selection not in MOVIE_FILTERS:
        raise ApiError("invalid_filter")
    if selection not in {"all", "upcoming"} and any(type(row.get("watched")) is not bool for row in rows):
        raise ApiError("watched_status_unavailable")
    if selection == "released_no_pause" and any(row.get("pause_checked") is not True for row in rows):
        raise ApiError("invalid_progress")
    if selection == "all":
        return rows
    return [row for row in rows if _movie_matches(selection, row["watched"], row["release_status"],
                                                  row["aired_unwatched"], row["progress"])]


def _movie_matches(selection, watched, status, aired_unwatched, progress):
    if selection == "unwatched":
        return watched is False
    if selection == "watched":
        return watched is True
    if selection == "released_no_pause":
        return aired_unwatched and progress == 0
    if selection == "undated_unwatched":
        return watched is False and status == "unknown_date"
    if selection == "released_unwatched":
        return aired_unwatched
    if selection == "unfinished":
        return aired_unwatched and progress > 0
    if selection == "upcoming":
        return status == "upcoming"
    raise ApiError("invalid_filter")


def _list_movie_progress(titles, watched, paused, now, selection, *, detail):
    """Filter compact list records and defer display until paging or detail matching."""
    now = _now(now)
    watched_ids, pauses = _movie_history(watched, paused, now)

    def eligible(title):
        seen = title.trakt_id in watched_ids
        status = _progress_status(title.release_at, now)
        progress, _ = pauses.get(title.trakt_id, (0, None))
        return _movie_matches(selection, seen, status, status == "aired" and not seen, progress)

    def key(title):
        progress, last_played = pauses.get(title.trakt_id, (0, None))
        status = _progress_status(title.release_at, now)
        return _widget_key("trakt:movie:" + str(title.trakt_id), title.release_at, status,
                           title.trakt_id in watched_ids, progress, last_played)

    def display(title):
        row = title.display()
        row["pause_checked"] = True
        return _with_progress(row, title.trakt_id in watched_ids, pauses.get(title.trakt_id), now)

    rows = list(titles) if selection == "all" else [title for title in titles if eligible(title)]
    if not detail:
        rows.sort(key=key)
    return rows, display


def continued(paused, now=None):
    """Normalize only dated, aired pause metadata; this is not a watched snapshot.

    The playback response may omit release dates. Such rows are excluded rather
    than assumed aired, so this deliberately conservative view may be incomplete.
    watched remains None: a pause proves partial progress, not current watch state.
    No external metadata lookup, source resolution or playback occurs here.
    """
    now = _now(now)
    selected, latest, events = {}, {}, {}
    index = _EpisodePauses()
    for source in paused:
        if (not isinstance(source, dict) or not isinstance(source.get("type"), str)
                or source["type"] not in {"movie", "episode"}):
            continue
        kind = source["type"]
        item, ident = source.get(kind), _id(source.get(kind))
        show_id = _id(source.get("show")) if kind == "episode" else None
        if ident is None or (kind == "episode" and show_id is None):
            continue
        key = (kind, ident)
        pause = _pause_event(source, key, now, events)
        if pause is None:
            continue
        if kind == "episode":
            index.identify(show_id, ident, item)
        # A newer event invalidates the old projection even if the new one
        # lacks extended metadata. Equal duplicates may supply missing details.
        progress, when = pause
        if key not in latest or when > latest[key]:
            latest[key] = when
            selected.pop(key, None)
        if when < latest[key] or not 0 < progress < 100:
            continue
        # A tied copy with a usable title can improve a numbered fallback.
        if key in selected and not selected[key].get("title_unknown"):
            continue
        try:
            if kind == "episode":
                metadata_id(ident)
                _, season, number = episode_arguments(show_id, item.get("season"), item.get("number"))
                untitled = "title" in item and item["title"] is None
                if untitled:
                    item = dict(item, title="Episode S%02dE%02d" % (season, number))
                else:
                    _metadata_text(item.get("title"))
            row = _row(item, kind, None, pause, now)
        except ApiError:
            continue
        if row["release_status"] != "aired":
            continue
        if kind == "episode":
            row.update(show_id=show_id, season=season, episode=number)
            if untitled:
                row["title_unknown"] = True
        selected[key] = row
    # Sort by exact UTC instant, retaining stable global identity for equal dates.
    rows = sorted(selected.values(), key=lambda row: row["id"])
    return sorted(rows, key=lambda row: row["last_played"], reverse=True)
