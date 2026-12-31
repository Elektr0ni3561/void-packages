"""Use the GitHub Releases API only for a dedicated draft in this fork."""

import json
import os
import re
import shutil
import subprocess
from urllib.parse import quote
from urllib.request import Request, urlopen

from repository import git


TAG = "local-builds"


def repository():
    repo = os.getenv("GITHUB_REPOSITORY")
    if not repo:
        remote = git("remote", "get-url", "origin").decode().strip()
        match = re.fullmatch(r"(?:git@github.com:|https://github.com/)(.+)", remote)
        if not match:
            raise SystemExit("Set GITHUB_REPOSITORY=OWNER/REPO for this remote")
        repo = match[1].removesuffix(".git")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise SystemExit("Invalid GitHub repository")
    return repo


class Draft:
    def __init__(self, create=False):
        self.repo = repository()
        self.token = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
        if not self.token and shutil.which("gh"):
            self.token = subprocess.check_output(
                ["gh", "auth", "token", "--hostname", "github.com"], text=True).strip()
        if not self.token:
            raise RuntimeError("Run gh auth login or provide GH_TOKEN with Contents: write")
        releases = [r for r in self.pages("") if r["tag_name"] == TAG]
        if len(releases) > 1 or any(not r["draft"] for r in releases):
            raise RuntimeError(f"Expected a single private draft named {TAG}")
        if not releases and create:
            releases.append(self.request("", "POST", data=json.dumps(
                {"tag_name": TAG, "name": TAG, "draft": True}).encode()))
        self.id = releases[0]["id"] if releases else None
        self.assets = {a["name"]: a for a in self.pages(f"/{self.id}/assets")} if self.id else {}

    def request(self, path, method="GET", data=None, output=None):
        domain = "uploads" if hasattr(data, "read") else "api"
        url = f"https://{domain}.github.com/repos/{self.repo}/releases{path}"
        request = Request(url, method=method, data=data)
        # Never forward the token to the asset storage redirect.
        request.add_unredirected_header("Authorization", f"Bearer {self.token}")
        if output is not None:
            request.add_header("Accept", "application/octet-stream")
        if domain == "uploads":
            request.add_header("Content-Length", str(os.fstat(data.fileno()).st_size))
            request.add_header("Content-Type", "application/octet-stream")
        elif data is not None:
            request.add_header("Content-Type", "application/json")
        with urlopen(request, timeout=120) as response:
            if output is not None:
                shutil.copyfileobj(response, output)
            elif method != "DELETE":
                return json.load(response)

    def pages(self, path):
        page = 1
        while True:
            items = self.request(f"{path}?per_page=100&page={page}")
            yield from items
            if len(items) < 100:
                return
            page += 1

    def download(self, asset, target):
        with target.open("wb") as stream:
            self.request(f"/assets/{asset['id']}", output=stream)
        if target.stat().st_size != asset["size"]:
            raise ValueError("Incomplete download")

    def upload(self, name, path):
        with path.open("rb") as stream:
            return self.request(f"/{self.id}/assets?name={quote(name)}", "POST", stream)

    def delete(self, asset):
        self.request(f"/assets/{asset['id']}", "DELETE")
