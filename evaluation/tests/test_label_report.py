"""The agreement report: per-item agreement, confusion matrix, Cohen's kappa and the list
of disagreements to adjudicate, for two labelers' finished CSVs of one round.

Synthetic rounds only (temp files, no network). The report must refuse an incomplete or
invalid sheet BEFORE printing anything derived from labels."""

import csv
import json
import random

import pytest

from evaluation.labeling import agreement, items, report
from evaluation.tests.test_labeling import fake_run

A5 = ["real issue", "real issue", "not an issue", "not an issue", "unclear"]
B5 = ["real issue", "not an issue", "not an issue", "not an issue", "not an issue"]
# observed agreement 0.6; chance = (2/5)(1/5) + (2/5)(4/5) = 0.4; kappa = 0.2 / 0.6 = 1/3
# (worked by hand here, independently of agreement.compare)


# ---- helpers --------------------------------------------------------------------
def make_round(tmp_path, count=5, round_id="rv-01"):
    results, cases = fake_run(tmp_path)
    chosen = items.build_items(results, cases, round_id, count, seed=1)
    items_path = tmp_path / f"{round_id}.items.json"
    items_path.write_text(json.dumps(chosen), encoding="utf-8")
    return chosen, items_path


def write_sheet(path, chosen, labels, notes=None):
    notes = notes or {}
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["item_id", "label", "note"])
        for item, label in zip(chosen, labels, strict=True):
            writer.writerow([item["item_id"], label, notes.get(item["item_id"], "")])
    return path


def run_report(capsys, tmp_path, chosen_items_path, a_path, b_path, round_id="rv-01", extra=()):
    code = report.main(["--round", round_id, "--items", str(chosen_items_path),
                        "--a", str(a_path), "--b", str(b_path), *extra])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def finished_pair(tmp_path, a=A5, b=B5, notes_a=None, notes_b=None, round_id="rv-01"):
    chosen, items_path = make_round(tmp_path, count=len(a), round_id=round_id)
    pa = write_sheet(tmp_path / "a.csv", chosen, a, notes_a)
    pb = write_sheet(tmp_path / "b.csv", chosen, b, notes_b)
    return chosen, items_path, pa, pb


# ---- refusing before revealing anything ----------------------------------------------
def test_an_incomplete_sheet_is_refused_and_nothing_derived_from_labels_is_printed(tmp_path, capsys):
    chosen, items_path = make_round(tmp_path)
    pa = write_sheet(tmp_path / "a.csv", chosen, A5, {chosen[0]["item_id"]: "SECRET-NOTE-A"})
    pb = write_sheet(tmp_path / "b.csv", chosen, ["real issue", "", "not an issue", "", "unclear"])
    code, out, err = run_report(capsys, tmp_path, items_path, pa, pb)
    assert code == 2 and out == ""  # not one line on stdout
    assert "labeler B" in err and "incomplete" in err and "2 of 5" in err
    assert chosen[1]["item_id"] in err  # points at the first item still to do
    assert "SECRET-NOTE-A" not in err and "kappa" not in err.lower()


def test_when_both_sheets_are_incomplete_both_are_named(tmp_path, capsys):
    chosen, items_path = make_round(tmp_path)
    pa = write_sheet(tmp_path / "a.csv", chosen, ["", "", "", "", ""])
    pb = write_sheet(tmp_path / "b.csv", chosen, ["real issue", "", "", "", ""])
    code, out, err = run_report(capsys, tmp_path, items_path, pa, pb)
    assert code == 2 and out == "" and "labeler A" in err and "labeler B" in err
    assert "5 of 5" in err and "4 of 5" in err


def test_a_blank_template_is_refused_like_any_incomplete_sheet(tmp_path, capsys):
    chosen, items_path = make_round(tmp_path)
    blank = tmp_path / "blank.csv"
    blank.write_text(items.blank_label_csv(chosen), encoding="utf-8")
    code, out, err = run_report(capsys, tmp_path, items_path, blank, blank)
    assert code == 2 and out == "" and "incomplete" in err


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda rows: rows.__setitem__(0, ["rv-01-01", "maybe", ""]), "maybe"),
        (lambda rows: rows.__setitem__(0, ["rv-01-01", "Real Issue", ""]), "Real Issue"),
        (lambda rows: rows.append(["rv-01-99", "unclear", ""]), "unknown items rv-01-99"),
        (lambda rows: rows.append(["rv-01-01", "unclear", ""]), "more than once"),
        (lambda rows: rows.pop(), "missing labels"),
    ],
)
def test_an_invalid_sheet_is_refused_with_a_message_naming_the_problem(tmp_path, capsys, mutate, message):
    chosen, items_path = make_round(tmp_path)
    pa = write_sheet(tmp_path / "a.csv", chosen, A5)
    rows = [[c["item_id"], label, ""] for c, label in zip(chosen, B5, strict=True)]
    mutate(rows)
    pb = tmp_path / "b.csv"
    with pb.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["item_id", "label", "note"])
        writer.writerows(rows)
    code, out, err = run_report(capsys, tmp_path, items_path, pa, pb)
    assert code == 2 and out == "" and message in err and "b.csv" in err


def test_a_wrong_header_or_missing_file_is_refused(tmp_path, capsys):
    chosen, items_path = make_round(tmp_path)
    pa = write_sheet(tmp_path / "a.csv", chosen, A5)
    bad = tmp_path / "b.csv"
    bad.write_text("id,label,note\n", encoding="utf-8")
    code, out, err = run_report(capsys, tmp_path, items_path, pa, bad)
    assert code == 2 and out == "" and "header" in err
    code, out, err = run_report(capsys, tmp_path, items_path, pa, tmp_path / "missing.csv")
    assert code == 2 and out == "" and "missing.csv" in err


# ---- the numbers -----------------------------------------------------------------------
def test_the_figures_match_a_hand_computed_example(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path)
    code, out, err = run_report(capsys, tmp_path, items_path, pa, pb)
    assert code == 0 and err == ""
    assert "Items: 5" in out
    assert "Raw agreement: 0.600 (3 of 5)" in out
    assert "Cohen's kappa, 3 labels: 0.333" in out


def test_the_figures_are_exactly_what_agreement_compare_computes(tmp_path, capsys):
    rng = random.Random(7)
    a = [rng.choice(agreement.LABELS) for _ in range(8)]
    b = [rng.choice(agreement.LABELS) for _ in range(8)]
    chosen, items_path, pa, pb = finished_pair(tmp_path, a=a, b=b)
    ids = [i["item_id"] for i in chosen]
    result = agreement.compare(
        agreement.read_labels(pa, ids), agreement.read_labels(pb, ids), ids)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)

    def shown(value):
        return "undefined" if value is None else f"{value:.3f}"

    assert f"Raw agreement: {shown(result.observed)}" in out
    assert f"Cohen's kappa, 3 labels: {shown(result.kappa)}" in out
    assert (f"Cohen's kappa, `unclear` merged into `not an issue`: "
            f"{shown(result.kappa_unclear_as_not_an_issue)}") in out


def test_the_confusion_matrix_has_labeler_a_in_rows_and_labeler_b_in_columns(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    assert "| A \\ B | real issue | not an issue | unclear | total |" in out
    assert "| real issue | 1 | 1 | 0 | 2 |" in out
    assert "| not an issue | 0 | 2 | 0 | 2 |" in out
    assert "| unclear | 0 | 1 | 0 | 1 |" in out
    assert "| total | 1 | 4 | 0 | 5 |" in out


def test_each_labelers_label_counts_are_shown_next_to_kappa(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    assert "| real issue | 2 | 1 |" in out
    assert "| not an issue | 2 | 4 |" in out
    assert "| unclear | 1 | 0 |" in out


def test_every_item_appears_in_the_per_item_table_with_both_labels_and_whether_they_agree(tmp_path, capsys):
    chosen, items_path, pa, pb = finished_pair(tmp_path)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    table = [line for line in out.splitlines() if line.startswith("| rv-01-")]
    assert [line.split("|")[1].strip() for line in table] == [i["item_id"] for i in chosen]
    assert table[0] == "| rv-01-01 | real issue | real issue | yes |"
    assert table[1] == "| rv-01-02 | real issue | not an issue | **no** |"
    assert table[4] == "| rv-01-05 | unclear | not an issue | **no** |"


def test_undefined_kappa_is_said_to_be_undefined_not_zero_or_one(tmp_path, capsys):
    same = ["real issue"] * 5
    _, items_path, pa, pb = finished_pair(tmp_path, a=same, b=same)
    code, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    assert code == 0 and "Cohen's kappa, 3 labels: undefined" in out
    assert "Raw agreement: 1.000 (5 of 5)" in out and "no disagreements" in out.lower()


def test_a_heavily_skewed_labeler_triggers_the_skew_warning(tmp_path, capsys):
    a = ["not an issue"] * 5
    b = ["not an issue"] * 4 + ["real issue"]
    _, items_path, pa, pb = finished_pair(tmp_path, a=a, b=b)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    assert "labeler A used `not an issue` for 100% of the items" in out
    assert "labeler B used `not an issue` for 80% of the items" in out


def test_an_even_spread_has_no_skew_warning(tmp_path, capsys):
    spread_a = ["real issue", "real issue", "not an issue", "not an issue", "unclear", "unclear"]
    spread_b = ["real issue", "not an issue", "not an issue", "real issue", "unclear", "unclear"]
    _, items_path, pa, pb = finished_pair(tmp_path, a=spread_a, b=spread_b)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    assert "used `" not in out.split("## Label counts")[0]  # no "labeler X used ..." warning


# ---- what the humans need to adjudicate -------------------------------------------------
def test_each_disagreement_shows_the_code_both_labels_and_both_notes(tmp_path, capsys):
    notes_a = {"rv-01-02": "A: intentional, see the \"docs\" | table"}
    notes_b = {"rv-01-02": "B: looks wrong\nsecond line", "rv-01-01": "B agrees here"}
    chosen, items_path, pa, pb = finished_pair(tmp_path, notes_a=notes_a, notes_b=notes_b)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    section = out.split("## Disagreements to adjudicate")[1]
    for position in (1, 4):  # rv-01-02 and rv-01-05 disagree
        assert items.render_item(chosen[position]) in section
    assert "A: intentional, see the \"docs\" | table" in section
    assert "B: looks wrong" in section and "second line" in section
    assert "**Labeler A:** real issue" in section and "**Labeler B:** not an issue" in section


def test_items_the_labelers_agreed_on_are_not_repeated_in_the_disagreement_section(tmp_path, capsys):
    chosen, items_path, pa, pb = finished_pair(tmp_path, notes_b={"rv-01-01": "B agrees here"})
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    section = out.split("## Disagreements to adjudicate")[1]
    for position in (0, 2, 3):
        assert items.render_item(chosen[position]) not in section
    assert "B agrees here" not in section


def test_the_report_says_how_the_disagreements_are_to_be_resolved(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    assert "protocol.md" in out and "untouched" in out and "does not write" in out


def test_hidden_fields_never_appear_in_the_report(tmp_path, capsys):
    chosen, items_path, pa, pb = finished_pair(tmp_path)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    for item in chosen:
        assert item["hidden"]["identity_key"] not in out
    for word in ("severity", "identity_key", "change_status", "sampled_with_seed"):
        assert word not in out


# ---- framing: practice vs reported, and honesty about uncertainty ---------------------------
def test_a_calibration_round_is_marked_as_practice_not_a_reported_figure(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path, round_id="calibration-01")
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb, round_id="calibration-01")
    assert "practice round" in out.lower() and "not a reported figure" in out.lower()


def test_a_main_round_is_not_marked_as_practice(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path, round_id="main-01")
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb, round_id="main-01")
    assert "practice round" not in out.lower()


def test_the_interval_caveat_is_stated_and_no_customary_wording_is_used(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path)
    _, out, _ = run_report(capsys, tmp_path, items_path, pa, pb)
    assert "interval" in out and "wide" in out
    assert "substantial agreement" not in out.lower()
    assert "no interval is computed" in out


# ---- output ------------------------------------------------------------------------------------
def test_out_writes_the_same_report_as_utf_8_with_lf(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path, notes_a={"rv-01-02": "naïve — note"})
    target = tmp_path / "out" / "report.md"
    code, out, _ = run_report(capsys, tmp_path, items_path, pa, pb, extra=["--out", str(target)])
    assert code == 0
    raw = target.read_bytes()
    assert b"\r" not in raw and raw.decode("utf-8").rstrip("\n") == out.rstrip("\n")
    assert "naïve — note" in raw.decode("utf-8")


def test_the_report_changes_no_label_file(tmp_path, capsys):
    _, items_path, pa, pb = finished_pair(tmp_path)
    before = (pa.read_bytes(), pb.read_bytes())
    run_report(capsys, tmp_path, items_path, pa, pb)
    assert (pa.read_bytes(), pb.read_bytes()) == before


# ---- the committed round ----------------------------------------------------------------------------
@pytest.mark.parametrize("round_id", ["calibration-01", "main-01"])
def test_default_paths_point_at_the_committed_round_and_both_label_sheets(round_id):
    items_path, a_path, b_path = report.default_paths(round_id)
    assert items_path.is_file() and a_path.is_file() and b_path.is_file()
    assert a_path.name == f"{round_id}.labeler-a.csv" and b_path.name == f"{round_id}.labeler-b.csv"


@pytest.mark.parametrize("round_id", ["calibration-01", "main-01"])
def test_the_committed_sheets_are_either_refused_as_incomplete_or_reported_on(round_id, capsys):
    """Holds for the blank templates today and for finished sheets later: the report
    never fabricates a figure from sheets that are not both complete."""
    code = report.main(["--round", round_id])
    captured = capsys.readouterr()
    if code == 2:
        assert captured.out == "" and "incomplete" in captured.err
    else:
        assert code == 0 and "Cohen's kappa" in captured.out
