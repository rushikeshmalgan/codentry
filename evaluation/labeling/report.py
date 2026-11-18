"""The agreement report for a finished labeling round: what the two labelers need in front
of them to adjudicate.

    python -m evaluation.labeling.report --round main-01 [--out report.md]

Given both labelers' CSVs it prints (markdown): raw agreement and Cohen's kappa (3 labels,
and with `unclear` merged into `not an issue`), each labeler's label counts, the confusion
matrix, a per-item agree/disagree table, and, for every disagreement, the item as the sheet
shows it with both labels and both notes side by side.

All figures come from `agreement.compare` (kappa itself from `metrics.stats`); nothing here
recomputes them. The report is a view for the humans' discussion: it never writes a label
file, an adjudication or a resolved label, and it chooses nothing.

It REFUSES (exit 2, nothing on stdout) unless both sheets are complete and legal, and says
which labeler is unfinished. That keeps protocol rule 2 intact: it cannot be used to peek at
the other labeler's half-finished answers, and a blank label is never counted or skipped.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from evaluation.labeling import agreement
from evaluation.labeling.agreement import LABELS, LabelError, read_item_ids, read_labels
from evaluation.labeling.items import render_item
from evaluation.labeling.review import default_paths as sheet_paths

ROUND_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SKEW_SHARE = 0.8  # warn when a labeler gave one label to at least this share of the items


def default_paths(round_id: str) -> tuple[Path, Path, Path]:
    """(items file, labeler A's csv, labeler B's csv) for a committed round."""
    items_path, a_path = sheet_paths(round_id, "a")
    return items_path, a_path, sheet_paths(round_id, "b")[1]


def read_finished(path: Path, item_ids: list[str], who: str) -> dict[str, tuple[str, str]]:
    """A complete, legal sheet or a LabelError that says what is wrong with it."""
    labels = read_labels(path, item_ids, allow_blank=True)  # structure and illegal labels
    blank = [i for i in item_ids if not labels[i][0]]
    if blank:
        raise LabelError(
            f"labeler {who.upper()}'s sheet ({path.name}) is incomplete: {len(blank)} of "
            f"{len(item_ids)} items have no label yet (the first is {blank[0]}). Both "
            "labelers must finish the whole round before agreement is computed."
        )
    return labels


def _fmt(value: float | None) -> str:
    return "undefined" if value is None else f"{value:.3f}"


def _quoted(note: str) -> str:
    if not note.strip():
        return "  (no note)"
    return "\n".join(f"  > {line}" for line in note.strip().splitlines())


def build_report(
    round_id: str,
    items: list[dict[str, Any]],
    labels_a: dict[str, tuple[str, str]],
    labels_b: dict[str, tuple[str, str]],
) -> str:
    ids = [item["item_id"] for item in items]
    result = agreement.compare(labels_a, labels_b, ids)
    n = result.n
    out = [f"# Agreement report: {round_id}", ""]
    if round_id.startswith("calibration"):
        out += [
            "> **This is a practice round, not a reported figure.** Calibration labels are "
            "practice: the discussion afterwards changes how you label (protocol.md, "
            "Procedure).",
            "",
        ]

    out += [
        "## Summary", "",
        f"- Items: {n}",
        f"- Raw agreement: {_fmt(result.observed)} ({n - len(result.disagreements)} of {n})",
        f"- Cohen's kappa, 3 labels: {_fmt(result.kappa)}",
        f"- Cohen's kappa, `unclear` merged into `not an issue`: "
        f"{_fmt(result.kappa_unclear_as_not_an_issue)}",
        f"- Disagreements to adjudicate: {len(result.disagreements)}",
    ]
    for who, labels in (("A", labels_a), ("B", labels_b)):
        for label in LABELS:
            count = sum(1 for i in ids if labels[i][0] == label)
            if n and count >= SKEW_SHARE * n:
                out.append(
                    f"- Warning: labeler {who} used `{label}` for {count / n:.0%} of the "
                    "items, so kappa can be low, or undefined, even when raw agreement is "
                    "high. Read it together with the counts below."
                )
    out.append("")
    if result.kappa is None or result.kappa_unclear_as_not_an_issue is None:
        out += [
            "Kappa is *undefined* when it has nothing to measure (no items, or both labelers "
            "used one single identical label for everything). It is not 0 and not 1.",
            "",
        ]
    out += [
        f"With {n} items the interval around kappa is wide, and no interval is computed by "
        "this report. Quote kappa with the raw agreement and the counts, and do not lean on a "
        "verbal scale for it (protocol.md, Agreement).",
        "",
    ]

    out += ["## Label counts", "", "| label | labeler A | labeler B |", "|---|---|---|"]
    for label in LABELS:
        count_a = sum(1 for i in ids if labels_a[i][0] == label)
        count_b = sum(1 for i in ids if labels_b[i][0] == label)
        out.append(f"| {label} | {count_a} | {count_b} |")
    out += [f"| total | {n} | {n} |", ""]

    out += [
        "## Confusion matrix (rows: labeler A, columns: labeler B)", "",
        "| A \\ B | " + " | ".join(LABELS) + " | total |",
        "|---|" + "---|" * (len(LABELS) + 1),
    ]
    for row in LABELS:
        cells = [result.confusion.get((row, col), 0) for col in LABELS]
        out.append(f"| {row} | " + " | ".join(str(c) for c in cells) + f" | {sum(cells)} |")
    column_totals = [sum(result.confusion.get((row, col), 0) for row in LABELS) for col in LABELS]
    out += ["| total | " + " | ".join(str(c) for c in column_totals) + f" | {n} |", ""]

    out += ["## Per item", "", "| item | labeler A | labeler B | agree |", "|---|---|---|---|"]
    disagreeing = set(result.disagreements)
    for item_id in ids:
        verdict = "**no**" if item_id in disagreeing else "yes"
        out.append(f"| {item_id} | {labels_a[item_id][0]} | {labels_b[item_id][0]} | {verdict} |")
    out.append("")

    out += ["## Disagreements to adjudicate", ""]
    if not disagreeing:
        out.append("There are no disagreements: the labelers gave the same label to every item.")
    else:
        out.append(
            "Settle each by discussion, as protocol.md (Resolution) describes: both original "
            "labeler files stay untouched, and an item the pair cannot settle becomes "
            "`unclear`. This report does not write an adjudication file or choose a label."
        )
        by_id = {item["item_id"]: item for item in items}
        for item_id in result.disagreements:
            label_a, note_a = labels_a[item_id]
            label_b, note_b = labels_b[item_id]
            out += [
                render_item(by_id[item_id]).rstrip("\n"), "",
                f"- **Labeler A:** {label_a}", _quoted(note_a),
                f"- **Labeler B:** {label_b}", _quoted(note_b), "",
            ]
    return "\n".join(out).rstrip("\n") + "\n"


def _round_id(value: str) -> str:
    if not ROUND_ID.match(value):
        raise argparse.ArgumentTypeError("a round id is lowercase letters, digits and dashes")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evaluation.labeling.report",
        description="Agreement report for a round both labelers have finished.",
    )
    parser.add_argument("--round", dest="round_id", type=_round_id, required=True)
    parser.add_argument("--items", type=Path, default=None, help="override the items file")
    parser.add_argument("--a", type=Path, default=None, help="override labeler A's csv")
    parser.add_argument("--b", type=Path, default=None, help="override labeler B's csv")
    parser.add_argument("--out", type=Path, default=None, help="also write the report here")
    args = parser.parse_args(argv)
    default_items, default_a, default_b = default_paths(args.round_id)
    items_path = args.items or default_items
    a_path, b_path = args.a or default_a, args.b or default_b

    try:
        ids = read_item_ids(items_path)
        items = json.loads(items_path.read_bytes().decode("utf-8"))
    except FileNotFoundError as exc:
        print(f"error: cannot find {exc.filename or items_path}", file=sys.stderr)
        return 2
    except (LabelError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    sheets: dict[str, dict[str, tuple[str, str]]] = {}
    problems: list[str] = []
    for who, path in (("a", a_path), ("b", b_path)):
        try:
            sheets[who] = read_finished(path, ids, who)
        except FileNotFoundError as exc:
            problems.append(f"cannot find {exc.filename or path}")
        except (LabelError, OSError) as exc:
            problems.append(str(exc))
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        return 2

    text = build_report(args.round_id, items, sheets["a"], sheets["b"])
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        with contextlib.suppress(ValueError, OSError):
            reconfigure(errors="replace")
    sys.stdout.write(text)
    if args.out is not None:
        try:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(text.encode("utf-8"))
        except OSError as exc:
            print(f"error: could not write {args.out}: {exc}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
