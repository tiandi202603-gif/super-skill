import importlib.util
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile


spec = importlib.util.spec_from_file_location(
    'release_bundle', Path(__file__).resolve().parents[1] / 'eval/release_bundle.py',
)
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


class ReleaseBundleTest(unittest.TestCase):
    def test_allowlisted_archive_is_reproducible_and_extractable(self):
        with TemporaryDirectory() as directory:
            location = Path(directory).resolve()
            root = location / 'source'
            root.mkdir()
            for path in bundle.files_for_release(bundle.ROOT):
                name = path.relative_to(bundle.ROOT)
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
            (root / 'eval/private-output.json').write_text('private state', encoding='utf-8')
            first, second = location / 'first.zip', location / 'second.zip'
            count, digest = bundle.build(root, first)
            self.assertEqual(bundle.build(root, second), (count, digest))
            dest = bundle.unpack(first, location / 'unpacked')
            self.assertTrue((dest / 'SKILL.md').is_file())
            self.assertFalse((dest / 'eval/private-output.json').exists())
            data = json.loads((dest / 'RELEASE-MANIFEST.json').read_text(encoding='utf-8'))
            self.assertEqual(len(data['sha256']), count)

    def test_catalog_index_and_repository_counts_match_packaged_entries(self):
        shipped = set(bundle.files_for_release(bundle.ROOT))
        catalog = bundle.ROOT / 'references/external-skills.md'
        index = catalog.read_text(encoding='utf-8')
        sections = re.findall(r'\]\((external-skills-[\w-]+\.md)\) \| (\d+) \|', index)
        self.assertTrue(sections)
        entries = []
        for section, count in sections:
            path = catalog.with_name(section)
            self.assertIn(path, shipped)
            rows = re.findall(r'\*\*([\w-]+)\*\* · `([^`]+)`.+?\[官方 Skill\]\(https://github\.com/\2/[^)]+/SKILL\.md\)',
                              path.read_text(encoding='utf-8'))
            self.assertEqual(len(rows), int(count), section)
            entries.extend(rows)
        self.assertEqual(len(entries), len(set(entries)))
        repo_rows = re.findall(r'^\| \[([^\]]+)\]\(https://github\.com/[^)]+\) \| ([\d,]+) \| [\d-]+ \| (\d+) \|$',
                               index, re.M)
        self.assertEqual({repo for _, repo in entries}, {repo for repo, _, _ in repo_rows})
        for repo, _, count in repo_rows:
            self.assertEqual(sum(source == repo for _, source in entries), int(count), repo)

    def test_catalog_license_checks_use_the_selected_file(self):
        audit_spec = importlib.util.spec_from_file_location("catalog_audit", bundle.ROOT / "eval/catalog_audit.py")
        audit = importlib.util.module_from_spec(audit_spec)
        audit_spec.loader.exec_module(audit)
        entries = audit.catalog_entries(bundle.ROOT)
        office = {"docx", "pdf", "pptx", "xlsx"}
        pinned = [row for row in entries if row[1] in office and "anthropics/skills" in row[2]]
        self.assertEqual({row[1] for row in pinned}, office)
        for _, name, source, label, license_url in pinned:
            revision = source.split("/blob/", 1)[1].split("/", 1)[0]
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            self.assertEqual(label, "Apache-2.0")
            self.assertTrue(license_url.endswith(f"/blob/{revision}/skills/{name}/LICENSE.txt"))
        self.assertTrue(audit.license_matches("MIT", "---\nname: sample\nlicense: MIT\n---\n"))
        self.assertTrue(audit.license_matches("Apache-2.0", "Apache License\nVersion 2.0, January 2004"))
        self.assertFalse(audit.license_matches("Apache-2.0", "All rights reserved. Use is subject to service terms."))

    def test_refuses_a_changed_archive_entry(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            archive = root / 'wrong.zip'
            with ZipFile(archive, 'w') as zf:
                bundle.member('SKILL.md', b'changed text', zf)
                bundle.member('RELEASE-MANIFEST.json', b'{"sha256":{"SKILL.md":"wrong digest"}}', zf)
            with self.assertRaisesRegex(ValueError, 'checksum differs'):
                bundle.unpack(archive, root / 'unpacked')
            self.assertFalse((root / 'unpacked').exists())


if __name__ == '__main__':
    unittest.main()
