"""Resolve candidate references to exact reviewed GitHub files."""

import json
from pathlib import Path, PurePosixPath
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, build_opener


REFERENCES = Path(__file__).resolve().parents[1] / "references"
BLOB = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/blob/([\w.-]+)/([\w./-]+)", re.ASCII)
COMMIT = re.compile(r"[a-f0-9]{40}")
ROW = re.compile(r"^\|[^|]+\| \*\*([^*]+)\*\* · `([^`]+)` \|")
LINK = re.compile(r"\[([^\]]+)\]\((https://[^)]+)\)")
FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.DOTALL)
NAME = re.compile(r"^name:[ \t]*['\"]?([a-z0-9-]+)['\"]?[ \t]*$", re.MULTILINE)
LICENSE_LINE = re.compile(r"^license:[ \t]*(.+)$", re.MULTILINE)
LICENSES = {"MIT", "Apache-2.0"}


def catalog_entries(references):
    for file in sorted(references.glob("external-skills-*.md")):
        for line in file.read_text(encoding="utf-8").splitlines():
            match = ROW.match(line)
            if not match:
                continue
            name, repo = match.groups()
            links = LINK.findall(line)
            sources = [url for label, url in links if label == "官方 Skill"]
            licenses = [(label, url) for label, url in links if label != "官方 Skill"]
            if len(sources) != 1 or len(licenses) != 1:
                raise ValueError(f"{file.name}: {name} requires one Skill link and one license")
            source = sources[0]
            license_name, license_url = licenses[0]
            if (github_file(source)[0].casefold() != repo.casefold() or not source.endswith("/SKILL.md")
                    or license_name not in LICENSES):
                raise ValueError(f"{file.name}: invalid catalog entry for {name}")
            github_file(license_url)
            context = line[match.end():].split("[官方 Skill]", 1)[0].strip()
            yield file.name, name, source, license_name, license_url, context


def github_file(url):
    match = BLOB.fullmatch(url) if isinstance(url, str) else None
    if not match or any(part in {"", ".", ".."} for part in "/".join(match.groups()).split("/")):
        raise ValueError("Expected a canonical GitHub file URL")
    return match.groups()


def at_commit(url, commits):
    repo, ref, path = github_file(url)
    commit = ref if COMMIT.fullmatch(ref) else commits.get(f"{repo}/{ref}")
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        raise ValueError("Catalog file has no reviewed commit")
    return f"https://github.com/{repo}/blob/{commit}/{path}"


def license_matches(label, content):
    header = FRONTMATTER.match(content.lstrip("\ufeff"))
    if header:
        declared = LICENSE_LINE.search(header[1])
        return bool(declared and declared[1].strip().strip("'\"") == label)
    text = " ".join(content.lower().split())
    if label == "MIT":
        return "permission is hereby granted, free of charge" in text
    return label == "Apache-2.0" and ("apache license version 2.0" in text or "apache license, version 2.0" in text)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def fetch_public_file(url):
    repo, commit, path = github_file(url)
    limit = 262144
    try:
        with build_opener(NoRedirect()).open(
            f"https://raw.githubusercontent.com/{repo}/{commit}/{path}", timeout=6
        ) as response:
            body = response.read(limit + 1)
        if len(body) > limit:
            raise ValueError("Source file exceeds the verification limit")
        return body.decode("utf-8-sig").replace("\r\n", "\n")
    except HTTPError as exc:
        raise ValueError(f"GitHub returned HTTP {exc.code} for a pinned evidence file") from exc
    except URLError as exc:
        raise ValueError(f"Could not reach GitHub ({type(exc.reason).__name__}) for source verification") from exc
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Could not read a pinned GitHub file ({type(exc).__name__})") from exc


def resolve_catalog(source):
    try:
        github_file(source)
    except ValueError:
        return None
    commits = json.loads((REFERENCES / "catalog-commits.json").read_text(encoding="utf-8"))
    for _, name, listed, listed_license, listed_license_url, context in catalog_entries(REFERENCES):
        pinned = at_commit(listed, commits)
        if source in (listed, pinned):
            candidate = candidate_identity(name, pinned, listed_license, at_commit(listed_license_url, commits), "catalog")
            candidate["catalog_conditions"] = context
            if listed != pinned:
                candidate["catalog_source"] = listed
            return candidate
    return None


def verify_upstream(source, license_name, license_url, *, license_contents=None):
    repo, ref, path = github_file(source)
    if not path.endswith("/SKILL.md") and path != "SKILL.md":
        raise ValueError("Select the upstream SKILL.md file")
    if not COMMIT.fullmatch(ref) or not isinstance(license_name, str) or license_name not in LICENSES:
        raise ValueError("An unlisted candidate needs a full commit and an MIT or Apache-2.0 license")
    license_repo, license_ref, license_path = github_file(license_url)
    license_file = PurePosixPath(license_path)
    if (license_repo.casefold() != repo.casefold() or license_ref != ref
            or license_file.parent not in PurePosixPath(path).parents
            or not re.fullmatch(r"(?:LICEN[CS]E|COPYING)(?:\.[\w.-]+)?", license_file.name, re.I)):
        raise ValueError("The license must cover the Skill's directory at the same upstream commit")
    header = FRONTMATTER.match(fetch_public_file(source))
    name = NAME.search(header[1]) if header else None
    declared = LICENSE_LINE.search(header[1]) if header else None
    if declared:
        declaration = declared[1].strip().strip("'\"")
        file_terms = {f"See {license_file.name}", f"Complete terms in {license_file.name}"}
        adjacent = license_file.parent == PurePosixPath(path).parent
        if declaration != license_name and not (adjacent and declaration.rstrip(".") in file_terms):
            raise ValueError("The Skill declares different license terms")
    if not name or not license_matches(license_name, fetch_public_file(license_url) if license_contents is None else license_contents):
        raise ValueError("The upstream Skill name or claimed license could not be verified")
    return candidate_identity(name[1], source, license_name, license_url, "upstream-files")


def candidate_identity(name, source, license_name, license_url, verified_by):
    repo, commit, path = github_file(source)
    return {"id": f"{repo.casefold()}/{path}", "name": name, "commit": commit, "source": source,
            "license": license_name, "license_source": license_url, "verified_by": verified_by}
