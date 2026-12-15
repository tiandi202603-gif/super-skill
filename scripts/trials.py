"""Run and retain the reviewed local Playwright CLI comparison."""
import csv
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4

from decisions import locked_store, now, save
from rules import check_workspace_project, private_home, project_context


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "eval/project-cases/northbank"
SNAPSHOT = ROOT / "references/playwright-trial-snapshot.json"
PLAYWRIGHT_SOURCE = ("https://github.com/microsoft/playwright-cli/blob/"
                     "dc5f4d5616ab5a28ded12fd7101a4d49bd59a820/skills/playwright-cli/SKILL.md")
TARGET = ".agents/skills/playwright-cli"
SKILL_DIRECTORIES = {".agents/skills", ".claude/skills"}


def target_path(skills_directory):
    if skills_directory not in SKILL_DIRECTORIES:
        raise ValueError("Unsupported project Skill directory")
    return PurePosixPath(skills_directory) / "playwright-cli"


def trial(cli, work):
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(work)))
    Thread(target=server.serve_forever, daemon=True).start()
    env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT") if key in os.environ}
    env["PWTEST_DAEMON_SESSION_DIR"] = str(work / "sessions")
    session = "super-skill-" + uuid4().hex[:12]

    def invoke(*args):
        run = subprocess.run([*cli, "-s=" + session, *args], cwd=work, env=env, capture_output=True,
                             text=True, timeout=20, check=True)
        if "### Error" in run.stdout:
            raise RuntimeError(run.stdout)
        return run.stdout

    try:
        url = f"http://127.0.0.1:{server.server_port}/merchants.html"
        invoke("open", url, "--browser=chrome", "--idle-timeout=30000")
        output = invoke("run-code", (work / "csv-trial.js").read_text(encoding="utf-8"))
        data = (work / "northbank-downloaded.csv").read_text(encoding="utf-8-sig")
        exported = list(csv.reader(data.splitlines()))
        expected = [["区域", "商户"], ["东区", "林记"], ["东区", "山茶"]]
        result_start = output.index("### Result") + len("### Result")
        observed, _ = json.JSONDecoder().raw_decode(output[result_start:].lstrip())
        return {"browser": observed, "exported": exported, "expected": expected, "checks": {
            "form_submitted": observed["confirmation"] == "已登记 A-08",
            "filter_correct": observed["visible"] == ["东区,林记", "东区,山茶"],
            "downloaded_csv": observed["filename"] == "merchants.csv",
            "csv_matches_visible_rows": exported == expected,
        }}
    finally:
        try:
            invoke("close")
        finally:
            server.shutdown()
            server.server_close()


def compare(cli):
    with TemporaryDirectory(prefix="northbank-browser-") as directory:
        work = Path(directory).resolve()
        for name in ("merchants.html", "csv-trial.js"):
            shutil.copy2(FIXTURE / name, work / name)
        before = trial(cli, work)
        page = work / "merchants.html"
        source = page.read_text(encoding="utf-8")
        original = "...rows.map(row => row.textContent)"
        if source.count(original) != 1:
            raise ValueError("synthetic export no longer contains the expected fixture")
        page.write_text(source.replace(original, "...rows.filter(row => !row.hidden).map(row => row.textContent)"), encoding="utf-8")
        after = trial(cli, work)
    result = {"seeded": before, "control": after, "checks": {
        "detected_wrong_csv": not before["checks"]["csv_matches_visible_rows"]
                              and ["西区", "青禾"] in before["exported"],
        "seeded_page_other_checks_pass": all(before["checks"][key] for key in ("form_submitted", "filter_correct", "downloaded_csv")),
        "corrected_export_passes_same_trial": all(after["checks"].values()),
    }}
    with TemporaryDirectory(prefix="super-skill-cli-version-") as cwd:
        result["cli_version"] = subprocess.check_output(cli + ["--version"], cwd=cwd, text=True, timeout=10).strip()
    return result


def runnable(candidate):
    return candidate["source"] == PLAYWRIGHT_SOURCE and SNAPSHOT.is_file() and bool(shutil.which("playwright-cli"))


def project_binding():
    project = project_context(Path.cwd())["project"]
    if not project:
        raise ValueError("A project identity is required for a trial")
    return project, check_workspace_project(project)


def start(candidate):
    project, workspace = project_binding()
    cli = shutil.which("playwright-cli")
    if not cli or not runnable(candidate):
        raise ValueError("The reviewed trial needs a locally available Playwright CLI")
    folder = private_home()
    trial_id = uuid4().hex
    record = {"id": trial_id, "project": project, "workspace": workspace, "candidate": candidate,
              "authorized_at": now(), "project_changes": [], "state": "failed"}
    try:
        report = compare([cli])
        record.update(result=report, state="passed" if all(report["checks"].values()) else "failed")
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, KeyError) as exc:
        record["failure"] = type(exc).__name__
    save(folder / f"trial-{trial_id}.json", record)
    return record


def read(trial_id):
    if not isinstance(trial_id, str) or not re.fullmatch(r"[a-f0-9]{32}", trial_id):
        raise ValueError("Invalid trial ID")
    path = private_home(create=False) / f"trial-{trial_id}.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Trial record is unavailable")
    record = json.loads(path.read_text(encoding="utf-8"))
    project, workspace = project_binding()
    if (record.get("id"), record["project"], record["workspace"]) != (trial_id, project, workspace):
        raise ValueError("Trial belongs to a different project")
    return record, path


def adoption_message(record, skills_directory=".agents/skills"):
    checks = record.get("result", {}).get("checks", {})
    if record.get("state") != "passed" or not checks or not all(checks.values()):
        raise ValueError("Only a verified successful trial can be offered for project use")
    if record.get("adoption", {}).get("state") == "enabled":
        raise ValueError("This trial already enabled the Skill in this project")
    result = record["result"]
    before, after = (len(result[key]["exported"]) - 1 for key in ("seeded", "control"))
    return (f"Playwright CLI {result['cli_version']} 已完成本地对照。页面筛出 2 行，故障样例下载 {before} 行，"
            f"修正样例用同一检查下载 {after} 行。试用只改动了合成副本。\n"
            f"官方版本：{record['candidate']['source']}\n"
            f"项目启用会写入 {target_path(skills_directory)}/ 及私有决定记录。这个步骤使用已安装的 CLI。\n"
            f"试用编号：{record['id']}")


def install_snapshot(project, candidate, skills_directory=".agents/skills"):
    relative = target_path(skills_directory)
    document = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    if candidate["source"] != PLAYWRIGHT_SOURCE or candidate["commit"] != document["commit"]:
        raise ValueError("Trial candidate and bundled versions differ")
    files = {}
    for item in document["files"]:
        name = PurePosixPath(item["path"])
        if (name.is_absolute() or ".." in name.parts or name in files
                or name.as_posix() not in {"SKILL.md", "LICENSE"} and not
                (len(name.parts) == 2 and name.parts[0] == "references" and name.suffix == ".md")):
            raise ValueError("Unsafe file path in bundled Skill")
        data = item["contents"].encode("utf-8")
        if sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("Bundled Skill has a modified file")
        files[name] = data
    if not {PurePosixPath("SKILL.md"), PurePosixPath("LICENSE")} <= files.keys():
        raise ValueError("Incomplete bundled Skill")
    for directory in (project / relative.parent.parent, project / relative.parent):
        if not directory.is_dir() or directory.is_symlink():
            raise ValueError("The project's Skill directory must exist inside this project")
    target = project / relative
    if target.exists() or target.is_symlink():
        if not target.is_symlink() and target.is_dir() and all(
                (target / f).is_file() and (target / f).resolve() == target / f and (target / f).read_bytes() == data
                for f, data in files.items()):
            return False
        raise ValueError("An existing Playwright Skill uses a different installation")
    with TemporaryDirectory(dir=target.parent, prefix=".super-skill-adoption-") as folder:
        staged = Path(folder)
        for name, data in files.items():
            path = staged / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        staged.rename(target)
    return True


def decide(trial_id, enable, skills_directory=".agents/skills"):
    with locked_store():
        record, path = read(trial_id)
        adoption_message(record, skills_directory)
        changed = False
        if enable:
            folder = Path(project_context(Path.cwd())["root"])
            changed = install_snapshot(folder, record["candidate"], skills_directory)
        record["adoption"] = {"state": "enabled" if enable else "deferred", "at": now(),
                              "project_changes": [str(target_path(skills_directory)) + "/"] if changed else []}
        save(path, record)
        return record["adoption"]
