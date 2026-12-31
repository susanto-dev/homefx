"""R9 offline suggestions for a single verified profile. Never seek or sync."""
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType

from tools.direct_selection import _title
from resources.lib.playback_events import _integer, _seconds, MAX_SECONDS
from resources.lib.trakt_preferences import _account_key, PreferencesError


@dataclass(frozen=True, slots=True, repr=False)
class Activity:
    """Trusted fixtures must omit unreliable timestamps and separately verify completion."""
    account: str
    generation: int
    identity: dict | MappingProxyType
    edition: str
    duration: float
    at: datetime | None
    position: float | None
    verified: bool
    completed: bool = False

    def __post_init__(self):
        # Copy even a read-only view: its caller may retain the backing dict.
        value = self.identity
        if type(value) is MappingProxyType:
            value = dict(value)
        object.__setattr__(self, 'identity', MappingProxyType(_title(value) or {}))


@dataclass(frozen=True, slots=True, repr=False)
class ResumeChoice:
    """A suggestion still needs confirmation. A conflict has no default."""
    state: str
    options: tuple[tuple[str, float], ...] = ()
    # Show durations and edition comparisons. Raw edition identifiers stay private.
    media: tuple[tuple[str, str, float], ...] = ()


def _utc(stamp):
    return type(stamp) is datetime and stamp.tzinfo is timezone.utc


def _edition(value):
    return type(value) is str and bool(value.strip()) and len(value) <= 128


def _retired(pause, observations, as_of):
    return _utc(pause.at) and any(item.completed and _utc(item.at) and pause.at < item.at <= as_of
                                  for _, item in observations)


def _review_media(edition, duration, observations, as_of):
    # Do not rescale between cuts or revive a pause superseded by completion.
    media = (('current', 'current', duration),) + tuple(
        (origin, 'same' if item.edition == edition else 'different', item.duration)
        for origin, item in observations)
    options = []
    for origin, item in observations:
        if item.completed or item.position >= duration:
            continue
        if _retired(item, observations, as_of):
            continue
        options.append((origin, item.position))
    if len(options) == 2 and options[0][1] == options[1][1]:
        options = [('both', options[0][1])]
    return ResumeChoice('review_media', tuple(options), media)


def recommend(identity, account, generation, edition, duration, *, as_of, local=None, trakt=None,
              review=False, trakt_completion=None):
    """Compare verified observations at a point in time, including intentional rewinds.

    None means no observation available from that side. A malformed or foreign
    observation invalidates the comparison. The caller must discard suggestions
    on title, file or account changes. Incompatible editions need a separate
    review before offering any position, even if the offsets happen to match.
    Supply trakt_completion only alongside a separate verified Trakt pause.
    """
    invalid = ResumeChoice('unavailable')
    title = _title(identity)
    if (title is None or type(account) is not str or not _integer(generation, 1)
            or not _edition(edition) or not _seconds(duration, MAX_SECONDS)
            or not duration or not _utc(as_of)):
        return invalid
    try:
        _account_key(account)
    except PreferencesError:
        return invalid

    observations = []
    for origin, item in (('local', local), ('trakt', trakt), ('trakt_completion', trakt_completion)):
        if item is None:
            continue
        if (type(item) is not Activity or item.verified is not True
                or type(item.account) is not str or item.account != account
                or not _integer(item.generation, 1) or item.generation != generation
                or item.identity != title or type(item.completed) is not bool
                or not _edition(item.edition) or not _seconds(item.duration, MAX_SECONDS)
                or not item.duration):
            return invalid
        if item.completed:
            if item.position is not None:
                return invalid
        elif not _seconds(item.position, item.duration) or not 0 < item.position < item.duration:
            return invalid
        observations.append((origin, item))

    if trakt_completion is not None and (not trakt_completion.completed or trakt is None or trakt.completed):
        return invalid
    if not observations:
        return ResumeChoice('empty')
    if any(item.edition != edition or item.duration != duration for _, item in observations):
        if review is True:
            return _review_media(edition, duration, observations, as_of)
        return ResumeChoice('review_media')

    # A clock can eliminate an older observation only when both are
    # reliable. Keep unknown and future dates in contention for the picker.
    def known(item):
        return _utc(item.at) and item.at <= as_of

    latest = max((item.at for _, item in observations if known(item)), default=None)
    contenders = [(origin, item) for origin, item in observations if not known(item) or item.at == latest]
    options = tuple((origin, item.position) for origin, item in contenders if not item.completed)
    if not options:
        return ResumeChoice('completed')
    # Keep both timestamps for agreement, unless completion retired one
    # of the matching pauses before the other was recorded.
    if (local is not None and trakt is not None and local.position == trakt.position
            and not any(_retired(item, observations, as_of) for item in (local, trakt))):
        options = (('both', local.position),)
    ask = len(options) > 1 or any(item.completed for _, item in contenders)
    return ResumeChoice('ask' if ask else 'suggest', options)
