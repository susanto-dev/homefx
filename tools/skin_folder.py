"""Synchronous Home and local Search visits to saved Video folders using fabricated readers."""
from tools.list_origin import _GuardedList, _identity, _page, _snapshot
from tools.native_origin import _reference
from tools.skin_home import HomeRows
from tools.skin_playlists import _identifier, _name
from tools.skin_view import PlaylistView, _plain, playlist_view


def _resolve(snapshot, account, list_id):
    _, keys, refs = snapshot(account)
    key = f'trakt-list:{list_id}'
    if (type(keys) is not list or type(refs) is not list or len(keys) != len(refs)
            or any(type(item) is not str for item in keys) or not all(map(_reference, refs))
            or len(set(refs)) != len(refs) or keys.count(key) != 1):
        raise ValueError
    return refs[keys.index(key)]


def _items(result):
    # Video's mixed pages cannot be filtered after slicing. Start with its
    # guarded unfiltered list, then use the same window as the Home row.
    number, _, items = _page(result)
    if number is not None or len(items) > 2000:
        raise ValueError
    return items


def _checked(items):
    # Check the complete list, including hidden kinds and later pages.
    # Keep only duplicate indexes and the requested display window.
    # Reuse validated strings, as in Video. The canonical ID includes
    # the media kind, so movie and series numbers may legitimately overlap.
    refs, titles = {}, {}
    for item in items:
        _, _, ref, canonical = _identity(item)
        if not _reference(ref) or ref in refs or canonical in titles:
            raise ValueError
        refs[ref] = titles[canonical] = None
        yield item


def _window(items, kind, page):
    cards = []
    offset = (page - 1) * 20
    for item in items:
        media, ident = item['kind'], item['trakt_id']
        if kind == 'all' or media == kind:
            title = item['title']
            if offset:
                offset -= 1
            elif len(cards) < 20:
                cards.append((media, ident, title))
    if any(not _name(title) for _, _, title in cards):
        raise ValueError
    return cards


def _cards(result, kind, page):
    window = _window(_checked(_items(result)), kind, page)
    return tuple((media, ident, _plain(title)) for media, ident, title in window)


def _saved_window(ref, result, kind, page, expected):
    # Reuse only validated identities during one guarded Video read. Still
    # inspect every item after callbacks, including hidden kinds and pages.
    order = None
    offset = (page - 1) * 20

    def matches():
        nonlocal order
        items = _items(result)
        if order is None or not _GuardedList._unchanged(ref, result, order, require_title=kind == 'all'):
            order = _snapshot(ref, result)
            if kind == 'all' and not all('title' in item for item in items):
                return False
        # Every mixed row was checked above, including offscreen title
        # fields. Only the visible page needs fresh display validation.
        if kind == 'all':
            window = _window(items[offset:offset + 20], kind, 1)
        else:
            window = _window(items, kind, page)
        return tuple(card[:2] for card in window) == expected

    return matches


def visit_folder(rows, selection, *, snapshot, read_list, show, page=1):
    """Visit an already saved Video list, then replace the screen on Back.

    Supply trusted fixture widget_snapshot (local, non-reentrant) and widget_list readers. The
    latter's guard checks local Video access, not fresh remote membership.
    show(state, cards) replaces all labels, returning synchronously on Back
    for ready or empty pages. Replace even a loading screen with the returned
    PlaylistView on failure. No labels, refs or return handles are persisted.
    """
    if (type(rows) is not HomeRows or type(selection) is not PlaylistView
            or type(selection.control) is not int or selection.control not in (101, 201, 202, 203)
            or not _identifier(selection.selected_id) or type(selection.focus) is not int
            or type(page) is not int or not 1 <= page <= 100 or not all(map(callable, (snapshot, read_list, show)))):
        return PlaylistView('invalid')
    control, key = selection.control, selection.selected_id
    kind = {202: 'movie', 203: 'show'}.get(control, 'all')
    return _visit(rows, selection, kind, page, snapshot, read_list, show,
                  lambda: playlist_view(rows, control, previous=key))


def _visit_preview(rows, preview, snapshot, read_list, show):
    # Search never displays Home's full pin picker. Establish just the
    # exact visible pin while checking withdrawals across the whole layout.
    key, kind = preview._list_id, preview._kind
    selection = PlaylistView('ready', selected_id=key, revision=preview._revision)

    def resolve():
        headers = rows._window_headers(kind, key, 1)
        if not headers or headers[0].id != key or rows.revision is not preview._revision:
            raise ValueError
        return selection

    return _visit(rows, selection, kind, preview._page, snapshot, read_list, show, resolve)


def _visit(rows, selection, kind, page, snapshot, read_list, show, resolve):
    if not rows._dialog_lock.acquire(blocking=False):
        return PlaylistView('busy')
    key = selection.selected_id
    try:
        catalogue = rows._snapshot()
        remaining = catalogue._remaining()
        current = resolve()
        if current.state != 'ready' or current.revision is not selection.revision or current != selection:
            raise ValueError
        del current

        def check_selection():
            nonlocal remaining
            # Pin edits and refreshes replace the revision. This catalogue
            # can only lose rows, so repeat both profile probes but rescan
            # pins (including hidden ones) only after a withdrawal.
            count = rows._read(lambda source: source._checked_remaining())
            if count != remaining:
                rows.home(kind)
                remaining = count
            if rows.revision is not selection.revision:
                raise ValueError

        show('loading', ())
        check_selection()
        ref = _resolve(snapshot, catalogue._scope[0], key)
        check_selection()
        result = read_list(ref)
        guard = result['guard']
        if guard() is not None:
            raise ValueError
        expected = rows.open_row(key, kind, page=page)
        check_selection()

        def authorized():
            # Video checks may change Home profile. The Home probe can
            # withdraw a saved list. Finish with a local preference read.
            return (guard() is None and catalogue.current()
                    and _resolve(snapshot, catalogue._scope[0], key) == ref
                    and rows._snapshot() is catalogue and result['guard'] is guard)

        if (not authorized() or rows.revision is not selection.revision
                or not catalogue._retains(key)):
            raise ValueError
        cards = _cards(result, kind, page)
        if tuple((media, ident) for media, ident, _ in cards) != tuple((item.kind, item.id) for item in expected):
            raise ValueError
        show('ready' if cards else 'empty', cards)
        # A reorder may change focus while the folder is open. Never restore
        # a replacement catalogue or an adjacent list after a withdrawal.
        back = resolve()
        if (back.state == 'ready' and authorized()
                and rows.revision is back.revision
                and catalogue._retains_all(rows._pins)):
            return back
    except Exception:
        return PlaylistView('unavailable')
    finally:
        rows._dialog_lock.release()
    return PlaylistView('selection_lost')
