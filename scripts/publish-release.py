"""Verify an APK and publish it to whalestuff.site using SSH."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import uuid

PROJECT = Path(__file__).resolve().parents[1]
BASE = "https://whalestuff.site/qingheng/releases/"
CERT = "eae3fbe0ff5c456b8b778eaf386dee11c1d17c41571a46a441900e595900115f"


def run(*args, cwd=None):
    result = subprocess.run([str(arg) for arg in args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--notes", required=True, type=Path)
    parser.add_argument("--ssh-key", type=Path)
    parser.add_argument("--host", default="ubuntu@whalestuff.site")
    parser.add_argument("--build-tools", type=Path)
    args = parser.parse_args()
    apk = args.apk.resolve()
    notes = args.notes.read_text(encoding="utf-8-sig").strip()
    if not notes:
        raise ValueError("Release notes cannot be empty")
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if not sdk and os.name == "nt":
        sdk = str(Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk")
    tools = args.build_tools or Path(sdk or "") / "build-tools/35.0.0"
    aapt = tools / ("aapt.exe" if os.name == "nt" else "aapt")
    apksigner = tools / ("apksigner.bat" if os.name == "nt" else "apksigner")
    # Relative APK name avoids aapt issues with non-ASCII parent directories.
    badging = run(aapt, "dump", "badging", apk.name, cwd=apk.parent)
    package = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging)
    if not package or package[1] != "cn.qingheng.app" or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,3}", package[3]):
        raise ValueError("Not a Qingheng release APK")
    version, code = package[3], int(package[2])
    signature = run(apksigner, "verify", "--print-certs", apk.name, cwd=apk.parent)
    certificates = re.findall(r"Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]+)", signature)
    if [value.lower() for value in certificates] != [CERT]:
        raise ValueError("Signing certificate changed; cannot update existing installations")
    commit = run("git", "rev-parse", "HEAD", cwd=PROJECT).strip()
    if run("git", "status", "--porcelain", cwd=PROJECT).strip():
        raise ValueError("Commit and sync source before publishing")
    remote = json.loads(run("gh", "api", "repos/yuhang-wang-xjtu/diet/git/ref/heads/master"))
    if remote["object"]["sha"] != commit:
        raise ValueError("GitHub source is not synchronized")
    name = f"qingheng-{version}.apk"
    digest = hashlib.sha256(apk.read_bytes()).hexdigest()
    manifest = {
        "version": version, "version_code": code, "package_name": package[1],
        "published_at": datetime.now(timezone.utc).isoformat(),
        "notes": notes, "source_commit": commit, "certificate_sha256": CERT,
        "apk": {"name": name, "url": f"{BASE}{version}/{name}", "size": apk.stat().st_size, "sha256": digest},
    }
    ssh_options = ["-o", "BatchMode=yes"]
    if args.ssh_key:
        ssh_options += ["-i", str(args.ssh_key.resolve()), "-o", "IdentitiesOnly=yes"]
    remote_dir = f"/home/ubuntu/qingheng-release-{uuid.uuid4().hex}"
    with tempfile.TemporaryDirectory(prefix="qingheng-release-") as temp:
        staged = Path(temp)
        shutil.copyfile(apk, staged / name)
        (staged / (name + ".sha256")).write_text(f"{digest}  {name}\n", encoding="ascii")
        (staged / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        run("ssh", *ssh_options, args.host, f"mkdir -m 700 {shlex.quote(remote_dir)}")
        for filename in (name, name + ".sha256", "manifest.json"):
            run("scp", *ssh_options, staged / filename, f"{args.host}:{remote_dir}/{filename}")
        print(run("ssh", *ssh_options, args.host,
                  f"sudo -n python3 /opt/qingheng/publish_release.py {shlex.quote(remote_dir)}").strip())
        # Only remove this invocation's three uploaded files and empty staging directory.
        command = "rm -- " + " ".join(shlex.quote(f"{remote_dir}/{f}") for f in (name, name + ".sha256", "manifest.json"))
        run("ssh", *ssh_options, args.host, command + " && rmdir -- " + shlex.quote(remote_dir))


if __name__ == "__main__":
    main()
