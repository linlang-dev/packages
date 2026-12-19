"""Validate and extend the public Lin index without running package code."""

import argparse
import base64
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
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


def validate_deps(deps, versions, name, target=""):
    require(isinstance(deps, dict), "invalid dependencies")
    names = set()
    records = []
    for key, spec in deps.items():
        alias = key.split("/")[-1]
        require(ALIAS.fullmatch(alias) and alias not in names and alias not in {"core", "std"},
                "invalid or duplicate import name")
        names.add(alias)
        if isinstance(spec, str):
            package, req = key, spec
        else:
            require(isinstance(spec, dict) and set(spec) <= {"version", "pkg", "package"}
                    and not ("pkg" in spec and "package" in spec), "use public index dependencies")
            package = spec.get("pkg", spec.get("package", key))
            req = spec.get("version")
        require(isinstance(package, str) and package != name and package in versions and isinstance(req, str)
                and any(matches(tag, req) for tag in versions[package]), "unresolved public dependency")
        entry = {"name": alias, "pkg": package, "req": req}
        if target:
            entry["target"] = target
        records.append(entry)
    return records


def manifest_metadata(text, name, tag, versions):
    doc = tomllib.loads(text)
    package = doc.get("package")
    require(isinstance(package, dict) and package.get("name") == name.split("/")[1]
            and package.get("version") == tag, "lin.toml name or version does not match tag")
    entry = package.get("entry", "src")
    require(isinstance(entry, str) and entry and "\\" not in entry and ":" not in entry
            and (entry == "." or all(x not in {"", ".", "..", ".git"} for x in entry.split("/"))),
            "entry must be inside the repository")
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
    if collected_deps:
        fields["deps"] = collected_deps
    return fields


def source(name):
    return f"https://github.com/{name}"


def validate_record_deps(name, deps):
    require(isinstance(deps, list), f"{name}: invalid deps")
    for item in deps:
        require(isinstance(item, dict) and set(item) <= {"name", "pkg", "req", "target"}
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


def validate_record(name, row):
    require(isinstance(row, dict) and set(row) <= {"name", "vers", "git", "rev", "subdir", "deps", *METADATA}
            and row.get("name") == name and row.get("git") == source(name) + ".git"
            and row.get("subdir", "") == "" and isinstance(row.get("rev"), str)
            and SHA.fullmatch(row["rev"]), f"{name}: invalid source or commit")
    version_key(row.get("vers"))
    metadata(row)
    if "deps" in row:
        validate_record_deps(name, row["deps"])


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


def catalog_rows(registry, versions):
    result = []
    for name in sorted(registry):
        tags = versions[name]
        stable = [tag for tag in tags if version_key(tag)[1]]
        # For equal precedence choose the lexically smallest complete tag, like lin.
        latest = max(sorted(stable or tags), key=version_key)
        fields = metadata(registry[name]) | metadata(tags[latest])
        result.append({"name": name, "vers": latest, "git": source(name), **fields})
    return result


def verify(root, base=None):
    registry, versions = load_index(root)
    catalog = json.loads((root / "index.json").read_text("utf-8"))
    dt.date.fromisoformat(catalog["generated"])
    require(catalog["packages"] == catalog_rows(registry, versions), "index.json out of sync")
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
        except ValueError as error:
            report(name, f"skipped {tag} ({error})")
            continue
        row = {"name": name, "vers": tag, "git": source(name) + ".git",
               "rev": tags[tag], "subdir": "", **fields}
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
    rows = catalog_rows(registry, versions)
    catalog = json.loads((root / "index.json").read_text("utf-8"))
    if not dry_run:
        if register and register in registry:
            write_json(root / REGISTRY, dict(sorted(registry.items())))
        if changed or catalog["packages"] != rows:
            today = dt.datetime.now(dt.timezone.utc).date().isoformat()
            write_json(root / "index.json", {"generated": today, "packages": rows})
        verify(root)
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify")
    check.add_argument("--base")
    update = commands.add_parser("sync")
    update.add_argument("--register", default="")
    update.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.command == "verify":
        verify(ROOT, args.base)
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
