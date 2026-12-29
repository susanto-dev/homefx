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


def _utc(stamp):
    return type(stamp) is datetime and stamp.tzinfo is timezone.utc


def _edition(value):
    return type(value) is str and bool(value.strip()) and len(value) <= 128


def recommend(identity, account, generation, edition, duration, *, as_of, local=None, trakt=None):
    """Compare verified observations at a point in time, including intentional rewinds.

    None means no observation available from that side. A malformed or foreign
    observation invalidates the comparison. The caller must discard suggestions
    on title, file or account changes. Incompatible editions need a separate
    review before offering any position, even if the offsets happen to match.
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
    for origin, item in (('local', local), ('trakt', trakt)):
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

    if not observations:
        return ResumeChoice('empty')
    if any(item.edition != edition or item.duration != duration for _, item in observations):
        return ResumeChoice('review_media')
    if len(observations) == 2:
        if local.position == trakt.position:
            if local.completed:
                return ResumeChoice('completed')
            return ResumeChoice('suggest', (('both', local.position),))
        if (not _utc(local.at) or not _utc(trakt.at) or local.at == trakt.at
                or max(local.at, trakt.at) > as_of):
            return ResumeChoice('ask', tuple((origin, item.position)
                                             for origin, item in observations if not item.completed))
        origin, latest = observations[0] if local.at > trakt.at else observations[1]
    else:
        origin, latest = observations[0]
    if latest.completed:
        return ResumeChoice('completed')
    return ResumeChoice('suggest', ((origin, latest.position),))
