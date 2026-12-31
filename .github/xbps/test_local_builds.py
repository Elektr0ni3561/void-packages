"""Offline tests for draft import. No GitHub credentials or XBPS builds."""

import io
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import local_builds as local
import releases


class Draft:
    def __init__(self):
        self.assets = {}
        self.data = {}

    def upload(self, name, path):
        self.data[name] = path.read_bytes()
        self.assets[name] = {"id": len(self.data), "name": name, "size": len(self.data[name]),
                             "created_at": "2099-01-01T00:00:00Z"}
        return self.assets[name]

    def download(self, asset, target):
        target.write_bytes(self.data[asset["name"]])

    def delete(self, asset):
        del self.data[asset["name"]]


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        key = self.root / "test"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        signers = self.root / "signers"
        signers.write_text('builder namespaces="void-xbps-upload" ' +
                           (self.root / "test.pub").read_text())
        self.enterContext(patch.multiple(local, SIGNERS=signers, KEY=key))
        self.enterContext(patch.dict(os.environ, GITHUB_REPOSITORY="example/fork"))
        self.files = local.packages()
        self.name, self.filename = next(iter(self.files.items()))
        self.matrix = [{"name": self.name, "rebuild": False}]
        self.binary = self.root / self.filename
        props = plistlib.dumps({"pkgname": self.name, "pkgver": self.filename.removesuffix(".x86_64.xbps"),
                                "architecture": "x86_64"})
        with tarfile.open(self.binary, "w") as archive:
            entry = tarfile.TarInfo("./props.plist")
            entry.size = len(props)
            archive.addfile(entry, io.BytesIO(props))
        self.draft = Draft()
        self.out = self.root / "verified"

    def send(self, **changes):
        meta = local.identity(self.name, self.filename, local.build_inputs(self.files))
        meta.update(size=self.binary.stat().st_size, sha256=local.sha256(self.binary),
                    source_commit="a" * 40)
        meta.update(changes)
        local.upload_one(self.draft, self.binary, meta)
        return meta["asset"]

    def stage(self):
        return local.stage(self.draft, self.files, self.matrix, self.out)

    def test_import_and_cleanup(self):
        self.send()
        used = self.stage()
        self.assertIn(self.name, used)
        self.assertEqual(self.binary.read_bytes(), (self.out / self.filename).read_bytes())
        newer = self.send()
        with patch.object(local, "Draft", return_value=self.draft), \
                patch.dict(os.environ, IMPORTED=json.dumps(used)):
            local.cleanup()
            self.assertIn(newer, self.draft.data)
            self.assertEqual(len(self.draft.data), 2)
            for asset in self.draft.assets.values():
                if asset["name"] in self.draft.data:
                    asset["created_at"] = "2020-01-01T00:00:00Z"
            os.environ["IMPORTED"] = "{}"
            local.cleanup()
            self.assertFalse(self.draft.data)

    def test_force(self):
        self.send()
        self.matrix[0]["rebuild"] = True
        self.assertEqual(self.stage(), {})

    def test_invalid_uploads_fall_back(self):
        binary = self.send()
        self.draft.data[binary] = b"x" * self.binary.stat().st_size
        manifest = self.send().replace(".xbps", ".json")
        doc = json.loads(self.draft.data[manifest])
        doc["metadata"]["source_commit"] = "b" * 40
        self.draft.data[manifest] = json.dumps(doc).encode()
        self.send(template_hash="stale")
        self.send(build_inputs="stale")
        with patch.object(local.time, "time", return_value=1):
            self.send()
        with patch("sys.stdout", new_callable=io.StringIO) as log:
            self.assertEqual(self.stage(), {})
            self.assertEqual(log.getvalue().count("Rejected upload"), 5)
        self.assertFalse(self.out.exists())

    def test_wrong_package(self):
        with self.assertRaises(ValueError):
            local.inspect_package(self.binary, "another", self.filename)

    def test_release_must_be_a_draft(self):
        release = {"draft": False, "tag_name": "local-builds", "id": 5}
        with patch.dict(os.environ, GH_TOKEN="test"), \
                patch.object(releases.Draft, "pages", return_value=[release]):
            with self.assertRaises(RuntimeError):
                releases.Draft(create=True)

    def test_release_delivery(self):
        requests = []

        def respond(request, timeout):
            requests.append(request)
            self.assertEqual(request.get_header("Authorization"), "Bearer test")
            self.assertNotIn("Authorization", request.headers)
            if request.method == "POST" and request.full_url.startswith("https://uploads."):
                self.assertEqual(request.data.read(), self.binary.read_bytes())
                return io.BytesIO(b'{"id": 23}')
            if request.method == "POST":
                self.assertTrue(json.loads(request.data)["draft"])
                return io.BytesIO(b'{"id": 42}')
            if request.full_url.endswith("/assets/23"):
                return io.BytesIO(self.binary.read_bytes())
            return io.BytesIO(b"[]")

        with patch.dict(os.environ, GH_TOKEN="test"), patch.object(releases, "urlopen", respond):
            draft = releases.Draft(create=True)
            asset = draft.upload(self.filename, self.binary)
            asset["size"] = self.binary.stat().st_size
            draft.download(asset, self.root / "download")
            self.assertEqual((self.root / "download").read_bytes(), self.binary.read_bytes())
            draft.delete(asset)
            self.assertEqual(requests[-1].method, "DELETE")
            self.assertIn("/releases/42/assets?name=", requests[3].full_url)


if __name__ == "__main__":
    unittest.main()
