"""Validate a synthetic, reconciled episode pair without choosing any media."""
import sys
from pathlib import Path

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.playback import _metadata
from resources.lib.playback_events import _integer


def next_identity(confirmed, candidate, generation):
    """Return detached metadata or None. The harness supplies the relationship.

    'completed' identifies the exact episode whose completion was reconciled
    for this account generation. 'next' names its known narrative successor.
    Ordering only rules out repeats and backwards movement. Neither adjacent
    numbering nor a playback sample establishes either fact.
    """
    if (type(candidate) is not dict or set(candidate) != {'generation', 'completed', 'next', 'aired', 'watched'}
            or not _integer(generation) or not _integer(candidate['generation'])
            or candidate['generation'] != generation
            or candidate['aired'] is not True or candidate['watched'] is not False):
        return None
    try:
        current = _metadata(confirmed)
        completed = _metadata(candidate['completed'])
        following = _metadata(candidate['next'])
    except ValueError:
        return None
    if (current != completed or current['kind'] != 'episode' or following['kind'] != 'episode'
            or current['season'] == 0 or following['show_trakt_id'] != current['show_trakt_id']
            or (following['season'], following['episode']) <= (current['season'], current['episode'])):
        return None
    return following
