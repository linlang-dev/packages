"""Validate and extend the public Lin index without running package code."""

import argparse
import base64
import datetime as dt
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ".github/registry.json"
COMPONENT = r"[a-z0-9][a-z0-9_-]{0,63}"
NAME = re.compile(rf"{COMPONENT}/{COMPONENT}")
ALIAS = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]{0,63}")
SHA = re.compile(r"[0-9a-f]{40}")
NUMBER = r"(0|[1-9][0-9]*)"
IDENTIFIERS = r"[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*"
VERSION = re.compile(rf"{NUMBER}\.{NUMBER}\.{NUMBER}(?:-({IDENTIFIERS}))?(?:\+{IDENTIFIERS})?")
METADATA = {"description": 500, "description_zh": 500, "license": 120}
FFI_PATTERN = re.compile(r"\bimport\s+std\.ffi\b|@(?:Extern|Link)\b")


class Invalid(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Invalid(message)


def version_key(tag):
    """SemVer precedence, excluding build metadata. Numeric strings compare by length first."""
    match = VERSION.fullmatch(tag) if isinstance(tag, str) else None
    require(match, "invalid SemVer")
    major, minor, patch, pre = match.groups()
    core = tuple((len(part), part) for part in (major, minor, patch))
    parts = []
    for part in pre.split(".") if pre else []:
        if part.isdigit():
            require(len(part) == 1 or not part.startswith("0"), "leading zero in prerelease")
            parts.append((0, len(part), part))
        else:
            parts.append((1, part))
    return core, pre is None, tuple(parts)


def _parse_clause(clause):
    require(isinstance(clause, str) and clause == clause.strip() and clause, "invalid requirement")
    if clause == "*":
        return ("*", None, None)
    for op in (">=", "<=", "!=", "^", "~", ">", "<", "="):
        if clause.startswith(op):
            rest = clause[len(op):]
            ver = rest.strip() if op not in ("^", "~") else rest
            require(ver, "invalid requirement")
            return (op, ver, version_key(ver))
    return ("=", clause, version_key(clause))


def validate_requirement(req):
    require(isinstance(req, str) and req.strip(), "invalid requirement")
    groups = []
    for raw_group in req.split("||"):
        group = raw_group.strip()
        require(group, "invalid requirement")
        clauses = []
        for raw_clause in group.split(","):
            clause = raw_clause.strip()
            require(clause, "invalid requirement")
            clauses.append(_parse_clause(clause))
        groups.append(clauses)
    return groups


def _matches_clause(tag, key, op, ver, bound):
    if op == "*":
        return key[1]
    if op == "=":
        return tag == ver
    if op == "!=":
        return tag != ver if "+" in ver else key != bound
    if not key[1] and (bound[1] or key[0] != bound[0]):
        return False
    if op in ("^", "~"):
        if key < bound:
            return False
        major, minor, _ = bound[0]
        prefix = 2 if op == "~" else 1 if major[1] != "0" else 2 if minor[1] != "0" else 3
        return key[0][:prefix] == bound[0][:prefix]
    if op == ">=":
        return key >= bound
    if op == "<=":
        return key <= bound
    if op == ">":
        return key > bound
    if op == "<":
        return key < bound
    return False


def matches(tag, req):
    key = version_key(tag)
    groups = validate_requirement(req)
    for clauses in groups:
        if all(_matches_clause(tag, key, op, ver, bound) for op, ver, bound in clauses):
            if not key[1]:
                # Prerelease tag only matches an AND group that explicitly references a prerelease
                # with the same major.minor.patch.
                if not any(bound is not None and not bound[1] and bound[0] == key[0]
                           for op, _, bound in clauses if op != "!="):
                    continue
            return True
    return False


def metadata(source):
    fields = {}
    for key, limit in METADATA.items():
        if key not in source:
            continue
        value = source[key]
        require(isinstance(value, str) and len(value) <= limit and value.isprintable(),
                f"invalid {key}")
        fields[key] = value
    return fields


def validate_features(features, message="invalid features"):
    require(isinstance(features, list) and all(
        isinstance(f, str) and f and f == f.strip() and f.isprintable()
        for f in features
    ), message)


def validate_deps(deps, versions, name, target=""):
    require(isinstance(deps, dict), "invalid dependencies")
    names = set()
    records = []
    for key, spec in deps.items():
        alias = key.split("/")[-1]
        require(ALIAS.fullmatch(alias) and alias not in names and alias not in {"core", "std"},
                "invalid or duplicate import name")
        names.add(alias)
        optional = False
        features = None
        if isinstance(spec, str):
            package, req = key, spec
        else:
            require(isinstance(spec, dict)
                    and set(spec) <= {"version", "pkg", "package", "optional", "features", "default-features"}
                    and not ("pkg" in spec and "package" in spec), "use public index dependencies")
            package = spec.get("pkg", spec.get("package", key))
            req = spec.get("version")
            if "optional" in spec:
                require(type(spec["optional"]) is bool, "invalid optional flag")
                optional = spec["optional"]
            if "default-features" in spec:
                require(type(spec["default-features"]) is bool, "invalid default-features flag")
            if "features" in spec:
                validate_features(spec["features"], "invalid dependency features")
                features = list(spec["features"])
        require(isinstance(package, str) and package != name and package in versions and isinstance(req, str)
                and any(matches(tag, req) for tag in versions[package]), "unresolved public dependency")
        entry = {"name": alias, "pkg": package, "req": req}
        if target:
            entry["target"] = target
        if optional:
            entry["optional"] = True
        if features is not None:
            entry["features"] = features
        records.append(entry)
    return records


def validate_entry(entry):
    require(isinstance(entry, str) and entry and entry.isprintable() and "\\" not in entry and ":" not in entry
            and (entry == "." or all(x not in {"", ".", "..", ".git"} for x in entry.split("/"))),
            "entry must be inside the repository")


def validate_bins(bins):
    require(isinstance(bins, list) and bins and all(
        isinstance(name, str) and re.fullmatch(COMPONENT, name) and name != "lin" for name in bins
    ) and len(bins) == len(set(bins)), "invalid, reserved or duplicate binary name")


def manifest_bins(doc):
    # Mirror lin install's [[bin]] defaults. A regular library may also have
    # [package].entry, so never infer a command from that field alone.
    if "bin" not in doc:
        return []
    package = doc["package"]
    targets = doc["bin"]
    require(isinstance(targets, list) and targets, "expected [[bin]] tables")
    names = []
    for target in targets:
        require(isinstance(target, dict), "invalid [[bin]] table")
        name = target.get("name", "")
        entry = target.get("entry", "")
        names.append(package["name"] if name == "" else name)
        validate_entry(package.get("entry", "src") if entry == "" else entry)
    validate_bins(names)
    return names


def manifest_metadata(text, name, tag, versions):
    doc = tomllib.loads(text)
    package = doc.get("package")
    require(isinstance(package, dict) and package.get("name") == name.split("/")[1]
            and package.get("version") == tag, "lin.toml name or version does not match tag")
    validate_entry(package.get("entry", "src"))
    require("index" not in package, "custom index in public package")
    if "lin" in package:
        lin_req = package["lin"]
        require(isinstance(lin_req, str) and lin_req.strip(), "invalid package.lin requirement")
        validate_requirement(lin_req)
    collected_deps = validate_deps(doc.get("dependencies", {}), versions, name)
    targets = doc.get("target", {})
    require(isinstance(targets, dict), "invalid targets")
    for target_name, target in targets.items():
        require(isinstance(target_name, str) and target_name and target_name.isprintable()
                and isinstance(target, dict), "invalid target")
        for section in ("dependencies", "deps"):
            collected_deps.extend(validate_deps(target.get(section, {}), versions, name, target_name))
    fields = metadata(package)
    if bins := manifest_bins(doc):
        fields["bins"] = bins
    if collected_deps:
        fields["deps"] = collected_deps
    return fields


def strip_lin_comments_and_strings(src):
    """Strip line/block comments and string/char literals from Lin source."""
    out = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and src[i] != "\n":
                i += 1
        elif ch == "/" and nxt == "*":
            depth = 1
            i += 2
            while i < n and depth > 0:
                if src[i] == "/" and i + 1 < n and src[i + 1] == "*":
                    depth += 1
                    i += 2
                elif src[i] == "*" and i + 1 < n and src[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    i += 1
            out.append(" ")
        elif ch in ('"', "'"):
            quote = ch
            i += 1
            while i < n and src[i] != quote:
                if src[i] == "\\" and i + 1 < n:
                    i += 2
                else:
                    i += 1
            if i < n:
                i += 1
            out.append(" ")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def source_uses_ffi(src):
    return bool(FFI_PATTERN.search(strip_lin_comments_and_strings(src)))


def archive_is_pure(tarball_bytes, entry="src", *binary_entries):
    """Scan library and command entry points together, including single files."""
    entries = {entry, *binary_entries}
    prefixes = tuple(path + "/" for path in entries)
    found_lin = False
    with tarfile.open(fileobj=io.BytesIO(tarball_bytes), mode="r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            parts = member.name.split("/", 1)
            rel = parts[1] if len(parts) == 2 else member.name
            if "." not in entries and rel not in entries and not rel.startswith(prefixes):
                continue
            if not rel.endswith(".lin") or rel.endswith("_test.lin"):
                continue
            found_lin = True
            stream = tf.extractfile(member)
            if stream is None:
                continue
            text = stream.read(4 * 1024 * 1024).decode("utf-8", "replace")
            if source_uses_ffi(text):
                return False
    return found_lin


def deps_are_pure(deps, versions):
    """Return True if every dependency resolves to a pure version in the index."""
    for dep in deps:
        pkg_tags = versions.get(dep["pkg"], {})
        matched = [t for t in pkg_tags if matches(t, dep["req"])]
        if not matched:
            return False
        stable = [t for t in matched if version_key(t)[1]]
        best = max(sorted(stable or matched), key=version_key)
        if pkg_tags[best].get("pure") is not True:
            return False
    return True


def manifest_entries(text):
    doc = tomllib.loads(text)
    entry = doc["package"].get("entry", "src")
    return [entry, *(target.get("entry") or entry for target in doc.get("bin", []))]


def source(name):
    return f"https://github.com/{name}"


def validate_record_deps(name, deps):
    require(isinstance(deps, list), f"{name}: invalid deps")
    for item in deps:
        require(isinstance(item, dict) and set(item) <= {"name", "pkg", "req", "target", "optional", "features"}
                and {"name", "pkg", "req"} <= set(item), f"{name}: invalid dep entry")
        alias, pkg, req = item["name"], item["pkg"], item["req"]
        require(isinstance(alias, str) and ALIAS.fullmatch(alias) and alias not in {"core", "std"},
                f"{name}: invalid dep alias")
        require(isinstance(pkg, str) and NAME.fullmatch(pkg) and pkg != name,
                f"{name}: invalid dep package")
        validate_requirement(req)
        if "target" in item:
            tgt = item["target"]
            require(isinstance(tgt, str) and tgt and tgt.isprintable(), f"{name}: invalid dep target")
        if "optional" in item:
            require(type(item["optional"]) is bool, f"{name}: invalid dep optional flag")
        if "features" in item:
            validate_features(item["features"], f"{name}: invalid dep features")


def validate_activity(row):
    if "bins" in row:
        validate_bins(row["bins"])
    if "indexed_at" in row:
        stamp = row["indexed_at"]
        require(isinstance(stamp, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp),
                "expected UTC index timestamp")
        dt.datetime.fromisoformat(stamp)


def validate_record(name, row):
    require(isinstance(row, dict) and set(row) <= {
                "name", "vers", "git", "rev", "subdir", "deps", "pure", "indexed_at", "bins", *METADATA}
            and row.get("name") == name and row.get("git") == source(name) + ".git"
            and row.get("subdir", "") == "" and isinstance(row.get("rev"), str)
            and SHA.fullmatch(row["rev"]), f"{name}: invalid source or commit")
    version_key(row.get("vers"))
    metadata(row)
    validate_activity(row)
    if "deps" in row:
        validate_record_deps(name, row["deps"])
    if "pure" in row:
        require(type(row["pure"]) is bool, f"{name}: invalid pure flag")


def load_index(root):
    registry = json.loads((root / REGISTRY).read_text("utf-8"))
    require(isinstance(registry, dict), "invalid registry")
    versions = {}
    for name, identity in registry.items():
        require(NAME.fullmatch(name) and isinstance(identity, dict)
                and set(identity) <= {"repository_id", "owner_id", *METADATA}
                and all(type(identity.get(k)) is int and identity[k] > 0 for k in ("repository_id", "owner_id")),
                "invalid repository registration")
        metadata(identity)
        path = root / name
        require(not path.is_symlink() and not path.parent.is_symlink(), f"{name}: unexpected link")
        text = path.read_bytes().decode("utf-8")
        require(text.endswith("\n") and "\r" not in text, f"{name}: expected LF-terminated JSONL")
        versions[name] = {}
        for line in text.splitlines():
            row = json.loads(line)
            validate_record(name, row)
            require(row["vers"] not in versions[name], f"{name}: duplicate version")
            versions[name][row["vers"]] = row
        require(versions[name], f"{name}: no releases")
    ids = [record["repository_id"] for record in registry.values()]
    require(len(ids) == len(set(ids)), "repository registered more than once")
    for directory in root.iterdir():
        if directory.name in {".git", ".github"} or not directory.is_dir():
            continue
        require(not directory.is_symlink(), "unexpected directory link")
        for path in directory.iterdir():
            require(path.relative_to(root).as_posix() in registry, f"unregistered file: {path.name}")
    return registry, versions


def catalog_rows(registry, versions, legacy=None):
    result = []
    for name in sorted(registry):
        tags = versions[name]
        stable = [tag for tag in tags if version_key(tag)[1]]
        # For equal precedence choose the lexically smallest complete tag, like lin.
        latest = max(sorted(stable or tags), key=version_key)
        fields = metadata(registry[name]) | metadata(tags[latest])
        entry = {"name": name, "vers": latest, "git": source(name), **fields}
        # Old JSONL is append-only. Only the trusted catalog can carry a
        # backfill for a pre-migration version, never for a newer selection.
        info = tags[latest]
        if "indexed_at" not in info and legacy:
            info = legacy.get((name, latest), info)
        validate_activity(info)
        for field in ("indexed_at", "bins"):
            if field in info:
                entry[field] = info[field]
        if tags[latest].get("pure") is True:
            entry["pure"] = True
        result.append(entry)
    return result


def legacy_activity(catalog, versions):
    return {(row["name"], row["vers"]): row for row in catalog["packages"]
            if "indexed_at" in row and "indexed_at" not in versions.get(row["name"], {}).get(row["vers"], {})}


def first_index_times(root):
    """Find the first addition, not the last rewrite (e.g. a pure-flag backfill)."""
    history = subprocess.check_output(
        ["git", "log", "--reverse", "--no-renames", "--format=@%ct", "-U0", "--", ":(glob)[a-z0-9]*/*"],
        cwd=root, encoding="utf-8")
    dates = {}
    for line in history.splitlines():
        if line.startswith("@") and line[1:].isdigit():
            stamp = dt.datetime.fromtimestamp(int(line[1:]), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        elif line.startswith("+{"):
            row = json.loads(line[1:])
            dates.setdefault((row["name"], row["vers"], row["rev"]), stamp)
    return dates


def verify(root, base=None):
    registry, versions = load_index(root)
    catalog = json.loads((root / "index.json").read_text("utf-8"))
    dt.date.fromisoformat(catalog["generated"])
    require(catalog["packages"] == catalog_rows(registry, versions, legacy_activity(catalog, versions)),
            "index.json out of sync")
    if base:
        # Only the trusted main-branch sync can change generated records and identities.
        changes = subprocess.check_output(
            ["git", "diff", "--name-only", "--no-renames", "-z", base, "HEAD", "--"],
            cwd=root).decode().split("\0")
        for path in changes:
            require(path not in {REGISTRY, "index.json"} and not NAME.fullmatch(path),
                    "use the registration workflow instead of editing generated files")
    print(f"Verified {len(versions)} packages and {sum(map(len, versions.values()))} versions")


class GitHub:
    def read(self, endpoint):
        # gh handles authentication on developer machines and on GitHub-hosted runners.
        result = subprocess.run(["gh", "api", "--method", "GET", "repos/" + endpoint],
                                capture_output=True, timeout=30)
        if result.returncode:
            if "/contents/lin.toml?" in endpoint and b"HTTP 404" in result.stderr:
                raise Invalid("no root lin.toml")
            raise OSError("GitHub API error: " + result.stderr.decode("utf-8", "replace").strip())
        require(len(result.stdout) <= 2_000_000, "GitHub response too large")
        return json.loads(result.stdout)

    def repository(self, name):
        return self.read(name)

    def tags(self, name):
        tags = {}
        for page in range(1, 101):
            rows = self.read(f"{name}/tags?per_page=100&page={page}")
            for row in rows:
                tag = row["name"]
                try:
                    version_key(tag)
                except Invalid:
                    continue  # ignore non-release refs, including v-prefixed tags
                sha = row["commit"]["sha"]
                require(SHA.fullmatch(sha) and tag not in tags, "invalid or unstable tag list")
                tags[tag] = sha
            if len(rows) < 100:
                return tags
        raise Invalid("tag list exceeded scan limit")

    def manifest(self, name, sha):
        file = self.read(f"{name}/contents/lin.toml?ref={sha}")
        require(file.get("type") == "file" and file.get("encoding") == "base64"
                and file.get("size", 0) <= 128 * 1024, "invalid or oversized lin.toml")
        return base64.b64decode(file["content"]).decode("utf-8")

    def tarball(self, name, sha):
        result = subprocess.run(["gh", "api", "--method", "GET", f"repos/{name}/tarball/{sha}"],
                                capture_output=True, timeout=60)
        if result.returncode:
            raise OSError("GitHub tarball error: " + result.stderr.decode("utf-8", "replace").strip())
        require(len(result.stdout) <= 20_000_000, "repository tarball too large")
        return result.stdout


def identify(api, name):
    repo = api.repository(name)
    require(repo["full_name"].lower() == name and repo["private"] is False,
            "not the registered public repository")
    return {"repository_id": repo["id"], "owner_id": repo["owner"]["id"]}


def discover(api, name, identity, versions, report):
    actual = identify(api, name)
    if identity is not None:
        require(all(identity[k] == v for k, v in actual.items()), "owner or repository ID changed")
    tags = api.tags(name)
    known = versions.get(name, {})
    for tag, row in known.items():
        require(tags.get(tag) == row["rev"], f"tag {tag} deleted or moved; registration frozen")
    additions = []
    for tag in sorted(tags.keys() - known.keys(), key=lambda v: (version_key(v), v)):
        try:
            text = api.manifest(name, tags[tag])
            fields = manifest_metadata(text, name, tag, versions)
            if hasattr(api, "tarball"):
                tar_bytes = api.tarball(name, tags[tag])
                if archive_is_pure(tar_bytes, *manifest_entries(text)) and deps_are_pure(fields.get("deps", []), versions):
                    fields["pure"] = True
        except ValueError as error:
            report(name, f"skipped {tag} ({error})")
            continue
        row = {"name": name, "vers": tag, "git": source(name) + ".git",
               "rev": tags[tag], "subdir": "",
               "indexed_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **fields}
        validate_record(name, row)
        additions.append(row)
    require(known or additions, "no valid release tags")
    if additions:
        require(identify(api, name) == actual and api.tags(name) == tags,
                "repository or tags changed during sync; retry")
    return actual, additions


def write_json(path, doc):
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", "utf-8", newline="\n")


def sync(root, api, register="", dry_run=False):
    registry, versions = load_index(root)
    catalog = json.loads((root / "index.json").read_text("utf-8"))
    legacy = legacy_activity(catalog, versions)
    pending = {row["name"]: row["vers"] for row in catalog["packages"] if "indexed_at" not in row}
    dates = first_index_times(root) if pending and not register else {}
    if register:
        require(NAME.fullmatch(register), "registration must be a lowercase owner/name")
        require(register not in registry, "already registered; ownership changes need manual review")
    errors = []
    changed = False

    def report(name, reason):
        # Quote untrusted text rather than interpreting it as a runner command.
        message = f"{name}: {reason}".replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::warning::{message}", file=sys.stderr)
        errors.append(name)

    for name in [register] if register else sorted(registry):
        try:
            identity, additions = discover(api, name, registry.get(name), versions, report)
            # A historical lookup must never block publication of a newer tag.
            if not additions and name in pending:
                tag = pending[name]
                rev = versions[name][tag]["rev"]
                if stamp := dates.get((name, tag, rev)):
                    # Re-read each old default release at most once and only
                    # after validating the owner and all of its pinned tags.
                    doc = tomllib.loads(api.manifest(name, rev))
                    require(doc["package"]["name"] == name.split("/")[1] and doc["package"]["version"] == tag,
                            "historical manifest mismatch")
                    info = {"indexed_at": stamp}
                    if bins := manifest_bins(doc):
                        info["bins"] = bins
                    legacy[name, tag] = info
        except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
            report(name, error)
            continue
        if not additions:
            continue
        changed = True
        if name not in registry:
            registry[name] = identity
            versions[name] = {}
        lines = []
        for row in additions:
            print(f"{name} {row['vers']} {row['rev']}")
            versions[name][row["vers"]] = row
            lines.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        if not dry_run:
            path = root / name
            path.parent.mkdir(exist_ok=True)
            with path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.writelines(lines)
    rows = catalog_rows(registry, versions, legacy)
    if not dry_run:
        if register and register in registry:
            write_json(root / REGISTRY, dict(sorted(registry.items())))
        if changed or catalog["packages"] != rows:
            today = dt.datetime.now(dt.timezone.utc).date().isoformat()
            write_json(root / "index.json", {"generated": today, "packages": rows})
        verify(root)
    return errors


def backfill_pure(root, api):
    """Scan all existing indexed releases and populate the verified 'pure' flag."""
    registry, versions = load_index(root)
    # Two passes: pass 1 checks each release's own source; pass 2 propagates transitive dep purity.
    own_pure = {}
    for name in sorted(registry):
        for tag, row in sorted(versions[name].items(), key=lambda kv: version_key(kv[0])):
            text = api.manifest(name, row["rev"])
            tar_bytes = api.tarball(name, row["rev"])
            own_pure[(name, tag)] = archive_is_pure(tar_bytes, *manifest_entries(text))
            print(f"{name}@{tag}: own_pure={own_pure[(name, tag)]}")
    for (name, tag), is_own in own_pure.items():
        if is_own:
            versions[name][tag]["pure"] = True
        else:
            versions[name][tag].pop("pure", None)
    # Fixed-point propagation for transitive deps
    changed = True
    while changed:
        changed = False
        for name in sorted(registry):
            for tag, row in versions[name].items():
                if row.get("pure") is True and not deps_are_pure(row.get("deps", []), versions):
                    row.pop("pure", None)
                    changed = True
    for name in sorted(registry):
        lines = []
        for tag in sorted(versions[name], key=lambda v: (version_key(v), v)):
            row = versions[name][tag]
            validate_record(name, row)
            lines.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        (root / name).write_text("".join(lines), "utf-8", newline="\n")
    catalog = json.loads((root / "index.json").read_text("utf-8"))
    rows = catalog_rows(registry, versions, legacy_activity(catalog, versions))
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    write_json(root / "index.json", {"generated": today, "packages": rows})
    verify(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify")
    check.add_argument("--base")
    update = commands.add_parser("sync")
    update.add_argument("--register", default="")
    update.add_argument("--dry-run", action="store_true")
    commands.add_parser("backfill-pure")
    args = parser.parse_args()
    if args.command == "verify":
        verify(ROOT, args.base)
    elif args.command == "backfill-pure":
        backfill_pure(ROOT, GitHub())
    else:
        errors = sync(ROOT, GitHub(), args.register, args.dry_run)
        if errors:
            if os.getenv("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
                    stream.write("warnings=true\n")
            else:
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
