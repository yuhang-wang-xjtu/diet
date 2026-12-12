"""Publish a complete release, then atomically switch the app's latest manifest."""
import argparse
import fcntl
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

ROOT = Path("/var/www/qingheng/releases")
BASE = "https://whalestuff.site/qingheng/releases/"
VERSION = re.compile(r"[0-9]+(?:\.[0-9]+){0,3}")
CERT = "eae3fbe0ff5c456b8b778eaf386dee11c1d17c41571a46a441900e595900115f"


def write(path, text):
    path.write_text(text, encoding="utf-8")
    path.chmod(0o644)


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def page(title, content):
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>""" + html.escape(title) + """</title><style>
body{font:16px/1.7 system-ui,sans-serif;color:#233e34;background:#f6f7f2;margin:0}
main{max-width:720px;margin:auto;padding:32px 20px}h1{line-height:1.3}
article{background:white;border-radius:20px;padding:24px;margin:20px 0}
a{color:#246c53}a.download{display:inline-block;background:#246c53;color:white;
padding:12px 22px;border-radius:12px;text-decoration:none;margin:8px 0}
pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}
small{color:#596d62}code{overflow-wrap:anywhere}
</style><main>""" + content + "</main></html>\n"


def card(release, latest=False):
    version = release["version"]
    apk = release["apk"]
    return (
        f'<article><h2>轻衡 {html.escape(version)}{" · 最新版" if latest else ""}</h2>'
        f'<small>{html.escape(release["published_at"][:10])} · Android 8.0 及以上 · '
        f'{apk["size"] / 1024 / 1024:.2f} MB</small><br>'
        f'<a class="download" href="{html.escape(apk["url"], quote=True)}">下载 APK</a> '
        f'<a href="{BASE}{version}/{apk["name"]}.sha256">SHA-256 文件</a>'
        f'<pre>{html.escape(release["notes"])}</pre>'
        '<small>直接覆盖安装，保留已有记录；请勿先卸载旧版。</small>'
        f'<details><summary>安装包校验值</summary><code>{apk["sha256"]}</code></details></article>'
    )


def publish(source):
    release = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    version = release["version"]
    if not VERSION.fullmatch(version) or type(release["version_code"]) is not int:
        raise ValueError("Invalid release version")
    apk = release["apk"]
    name = f"qingheng-{version}.apk"
    if (release["package_name"] != "cn.qingheng.app" or release["certificate_sha256"] != CERT
            or apk["name"] != name or apk["url"] != f"{BASE}{version}/{name}"):
        raise ValueError("Package, signature or APK URL does not match Qingheng")
    data = (source / name).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    checksum = f"{digest}  {name}\n"
    if not 0 < len(data) <= 200 * 1024 * 1024 or len(data) != apk["size"] or digest != apk["sha256"]:
        raise ValueError("APK size or SHA-256 does not match manifest")
    if (source / (name + ".sha256")).read_text(encoding="ascii") != checksum:
        raise ValueError("Invalid SHA-256 file")
    releases = [json.loads(p.read_text(encoding="utf-8")) for p in ROOT.glob("*/manifest.json")]
    if releases and release["version_code"] <= max(r["version_code"] for r in releases):
        raise ValueError("versionCode must increase; published versions cannot be replaced")
    if releases and tuple(map(int, version.split("."))) <= max(tuple(map(int, r["version"].split("."))) for r in releases):
        raise ValueError("versionName must increase")
    if (ROOT / version).exists():
        raise ValueError("Version already published")
    with tempfile.TemporaryDirectory(prefix=".release-", dir=ROOT.parent) as temp:
        staged = Path(temp) / version
        staged.mkdir(mode=0o755)
        shutil.copyfile(source / name, staged / name)
        (staged / name).chmod(0o644)
        write(staged / (name + ".sha256"), checksum)
        write(staged / "manifest.json", encode(release))
        write(staged / "index.html", page(f"轻衡 {version}", f'<h1>轻衡</h1>{card(release)}<a href="{BASE}">全部版本</a>'))
        os.rename(staged, ROOT / version)
    releases.append(release)
    releases.sort(key=lambda r: r["version_code"], reverse=True)
    index = page("轻衡 · 版本发布", '<h1>轻衡 · 版本发布</h1><p>记录饮食、运动与体重，查看每日营养与热量缺口。</p>'
                 + "".join(card(r, i == 0) for i, r in enumerate(releases)))
    # The manifest changes last, so clients never discover an incomplete APK.
    for filename, contents in (("index.html", index), ("latest.json", encode(release))):
        temporary = ROOT / (filename + ".pending")
        write(temporary, contents)
        os.replace(temporary, ROOT / filename)
    print(json.dumps({"version": version, "page": BASE, "apk": apk["url"], "sha256": digest}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o755)
    with Path("/var/lock/qingheng-release.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        publish(args.directory.resolve())
