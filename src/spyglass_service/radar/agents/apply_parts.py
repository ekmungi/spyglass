"""What a proposal remembers between two presses, and how it is stored when it closes.

A press can write part of a proposal and leave it open, because a value of the reader's own was
refused while it was being written. Each stored item that was written is then marked with its step,
and each row of the reader's own that was written is kept with its group. A later press never runs
them again, and the closing press stores all of them together, in the order the conversation shows.
Nothing here runs an action or touches the database: these are plain functions over the stored groups.
"""

# The marks of an open proposal. None of them is left in a proposal that has closed.
DONE = "done"            # on an item: it was written by an earlier press
DONE_STEP = "done_step"  # on an item: the step that press reported for it
WRITTEN = "written"      # on a group: the reader's own rows an earlier press wrote, each with its step


def done_indexes(items: list[dict]) -> set[int]:
    """The indexes of the items an earlier press wrote."""
    return {index for index, item in enumerate(items) if item.get(DONE) is True}


def done_step(item: dict) -> dict:
    """The step an earlier press reported for a written item."""
    return item[DONE_STEP]


def earlier_rows(groups: list[dict]) -> list[tuple[int, dict, dict]]:
    """The reader's own rows that earlier presses wrote, as (group index, stored item, step)."""
    return [(group_no, entry["item"], entry["step"])
            for group_no, group in enumerate(groups) for entry in group.get(WRITTEN, [])]


def marked(groups: list[dict], written: dict[int, dict], rewritten: dict[int, dict],
           rows: list[tuple[int, dict, dict]]) -> list[dict]:
    """The groups of a proposal that stays open after a press wrote part of it.

    `written` holds the step of each item this press wrote, by item index, `rewritten` the items
    that were written with a value the reader changed, and `rows` the reader's own rows that were
    written, as (group index, stored item, step). No item moves, so every index stays what it was.
    """
    out, index = [], 0
    for group_no, group in enumerate(groups):
        items = []
        for item in group.get("items", []):
            if index in written:
                item = {**rewritten.get(index, item), "selected": True, DONE: True,
                        DONE_STEP: written[index]}
            items.append(item)
            index += 1
        kept = [*group.get(WRITTEN, []),
                *({"item": stored, "step": step} for target, stored, step in rows if target == group_no)]
        out.append({**group, "items": items, **({WRITTEN: kept} if kept else {})})
    return out


def stored_after(groups: list[dict], chosen: list[int], rewritten: dict[int, dict],
                 new_rows: list[tuple[int, dict]]) -> tuple[list[dict], list[int]]:
    """The groups as stored when a proposal closes, and the new index of each item that was run.

    `chosen` are the indexes that were run, by this press or an earlier one, and `new_rows` the
    reader's own rows that were written, as (group index, stored item). Each item's `selected`
    becomes the choice that was applied, a changed item holds what was written, the reader's own
    rows follow the items of their group, and the marks of an open proposal are taken away. The
    indexes come back in step order: the chosen items, then the rows.
    """
    picked, out, moved, row_index = set(chosen), [], {}, {}
    old = position = 0
    for group_no, group in enumerate(groups):
        items = []
        for item in group.get("items", []):
            kept = {key: value for key, value in rewritten.get(old, item).items()
                    if key not in (DONE, DONE_STEP)}
            items.append({**kept, "selected": old in picked})
            moved[old] = position
            old, position = old + 1, position + 1
        for row_no, (target, stored) in enumerate(new_rows):
            if target == group_no:
                items.append(stored)
                row_index[row_no] = position
                position += 1
        out.append({**{key: value for key, value in group.items() if key != WRITTEN}, "items": items})
    return out, [moved[i] for i in chosen] + [row_index[n] for n in sorted(row_index)]
