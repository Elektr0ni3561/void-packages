"""Sign tested XBPS builds locally and verify them before CI import."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import time
import uuid
from xml.parsers.expat import ExpatError

from releases import Draft, repository
from repository import build_inputs, git, packages


KEY = Path(os.getenv("XBPS_UPLOAD_KEY", "~/.config/xbps-upload/ed25519")).expanduser()
SIGNERS = Path(".github/xbps/allowed_signers")
NAMESPACE = "void-xbps-upload"
TTL = 14 * 86400
ASSET = re.compile(r"([\w+.-]+)-([a-zA-Z0-9.+]+)_([0-9]+)\.x86_64-([a-f0-9]{32})\.(json|xbps)")


def init_key():
    if KEY.resolve().is_relative_to(Path.cwd()):
        raise SystemExit("Keep the private key outside the checkout")
    if KEY.exists() or Path(f"{KEY}.pub").exists():
        raise SystemExit(f"Key already exists: {KEY}")
    KEY.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    subprocess.run(["ssh-keygen", "-t", "ed25519", "-C", NAMESPACE, "-f", KEY], check=True)
    public = Path(f"{KEY}.pub").read_text().strip()
    with SIGNERS.open("a") as out:
        print(f"builder namespaces=\"{NAMESPACE}\" {public}", file=out)
    print(f"Review and commit only {SIGNERS}. Keep {KEY} private.")


def identity(name, filename, shared):
    version, revision = filename[len(name) + 1:].removesuffix(".x86_64.xbps").rsplit("_", 1)
    return {
        "repository": repository(), "pkgname": name, "version": version,
        "revision": int(revision), "architecture": "x86_64", "libc": "glibc",
        "template_hash": git("rev-parse", f"HEAD:srcpkgs/{name}").decode().strip(),
        "build_inputs": shared.hexdigest(),
    }


def inspect_package(path, name, filename):
    if path.is_symlink() or not 0 < path.stat().st_size < 1_000_000_000:
        raise ValueError(f"Invalid file or size: {path}")
    raw = subprocess.check_output(["tar", "-xOf", path, "--occurrence=1", "./props.plist"])
    try:
        props = plistlib.loads(raw)
    except (plistlib.InvalidFileException, ExpatError) as exc:
        raise ValueError(f"Invalid XBPS properties: {path}") from exc
    if not isinstance(props, dict):
        raise ValueError("Invalid XBPS properties")
    if (props.get("pkgname") != name or props.get("architecture") != "x86_64"
            or props.get("pkgver") != filename.removesuffix(".x86_64.xbps")):
        raise ValueError(f"XBPS metadata does not match {filename}")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def message(metadata):
    return json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode()


def sign(metadata):
    signature = subprocess.check_output(
        ["ssh-keygen", "-q", "-Y", "sign", "-f", KEY, "-n", NAMESPACE],
        input=message(metadata))
    return {"metadata": metadata, "signature": signature.decode()}


def verify(envelope, expected, asset):
    metadata = envelope["metadata"]
    with tempfile.TemporaryDirectory() as tmp:
        signature = Path(tmp) / "manifest.sig"
        signature.write_text(envelope["signature"])
        subprocess.run(["ssh-keygen", "-Y", "verify", "-f", SIGNERS, "-I", "builder",
                        "-n", NAMESPACE, "-s", signature], input=message(metadata),
                       capture_output=True, check=True)
    if any(metadata.get(k) != v for k, v in expected.items()):
        raise ValueError("Source, environment or package mismatch")
    if metadata["asset"] != asset["name"] or metadata["size"] != asset["size"]:
        raise ValueError("Asset mismatch")
    if not 0 <= time.time() - metadata["created"] <= TTL:
        raise ValueError("Expired or future-dated upload")
    return metadata["sha256"]


def find_binary(filename, directory):
    root = directory or Path("hostdir/binpkgs")
    paths = [p for p in root.rglob(filename) if "debug" not in p.parts and p.is_file()]
    if len(paths) > 1:
        raise ValueError(f"Multiple copies of {filename}; select one with --directory")
    return paths[0] if paths else None


def checked_binary(name, filename, directory):
    path = find_binary(filename, directory)
    if not path:
        raise ValueError(f"Missing {filename}")
    built = path.stat().st_mtime_ns
    if any(p.lstat().st_mtime_ns > built for p in Path("srcpkgs", name).rglob("*")
           if not p.is_dir()):
        raise ValueError(f"{path} predates package files; verify the build first")
    inspect_package(path, name, filename)
    return path


def upload_one(draft, path, metadata):
    stem = path.name.removesuffix(".xbps") + "-" + uuid.uuid4().hex
    metadata.update(asset=stem + ".xbps", created=int(time.time()))
    envelope = sign(metadata)
    verify(envelope, metadata, {"name": metadata["asset"], "size": path.stat().st_size})
    with tempfile.TemporaryDirectory() as tmp:
        manifest = Path(tmp) / "manifest.json"
        manifest.write_text(json.dumps(envelope))
        uploaded = draft.upload(metadata["asset"], path)
        try:
            if uploaded["name"] != metadata["asset"] or uploaded["size"] != metadata["size"]:
                raise ValueError("GitHub changed the uploaded asset")
            draft.upload(stem + ".json", manifest)
        except Exception:
            draft.delete(uploaded)
            raise


def upload():
    parser = argparse.ArgumentParser(prog="xbps-upload", description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--init-key", action="store_true", help="Generate an SSH signing key and enroll its public key")
    mode.add_argument("--list", action="store_true", help="List local-builds draft assets")
    mode.add_argument("--delete", action="store_true", help="Delete all uploads for named packages")
    mode.add_argument("--all", action="store_true", help="Upload eligible binaries from packages.txt")
    mode.add_argument("--build", action="store_true", help="Lint, build with checks, then upload")
    parser.add_argument("--dry-run", action="store_true", help="Validate existing binaries without uploading")
    parser.add_argument("--directory", type=Path, help="Search this binary repository only")
    parser.add_argument("names", nargs="*")
    args = parser.parse_args(sys.argv[2:])
    if args.init_key or args.list:
        if args.names or args.dry_run or args.directory:
            parser.error("Use --init-key or --list alone")
        if args.init_key:
            return init_key()
        for name, asset in Draft().assets.items():
            if ASSET.fullmatch(name):
                print(asset["created_at"], asset["size"], name)
        return
    if args.all == bool(args.names):
        parser.error("Provide package names or --all")
    if args.delete:
        draft = Draft()
        for name, asset in draft.assets.items():
            match = ASSET.fullmatch(name)
            if match and match[1] in args.names:
                print("Delete", name)
                if not args.dry_run:
                    draft.delete(asset)
        return
    files = packages()
    if set(args.names) - files.keys():
        parser.error("Only applications in .github/xbps/packages.txt can be uploaded")
    if args.build and (args.directory or args.dry_run):
        parser.error("--build cannot be combined with --directory or --dry-run")
    if git("status", "--porcelain", "--", "srcpkgs", "common", "etc", "xbps-src",
           ".github/xbps/packages.txt"):
        parser.error("Commit package and build input changes first")
    shared = build_inputs(files)
    draft = None
    count = 0
    for name in dict.fromkeys(args.names or files):
        filename = files[name]
        if args.build:
            subprocess.run(["xlint", f"srcpkgs/{name}/template"], check=True)
            subprocess.run(["./xbps-src", "-Q", "-G", "-f", "-r", "upload", "pkg", name], check=True)
            args.directory = Path("hostdir/binpkgs/upload")
        try:
            path = checked_binary(name, filename, args.directory)
        except (ValueError, subprocess.SubprocessError) as exc:
            if not args.all:
                raise
            print(f"Skipping {name}: {exc}", file=sys.stderr)
            continue
        metadata = identity(name, filename, shared)
        metadata.update(source_commit=git("rev-parse", "HEAD").decode().strip(),
                        sha256=sha256(path), size=path.stat().st_size)
        print(path, metadata["sha256"], flush=True)
        if not args.dry_run:
            if not SIGNERS.exists() or not KEY.is_file():
                parser.error("Initialize an upload signer with --init-key")
            draft = draft or Draft(create=True)
            upload_one(draft, path, metadata)
        count += 1
    if not count:
        raise ValueError("No matching binaries")
    print("Validated" if args.dry_run else "Uploaded", count, "package(s)")


def stage(draft, files, matrix, destination):
    shared = build_inputs(files)
    imported = {}
    assets = sorted(draft.assets.values(), key=lambda a: a["created_at"], reverse=True)
    candidates = {m["name"] for m in matrix if not m["rebuild"]}
    for manifest in assets:
        match = ASSET.fullmatch(manifest["name"])
        if not match or match[5] != "json" or manifest["size"] > 16384:
            continue
        name = match[1]
        if name not in candidates or name in imported:
            continue
        filename = files[name]
        if manifest["name"].rsplit("-", 1)[0] != filename.removesuffix(".xbps"):
            continue
        try:
            binary = draft.assets[manifest["name"].removesuffix(".json") + ".xbps"]
            if not 0 < binary["size"] < 1_000_000_000:
                raise ValueError("Invalid asset size")
            with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
                path = Path(tmp) / filename
                doc = Path(tmp) / "manifest.json"
                draft.download(manifest, doc)
                digest = verify(json.loads(doc.read_bytes()), identity(name, filename, shared), binary)
                draft.download(binary, path)
                if sha256(path) != digest:
                    raise ValueError("Digest mismatch")
                inspect_package(path, name, filename)
                destination.mkdir(exist_ok=True)
                path.rename(destination / filename)
                imported[name] = [binary["id"], manifest["id"]]
        except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            print(f"::warning::Rejected upload for {name}: {type(exc).__name__}")
    return imported


def imports():
    result = {}
    matrix = json.loads(os.environ["MATRIX"])["include"]
    if SIGNERS.is_file() and any(not item["rebuild"] for item in matrix):
        try:
            result = stage(Draft(), packages(), matrix, Path("verified"))
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"::warning::Local imports unavailable: {type(exc).__name__}")
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("imports=" + json.dumps(result, separators=(",", ":")), file=out)


def cleanup():
    used = {i for pair in json.loads(os.getenv("IMPORTED", "{}")).values() for i in pair}
    draft = Draft()
    for asset in draft.assets.values():
        if ASSET.fullmatch(asset["name"]):
            age = datetime.now(timezone.utc) - datetime.fromisoformat(asset["created_at"])
            if asset["id"] in used or age.total_seconds() >= TTL:
                draft.delete(asset)


if __name__ == "__main__":
    try:
        {"upload": upload, "imports": imports, "cleanup": cleanup}[sys.argv[1]]()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
