"""Check one saved Video card for local stop storage, display or startup."""
from collections.abc import Callable
from dataclasses import dataclass

from tools.local_restart import LocalRestart
from tools.native_playback import _check_fixture
from tools.personal_sources import _grant
from tools.restart_progress import restart_view
from tools.resume_choice import _edition, _utc
from tools.resume_prompt import ResumeView
from tools.skin_details import CardDetails
from tools.skin_episodes import EpisodeChoice
from tools.skin_folder import _resolve, _saved_window
from tools.skin_layout import _digest
from tools.skin_playlists import PlaylistCatalogue, Title, _identifier, _scope
from tools.skin_progress import ProgressSnapshot, _UNAVAILABLE, progress_for
from tools.skin_restart import SavedHome
from tools.skin_search_details import SearchPanel, search_panel
from tools.skin_unified_search import SearchDetails


def _pin_revision(home):
    # SkinStore atomically replaces the layout. A final profile probe can
    # pump a save in another editor, even if its visible pins are identical.
    info = home._store._path.lstat()
    return info.st_dev, info.st_ino, info.st_ctime_ns


def saved_movie_progress(home, selection, restart, *, home_scope, snapshot, read_list, grant,
                         edition, duration, as_of, read_trakt=None):
    """Display a matching saved movie's progress, optionally comparing a local fixture probe."""
    return _saved_progress(home, selection, restart, None, home_scope, snapshot, read_list, grant,
                           edition, duration, as_of, read_trakt)


def saved_episode_progress(home, selection, restart, *, episode, home_scope, snapshot, read_list, grant,
                           edition, duration, as_of, read_trakt=None):
    """Require a current episode choice from this show card, never infer one from the grant."""
    if episode is None:
        return _UNAVAILABLE
    return _saved_progress(home, selection, restart, episode, home_scope, snapshot, read_list, grant,
                           edition, duration, as_of, read_trakt)


def saved_search_panel(home, selection, restart, *, list_id, home_scope, snapshot, read_list, grant,
                       edition, duration, as_of, episode=None, read_trakt=None):
    """Display a Video stop only with independent evidence from one named saved Home pin.

    Search supplies focus, never list membership. The containing list can have a
    different title spelling or page order from the search results. As on Home,
    use only local fixture readers and discard the panel on any navigation.
    """
    if list_id is None:
        return SearchPanel('unavailable')
    panel = _saved_progress(home, selection, restart, episode, home_scope, snapshot, read_list, grant,
                            edition, duration, as_of, read_trakt, search_list=list_id)
    return SearchPanel('unavailable') if panel is _UNAVAILABLE else panel


def _saved_progress(home, selection, restart, episode, home_scope, snapshot, read_list, grant,
                    edition, duration, as_of, read_trakt, *, search_list=None):
    """Supply trusted fixture widget_snapshot, widget_list and one explicit local grant.

    Supply a pure home_scope flag read independent of the interactive Home
    probe. Video account and saved-selection probes are pure local reads. The
    current Home catalogue and guarded list establish access for this display.
    No progress is supplied by the card or inferred from a missing checkpoint.
    As in Video, read_trakt is a pure local probe of independent fabricated
    activity for this title. None means absent. Never fetch or refresh here.
    """
    if type(home) is not SavedHome or not home.rows._dialog_lock.acquire(blocking=False):
        return _UNAVAILABLE
    try:
        view = _read_saved(home, selection, restart, episode, search_list, home_scope, snapshot, read_list,
                           grant, edition, duration, as_of, read_trakt, display=True)
        return _UNAVAILABLE if view is None else view
    finally:
        home.rows._dialog_lock.release()


def _saved_evidence(home, selection, restart, *, episode, list_id, home_scope, snapshot, read_list,
                    grant, edition, duration, as_of, read_trakt):
    """Read under the caller's dialog lock, with a final veto for late withdrawals.

    Compare the snapshot, fixture, episode ID and both file revisions across
    reads. Invoke the fifth element after interactive recorder probes.
    """
    return _read_saved(home, selection, restart, episode, list_id, home_scope, snapshot, read_list,
                       grant, edition, duration, as_of, read_trakt, display=False)


@dataclass(frozen=True, slots=True, repr=False)
class _CardAccess:
    account: str
    generation: int
    identity: dict
    fixture: str
    episode_id: int | None
    catalogue: PlaylistCatalogue
    title: Title
    stamp: tuple
    stop: tuple | None
    current: Callable
    retained: Callable
    guarded: Callable
    authorized: Callable
    same_episode: Callable


def _card_access(home, selection, restart, episode, search_list, home_scope, snapshot, read_list,
                 grant, edition, as_of, *, bind_stop):
    try:
        details_type = CardDetails if search_list is None else SearchDetails
        if (type(home) is not SavedHome or type(selection) is not details_type
                or search_list is not None and not _identifier(search_list)
                or episode is not None and type(episode) is not EpisodeChoice
                or not _identifier(selection._title_id)
                or type(restart) is not LocalRestart or not _edition(edition) or not _utc(as_of)
                or not callable(snapshot) or not callable(read_list) or not callable(home_scope)
                or home._store._path.parent != restart._path.parent):
            return None
        rows = home.rows
        account, generation = home._scope
        # Bind the requested file before the first Home probe can change
        # a mutable grant. The visible card and episode still need validation.
        episode_id = None
        if episode is None:
            identity = dict(kind='movie', trakt_id=selection._title_id)
        else:
            chosen = episode._episode
            season, number, episode_id, _, release_at = chosen
            if (episode._details is not selection or not _identifier(episode_id)
                    or not _utc(release_at) or release_at > as_of):
                return None
            identity = dict(kind='episode', show_trakt_id=selection._title_id, season=season, episode=number)
        fixture = _grant(grant, identity, generation)['fixture']
        _check_fixture(fixture)

        def same_profile():
            scope = home_scope()
            return (type(scope) is tuple and len(scope) == 2 and _scope(*scope)
                    and scope == (account, generation) and home._store._path.parent == restart._path.parent)

        if not same_profile():
            return None
        revision = home._revision
        stamp = _pin_revision(home)
        # Bind startup to the journal before interactive card and list
        # probes. Display continues to use the latest stop at read time.
        stop = restart._revision() if bind_stop else None
        catalogue = rows._snapshot()
        if search_list is None:
            (window, row, index), _ = selection._resolve(rows, focused=True)
            visible = window.rows[row]
            title = Title(*visible.cards[index])
            key, page = visible.list_id, window.page
            kind = {202: 'movie', 203: 'show'}.get(window.control, 'all')
            expected = tuple(card[:2] for card in visible.cards)
        else:
            title = Title(*selection.card(rows))
            key, kind = search_list, 'all'
            page, expected = catalogue._containing_page(key, title)
        if title.kind != ('movie' if episode is None else 'show'):
            return None
        # Resolve only this pin. The window still detects withdrawals
        # elsewhere in the layout, including hidden rows.
        headers = rows._window_headers('all', key, 1)
        if not headers or headers[0].id != key:
            return None
        header = headers[0]
        namespace, version, pins = home._store.load()
        if (version != revision or [_digest(namespace, header), True] not in pins
                or not restart._owns(account, generation)):
            return None

        def current():
            return (same_profile() and rows.revision is selection._revision and home._revision == revision
                    and (search_list is None or selection._retained(rows))
                    and _pin_revision(home) == stamp and catalogue._retains_all(rows._pins)
                    and _grant(grant, identity, generation)['fixture'] == fixture)

        if not current():
            return None
        ref = _resolve(snapshot, account, key)
        result = read_list(ref)
        guard = result['guard']
        matches = _saved_window(ref, result, kind, page, expected)

        def retained():
            return (restart._owns(account, generation) and _resolve(snapshot, account, key) == ref
                    and current() and matches())

        def guarded():
            return result['guard'] is guard and guard() is None and result['guard'] is guard and retained()

        def accessible():
            # A Home probe can disconnect Video without editing the pin.
            # Recheck the original local library guard after that probe.
            return guard() is None and catalogue.current() and guarded()

        series_check = None

        def authorized():
            nonlocal series_check
            if episode is None:
                return accessible()
            # Recheck the retained series after the last interactive guard.
            # A replacement at the same season and number is a different stop.
            checked = episode._checked_identity(rows, selection, final_check=accessible)
            if checked is None:
                return False
            actual, series_check = checked
            return actual == identity and episode._episode is chosen

        def same_episode(revision=None):
            return episode is None or series_check(revision)

        return _CardAccess(account, generation, identity, fixture, episode_id, catalogue, title, stamp, stop,
                           current, retained, guarded, authorized, same_episode)
    except Exception:
        return None


def _stop_access(home, selection, restart, *, episode, list_id, home_scope, snapshot, read_list,
                 grant, edition, at):
    """Prepare under the dialog lock before taking the private journal reservation.

    A first stop needs no earlier checkpoint. Only pure account, layout, grant,
    guarded Video data and retained series checks may run during commit.
    """
    access = _card_access(home, selection, restart, episode, list_id, home_scope, snapshot, read_list,
                          grant, edition, at, bind_stop=False)
    try:
        if access is None or not access.authorized():
            return None
    except Exception:
        return None

    def final_check():
        try:
            return access.guarded() and access.same_episode()
        except Exception:
            return False

    return access.identity.copy(), access.fixture, access.episode_id, final_check


def _read_saved(home, selection, restart, episode, search_list, home_scope, snapshot, read_list,
                grant, edition, duration, as_of, read_trakt, *, display):
    if read_trakt is not None and not callable(read_trakt):
        return None
    access = _card_access(home, selection, restart, episode, search_list, home_scope, snapshot, read_list,
                          grant, edition, as_of, bind_stop=not display)
    if access is None:
        return None
    account, generation = access.account, access.generation
    identity, fixture, episode_id = access.identity, access.fixture, access.episode_id
    try:
        def activity():
            # Validate both probes independently. A malformed value can
            # compare equal to valid evidence (for example 1 and True).
            media = ResumeView(account, fixture, edition, duration, None, None)
            evidence = restart_view(media, read_trakt(), identity, generation, episode_id, as_of)
            if evidence is None:
                raise ValueError('invalid_activity')
            return evidence.trakt, evidence.trakt_completion

        stop = restart._revision() if display else access.stop
        if stop is None or not access.authorized() or not display and restart._revision() != stop:
            return None
        options = {} if episode is None else dict(episode_id=episode_id)
        if not display or read_trakt is not None:
            options['include_completion'] = True
        local = restart.read(account, generation, identity.copy(), fixture, edition, **options)
        if local is None or not access.current():
            return None
        trakt, completion = None, None
        if read_trakt is not None:
            if not access.authorized() or restart._revision() != stop:
                return None
            trakt, completion = activity()
        progress = ProgressSnapshot(account, generation, identity, edition, duration, as_of, local=local,
                                    trakt=trakt, trakt_completion=completion)
        if not display or search_list is None:
            view = progress_for(access.catalogue, access.title, progress)
        else:
            view = search_panel(home.rows, selection, progress, episode=episode)
        if not access.authorized() or restart._revision() != stop:
            return None
        if read_trakt is not None:
            # Display readers are pure. Startup must also recheck the
            # selected episode and Video guard after the last observation.
            check = access.retained if display else access.authorized
            if activity() != (trakt, completion) or not check() or restart._revision() != stop:
                return None
        if display:
            return view
        if view.state == 'unavailable':
            return None

        def final_check(revision=None):
            # The recorder's shutdown probe can pump a withdrawal. Use only
            # retained data and pure profile, list and journal checks here.
            try:
                if not access.guarded() or restart._revision() != stop:
                    return False
                if read_trakt is not None and (activity() != (trakt, completion)
                                               or not access.guarded() or restart._revision() != stop):
                    return False
                return access.same_episode(revision)
            except Exception:
                return False

        return progress, fixture, episode_id, (access.stamp, stop), final_check
    except Exception:
        return None
