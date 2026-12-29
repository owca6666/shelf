"""Build the Windows interface in a temporary directory before replacing an installation."""
import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
VERSION = "24.16.0"
# Published at https://nodejs.org/en/blog/release/v24.16.0
CHECKSUMS = {
    "arm64": "14834611d4c6b3c06054e7007732b90474c16e0b32f395e05b55a571ef71c6d2",
    "x64": "edaca9bd58ec8e92037dac4e877d52f6b8f430b81c18b57e264b4e2fb111cd56",
}


def node_tools(folder):
    arch = "arm64" if platform.machine().lower() == "arm64" else "x64"
    name = f"node-v{VERSION}-win-{arch}"
    archive = folder / "node.zip"
    print("Downloading temporary build tools from nodejs.org...", flush=True)
    with urllib.request.urlopen(f"https://nodejs.org/dist/v{VERSION}/{name}.zip", timeout=90) as response:
        with archive.open("wb") as file:
            shutil.copyfileobj(response, file)
    with archive.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != CHECKSUMS[arch]:
            raise ValueError("The Node.js download did not match its published checksum.")
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(folder)
    return folder / name


def build():
    with tempfile.TemporaryDirectory(prefix="shelf-") as tmp:
        folder = Path(tmp)
        tools = node_tools(folder)
        node = tools / "node.exe"
        npm = tools / "node_modules/npm/bin/npm-cli.js"
        web = folder / "web"
        shutil.copytree(SOURCE / "web-source", web)
        env = dict(os.environ, PATH=str(tools) + os.pathsep + os.environ.get("PATH", ""))
        print("Preparing the Shelf interface...", flush=True)
        subprocess.run([node, npm, "install", "--include=dev", "--include=optional", "--ignore-scripts",
                        "--no-audit", "--no-fund", "--cache", folder / "cache"], cwd=web, env=env, check=True)
        subprocess.run([node, "build.mjs"], cwd=web, env=env, check=True)
        output = web / "dist"
        index = (output / "index.html").read_text(encoding="utf-8")
        for ext in ("js", "css"):
            if not any(f"/assets/{p.name}" in index for p in (output / "assets").glob(f"app-*.{ext}")):
                raise ValueError(f"The interface is missing its {ext} file.")
        shutil.copytree(output, SOURCE / "web", dirs_exist_ok=True)


if __name__ == "__main__":
    build()
