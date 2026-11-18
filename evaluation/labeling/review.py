"""An offline, interactive tool for one labeler to record their OWN labels.

    python -m evaluation.labeling.review --round main-01 --labeler a

It walks the items of a round one at a time, shows each exactly as the sheet shows it
(`items.render_item`: the code, the tool's rule and message, nothing from `hidden`), asks for
`1` real issue / `2` not an issue / `3` unclear plus an optional note, and writes the
answer straight into the labeler's CSV (`labels/<round>.labeler-<a|b>.csv`, header
`item_id,label,note`). The CSV is the only state: re-running resumes at the first item that
has no label yet, and an answer can be revised (`b` or `g <item id>`).

What this tool will never do (protocol.md, rules 1-3):

- label, pre-fill, suggest, rank or default anything: Enter alone records nothing, the
  choices are always listed in the protocol's order, and no model is involved anywhere;
- show the other labeler's file (it never reads it) or any hidden field (arm, severity,
  identity key, whether the tool called the finding new).

Everything it accepts is checked by `agreement.read_labels` (the same validator the
agreement checker uses, with `allow_blank` for a sheet still being filled in), and a file
that does not validate is refused and left untouched. Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from evaluation.labeling.agreement import HEADER, LABELS, LabelError, read_item_ids, read_labels
from evaluation.labeling.items import LABELERS, render_item

LABELING_DIR = Path(__file__).resolve().parent
ROUND_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")

QUESTION = (
    "The question: is this a real problem in the code as written here, something a "
    "reasonable maintainer would want changed?"
)
CHOICES = {str(n): label for n, label in enumerate(LABELS, start=1)}
MENU = ("  " + "   ".join(f"{n} = {label}" for n, label in CHOICES.items()) + "\n"
        "  s = skip   b = back   g <item id> = go to   q = quit "
        "(progress is saved after every answer)")
HINT = "Not understood: use 1, 2 or 3 to label, or s, b, g <item id>, q."


def default_paths(round_id: str, labeler: str) -> tuple[Path, Path]:
    """(items file, this labeler's csv) for a committed round."""
    return (
        LABELING_DIR / "calibration" / f"{round_id}.items.json",
        LABELING_DIR / "labels" / f"{round_id}.labeler-{labeler}.csv",
    )


def labels_csv(items: list[dict[str, Any]], labels: dict[str, tuple[str, str]]) -> str:
    """The label file's exact text: header, then every item in the items file's order.
    With every label blank this is `items.blank_label_csv`, byte for byte."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    for item in items:
        label, note = labels[item["item_id"]]
        writer.writerow([item["item_id"], label, note])
    return buffer.getvalue()


def save_labels(
    path: Path, items: list[dict[str, Any]], labels: dict[str, tuple[str, str]]
) -> None:
    """Write the whole file to a sibling temp file and swap it in, so an interruption can
    never leave a half-written label sheet. UTF-8, LF, no byte-order mark."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(labels_csv(items, labels).encode("utf-8"))
    os.replace(temporary, path)


def parse_label(answer: str) -> str | None:
    """The label an answer names (`1`/`2`/`3` or the label text), or None. No guessing."""
    text = answer.strip().lower()
    if text in CHOICES:
        return CHOICES[text]
    return text if text in LABELS else None


def review(
    items: list[dict[str, Any]],
    labels_path: Path,
    labels: dict[str, tuple[str, str]],
    *,
    ask: Callable[[str], str],
    say: Callable[[str], None],
) -> bool:
    """Run the session; True when every item has a label at the end. Raises OSError if a
    save fails (the caller reports it; nothing is silently dropped)."""
    ids = [item["item_id"] for item in items]
    total = len(ids)

    def labeled() -> int:
        return sum(1 for i in ids if labels[i][0])

    def next_pending(position: int) -> int | None:
        """The next item (wrapping) with no label; may be `position` itself."""
        for step in range(1, total + 1):
            candidate = (position + step) % total
            if not labels[ids[candidate]][0]:
                return candidate
        return None

    position = next((n for n, i in enumerate(ids) if not labels[i][0]), None)
    if position is None:
        say("Every item already has a label. Use g <item id> to revise one, or q to quit.")
        position = 0

    while True:
        item_id = ids[position]
        label, note = labels[item_id]
        say(render_item(items[position]))
        status = (f"current label: {label}" + (f" | note: {note}" if note else "")
                  if label else "not labeled yet")
        say(f"[{position + 1}/{total}] {item_id} | {status} | {labeled()} of {total} labeled")
        say(MENU)
        try:
            answer = ask("> ").strip()
        except (EOFError, KeyboardInterrupt):
            say("\nStopped. Your progress is saved; run the same command to resume.")
            return labeled() == total

        chosen = parse_label(answer)
        command, _, argument = answer.partition(" ")
        if chosen is not None:
            try:
                keep = "Enter keeps the current note, - clears it" if note else "Enter for none"
                new_note = ask(
                    f"note (what you looked at beyond the sheet, or why; {keep}): "
                ).strip()
            except (EOFError, KeyboardInterrupt):
                say("\nStopped before this answer was complete, so it was not recorded.")
                return labeled() == total
            labels[item_id] = (chosen, "" if new_note == "-" else new_note or note)
            save_labels(labels_path, items, labels)
            following = next_pending(position)
            if following is None:
                say(f"\nAll {total} items are labeled and saved to {labels_path}.\n"
                    "Do not compare with the other labeler until both of you are finished.")
                return True
            position = following
        elif command.lower() == "s" and not argument:
            following = next_pending(position)
            if following is None:
                say("Nothing else is waiting. Revise with b or g <item id>, or q to quit.")
            elif following == position:
                say("That is the only item left; label it, or q to quit.")
            else:
                position = following
        elif command.lower() == "b" and not argument:
            if position == 0:
                say("Already at the first item.")
            else:
                position -= 1
        elif command.lower() == "g" and argument.strip():
            wanted = argument.strip()
            if wanted in ids:
                position = ids.index(wanted)
            else:
                say(f"There is no item {wanted} in this round.")
        elif command.lower() == "q" and not argument:
            say("Progress is saved.")
            return labeled() == total
        else:
            say(HINT)


def _round_id(value: str) -> str:
    if not ROUND_ID.match(value):
        raise argparse.ArgumentTypeError("a round id is lowercase letters, digits and dashes")
    return value


def main(
    argv: list[str] | None = None,
    *,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
    err: Callable[[str], None] | None = None,
) -> int:
    if err is None:
        def err(message: str) -> None:
            print(message, file=sys.stderr)
    parser = argparse.ArgumentParser(
        prog="python -m evaluation.labeling.review",
        description="Record your own labels for a labeling round, one item at a time.",
    )
    parser.add_argument("--round", dest="round_id", type=_round_id, required=True,
                        help="e.g. main-01 or calibration-01")
    parser.add_argument("--labeler", choices=LABELERS, required=True,
                        help="which sheet is yours")
    parser.add_argument("--items", type=Path, default=None,
                        help="override the round's items file (default: the committed one)")
    parser.add_argument("--labels", type=Path, default=None,
                        help="override your label csv (default: labels/<round>.labeler-<a|b>.csv)")
    args = parser.parse_args(argv)
    default_items, default_labels = default_paths(args.round_id, args.labeler)
    items_path = args.items or default_items
    labels_path = args.labels or default_labels

    # a console that cannot encode a character must not crash the session
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        with contextlib.suppress(ValueError, OSError):
            reconfigure(errors="replace")

    try:
        item_ids = read_item_ids(items_path)
        items = json.loads(items_path.read_bytes().decode("utf-8"))
        if labels_path.exists():
            labels = read_labels(labels_path, item_ids, allow_blank=True)
        else:
            labels = {i: ("", "") for i in item_ids}
            labels_path.parent.mkdir(parents=True, exist_ok=True)
            save_labels(labels_path, items, labels)
    except FileNotFoundError as exc:
        err(f"error: cannot find {exc.filename or items_path}")
        return 2
    except (LabelError, OSError, KeyError, json.JSONDecodeError) as exc:
        err(f"error: {exc}")
        return 2

    say(f"Codentry labeling review: round {args.round_id}, labeler {args.labeler.upper()}")
    say(QUESTION)
    say("Choose with 1, 2 or 3; the definitions are in evaluation/labeling/protocol.md.")
    say("Work independently: do not open the other labeler's file or discuss items until "
        "you have both finished.")
    say(f"Saving to {labels_path}  ({sum(1 for v in labels.values() if v[0])} of "
        f"{len(item_ids)} already labeled)")
    try:
        review(items, labels_path, labels, ask=ask, say=say)
    except OSError as exc:
        err(f"error: could not save, your last answer was NOT saved: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
