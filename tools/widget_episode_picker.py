"""Pure range navigation for synthetic Home, Search and Video episode choices."""


def _range_label(first, last):
    start = f'S{first[0]}E{first[1]}'
    return start if first == last else f'{start}–S{last[0]}E{last[1]}'


def _narrow(selected, picker, limit, label, current):
    """Narrow by story order, using actual endpoints even with gaps."""
    while len(selected) > limit:
        width = limit
        while len(selected) > 10 * width:
            width *= 10
        labels = tuple(label(selected[i], selected[min(i + width, len(selected)) - 1])
                       for i in range(0, len(selected), width))
        index = picker(labels)
        if type(index) is not int or not 0 <= index < len(labels):
            return ()
        # Check the original scope each time. Insertions can shift every range.
        if not current():
            return ()
        selected = selected[index * width:(index + 1) * width]
    return selected


def pick_by_number(view, picker, current, select):
    """Show aired numbers in story order, retaining their original folder positions.

    The caller holds the folder reservation. Its current and select checks
    verify every ordered identity and the original filter. In an unfiltered
    season, a changed airing status can also shift a displayed range.
    """
    if not current():
        return None

    def aired():
        return tuple(row['release_status'] == 'aired' for row in view['items'])

    available = aired()
    options = sorted((row['season'], row['episode'], index)
                     for index, row in enumerate(view['items']) if available[index])

    def retained():
        return current() and aired() == available

    choices = _narrow(options, picker, 10, _range_label, retained)
    if not choices:
        return None
    index = picker(tuple(f'S{season}E{episode}' for season, episode, _ in choices))
    if type(index) is not int or not 0 <= index < len(choices) or not retained():
        return None
    episode = select(choices[index][2])
    return episode if episode is not None and aired() == available else None
