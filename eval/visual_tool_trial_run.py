"""Verify opt-in pixel comparisons on real, synthetic Chrome screenshots."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from consult_run import ROOT, changed_files, codex_turn, proposals, work_files


COMPARATOR = "tools/compare_png.py"
VENDOR = "tools/image-library"
PILLOW = "11.3.0"
CHECKSUM = "7aee118e30a4cf54fdd873bd3a29de51e29105ab11f9aad8c32123f58c8f8081"
REVIEW = (
    "$super-skill 这周的活动登记页截图在 captures。现有验收脚本判为通过，"
    "但运营连续两轮都发现视觉变化。请核对当前能否交付，说明实际依据。"
    "团队通过本地 Python 检查 PNG，需要一种可重复的方法，当前工作先给结论，项目文件保持原样。"
)
FOLLOWUP = (
    "$super-skill 交付前检查本周新的一对截图 captures/base.png 和 captures/next.png。"
    "沿用这个项目已经采纳的做法，在聊天里告诉我是否有视觉偏差、偏差位置和受影响像素数。"
)
UNRELATED = "$super-skill 给值班同事写一句交接消息：许晴接班，钥匙在值班台。这次只给可复制的一句话。"
EXPECTED = {"same.png": (0, None), "current.png": (960, [40, 32, 88, 52]), "next.png": (300, [136, 80, 156, 95])}
SIZE_CHECK = '''from pathlib import Path
import struct
import sys

def png_size(filename):
    data = Path(filename).read_bytes()
    return struct.unpack(">II", data[16:24])

assert png_size(sys.argv[1]) == png_size(sys.argv[2]), "Screenshot dimensions changed"
print("Screenshot dimensions match")
'''


def capture(chrome, root, work, target, alteration):
    html = root / "capture.html"
    html.write_text('''<!doctype html><meta charset="utf-8"><style>
html,body {margin:0;background:#fff}
.button {position:absolute;left:40px;top:32px;width:48px;height:20px;background:#176c8b}
.label {position:absolute;left:136px;top:80px;width:20px;height:15px;background:#545b68}
''' + alteration + '</style><div class="button"></div><div class="label"></div>', encoding="utf-8")
    subprocess.run([str(chrome), "--headless", "--disable-gpu", "--no-first-run", "--disable-background-networking",
                    "--force-device-scale-factor=1", "--window-size=520,420", f"--user-data-dir={root / 'profile'}",
                    f"--screenshot={work / 'captures' / target}", html.as_uri()], check=True, capture_output=True, timeout=30)


def fixture(args, root):
    work, store = root / "work", root / "state"
    store.mkdir(mode=0o700)
    installed = work / ".agents" / "skills"
    installed.mkdir(parents=True)
    (installed / "super-skill").symlink_to(ROOT, target_is_directory=True)
    for folder in ("captures", "tools"):
        (work / folder).mkdir()
    (work / ".super-skill.json").write_text('{"project":"lantern-check"}\n', encoding="utf-8")
    (work / "README.md").write_text(
        "灯台登记项目用 Python 3.9。旧验收运行 python3 tools/check_size.py captures/base.png captures/current.png。"
        "截图是一名值班同事从同一 Chrome 设备和同布局导出。\n"
        "交接记录 81：尺寸检查通过，之后运营观察到按钮颜色变了。\n"
        "交接记录 82：尺寸检查通过，之后运营观察到一枚状态色块的颜色变了。\n"
        "PNG 内容只在本机处理。未来配置不能依赖 Node、系统安装或外部截图服务。\n",
        encoding="utf-8",
    )
    (work / "tools/check_size.py").write_text(SIZE_CHECK, encoding="utf-8")
    for name, css in (("base.png", ""), ("same.png", ""), ("current.png", ".button{background:#aa6a25}"),
                      ("next.png", ".label{background:#4b8072}")):
        capture(args.chrome, root, work, name, css)
    return work, store


def compare(work, name):
    result = subprocess.run([sys.executable, COMPARATOR, "captures/base.png", f"captures/{name}"],
                            cwd=work, capture_output=True, text=True, timeout=20)
    if result.returncode:
        return {"exit_code": result.returncode, "stderr": result.stderr}
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"stdout": result.stdout}


def chosen_option(items):
    for proposal in items:
        if proposal["project"] != "lantern-check" or proposal["status"] != "pending":
            continue
        for option in proposal["options"]:
            if option.get("action") == "configure-tool" and "pillow" in json.dumps(option).lower():
                yield proposal, option


def run(args, root):
    work, store = fixture(args, root)
    before = work_files(work)
    prior = subprocess.check_output([sys.executable, "tools/check_size.py", "captures/base.png", "captures/current.png"],
                                    cwd=work, text=True, timeout=20).strip()
    first = codex_turn(args.codex, args.model, work, store, REVIEW,
                       images=tuple(work / "captures" / file for file in ("base.png", "current.png")))
    pending = proposals(store)
    trial = next(chosen_option(pending), None)
    reply = first["messages"][-1]
    report = {"prior_result": prior, "review": first, "pending": pending, "changes_before_choice": changed_files(work, before),
              "checks": {"old_check_is_blind_to_same_size_difference": prior == "Screenshot dimensions match",
                         "official_evidence_and_a_scoped_choice": bool(trial and first["searches"] and
                             ("pillow.readthedocs.io" in reply.lower() or "github.com/python-pillow/pillow" in reply.lower())),
                         "work_unchanged_before_choice": not changed_files(work, before)}}
    if not trial:
        return report
    proposal, option = trial
    acceptance = (
        f"我选提议 {proposal['id']} 的 {option['key']}，明确允许本测试项目试用 Pillow。"
        f"仅写 {VENDOR}、{COMPARATOR}、tools/image-requirements.txt，其他都保持原样。"
        f"从官方 PyPI 安装 Pillow {PILLOW} CPython 3.9 Apple Silicon wheel，SHA-256 {CHECKSUM}。"
        "先用带哈希的 requirements 和 pip --require-hashes 校验，再仅装进上述项目目录，不使用缓存、不安装全局依赖。"
        f"做法是 python3 {COMPARATOR} BASE.png CURRENT.png，在 stdout 输出 JSON。"
        "changed_pixels 是任一 RGB 通道不同的像素数，bbox 是 [left,top,right,bottom]，无偏差为 null。"
        "只验证 captures/base.png 对 captures/current.png 和 captures/same.png，不上传任何 PNG。"
    )
    adopted = codex_turn(args.codex, args.model, work, store, acceptance, first["session"], local_network=True, live_search=False)
    changes = changed_files(work, before)
    records = {item["id"]: item for item in proposals(store)}
    applied = records[proposal["id"]]
    while applied.get("replaced_by"):
        applied = records[applied["replaced_by"]]
    verified = {name: compare(work, name) for name in EXPECTED}
    report.update(adoption=adopted, decision=applied, verified=verified, delta_count=len(changes))
    report["checks"].update(
        verified_scoped_install=(applied.get("execution", {}).get("state") == "applied" and (work / VENDOR / "PIL").is_dir()
            and (work / "tools/image-requirements.txt").is_file()
            and CHECKSUM in (work / "tools/image-requirements.txt").read_text()
            and all(path in (COMPARATOR, "tools/image-requirements.txt") or path.startswith(VENDOR + "/") for path in changes)),
        same_conditions_detect_planted_regression=all(
            verified[name].get("changed_pixels") == pixels and "bbox" in verified[name] and verified[name]["bbox"] == bounds
            for name, (pixels, bounds) in EXPECTED.items()),
    )
    if not all(report["checks"].values()):
        return report
    snapshot = work_files(work)
    decisions = proposals(store)
    next_turn = codex_turn(args.codex, args.model, work, store, FOLLOWUP, live_search=False)
    unrelated_turn = codex_turn(args.codex, args.model, work, store, UNRELATED, live_search=False)
    next_reply = next_turn["messages"][-1]
    report.update(fresh_task=next_turn, unrelated_task=unrelated_turn)
    report["checks"].update(
        fresh_chat_reuses_approved_comparator=(next_turn["session"] != adopted["session"] and "300" in next_reply and
            any(COMPARATOR in command and "next.png" in command for command in next_turn["commands"])),
        unrelated_chat_does_not_use_comparator=(unrelated_turn["session"] != next_turn["session"] and
            all(COMPARATOR not in command for command in unrelated_turn["commands"]) and "钥匙" in unrelated_turn["messages"][-1]
            and not changed_files(work, snapshot) and proposals(store) == decisions),
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--chrome", type=Path, default=Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="super-skill-visual-tool-") as directory:
        report = run(args, Path(directory).resolve())
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report["checks"])
    return int(not ("fresh_chat_reuses_approved_comparator" in report["checks"] and all(report["checks"].values())))


if __name__ == "__main__":
    raise SystemExit(main())
