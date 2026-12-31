"""Plan isolated builds and check unsigned artifacts before signing."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def packages():
    result = {}
    for line in Path(".github/xbps/packages.txt").read_text().splitlines():
        name = line.partition("#")[0].strip()
        if not name:
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_+][a-zA-Z0-9_+.-]*", name) or name in result:
            raise SystemExit(f"Invalid or duplicate package: {name}")
        directory = Path("srcpkgs", name)
        template = (directory / "template").read_text()
        if directory.is_symlink() or f"pkgname={name}" not in template.splitlines():
            raise SystemExit(f"Expected a main package: {name}")
        version = re.search(r"^version=([a-zA-Z0-9.+]+)$", template, re.M)
        revision = re.search(r"^revision=([0-9]+)$", template, re.M)
        if not version or not revision:
            raise SystemExit(f"Expected literal version and revision: {name}")
        result[name] = f"{name}-{version[1]}_{revision[1]}.x86_64.xbps"
    if not result:
        raise SystemExit("Empty package list")
    return result


def git(*args):
    return subprocess.check_output(["git", *args])


def build_inputs(files, *, legacy=None):
    # Each listed application builds independently. Conservatively invalidate
    # all applications if a potential dependency outside the list changes.
    paths = ["common", "etc", "xbps-src"]
    if legacy:
        paths.extend([".github/xbps", ".github/workflows/void-repo.yml"])
    shared = hashlib.sha256(git("ls-tree", legacy or "HEAD", *paths))
    for entry in git("ls-tree", "HEAD:srcpkgs").splitlines():
        if entry.split(b"\t", 1)[1].decode() not in files:
            shared.update(entry)
    return shared


def previous_cache(files):
    # The last Pages build cached its binaries before collect failed. Only
    # migrate that trusted run while its commit is in the shallow checkout.
    ref = "1e1e75931d99fccf3fd5c113f9aba5309a457057"
    if os.getenv("VOID_IMAGE") != "ghcr.io/void-linux/void-glibc-full:latest":
        return None
    if ref not in git("rev-list", "--max-count=8", "HEAD").decode().splitlines():
        return None
    if git("diff", "--name-only", ref, "HEAD", "--", "common", "etc", "xbps-src",
           "srcpkgs", ".github/xbps/build.sh", ".github/xbps/Dockerfile"):
        return None
    return build_inputs(files, legacy=ref)


def plan(files):
    selected = os.getenv("PACKAGE", "")
    if selected and selected not in files:
        raise SystemExit(f"Unknown package: {selected}")
    publish = os.getenv("PUBLISH") == "true"
    shared = build_inputs(files)
    shared.update(git("ls-tree", "HEAD", ".github/xbps/build.sh", ".github/xbps/Dockerfile",
                      ".github/xbps/allowed_signers"))
    shared.update(os.getenv("VOID_IMAGE", "").encode())
    previous = previous_cache(files)
    matrix = []
    for name, filename in files.items():
        if selected and name != selected and not publish:
            continue
        digest = shared.copy()
        tree = git("rev-parse", f"HEAD:srcpkgs/{name}")
        digest.update(tree)
        legacy = ""
        if previous:
            old = previous.copy()
            old.update(tree)
            legacy = f"xbps-x86_64-202612-{name}-{old.hexdigest()}-52999390711-"
        template = Path("srcpkgs", name, "template").read_text()
        matrix.append({
            "name": name, "file": filename, "hash": digest.hexdigest(), "legacy": legacy,
            "group": "cargo" if "build_style=cargo" in template else "base",
            "rebuild": selected == name or os.getenv("FORCE") == "true",
        })
    print("matrix=" + json.dumps({"include": matrix}))


def collect(files):
    artifacts = Path("artifacts")
    expected = {artifacts / f"unsigned-{name}" / filename
                for name, filename in files.items()}
    actual = {p for p in artifacts.rglob("*") if not p.is_dir()}
    if actual != expected:
        raise SystemExit(f"Missing or unexpected artifacts: {actual ^ expected}")
    output = Path("out")
    output.mkdir()
    total = 0
    for path in sorted(expected):
        size = path.stat().st_size
        if path.is_symlink() or not path.is_file() or not size:
            raise SystemExit(f"Invalid artifact: {path}")
        if size >= 2**31:
            raise SystemExit(f"GitHub release assets must be smaller than 2 GiB: {path}")
        total += size
        print(f"- `{path.name}`: {size / 2**20:.1f} MiB")
        path.rename(output / path.name)
    print(f"\nTotal: {total / 2**20:.1f} MiB")


if __name__ == "__main__":
    {"plan": plan, "collect": collect}[sys.argv[1]](packages())
