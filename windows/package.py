"""Makes dist/Shelf-Windows.zip. Build the web interface first: cd web && npm install && npm run build"""
import argparse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOP = "Shelf for Windows"


def crlf(path: Path) -> bytes:
    """Notepad, cmd and PowerShell are happiest with Windows line endings."""
    return path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-on-install", action="store_true",
                        help="Bundle web sources for local Windows builds without npm")
    online = parser.parse_args().build_on_install
    web = ROOT / "web" / "dist"
    if not online and not (web / "index.html").is_file():
        raise SystemExit("web/dist is missing. Build the web interface first.")
    out = ROOT / "dist" / ("Shelf-Windows-Setup.zip" if online else "Shelf-Windows.zip")
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("Install Shelf.cmd", "Uninstall Shelf.cmd", "README.txt"):
            z.writestr(f"{TOP}/{name}", crlf(ROOT / "windows" / name))
        z.writestr(f"{TOP}/files/setup.ps1", crlf(ROOT / "windows" / "setup.ps1"))
        for name in ("requirements.txt", "shelf_windows.py", "shelf.ico", "LICENSE"):
            z.write(ROOT / name, f"{TOP}/files/{name}")
        folders = [(ROOT / "app", "app")]
        if online:
            z.write(ROOT / "windows" / "build_web.py", f"{TOP}/files/build_web.py")
            for name in ("build.mjs", "index.html", "package.json", "tsconfig.json"):
                z.write(ROOT / "web" / name, f"{TOP}/files/web-source/{name}")
            for name in ("src", "public"):
                folders.append((ROOT / "web" / name, "web-source/" + name))
        else:
            folders.append((web, "web"))
        for folder, target in folders:
            for p in sorted(folder.rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts:
                    z.write(p, f"{TOP}/files/{target}/{p.relative_to(folder).as_posix()}")
    print(out)


if __name__ == "__main__":
    main()
