"""Read-only synthetic Trakt evidence for the selected saved Video recording."""
from dataclasses import dataclass, replace

from tools.resume_choice import Activity, recommend
from tools.resume_prompt import _recordable_view
from resources.lib.playback_events import _integer


@dataclass(frozen=True, slots=True, repr=False)
class TraktProgress:
    """A verified pause and independently confirmed watch for one exact title.

    The fixture must attest the same episode ID for both observations.
    Use a single Activity when only one exists, or None for absence.
    No browsing percentage or watched flag can supply either record.
    """
    pause: Activity
    completion: Activity
    episode_id: int | None = None


def restart_view(media, progress, identity, generation, episode_id, as_of):
    """Revalidate both records on every probe, even when one is older."""
    completion = None
    if type(progress) is TraktProgress:
        if identity['kind'] == 'episode':
            if (not _integer(episode_id, 1) or not _integer(progress.episode_id, 1)
                    or progress.episode_id != episode_id):
                return None
        elif progress.episode_id is not None:
            return None
        if progress.pause is None or progress.completion is None:
            return None
        progress, completion = progress.pause, progress.completion
    view = replace(media, trakt=progress, trakt_completion=completion)
    if not _recordable_view(view):
        return None
    choice = recommend(identity, view.account, generation, view.edition, view.duration,
                       as_of=as_of, trakt=progress, trakt_completion=completion)
    return None if choice.state == 'unavailable' else view
