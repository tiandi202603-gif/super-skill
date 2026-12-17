"""Build a local source archive containing the installable Skill and public evals."""

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
ENTRY = "super-skill/"
VERSION = "0.1.0-preview.20261215.2"
PUBLIC_MEDIA_SHA256 = {
    "media/super-skill-cover.zh-CN.png": "829473a5473aa930c3f2b522ff170015715a726892b844f5bb035f70869e8e1c",
    "media/super-skill-cover.en.png": "7cb0944d8d0289324d58d8a8f7c78628abb5fbe1fe0e41d3cf935af3fc040c3f",
    "media/super-skill-demo.en.mp4": "d37b60ad97a0c9018e0470f78a218ead63c04793b76cfdc7bfa210d6df5a3ba5",
    "media/super-skill-demo.zh-CN.mp4": "82c9440217aad6afdbf4b43bc4e9f6dfc1d7a565b1e0b57bac0d24328a71e4c2",
}
FIXTURE_EXTENSIONS = {".css", ".csv", ".html", ".js", ".json", ".jsonl", ".md", ".py", ".txt", ".tsv"}
AUDITED_EVIDENCE = {
    "observed-consult.json", "observed-expanded-learning.json", "observed-fact-review.json",
    "observed-project-first-runs.json", "observed-project-retests.json", "observed-replay-retest.json",
    "observed-replay.json", "observed-rc3-release.json", "observed-northbank-20261125.json",
    "observed-candidate-diagnosis-20261125.json", "observed-community-trial-20261125.json",
    "observed-blind-routing-20261126.json", "verified-learning.json",
}
PUBLIC_INPUTS = {
    "conflict.json", "consult.json", "held-out-additional.json", "held-out.json", "learn-boundaries.json",
    "learn-expanded.json", "learn.json", "replay-cases.json", "revise.json",
}
LOCAL_MARKERS = (
    re.compile(r"/(?:Users/[^/\s]+/(?:Desktop|\.codex)|(?:private/var|var)/folders)/[^\s|\"']+"),
    re.compile("codex://" + r"threads/[0-9a-f-]{28,}"),
    re.compile(r"\b(?:sk-(?:proj-)?|gh[pousr]_)[A-Za-z0-9_-]{30,}\b"),
)


def files_for_release(root):
    paths = [root / name for name in (
        ".gitignore", ".github/workflows/checks.yml", "LICENSE", "README.md", "README.zh-CN.md",
        "RELEASE.md", "SKILL.md", "media/super-skill-demo.en.srt",
        "PROGRESS.md", "CONTRIBUTING.md", "SECURITY.md", "examples/project-activation/AGENTS.md",
        "references/catalog-commits.json", "references/playwright-trial-snapshot.json",
    )]
    paths.extend(root / name for name in PUBLIC_MEDIA_SHA256)
    for folder, extension in (("scripts", "*.py"), ("references", "*.md"), ("tests", "test_*.py"), ("eval", "*.py")):
        paths.extend((root / folder).glob(extension))
    paths.extend(root / "eval" / name for name in AUDITED_EVIDENCE | PUBLIC_INPUTS |
                 {"COVERAGE.md", "DEMO.md", "HOST-COMPATIBILITY.md", "TEST-PLAN.md"})
    fixtures = root / "eval/project-cases"
    paths.extend(path for path in fixtures.rglob("*") if path.is_file() and path.suffix in FIXTURE_EXTENSIONS
                 and all(not part.startswith(".") for part in path.relative_to(fixtures).parts[:-1])
                 and (not path.name.startswith(".") or path.name == ".super-skill.json"))
    return sorted(paths)


def safe_content(root, path):
    if path.is_symlink() or path.resolve() != path or not path.is_file():
        raise ValueError(f"missing file or symbolic link: {path.relative_to(root)}")
    payload = path.read_bytes()
    name = path.relative_to(root).as_posix()
    if name in PUBLIC_MEDIA_SHA256:
        if sha256(payload).hexdigest() != PUBLIC_MEDIA_SHA256[name]:
            raise ValueError(f"media differs from the reviewed file: {name}")
        return payload
    text = payload.decode("utf-8")
    if any(pattern.search(text) for pattern in LOCAL_MARKERS):
        raise ValueError(f"possible local reference or credential: {path.relative_to(root)}")
    return payload


def member(name, data, archive):
    entry = ZipInfo(ENTRY + name, (1980, 1, 1, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, data, compress_type=ZIP_DEFLATED)


def build(root, output):
    checksums = {}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".zip", delete=False) as handle:
        temp = Path(handle.name)
    try:
        with ZipFile(temp, "w") as archive:
            for path in files_for_release(root):
                name = path.relative_to(root).as_posix()
                payload = safe_content(root, path)
                member(name, payload, archive)
                checksums[name] = sha256(payload).hexdigest()
            manifest = json.dumps({"version": VERSION, "license": "MIT", "sha256": checksums,
                                   "third_party": {"references/playwright-trial-snapshot.json": "Apache-2.0"}}, indent=2,
                                  sort_keys=True) + "\n"
            member("RELEASE-MANIFEST.json", manifest.encode("utf-8"), archive)
        temp.replace(output)
    finally:
        if temp.exists():
            temp.unlink()
    checksum = sha256(output.read_bytes()).hexdigest()
    output.with_suffix(output.suffix + ".sha256").write_text(f"{checksum}  {output.name}\n", encoding="utf-8")
    return len(checksums), checksum


def unpack(bundle, destination):
    with ZipFile(bundle) as archive:
        entries = archive.namelist()
        manifest_name = ENTRY + "RELEASE-MANIFEST.json"
        manifest = json.loads(archive.read(manifest_name))["sha256"]
        expected = {ENTRY + name for name in manifest} | {manifest_name}
        if set(entries) != expected or len(entries) != len(expected):
            raise ValueError("bundle entries do not match the manifest")
        for name in entries:
            relative = name.removeprefix(ENTRY)
            path = PurePosixPath(relative)
            if not relative or path.is_absolute() or ".." in path.parts or path.as_posix() != relative:
                raise ValueError("unsafe bundle path")
            data = archive.read(name)
            if name != manifest_name and sha256(data).hexdigest() != manifest[relative]:
                raise ValueError(f"checksum differs for {relative}")
        destination.mkdir()
        archive.extractall(destination)
    return destination / ENTRY.rstrip("/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / f"super-skill-{VERSION}.zip")
    args = parser.parse_args()
    files, checksum = build(ROOT, args.output.resolve())
    print(f"{files} source and evidence files; SHA-256 {checksum}")


if __name__ == "__main__":
    main()
