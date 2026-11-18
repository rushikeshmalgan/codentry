"""The interactive review tool: a labeler records their OWN labels into the existing CSV.

Everything here is synthetic: scripted answers, temporary files, no network. The real
label sheets in evaluation/labeling/labels/ are never written (one test proves it)."""

import hashlib
import json

import pytest
from jsonschema import Draft202012Validator

from evaluation.labeling import agreement, items, review
from evaluation.labeling.agreement import LabelError, read_labels
from evaluation.tests.test_labeling import LABELING, SCHEMA, fake_run


# ---- helpers --------------------------------------------------------------------
def make_round(tmp_path, count=4):
    """(items, items file, a labels path that does not exist yet) for a synthetic round."""
    results, cases = fake_run(tmp_path)
    chosen = items.build_items(results, cases, "rv-01", count, seed=1)
    items_path = tmp_path / "rv-01.items.json"
    items_path.write_text(json.dumps(chosen), encoding="utf-8")
    return chosen, items_path, tmp_path / "mine.csv"


def ids_of(chosen):
    return [i["item_id"] for i in chosen]


def run(items_path, labels_path, answers, extra=()):
    """Run the tool with scripted answers; returns (exit code, everything it said)."""
    said: list[str] = []
    feed = iter(answers)

    def ask(prompt):
        said.append(prompt)
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    argv = ["--round", "rv-01", "--labeler", "a", "--items", str(items_path),
            "--labels", str(labels_path), *extra]
    code = review.main(argv, ask=ask, say=said.append, err=said.append)
    return code, "\n".join(said)


def committed_label_hashes():
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((LABELING / "labels").glob("*.csv"))
    }


# ---- recording the labeler's own choices ------------------------------------------
def test_a_session_records_the_labelers_choices_and_notes_in_the_existing_csv_format(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    code, _ = run(items_path, labels_path,
                  ["1", "", "2", "a note", "3", "", "1", "looked at the docs"])
    assert code == 0
    labels = read_labels(labels_path, ids_of(chosen))  # strict: complete and legal
    assert [labels[i] for i in ids_of(chosen)] == [
        ("real issue", ""), ("not an issue", "a note"), ("unclear", ""),
        ("real issue", "looked at the docs"),
    ]


def test_the_choices_are_one_two_three_or_the_label_text(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["real issue", "", "NOT AN ISSUE", "", "3", "", " 2 ", ""])
    labels = read_labels(labels_path, ids_of(chosen))
    assert [labels[i][0] for i in ids_of(chosen)] == [
        "real issue", "not an issue", "unclear", "not an issue"]


def test_there_is_no_default_pressing_enter_records_nothing(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    code, said = run(items_path, labels_path, ["", "   ", "q"])
    assert code == 0 and "use 1, 2 or 3" in said
    assert read_labels(labels_path, ids_of(chosen), allow_blank=True) == {
        i: ("", "") for i in ids_of(chosen)}


def test_unrecognized_input_is_never_taken_for_a_label(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["maybe", "yes", "4", "real", "q"])
    assert all(label == "" for label, _ in read_labels(
        labels_path, ids_of(chosen), allow_blank=True).values())


def test_the_menu_lists_the_labels_in_protocol_order_and_is_the_same_for_every_item(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    _, said = run(items_path, labels_path, ["q"])
    menu = f"1 = {agreement.LABELS[0]}   2 = {agreement.LABELS[1]}   3 = {agreement.LABELS[2]}"
    assert menu in said
    _, said = run(items_path, labels_path, ["s", "s", "s", "s", "q"])
    assert said.count(menu) >= 4  # every item shows the same menu: nothing is ranked or highlighted
    for word in ("default", "recommend", "suggest", "likely", "probably"):
        assert word not in said.lower(), word


# ---- progress, resume, revising ---------------------------------------------------------
def test_progress_is_saved_after_every_answer_and_a_half_filled_sheet_is_not_a_complete_one(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["1", "", "2", "", "q"])
    ids = ids_of(chosen)
    partial = read_labels(labels_path, ids, allow_blank=True)
    assert [partial[i][0] for i in ids] == ["real issue", "not an issue", "", ""]
    with pytest.raises(LabelError, match="blank"):  # what the report would also refuse
        read_labels(labels_path, ids)


def test_a_stopped_input_stream_keeps_what_was_already_saved(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    code, said = run(items_path, labels_path, ["3", "n1"])  # input ends at the next prompt
    assert code == 0 and "progress is saved" in said.lower()
    assert read_labels(labels_path, ids_of(chosen), allow_blank=True)[chosen[0]["item_id"]] == (
        "unclear", "n1")


def test_a_choice_whose_note_prompt_is_cut_off_is_not_recorded(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["1"])  # input ends at the note prompt
    assert read_labels(labels_path, ids_of(chosen), allow_blank=True)[chosen[0]["item_id"]] == ("", "")


def test_resume_starts_at_the_first_unlabeled_item_and_keeps_existing_labels_and_notes(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["2", "first", "1", "second", "q"])
    code, said = run(items_path, labels_path, ["3", "third", "1", "", "q"])
    assert code == 0 and "2 of 4 already labeled" in said
    labels = read_labels(labels_path, ids_of(chosen))
    assert [labels[i] for i in ids_of(chosen)] == [
        ("not an issue", "first"), ("real issue", "second"), ("unclear", "third"),
        ("real issue", "")]


def test_skip_leaves_an_item_blank_and_comes_back_to_it_last(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    ids = ids_of(chosen)
    run(items_path, labels_path, ["s", "1", "", "2", "", "q"])
    partial = read_labels(labels_path, ids, allow_blank=True)
    assert partial[ids[0]][0] == "" and partial[ids[1]][0] == "real issue"
    assert partial[ids[2]][0] == "not an issue" and partial[ids[3]][0] == ""
    code, _ = run(items_path, labels_path, ["3", "", "1", ""])  # the skipped item, then the last
    assert code == 0
    assert read_labels(labels_path, ids)[ids[0]][0] == "unclear"


def test_skipping_the_only_remaining_item_does_not_loop_or_record_anything(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path, count=3)
    run(items_path, labels_path, ["1", "", "1", ""])
    code, said = run(items_path, labels_path, ["s", "q"])
    assert code == 0 and "only item left" in said
    assert read_labels(labels_path, ids_of(chosen), allow_blank=True)[chosen[2]["item_id"]][0] == ""


def test_back_reopens_the_previous_item_showing_the_labelers_own_answer_for_revising(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    ids = ids_of(chosen)
    # label item 1 with a note, go back from item 2, change the label, keep the note (Enter)
    run(items_path, labels_path, ["1", "my note", "b", "2", "", "q"])
    labels = read_labels(labels_path, ids, allow_blank=True)
    assert labels[ids[0]] == ("not an issue", "my note")


def test_a_note_can_be_cleared_with_a_dash_and_enter_keeps_it(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    ids = ids_of(chosen)
    _, said = run(items_path, labels_path, ["1", "keep me", "b", "1", "-", "q"])
    assert "current label: real issue" in said and "keep me" in said  # their own answer, shown back
    assert read_labels(labels_path, ids, allow_blank=True)[ids[0]] == ("real issue", "")


def test_back_at_the_first_item_stays_put(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    code, said = run(items_path, labels_path, ["b", "q"])
    assert code == 0 and "already at the first item" in said.lower()


def test_goto_jumps_to_an_item_by_id_and_unknown_ids_are_refused(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    ids = ids_of(chosen)
    _, said = run(items_path, labels_path, ["g nope-99", f"g {ids[2]}", "2", "", "q"])
    assert "no item nope-99" in said
    labels = read_labels(labels_path, ids, allow_blank=True)
    assert labels[ids[2]][0] == "not an issue" and labels[ids[0]][0] == ""


def test_a_finished_sheet_can_be_reopened_for_revision(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path, count=3)
    ids = ids_of(chosen)
    run(items_path, labels_path, ["1", "", "1", "", "1", ""])
    code, said = run(items_path, labels_path, [f"g {ids[1]}", "3", "changed my mind", "q"])
    assert code == 0 and "every item already has a label" in said.lower()
    assert read_labels(labels_path, ids)[ids[1]] == ("unclear", "changed my mind")


# ---- what the labeler is shown ------------------------------------------------------------
def test_each_item_is_shown_exactly_as_the_sheet_shows_it(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    _, said = run(items_path, labels_path, ["s", "s", "s", "s", "q"])
    for item in chosen:
        assert items.render_item(item) in said


def test_nothing_hidden_from_labelers_is_ever_shown_or_prompted(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    _, said = run(items_path, labels_path,
                  ["1", "", "g rv-01-02", "b", "s", "2", "", "3", "", "q"])
    for item in chosen:
        assert item["hidden"]["identity_key"] not in said
        assert item["hidden"]["severity"] not in said
    for word in ("severity", "identity", "change_status", "sampled_with_seed", "arm"):
        assert word not in said.lower(), word


# ---- the file it writes ----------------------------------------------------------------------------
def test_a_missing_labels_file_starts_as_the_blank_template(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["q"])
    assert labels_path.read_bytes() == items.blank_label_csv(chosen).encode("utf-8")


def test_the_file_is_lf_utf8_without_a_bom_in_item_order_with_exactly_the_header(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["2", "naïve, \"quoted\" note", "q"])
    raw = labels_path.read_bytes()
    assert b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf")
    lines = raw.decode("utf-8").split("\n")
    assert lines[0] == "item_id,label,note"
    assert [line.split(",")[0] for line in lines[1:-1]] == ids_of(chosen)
    assert read_labels(labels_path, ids_of(chosen), allow_blank=True)[chosen[0]["item_id"]] == (
        "not an issue", "naïve, \"quoted\" note")


def test_every_written_row_validates_against_the_label_schema(tmp_path):
    assert tuple(SCHEMA["$defs"]["label"]["enum"]) == agreement.LABELS  # one source of truth
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["1", "", "2", "n", "3", "", "1", ""])
    validator = Draft202012Validator({**SCHEMA, "oneOf": [{"$ref": "#/$defs/label_row"}]})
    labels = read_labels(labels_path, ids_of(chosen))
    for item_id, (label, note) in labels.items():
        assert list(validator.iter_errors({"item_id": item_id, "label": label, "note": note})) == []


def test_saving_leaves_no_temporary_file_behind(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["1", "", "q"])
    assert sorted(p.name for p in tmp_path.glob("mine*")) == ["mine.csv"]


def test_a_failed_save_stops_loudly_instead_of_pretending_the_answer_was_kept(tmp_path, monkeypatch):
    chosen, items_path, labels_path = make_round(tmp_path)

    def boom(path, items_, labels):
        raise PermissionError("file is open in another program")

    run(items_path, labels_path, ["q"])  # creates the blank template first
    monkeypatch.setattr(review, "save_labels", boom)
    code, said = run(items_path, labels_path, ["1", ""])
    assert code == 2 and "NOT saved" in said and "open in another program" in said


# ---- refusing bad input --------------------------------------------------------------------------------
def test_an_invalid_existing_label_file_is_refused_and_left_byte_for_byte_alone(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    bad = items.blank_label_csv(chosen).replace("rv-01-01,,", "rv-01-01,maybe,", 1)
    labels_path.write_bytes(bad.encode("utf-8"))
    code, said = run(items_path, labels_path, ["1", ""])
    assert code == 2 and "maybe" in said
    assert labels_path.read_bytes() == bad.encode("utf-8")


def test_a_label_file_for_other_items_is_refused(tmp_path):
    chosen, items_path, labels_path = make_round(tmp_path)
    labels_path.write_text("item_id,label,note\nother-01,,\n", encoding="utf-8")
    code, said = run(items_path, labels_path, ["q"])
    assert code == 2 and "missing labels" in said


def test_a_missing_items_file_is_reported(tmp_path):
    code, said = run(tmp_path / "nope.items.json", tmp_path / "x.csv", ["q"])
    assert code == 2 and "nope.items.json" in said


def test_the_labeler_must_be_a_or_b():
    with pytest.raises(SystemExit):
        review.main(["--round", "x", "--labeler", "c"])


# ---- the real sheets -------------------------------------------------------------------------------------
@pytest.mark.parametrize("round_id", ["calibration-01", "main-01"])
@pytest.mark.parametrize("who", ["a", "b"])
def test_default_paths_point_at_the_committed_round_files(round_id, who):
    items_path, labels_path = review.default_paths(round_id, who)
    assert items_path.resolve() == (LABELING / "calibration" / f"{round_id}.items.json").resolve()
    assert labels_path.resolve() == (LABELING / "labels" / f"{round_id}.labeler-{who}.csv").resolve()
    assert items_path.is_file() and labels_path.is_file()


def test_a_session_with_explicit_paths_never_touches_the_committed_label_sheets(tmp_path):
    before = committed_label_hashes()
    chosen, items_path, labels_path = make_round(tmp_path)
    run(items_path, labels_path, ["1", "", "2", "", "3", "", "1", ""])
    assert committed_label_hashes() == before and before  # and there are committed sheets to compare
