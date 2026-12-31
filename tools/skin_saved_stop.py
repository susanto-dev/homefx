"""Save one verified offline stop before returning to the original Home or Search card."""
from tools.local_restart import LocalRestart, _target
from tools.personal_sources import _grant
from tools.resume_choice import _edition, _utc
from tools.skin_local_progress import _stop_access


def save_stop(source, callbacks, home, restart, chosen, key, edition, at, **readers):
    if (type(restart) is not LocalRestart or not _edition(edition) or not _utc(at)
            or source._rows is not home.rows or not source._lock.acquire(blocking=False)):
        return False
    try:
        # Bookmark ownership probes may pump another recorder before the list read.
        revision = restart._revision()
        if source._saved_stop or not callbacks.terminal_accepted:
            return False
        bound = source._recording_guard(callbacks, stopped=True)
        if bound is None or not bound():
            return False
        account, generation = source._scope
        selection = callbacks._selection
        fixture = selection._selected._fixture
        bookmark = selection.stopped_bookmark()
        if bookmark is None or not restart._owns(account, generation):
            return False
        duration = bookmark['duration']
        # An independently measured scrub supersedes a pending startup
        # choice without proving its landing. Preserve the original media.
        if callbacks._seek_captured and source._measured != (callbacks, bookmark['position'], duration):
            return False
        if source._resume_media is not None and (source._resume_media != (edition, duration)
                                                or not source._landed and not callbacks._seek_captured):
            return False

        def attached():
            return ((chosen is None or chosen.current(home))
                    and _grant(readers['grant'], selection._identity, generation)['fixture'] == fixture
                    and (revision is None or restart._revision() == revision) and bound()
                    and callbacks.sequence == selection._selected._events._sequence
                    and selection._check_recording())

        if not attached() or source._cancelled() is not False:
            return False
        access = _stop_access(home, source._return[1], restart, episode=source._episode,
                              list_id=key, edition=edition, at=at, **readers)
        if access is None:
            return False
        identity, path, episode_id, retained = access
        if identity != selection._identity or fixture != path:
            return False
        target = _target(restart._owner, identity, fixture, edition, episode_id)

        def verified():
            # The journal holds its own reservation here. No interactive
            # recorder, cancellation or remote callbacks under that lock.
            return (restart._owns(account, generation) and retained() and attached()
                    and selection._verified_observation('stopped'))

        if (selection.stopped_bookmark() != bookmark or source._cancelled() is not False
                or restart._revision() != revision or not verified()):
            return False
        source._saved_stop = restart._store(target, at, bookmark['position'], duration, verified,
                                            require_empty=revision is None)
        return source._saved_stop
    except Exception:
        return False
    finally:
        source._lock.release()
