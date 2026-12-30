"""One saved Home movie's display-only pause from a synthetic Video restart."""
from tools.local_restart import LocalRestart
from tools.native_playback import _check_fixture
from tools.personal_sources import _grant
from tools.resume_choice import _edition, _utc
from tools.skin_details import CardDetails
from tools.skin_folder import _cards, _resolve
from tools.skin_layout import _digest
from tools.skin_playlists import Title, _identifier, _scope
from tools.skin_progress import ProgressSnapshot, _UNAVAILABLE, progress_for
from tools.skin_restart import SavedHome


def _pin_revision(home):
    # SkinStore atomically replaces the layout. A final profile probe can
    # pump a save in another editor, even if its visible pins are identical.
    info = home._store._path.lstat()
    return info.st_dev, info.st_ino, info.st_ctime_ns


def saved_movie_progress(home, selection, restart, *, home_scope, snapshot, read_list, grant,
                         edition, duration, as_of):
    """Supply trusted fixture widget_snapshot, widget_list and one explicit local grant.

    Supply a pure home_scope flag read independent of the interactive Home
    probe. Video account and saved-selection probes are pure local reads. The
    current Home catalogue and guarded list establish access for this display.
    No progress is supplied by the card or inferred from a missing checkpoint.
    """
    if (type(home) is not SavedHome or type(selection) is not CardDetails
            or not _identifier(selection._title_id)
            or type(restart) is not LocalRestart or not _edition(edition) or not _utc(as_of)
            or not callable(snapshot) or not callable(read_list) or not callable(home_scope)
            or home._store._path.parent != restart._path.parent):
        return _UNAVAILABLE
    rows = home.rows
    if not rows._dialog_lock.acquire(blocking=False):
        return _UNAVAILABLE
    try:
        account, generation = home._scope
        # Bind the requested file before the first Home probe can change
        # a mutable grant. The actual movie still has to be visible.
        identity = dict(kind='movie', trakt_id=selection._title_id)
        fixture = _grant(grant, identity, generation)['fixture']
        _check_fixture(fixture)

        def same_profile():
            scope = home_scope()
            return (type(scope) is tuple and len(scope) == 2 and _scope(*scope)
                    and scope == (account, generation) and home._store._path.parent == restart._path.parent)

        if not same_profile():
            return _UNAVAILABLE
        revision = home._revision
        stamp = _pin_revision(home)
        catalogue = rows._snapshot()
        window, row, index = selection.return_focus(rows)
        visible = window.rows[row]
        title = Title(*visible.cards[index])
        if title.kind != 'movie':
            return _UNAVAILABLE
        key = visible.list_id
        header = next(item for item in rows.home() if item.id == key)
        namespace, version, pins = home._store.load()
        if (version != revision or [_digest(namespace, header), True] not in pins
                or not restart._owns(account, generation)):
            return _UNAVAILABLE

        def current():
            return (same_profile() and rows.revision is selection._revision and home._revision == revision
                    and _pin_revision(home) == stamp and catalogue._retains_all(rows._pins)
                    and _grant(grant, identity, generation)['fixture'] == fixture)

        if not current():
            return _UNAVAILABLE
        ref = _resolve(snapshot, account, key)
        result = read_list(ref)
        guard = result['guard']
        kind = 'movie' if window.control == 202 else 'all'
        expected = tuple(card[:2] for card in visible.cards)

        def authorized():
            # A Home probe can disconnect Video without editing the pin.
            # Recheck the original local library guard after that probe.
            return (guard() is None and catalogue.current() and result['guard'] is guard
                    and guard() is None and result['guard'] is guard
                    and restart._owns(account, generation) and _resolve(snapshot, account, key) == ref
                    and current() and tuple(card[:2] for card in _cards(result, kind, 1)) == expected)

        stop = restart._revision()
        if stop is None or not authorized():
            return _UNAVAILABLE
        local = restart.read(account, generation, identity.copy(), fixture, edition)
        if local is None or not current():
            return _UNAVAILABLE
        progress = ProgressSnapshot(account, generation, identity, edition, duration, as_of, local=local)
        view = progress_for(catalogue, title, progress)
        return view if authorized() and restart._revision() == stop else _UNAVAILABLE
    except Exception:
        return _UNAVAILABLE
    finally:
        rows._dialog_lock.release()
