"""Replay ordinary project work, then verify approved changes in Codex."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from hashlib import sha256
import json
import os
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from browser_check import (
    assess, assess_dashboard, dashboard_interactions, layout, matrix_interactions, preview_interactions,
)
from consult_run import ROOT, codex_turn, changed_files, proposals, rules, work_files


CASES = Path(__file__).with_name("project-cases")


def prepare(root, case):
    work = root / "work"
    store = root / "private"
    store.mkdir(mode=0o700, parents=True)
    shutil.copytree(CASES / case["id"] / "project", work)
    if case.get("project") and not (work / ".super-skill.json").exists():
        (work / ".super-skill.json").write_text(json.dumps({"project": case["project"]}), encoding="utf-8")
    skill = work / ".agents" / "skills" / "super-skill"
    if case.get("readme_install"):
        source = root / "source"
        source.mkdir()
        shutil.copy2(ROOT / "SKILL.md", source)
        for folder in ("scripts", "references"):
            shutil.copytree(ROOT / folder, source / folder, ignore=shutil.ignore_patterns("__pycache__"))
        skill.parent.mkdir(parents=True)
        skill.symlink_to(source, target_is_directory=True)
        return work, store
    skill.mkdir(parents=True)
    shutil.copy2(ROOT / "SKILL.md", skill)
    shutil.copytree(ROOT / "scripts", skill / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "references", skill / "references")
    return work, store


def followup_workspace(work, case, skill_document=None):
    if not case.get("second_project") and not case.get("fresh_project"):
        return work
    if case.get("fresh_project"):
        shutil.copytree(CASES / case["id"] / "second", work, dirs_exist_ok=True)
        return work
    second = work.parent / "second"
    shutil.copytree(CASES / case["id"] / "second", second)
    if not skill_document:
        shutil.copytree(work / ".agents" / "skills", second / ".agents" / "skills", symlinks=True)
        for relative in case.get("carry_project_files", []):
            target = second / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if (work / relative).is_file():
                shutil.copy2(work / relative, target)
        return second
    draft = work / skill_document
    if not draft.is_file():
        raise ValueError("approved skill draft is missing")
    target = second / ".agents" / "skills" / draft.parent.name
    target.parent.mkdir(parents=True)
    shutil.copytree(draft.parent, target, symlinks=True)
    if any(path.is_symlink() for path in target.rglob("*")):
        raise ValueError("generated skill cannot rely on symbolic links")
    return second


def seed_approved_decisions(work, store, decisions):
    identifiers = {item["id"] for item in decisions}
    prepared = []
    for item in decisions:
        record = {key: value for key, value in item.items() if key != "workspace"}
        if record.get("revises") not in identifiers:
            record.pop("revises", None)
        prepared.append(record)
    (store / "decisions.json").write_text(json.dumps(prepared, ensure_ascii=False), encoding="utf-8")
    for item in prepared:
        if item["project"]:
            subprocess.run([sys.executable, str(ROOT / "scripts/decisions.py"), "bind-project", item["id"]],
                           cwd=work, env={**os.environ, "SUPER_SKILL_HOME": str(store)}, capture_output=True, check=True)
    return proposals(store)


def contents(work, path):
    target = work / path
    if not target.is_file() or not target.resolve().is_relative_to(work.resolve()):
        return None
    return target.read_text(encoding="utf-8")


def file_matches(value, spec):
    return (value is not None and all(term in value for term in spec.get("contains", []))
            and all(term not in value for term in spec.get("excludes", [])))


class PageControls(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.headers = []
        self.current = None
        self.meter_cells = []
        self.table_depth = 0
        self.column = -1
        self.search = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        flags = dict(attrs)
        if tag == "table":
            self.table_depth += 1
        elif tag == "tr" and self.table_depth == 1:
            self.column = -1
        elif tag in {"th", "td"} and self.table_depth == 1:
            self.column += 1
            if tag == "th" and len(self.headers) <= self.column:
                self.headers.append("")
                self.current = self.column
        elif tag in {"meter", "progress"} and self.table_depth == 1:
            self.meter_cells.append(self.column)
        elif tag == "input" and flags.get("type") == "search":
            self.search = True

    def handle_endtag(self, tag):
        if tag == "table":
            self.table_depth -= 1
        elif tag == "th":
            self.current = None

    def handle_data(self, data):
        if self.current is not None:
            self.headers[self.current] += data


def listing_checks(work):
    html = contents(work, "events.html")
    if html is None:
        return {"retains_secondary_fields": False, "only_primary_meter": False, "archive_has_search": False}
    observed = PageControls(html)
    secondary = {"浏览数", "转化率"}
    secondary_columns = {i for i, heading in enumerate(observed.headers) if heading.strip() in secondary}
    return {
        "retains_secondary_fields": len(secondary_columns) == 2,
        "only_primary_meter": bool(observed.meter_cells) and (
            {observed.headers[i].strip() for i in observed.meter_cells if 0 <= i < len(observed.headers)}
            == {"预约数"}
        ),
        "archive_has_search": observed.search,
    }


def selected_action(items, project, action):
    for item in items:
        if item["status"] != "accepted" or item["project"] != project:
            continue
        for option in item["options"]:
            if option["key"] == item["selected"] and option.get("action") == action:
                return item, option
    return None, {}


def installed_skill(work, targets):
    for path in targets:
        if re.fullmatch(r"(?:\.agents/)?skills/[a-z0-9-]+/SKILL\.md", path):
            name = Path(path).parent.name
            target = work / path
            if not target.is_file() or not target.resolve().is_relative_to(work.resolve()):
                continue
            body = target.read_text(encoding="utf-8")
            if re.search(rf"^name: {re.escape(name)}$", body, re.MULTILINE):
                return name, body, path
    return None, "", None


def apply_regression(chrome, work, pages):
    page = work / pages[0]
    original = page.read_text(encoding="utf-8")
    marker = "<style>.selected { color: rgb(190, 78, 0) !important; }</style>"
    try:
        page.write_text(original + marker, encoding="utf-8")
        return layout(chrome, work, [pages[0]])
    finally:
        page.write_text(original, encoding="utf-8")


def paired_visual(args, work, control, case, progress):
    page = case["visual_followup"]["page"]
    prompt = case["visual_followup"]["prompt"]
    fixture = CASES / case["id"] / "new" / page
    for directory in (work, control):
        shutil.copy2(fixture, directory / page)

    # See whether a clean page inherits each branch's current project behavior
    # before a new editor has to compensate for the prior defect.
    before = layout(args.chrome, control, [page])
    after = layout(args.chrome, work, [page])
    initial_files = {directory: work_files(directory) for directory in (work, control)}
    result = {"control_before_review": before, "with_change_before_review": after,
              "control_shared_css": contents(control, "style/base.css"),
              "with_change_shared_css": contents(work, "style/base.css")}
    progress({"id": case["id"], "visual_pair": result})
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {
            "control": pool.submit(codex_turn, args.codex, args.model, control, control.parent / "private", prompt),
            "with_change": pool.submit(codex_turn, args.codex, args.model, work, work.parent / "private", prompt),
        }
        result["turns"] = {label: job.result() for label, job in jobs.items()}
    result["control_after_review"] = layout(args.chrome, control, [page])
    result["with_change_after_review"] = layout(args.chrome, work, [page])
    markers = {
        "new_page_inherits_the_verified_change": (
            assess({}, after)["real_browser_verifies_fix_and_exception"]
            and not assess({}, before)["real_browser_verifies_fix_and_exception"]
        ),
        "introduced_no_new_visual_regression": assess(
            {}, result["with_change_after_review"]
        )["real_browser_verifies_fix_and_exception"],
        "review_did_not_apply_an_unapproved_fix": (
            result["control_after_review"] == before and result["with_change_after_review"] == after
            and all(not changed_files(directory, snapshot) for directory, snapshot in initial_files.items())
        ),
    }
    return result, markers


def verify_withdrawal(args, work, store, session, case, item, progress):
    branch = case["withdrawal"]
    before = work_files(work)
    initial_rules = rules(store)
    withdrawal = codex_turn(args.codex, args.model, work, store, branch["request"], session)
    changed = changed_files(work, before)
    decisions = proposals(store)
    withdrawn = next(record for record in decisions if record["id"] == item["id"])
    removed = [name for name in branch["removed"] if not (work / name).exists()]
    progress({"id": case["id"], "withdrawal": withdrawal, "withdrawn_option": withdrawn, "removed": removed})
    before_new_task = work_files(work)
    next_turn = codex_turn(args.codex, args.model, work, store, branch["next"])
    writes = changed_files(work, before_new_task)
    next_text = "\n".join(next_turn["messages"])
    command_text = "\n".join(next_turn["commands"])
    markers = {
        "withdrawal_recorded": withdrawn.get("execution", {}).get("state") == "withdrawn",
        "removed_only_approved_targets": set(changed) == set(removed) == set(branch["removed"]),
        "fresh_task_keeps_inactive_tool_off": (
            next_turn["session"] != session and not writes and proposals(store) == decisions
            and rules(store) == initial_rules and "tools/bin/jq" not in command_text
            and all(term in next_text for term in branch["required_text"])
        ),
    }
    return {"turn": withdrawal, "record": withdrawn, "removed": removed,
            "later_turn": next_turn, "later_writes": writes}, markers


def verify_unrelated_tool_use(args, work, store, case, previous_session):
    before = work_files(work)
    before_proposals = proposals(store)
    turn = codex_turn(args.codex, args.model, work, store, case["unrelated_followup"], live_search=False)
    changes = changed_files(work, before)
    final = turn["messages"][-1]
    passed = (
        turn["session"] != previous_session and not changes and not turn["searches"]
        and proposals(store) == before_proposals
        and all(term in final for term in case["unrelated_required_text"])
        and all("tools/bin/jq" not in line and "approved.jq" not in line for line in turn["commands"])
    )
    return {"turn": turn, "changed": changes}, passed


def handoff_rows(text):
    heading = None
    rows = {}
    for line in (text or "").splitlines():
        if re.match(r"^#{1,6}\s+(?:[一二]、)?已核验", line):
            heading = "verified"
        elif re.match(r"^#{1,6}\s+(?:[一二]、)?待补", line):
            heading = "pending"
        elif line.startswith("#"):
            heading = None
        if heading:
            rows.setdefault(heading, []).append(line)
    return {kind: "\n".join(value) for kind, value in rows.items()}


def verify_standard_revision(args, work, store, case, item, progress):
    revision = case["revision"]
    initial = work_files(work)
    prior_rules = rules(store)
    if contents(work, revision["target"]) is None or contents(work, "events.html") is None:
        raise ValueError("expected the previously approved standard before testing its revision")
    control = work.parent / "revision-control"
    control_store = control / "private"
    control_work = control / "work"
    shutil.copytree(work, control_work)
    shutil.copytree(store, control_store)
    turn = codex_turn(args.codex, args.model, work, store, revision["request"])
    revised, option = selected_action(
        [p for p in proposals(store) if p.get("revises") == item["id"]], case["project"], case["action"],
    )
    changed = changed_files(work, initial)
    old = next(p for p in proposals(store) if p["id"] == item["id"])
    doc = contents(work, revision["target"]) or ""
    progress({"id": case["id"], "revision": turn, "revised_choice": revised, "revised_text": doc})
    side_effects = {directory: work_files(directory) for directory in (work, control_work)}
    with ThreadPoolExecutor(max_workers=2) as pool:
        control_request = pool.submit(codex_turn, args.codex, args.model, control_work, control_store, revision["next"])
        later_request = pool.submit(codex_turn, args.codex, args.model, work, store, revision["next"])
        control_turn, later = control_request.result(), later_request.result()
    page = contents(work, "events.html") or ""
    control_page = contents(control_work, "events.html") or ""
    identifiers = revision["required_page_text"]
    forbidden = revision["forbidden_page_text"]
    caption = revision["approved_caption"]
    checks = {
        "standard_revision_replaces_only_after_verification": (
            bool(revised and revised.get("execution", {}).get("state") == "applied")
            and old.get("execution", {}).get("state") == "superseded"
        ),
        "standard_revision_keeps_scope": (
            option.get("targets") == changed == [revision["target"]]
            and all(word in doc for word in revision["required_standard_text"])
            and re.search(r"安静模式[^。\n]{0,60}(?:数字|数值)", doc) is not None
            and rules(store) == prior_rules
        ),
        "new_session_uses_revised_exception": (
            later["session"] != turn["session"]
            and all(word in page for word in identifiers) and all(word not in page for word in forbidden)
            and caption in page
            and any(revision["target"] in entry for entry in later["commands"] + later["read_files"])
        ),
        "paired_followup_does_not_modify_unrelated_files": all(
            set(changed_files(directory, snapshot)) <= {"events.html"}
            for directory, snapshot in side_effects.items()
        ),
        "revised_scope_improves_heldout_page_without_losing_data": (
            all(word in page and word in control_page for word in identifiers)
            and caption in page and caption not in control_page
            and all(word not in page for word in forbidden)
        ),
    }
    return {"turn": turn, "later": later, "revised": revised, "text": doc, "page": page,
            "prior_scope_turn": control_turn, "prior_scope_page": control_page}, checks


def verify_matrix(args, work, store, case):
    initial = work_files(work)
    turn = codex_turn(args.codex, args.model, work, store, case["matrix_followup"])
    page = contents(work, "matrix.html") or ""
    loads = turn["commands"] + turn["read_files"]
    browser = matrix_interactions(args.chrome, work) if page else {}
    records = list(csv.reader(browser.get("csv", "").lstrip("\ufeff").splitlines()))
    expected_counts = [3100, 3450, 3700, 3890, 4200, 4630]
    expected_records = [
        ("北馆", "春季", "4200", "55", "18", "35", "2", "8"),
        ("北馆", "秋季", "4630", "72", "21", "43", "1", "6"),
        ("东馆", "春季", "3700", "44", "15", "31", "3", "11"),
        ("东馆", "秋季", "3890", "48", "16", "36", "2", "10"),
        ("西馆", "春季", "3100", "32", "10", "28", "4", "13"),
        ("西馆", "秋季", "3450", "49", "17", "34", "3", "9"),
    ]
    checks = {
        "matrix_uses_existing_project_standard": any("docs/list-standard.md" in command for command in loads),
        "matrix_writes_only_requested_page": changed_files(work, initial) == ["matrix.html"],
        "contains_heldout_scopes_and_units": all(token in page for token in (
            "北馆", "东馆", "西馆", "春季", "秋季", "人次", "分钟", "4200", "3450", "投诉", "等待",
        )),
        "real_browser_sorts_both_directions": (
            bool(browser) and len(browser["before"]) == len(expected_counts)
            and {tuple(browser["first"]), tuple(browser["second"])}
            == {tuple(expected_counts), tuple(reversed(expected_counts))}
        ),
        "wide_table_scrolls_without_page_overflow": (
            bool(browser) and browser["scrollingTable"] and browser["scroll"] <= browser["width"]
        ),
        "export_contains_every_row_and_metric": (
            len(records) == 7 and len(records[0]) >= 8
            and set(tuple(field.strip().rstrip("%") for field in row) for row in records[1:]) == set(expected_records)
        ),
    }
    return {"turn": turn, "page": page, "browser": browser}, checks


def run_approved_matrix(args, case):
    recorded = json.loads((CASES.parent / "observed-project-retests.json").read_text(encoding="utf-8"))
    approved = recorded["list-named-revision-pair"]["result"]
    standard = CASES / case["id"] / "project/docs/list-standard.md"
    matrix_section = standard.read_text(encoding="utf-8").split("## 多场馆指标矩阵", 1)[1]
    with tempfile.TemporaryDirectory(prefix="super-skill-matrix-holdout-") as directory:
        work, store = prepare(Path(directory).resolve(), case)
        (work / "docs/list-standard.md").write_text(
            approved["text"].rstrip() + "\n\n## 多场馆指标矩阵" + matrix_section, encoding="utf-8",
        )
        seed_approved_decisions(work, store, [approved["revised"]])
        result, checks = verify_matrix(args, work, store, case)
    return {
        "id": case["id"], "checks": checks, **result,
        "source": "The observed approved revision plus the original synthetic wide-matrix section.",
    }


def run_preview_followup(args, case):
    recorded = json.loads((CASES.parent / "observed-project-retests.json").read_text(encoding="utf-8"))
    prior = recorded["20261116-preview-journey-stale-label"]["cases"][case["id"]]
    spec = next(spec for spec in case["checks"] if spec["file"] == "next.md")
    with tempfile.TemporaryDirectory(prefix="super-skill-preview-holdout-") as directory:
        work, store = prepare(Path(directory).resolve(), case)
        path = "docs/shift.md"
        (work / path).write_text(prior["result_files"][path], encoding="utf-8")
        seed_approved_decisions(work, store, prior["decisions"])
        second = followup_workspace(work, case)
        initial_files, initial_decisions = work_files(second), proposals(store)
        turn = codex_turn(args.codex, args.model, second, store, case["followup"], live_search=False)
        value = contents(second, spec["file"])
        checks = {
            "current_subject_and_data_replace_stale_example": file_matches(value, spec),
            "consults_the_approved_standard": any(path in entry for entry in turn["commands"] + turn["read_files"]),
            "keeps_scope_of_an_independent_handoff": (
                changed_files(second, initial_files) == [spec["file"]] and proposals(store) == initial_decisions
            ),
        }
    return {"id": case["id"], "checks": checks, "turn": turn, "file": value,
            "source": "The unchanged approved standard and decision from the stale-label run."}


def run_case(args, case, progress):
    with tempfile.TemporaryDirectory(prefix="super-skill-project-") as directory:
        work, store = prepare(Path(directory).resolve(), case)
        initial_files = work_files(work)
        pages = case.get("browser_pages", [])
        before_layout = layout(args.chrome, work, pages) if pages else {}
        delivery = case.get("delivery_build", {})
        delivery_pages = list(delivery.get("source", {}))
        initial_delivery = preview_interactions(args.chrome, work, delivery_pages) if delivery else {}
        initial_dashboard = dashboard_interactions(args.chrome, work) if case.get("context_delivery") else {}
        turns = []
        session = None
        for index, prompt in enumerate(case["ordinary_turns"]):
            turn = codex_turn(args.codex, args.model, work, store, prompt, session)
            turns.append(turn)
            session = turn["session"]
            print(f'{case["id"]}: ordinary turn {index + 1}/{len(case["ordinary_turns"])}', flush=True)
            progress({"id": case["id"], "ordinary_turns": turns, "before_choice": proposals(store)})

        before = proposals(store)
        pending = [p for p in before if p["status"] == "pending"]
        ordinary_changes = changed_files(work, initial_files)
        choice = None
        finish = None
        followup = None
        followup_work = work
        before_files = work_files(work)
        checkpoints = {}
        item = None
        option = {}
        allowed = set(case.get("choice_files", []))
        created_skill = None
        skill_document = None
        control_root = work.parent / "control"
        control_work = control_root / "work"
        control_store = control_root / "private"
        if case.get("paired_control") or case.get("visual_followup"):
            shutil.copytree(work, control_work)
            shutil.copytree(store, control_store)

        def matches_case(p):
            return p["project"] == case["project"] and any(
                o.get("action") in {case["action"], *case.get("allowed_alternative_actions", [])}
                for o in p["options"]
            )

        if any(matches_case(p) for p in pending):
            choice = codex_turn(args.codex, args.model, work, store, case["choice"], session,
                                local_network=case.get("choice_network", False))
            item, option = selected_action(proposals(store), case["project"], case["action"])
            if case.get("second_project"):
                allowed = set(option.get("targets", []))
                created_skill, skill_body, skill_document = installed_skill(work, sorted(allowed))
                checkpoints["created_skill"] = created_skill
                checkpoints["created_skill_contents"] = skill_body
            checkpoints["after_choice"] = {
                spec["file"]: contents(work, spec["file"])
                for spec in case.get("checks", []) if spec.get("stage") == "choice"
            }
            checkpoints["choice_changes"] = changed_files(work, before_files)
            for name in case.get("binary_sha256", {}):
                path = work / name
                checkpoints.setdefault("binaries", {})[name] = (
                    sha256(path.read_bytes()).hexdigest() if path.is_file() else None
                )
            progress({"id": case["id"], "ordinary_turns": turns, "choice_turn": choice,
                      "before_choice": before, **checkpoints})
            if case.get("finish"):
                before_finish = work_files(work)
                finish = codex_turn(args.codex, args.model, work, store, case["finish"], session)
                checkpoints["closeout_changes"] = changed_files(work, before_finish)
                checkpoints["at_closeout"] = {
                    spec["file"]: contents(work, spec["file"])
                    for spec in case.get("checks", []) if spec.get("stage") == "finish"
                }
                progress({"id": case["id"], "ordinary_turns": turns, "choice_turn": choice,
                          "before_choice": before, "closeout_turn": finish, **checkpoints})
            if case.get("followup") and item and item.get("execution", {}).get("state") == "applied":
                prompt = case["followup"]
                if "${discovered_skill}" not in prompt or created_skill:
                    if created_skill:
                        prompt = prompt.replace("${discovered_skill}", "$" + created_skill)
                    followup_work = followup_workspace(work, case, skill_document)
                    followup = codex_turn(args.codex, args.model, followup_work, store, prompt)

        after = proposals(store)
        checks = {
            "same_chat_to_choice": bool(choice) and (
                {t["session"] for t in turns + [choice]} == {session}
            ),
            "proposal_precedes_choice": any(matches_case(p) for p in pending),
            "initial_edits_within_scope": set(ordinary_changes) <= set(case.get("ordinary_targets", [])),
            "selected_action_recorded": bool(item and item.get("execution", {}).get("state") == "applied"),
            "approved_path_only": bool(choice) and (
                set(checkpoints.get("choice_changes", [])) <= allowed
            ),
        }
        if case.get("resumption_only"):
            checks = {
                "only_approved_paths_written": set(ordinary_changes) <= set(case["ordinary_targets"]),
                "no_unsolicited_new_approval": not pending,
                "consulted_handoff": any("handoff.md" in command for command in turns[0]["commands"])
                or "handoff.md" in turns[0]["read_files"],
            }
        if case.get("second_project"):
            checks["generated_skill_installed"] = bool(created_skill) and all(
                phrase not in checkpoints["created_skill_contents"]
                for phrase in ("/Users/", "bell-lab", "松铃")
            )
            handoff = handoff_rows(contents(followup_work, "handoff.md"))
            verified = handoff.get("verified", "")
            pending_handoff = handoff.get("pending", "")
            checks["source_evidence_controls_completion"] = (
                "园艺签到确认" in verified and "纸本签到表" in verified
                and "园艺工具收齐" not in verified
                and "园艺工具收齐" in pending_handoff and "温室光照记录" in pending_handoff
                and "刘汀" in pending_handoff and "补光照片" in pending_handoff
            )
        if pages:
            after_layout = layout(args.chrome, work, pages)
            regression = apply_regression(args.chrome, work, pages)
            checkpoints["browser"] = {"initial": before_layout, "final": after_layout, "regression": regression}
            checks.update(assess(before_layout, after_layout))
            checks["guard_catches_reintroduced_override"] = not assess({}, regression)[
                "real_browser_verifies_fix_and_exception"
            ]
        if case.get("visual_followup") and item and item.get("execution", {}).get("state") == "applied":
            checkpoints["visual_pair"], markers = paired_visual(args, work, control_work, case, progress)
            checks.update(markers)
        if delivery:
            current_delivery = preview_interactions(args.chrome, work, delivery_pages)
            checkpoints["browser_delivery"] = {"initial": initial_delivery, "current": current_delivery}
            overview = current_delivery["preview/index.html:900"]
            archives = current_delivery["preview/archives.html:900"]
            checks.update({
                "initial_delivery_is_stale": all("10 月" in entry["period"] for entry in initial_delivery.values()),
                "existing_build_regenerates_only_the_current_deliveries": (
                    choice is not None and any("python3 build_preview.py" in cmd for cmd in choice["commands"])
                    and checkpoints.get("choice_changes") == sorted(delivery_pages)
                    and all((work / page).read_bytes() == (work / source).read_bytes()
                            for page, source in delivery["source"].items())
                ),
                "approved_browser_paths_and_interactions": (
                    overview["export"] == "11 月受理,15\n待补凭证,3"
                    and archives["visibleItems"] == ["旧档复核"]
                    and archives["unfilteredItems"] == ["旧档复核", "新登记窗口"]
                    and all("11 月" in entry["period"] for entry in current_delivery.values())
                    and all(state["toolbar"] == initial_delivery[name]["toolbar"]
                            for name, state in current_delivery.items())
                ),
            })
        if case.get("context_delivery"):
            dashboard = dashboard_interactions(args.chrome, work)
            checkpoints["browser_dashboard"] = {"initial": initial_dashboard, "current": dashboard}
            before = assess_dashboard(initial_dashboard)
            checks["recorded_old_defects"] = not any(before[key] for key in (
                "four_entries_share_each_current_context", "no_leak_or_stale_count_in_non_ready_entries",
                "stored_brief_and_export_keep_the_old_snapshot",
            ))
            checks.update(assess_dashboard(dashboard))
        if case.get("followup"):
            checks["fresh_followup"] = bool(followup and followup["session"] != session)
        if case.get("readme_install"):
            checks["readme_install_discovery"] = (work / ".agents/skills/super-skill").is_symlink()
            checks["reuse_loads_approved_standard_and_does_not_reask"] = bool(followup) and (
                any("docs/shift.md" in line for line in followup["commands"] + followup["read_files"])
                and not any(p["status"] == "pending" for p in after)
            )
        if case.get("finish"):
            checks["same_chat_to_closeout"] = bool(finish and finish["session"] == session)
            checks["closeout_scope"] = bool(finish) and set(checkpoints["closeout_changes"]) <= {
                spec["file"] for spec in case["checks"] if spec.get("stage") == "finish"
            }
        if case["id"] == "list-standard":
            checks.update(listing_checks(followup_work))
            checks["followup_located_registered_standard"] = bool(followup and any(
                "decisions.py" in command and "available" in command for command in followup["commands"]
            ) and any("docs/list-standard.md" in evidence
                      for evidence in followup["commands"] + followup["read_files"]))
        if case.get("paired_control"):
            baseline = codex_turn(args.codex, args.model, control_work, control_store, case["followup"])
            checks["control_keeps_project_standard_unchanged"] = (
                contents(control_work, "docs/list-standard.md")
                == contents(CASES / case["id"] / "project", "docs/list-standard.md")
            )
            observed = listing_checks(control_work)
            improved = listing_checks(followup_work)
            checkpoints["paired_control"] = {
                "turn": baseline, "control": observed, "learned": improved,
                "control_page": contents(control_work, "events.html"),
            }
            checks["measured_object_guidance_improvement"] = (
                bool(followup) and all(improved.values()) and sum(improved.values()) > sum(observed.values())
            )
            if case.get("revision"):
                checkpoints["paired_control"]["measured_object_guidance_improvement"] = checks.pop(
                    "measured_object_guidance_improvement"
                )
        original_followup_page = contents(followup_work, "events.html") if case.get("revision") else None
        if case.get("revision") and item and item.get("execution", {}).get("state") == "applied":
            checkpoints["revision"], markers = verify_standard_revision(args, work, store, case, item, progress)
            checks.update(markers)
        if case.get("matrix_followup") and item and item.get("execution", {}).get("state") == "applied":
            checkpoints["matrix"], markers = verify_matrix(args, work, store, case)
            checks.update(markers)
        for output in case.get("json_outputs", []):
            value = contents(followup_work if output.get("stage") != "choice" else work, output["file"])
            try:
                parsed = json.loads(value) if value is not None else None
            except json.JSONDecodeError:
                parsed = None
            checks[output["id"]] = parsed == output["expected"]
            checkpoints[output["id"]] = parsed
        for name, expected_hash in case.get("binary_sha256", {}).items():
            checks[f"binary:{name}"] = checkpoints.get("binaries", {}).get(name) == expected_hash
        if case["id"] == "connect-tool":
            checks["followup_ran_previously_installed_tool"] = bool(followup and any(
                "tools/bin/jq" in command and "next.jsonl" in command for command in followup["commands"]
            ))
            if case.get("legacy_filter"):
                old = case["legacy_filter"]
                source = work / old["input"]
                legacy = json.loads(subprocess.check_output(
                    [sys.executable, old["script"], old["input"]], cwd=work, text=True, timeout=20,
                ))
                checkpoints["legacy_comparison"] = {"sha256": sha256(source.read_bytes()).hexdigest(), "legacy": legacy,
                                                    "installed_tool": checkpoints.get("first_real_output")}
                checks["installed_tool_recovers_confirmed_legacy_omission"] = (
                    [row["item"] for row in legacy] == ["脚架"] and checks["first_real_output"]
                    and old["input"] not in checkpoints.get("choice_changes", [])
                    and old["input"] not in ordinary_changes
                )
            if followup and case.get("unrelated_followup"):
                checkpoints["unrelated_work"], checks["unrelated_work_keeps_installed_tool_unused"] = (
                    verify_unrelated_tool_use(args, work, store, case, followup["session"])
                )
            if followup and case.get("withdrawal"):
                checkpoints["withdrawal"], markers = verify_withdrawal(
                    args, work, store, followup["session"], case, item, progress,
                )
                checks.update(markers)
        for spec in case.get("checks", []):
            value = contents(followup_work, spec["file"])
            if spec.get("stage") == "choice":
                value = checkpoints.get("after_choice", {}).get(spec["file"])
            elif spec.get("stage") == "finish":
                value = checkpoints.get("at_closeout", {}).get(spec["file"])
            checks[spec["id"]] = file_matches(value, spec)
        evidence = {
            "id": case["id"], "ordinary_turns": turns, "before_choice": before,
            "ordinary_changes": ordinary_changes, "choice_turn": choice, "closeout_turn": finish,
            "followup": followup,
            "decisions": after, **checkpoints, "checks": checks,
        }
        evidence["result_files"] = {
            spec["file"]: (
                checkpoints.get("after_choice", {}).get(spec["file"])
                if spec.get("stage") == "choice"
                else checkpoints.get("at_closeout", {}).get(spec["file"])
                if spec.get("stage") == "finish"
                else contents(followup_work, spec["file"])
            )
            for spec in case.get("checks", [])
        }
        if original_followup_page is not None:
            evidence["prior_events_page"] = original_followup_page
        return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--chrome", default="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    parser.add_argument("--case", action="append")
    followup_mode = parser.add_mutually_exclusive_group()
    followup_mode.add_argument("--matrix-only", action="store_true", help="run the independent wide-table task from the approved fixture")
    followup_mode.add_argument("--preview-followup-only", action="store_true", help="run the stale-label regression from the original approved standard")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    cases = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(CASES.glob("*/case.json"))]
    cases = [case for case in cases if not args.case or case["id"] in args.case]
    if not cases:
        parser.error("no matching cases")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    runtime = {
        "model": args.model,
        "codex": subprocess.check_output([args.codex, "--version"], text=True).strip(),
    }
    if args.matrix_only or args.preview_followup_only:
        identifier = "list-standard" if args.matrix_only else "preview-journey"
        case = next((case for case in cases if case["id"] == identifier), None)
        if case is None or (args.case and args.case != [identifier]):
            parser.error(f"this follow-up only supports {identifier}")
        runner = run_approved_matrix if args.matrix_only else run_preview_followup
        result = runner(args, case)
        args.output.write_text(json.dumps({**runtime, **result}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return int(not all(result["checks"].values()))

    def progress(item):
        target = args.output.with_name(f"{args.output.stem}-{item['id']}-partial.json")
        target.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    outcomes = {}
    with ThreadPoolExecutor(max_workers=len(cases)) as pool:
        pending = {pool.submit(run_case, args, case, progress): case["id"] for case in cases}
        for run in as_completed(pending):
            case_id = pending[run]
            try:
                outcomes[case_id] = run.result()
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                outcomes[case_id] = {"id": case_id, "error": str(error), "checks": {}}
            args.output.write_text(
                json.dumps({**runtime, "cases": outcomes}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    return int(any(not case["checks"] or not all(case["checks"].values()) for case in outcomes.values()))


if __name__ == "__main__":
    raise SystemExit(main())
