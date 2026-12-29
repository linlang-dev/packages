import contextlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import index


class Fixture:
    def __init__(self):
        self.owner = 42
        self.repository_id = 100
        self.private = False
        self.refs = {}
        self.files = {}
        self.reads = []

    def release(self, tag, extra="", name="demo"):
        sha = f"{len(self.files) + 1:040x}"
        self.refs[tag] = sha
        self.files[sha] = f'[package]\nname = "{name}"\nversion = "{tag}"\n{extra}'
        return sha

    def repository(self, name):
        return {"full_name": name, "id": self.repository_id,
                "owner": {"id": self.owner}, "private": self.private}

    def tags(self, name):
        return dict(self.refs)

    def manifest(self, name, sha):
        self.reads.append(sha)
        return self.files[sha]


class IndexTest(unittest.TestCase):
    name = "alice/demo"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / ".github").mkdir()
        index.write_json(self.root / index.REGISTRY, {})
        index.write_json(self.root / "index.json", {"generated": "2026-12-12", "packages": []})
        self.api = Fixture()
        self.sha = self.api.release("0.1.0", 'description = "Demo"\nlicense = "MIT"')
        self.record = self.root / self.name
        self.log = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.log))
        self.enterContext(contextlib.redirect_stderr(self.log))

    def register(self):
        self.assertEqual(index.sync(self.root, self.api, self.name), [], self.log.getvalue())
        self.assertTrue(self.record.is_file())

    def snapshot(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def catalog(self):
        return json.loads((self.root / "index.json").read_text("utf-8"))["packages"][0]

    def test_registration_and_repeated_sync(self):
        before = self.snapshot()
        self.assertFalse(index.sync(self.root, self.api, self.name, dry_run=True))
        self.assertEqual(self.snapshot(), before)
        self.register()
        self.assertEqual(self.catalog()["license"], "MIT")
        self.assertEqual(self.catalog()["description"], "Demo")
        self.assertEqual(json.loads(self.record.read_bytes())["rev"], self.sha)
        self.api.reads.clear()
        before = self.snapshot()
        self.assertFalse(index.sync(self.root, self.api))
        self.assertEqual(self.api.reads, [])
        self.assertEqual(self.snapshot(), before)
        with self.assertRaises(index.Invalid):
            index.sync(self.root, self.api, self.name)

    def test_append_only_and_highest_stable(self):
        self.register()
        first = self.record.read_bytes()
        self.api.release("0.10.0", 'description = "Next"\ndescription_zh = "新版"')
        self.api.release("0.9.0")
        self.api.release("1.0.0-rc.2")
        self.assertFalse(index.sync(self.root, self.api))
        self.assertEqual(self.catalog()["vers"], "0.10.0")
        self.assertEqual(self.catalog()["description_zh"], "新版")
        self.assertTrue(self.record.read_bytes().startswith(first))
        self.api.release("0.0.9")
        self.assertFalse(index.sync(self.root, self.api))
        self.assertEqual(self.catalog()["vers"], "0.10.0")
        self.assertEqual(len(self.record.read_text().splitlines()), 5)

    def test_registration_boundary(self):
        for invalid in ("../demo", "alice/-demo", "alice/demo/x", "Alice/demo", "alice/e.vil"):
            with self.subTest(invalid=invalid), self.assertRaises(index.Invalid):
                index.sync(self.root, self.api, invalid)
        self.api.private = True
        self.assertTrue(index.sync(self.root, self.api, self.name))
        self.assertFalse(self.record.exists())

    def test_immutable_identity_and_commits(self):
        self.register()
        before = self.snapshot()
        for key in ("owner", "repository_id"):
            with patch.object(self.api, key, 333):
                self.assertTrue(index.sync(self.root, self.api))
        del self.api.refs["0.1.0"]
        self.assertTrue(index.sync(self.root, self.api))
        self.api.release("0.1.0")
        self.api.release("0.2.0")
        self.assertTrue(index.sync(self.root, self.api))
        self.assertEqual(self.snapshot(), before)

    def test_manifest_rejections_and_racing_tags(self):
        self.register()
        first = self.record.read_bytes()
        self.api.release("0.2.0", name="wrong")
        self.api.refs["0.3.0"] = self.sha
        self.api.release("0.4.0", '[dependencies]\nlocal = { path = "../dev" }')
        self.api.release("0.5.0", '[target.linux.dependencies]\n"missing/foo" = "1.0.0"')
        self.api.release("0.6.0", 'entry = "../wrong"')
        self.assertTrue(index.sync(self.root, self.api))
        self.assertEqual(self.record.read_bytes(), first)
        self.api.release("0.7.0")
        with patch.object(self.api, "tags", side_effect=[dict(self.api.refs), {}]):
            self.assertTrue(index.sync(self.root, self.api))
        self.assertEqual(self.record.read_bytes(), first)

    def test_public_dependencies_and_unknown_targets(self):
        self.register()
        _, versions = index.load_index(self.root)
        doc = '[package]\nname = "app"\nversion = "1.0.0"\nlin = ">=0.17.0"\n[target.linux.dependencies]\n'
        valid = doc + 'lib = { pkg = "alice/demo", version = "^0.1.0" }'
        self.assertEqual(index.manifest_metadata(valid, "bob/app", "1.0.0", versions), {
            "deps": [{"name": "lib", "pkg": "alice/demo", "req": "^0.1.0", "target": "linux"}]
        })
        with self.assertRaises(index.Invalid):
            index.manifest_metadata('[package]\nname = "app"\nversion = "1.0.0"\nlin = "latest"\n', "bob/app", "1.0.0", versions)
        for invalid in ['"alice/demo" = "^0.2.0"', '"alice/demo" = "latest"',
                        'lib = { git = "https://github.com/alice/demo" }',
                        'lib = { pkg = "alice/demo", version = "*", registry = "mirror" }']:
            with self.subTest(invalid=invalid), self.assertRaises(index.Invalid):
                index.manifest_metadata(doc + invalid, "bob/app", "1.0.0", versions)

    def test_sync_records_deps_in_jsonl_not_catalog(self):
        self.register()
        app_api = Fixture()
        app_api.repository_id = 200
        app_api.release(
            "1.0.0",
            '[dependencies]\n"alice/demo" = ">=0.1.0, !=0.2.0, <1.0.0"\n',
            name="app",
        )
        self.assertEqual(index.sync(self.root, app_api, "bob/app"), [], self.log.getvalue())
        row = json.loads((self.root / "bob/app").read_text("utf-8").splitlines()[0])
        self.assertEqual(row["deps"], [{"name": "demo", "pkg": "alice/demo", "req": ">=0.1.0, !=0.2.0, <1.0.0"}])
        catalog_pkgs = json.loads((self.root / "index.json").read_text("utf-8"))["packages"]
        for item in catalog_pkgs:
            self.assertNotIn("deps", item)
        index.verify(self.root)
        bad_row = dict(row, deps=[{"name": "std", "pkg": "alice/demo", "req": "^0.1.0"}])
        with self.assertRaises(index.Invalid):
            index.validate_record("bob/app", bad_row)

    def test_dependency_features_and_optional_keys(self):
        self.register()
        _, versions = index.load_index(self.root)
        header = '[package]\nname = "app"\nversion = "1.0.0"\nlin = ">=0.22.0-rc.1"\n'
        valid = (
            header
            + '[features]\ndefault = ["full"]\nfull = ["opt_dep", "feat_dep/web"]\n'
            + '[dependencies]\n'
            + 'opt_dep = { pkg = "alice/demo", version = "^0.1.0", optional = true }\n'
            + 'feat_dep = { pkg = "alice/demo", version = ">=0.1.0", features = ["web", "config"], default-features = false }\n'
            + 'bare_dep = { pkg = "alice/demo", version = "^0.1.0", optional = false, features = [], default-features = true }\n'
        )
        self.assertEqual(index.manifest_metadata(valid, "bob/app", "1.0.0", versions), {
            "deps": [
                {"name": "opt_dep", "pkg": "alice/demo", "req": "^0.1.0", "optional": True},
                {"name": "feat_dep", "pkg": "alice/demo", "req": ">=0.1.0", "features": ["web", "config"]},
                {"name": "bare_dep", "pkg": "alice/demo", "req": "^0.1.0", "features": []},
            ]
        })

        app_api = Fixture()
        app_api.repository_id = 201
        app_api.release(
            "1.0.0",
            '[features]\ndefault = ["opt_dep"]\n[dependencies]\n'
            'opt_dep = { pkg = "alice/demo", version = "^0.1.0", optional = true, features = ["http"] }\n',
            name="app",
        )
        self.assertEqual(index.sync(self.root, app_api, "bob/app"), [], self.log.getvalue())
        row = json.loads((self.root / "bob/app").read_text("utf-8").splitlines()[0])
        self.assertEqual(row["deps"], [
            {"name": "opt_dep", "pkg": "alice/demo", "req": "^0.1.0", "optional": True, "features": ["http"]}
        ])
        index.verify(self.root)

        base = header + '[dependencies]\n'
        for invalid in [
            'lib = { pkg = "alice/demo", version = "^0.1.0", optional = "yes" }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", optional = 1 }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", features = "web" }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", features = [123] }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", features = [""] }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", features = [" web "] }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", default-features = 1 }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", default-features = "false" }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", path = "../foo", optional = true }',
            'lib = { pkg = "alice/demo", version = "^0.1.0", git = "https://github.com/alice/demo", features = ["web"] }',
            'lib = { pkg = "alice/demo", package = "alice/demo", version = "^0.1.0", optional = true }',
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(index.Invalid):
                index.manifest_metadata(base + invalid, "bob/app", "1.0.0", versions)

        for bad_dep in [
            {"name": "lib", "pkg": "alice/demo", "req": "^0.1.0", "optional": "yes"},
            {"name": "lib", "pkg": "alice/demo", "req": "^0.1.0", "optional": 1},
            {"name": "lib", "pkg": "alice/demo", "req": "^0.1.0", "features": "web"},
            {"name": "lib", "pkg": "alice/demo", "req": "^0.1.0", "features": [123]},
            {"name": "lib", "pkg": "alice/demo", "req": "^0.1.0", "features": [""]},
        ]:
            with self.subTest(bad_dep=bad_dep), self.assertRaises(index.Invalid):
                index.validate_record("bob/app", dict(row, deps=[bad_dep]))

    def test_multiple_commands_and_default_name(self):
        self.api.files[self.sha] += '\n[[bin]]\nentry = "cmd/demo"\n[[bin]]\nname = "demo-fmt"\n'
        self.register()
        row = json.loads(self.record.read_bytes())
        self.assertEqual(row["bins"], ["demo", "demo-fmt"])
        self.assertEqual(self.catalog()["bins"], row["bins"])
        self.assertEqual(self.catalog()["indexed_at"], row["indexed_at"])
        self.assertTrue(row["indexed_at"].endswith("Z"))
        self.api.release("0.2.0-beta", '[[bin]]\nname = "preview"')
        self.assertFalse(index.sync(self.root, self.api))
        self.assertEqual(self.catalog()["bins"], row["bins"])
        self.api.release("0.2.0")
        self.assertFalse(index.sync(self.root, self.api))
        self.assertNotIn("bins", self.catalog())

    def test_malformed_command_declarations(self):
        base = self.api.files[self.sha] + "\n"
        for extra in ('[bin]\nname = "demo"', '[[bin]]\nname = "lin"', '[[bin]]\nname = 42',
                      '[[bin]]\nname = "--force"', '[[bin]]\nname = "bad path"',
                      '[[bin]]\nentry = "../cmd"', '[[bin]]\nentry = "D:/other"',
                      '[[bin]]\nname = "demo"\n[[bin]]'):
            with self.subTest(extra=extra), self.assertRaises(index.Invalid):
                index.manifest_metadata(base + extra, self.name, "0.1.0", {})
        self.register()
        for fields in ({"bins": ["lin"]}, {"bins": ["test", "test"]}, {"indexed_at": "yesterday"}):
            with self.assertRaises(index.Invalid):
                index.validate_record(self.name, json.loads(self.record.read_bytes()) | fields)

    def test_backfill_keeps_history_and_original_index_date(self):
        self.register()
        old = json.loads(self.record.read_bytes())
        del old["indexed_at"]
        line = json.dumps(old)
        self.record.write_bytes((line + "\n").encode())
        index.write_json(self.root / "index.json", {
            "generated": "2026-12-12", "packages": index.catalog_rows(*index.load_index(self.root))
        })
        self.api.files[self.sha] += '\n[[bin]]\nname = "demo-cli"'
        history = "@1000000000\n+" + line + "\n@1100000000\n+" + line + "\n"
        with patch.object(index.subprocess, "check_output", return_value=history):
            self.assertFalse(index.sync(self.root, self.api))
        self.assertEqual(self.record.read_text(), line + "\n")
        self.assertEqual(self.catalog()["indexed_at"], "2001-09-09T01:46:40Z")
        self.assertEqual(self.catalog()["bins"], ["demo-cli"])
        self.api.reads.clear()
        self.assertFalse(index.sync(self.root, self.api))
        self.assertEqual(self.api.reads, [])
        self.api.release("0.2.0")
        self.assertFalse(index.sync(self.root, self.api))
        self.assertNotIn("bins", self.catalog())
        self.assertNotEqual(self.catalog()["indexed_at"], "2001-09-09T01:46:40Z")

    def test_catalog_and_pr_integrity(self):
        self.register()
        with patch.object(index.subprocess, "check_output", return_value=b"alice/demo\0"):
            with self.assertRaises(index.Invalid):
                index.verify(self.root, "base")
        self.record.write_bytes(self.record.read_bytes() * 2)
        with self.assertRaises(index.Invalid):
            index.verify(self.root)

    def test_semver_order_and_ranges(self):
        tags = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
                "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "10.0.0"]
        self.assertEqual(sorted(reversed(tags), key=index.version_key), tags)
        for invalid in ("v1.0.0", "1.0", "00.1.2", "1.0.0-01", "1.0.0-abc..0", "1.2.3+"):
            with self.assertRaises(index.Invalid):
                index.version_key(invalid)
        for tag, req, result in [
            ("0.0.4", "^0.0.3", False), ("0.1.8", "^0.1.1", True),
            ("0.2.0", "^0.1.1", False), ("1.3.0", "~1.2.0", False),
            ("1.2.3-rc.2", "^1.2.3-rc.1", True), ("1.2.4-rc.1", "^1.2.3-rc.1", False),
            ("1.2.0-rc.1", "*", False), ("1.2.0+xyz", "1.2.0", False),
            ("1.2.0", ">=1.2.0, <1.5.0", True), ("1.5.0", ">=1.2.0, <1.5.0", False),
            ("1.2.0", ">= 1.2.0, < 1.5.0", True),
            ("1.2.3", "^1.0.0, !=1.2.4", True), ("1.2.4", "^1.0.0, !=1.2.4", False),
            ("1.4.0", "^1.0.0 || ^2.0.0", True), ("2.1.0", "^1.0.0 || ^2.0.0", True),
            ("3.0.0", "^1.0.0 || ^2.0.0", False), ("1.2.3", "=1.2.3", True),
            ("1.3.0-alpha.1", ">=1.2.0, <1.5.0", False),
        ]:
            self.assertEqual(index.matches(tag, req), result, (tag, req))
        for bad_req in (">=1.2.0,", ",>=1.2.0", "^1.0.0 ||", "|| ^1.0.0", "==1.0.0", "latest"):
            with self.assertRaises(index.Invalid):
                index.matches("1.2.0", bad_req)

    def test_github_pagination_and_release_names(self):
        api = index.GitHub()
        page = [{"name": f"1.0.{i}", "commit": {"sha": self.sha}} for i in range(100)]
        tail = [{"name": "v1.1.0"}, {"name": "latest"}, {"name": "1.1.0", "commit": {"sha": self.sha}}]
        with patch.object(api, "read", side_effect=[page, tail]) as request:
            self.assertEqual(len(api.tags(self.name)), 101)
            self.assertIn("page=2", request.call_args.args[0])

    @staticmethod
    def make_tarball(files):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for rel, content in files.items():
                data = content.encode("utf-8")
                info = tarfile.TarInfo(name=f"repo-abc/{rel}")
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def test_pure_detection_and_transitive_deps(self):
        # Comments and string literals mentioning FFI do not disqualify pure packages
        pure_src = (
            '// import std.ffi\n'
            '/* @Extern("c_fn") /* nested @Link("z") */ */\n'
            'pub fun Greet() -> String { "import std.ffi @Extern @Link" }\n'
        )
        self.assertFalse(index.source_uses_ffi(pure_src))
        self.assertTrue(index.source_uses_ffi('import std.ffi\npub fun F() {}'))
        self.assertTrue(index.source_uses_ffi('@Extern("puts")\nfun puts()'))
        self.assertTrue(index.source_uses_ffi('@Link("sqlite3")\npub fun Open() {}'))

        # *_test.lin using std.ffi does not disqualify pure library
        pure_tar = self.make_tarball({
            "src/lib.lin": pure_src,
            "src/lib_test.lin": "import std.ffi\n@Test fun T() {}",
        })
        self.assertTrue(index.archive_is_pure(pure_tar, "src"))

        cli_tar = self.make_tarball({"src/lib.lin": pure_src, "cmd/tool.lin": "import std.ffi"})
        entries = index.manifest_entries('[package]\nname = "demo"\n[[bin]]\nentry = "cmd/tool.lin"')
        self.assertFalse(index.archive_is_pure(cli_tar, *entries))
        self.assertFalse(index.archive_is_pure(cli_tar, "src", "cmd"))

        ffi_tar = self.make_tarball({
            "src/lib.lin": "import std.ffi\npub fun Open() {}",
        })
        self.assertFalse(index.archive_is_pure(ffi_tar, "src"))

        # Empty entry (no .lin files) is not pure
        empty_tar = self.make_tarball({"README.md": "# hi"})
        self.assertFalse(index.archive_is_pure(empty_tar, "src"))

        # Transitive dep purity
        versions = {
            "alice/purelib": {"0.1.0": {"pure": True}},
            "alice/ffilib": {"0.1.0": {}},
        }
        self.assertTrue(index.deps_are_pure([{"pkg": "alice/purelib", "req": "^0.1.0"}], versions))
        self.assertFalse(index.deps_are_pure([{"pkg": "alice/ffilib", "req": "^0.1.0"}], versions))


if __name__ == "__main__":
    unittest.main()
