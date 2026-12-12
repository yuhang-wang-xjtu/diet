#!/usr/bin/env python3
"""Read/write Qingheng foods and photos. Credentials never belong in source control."""
import argparse
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path(__file__).resolve().parents[1] / ".qingheng/access.json")
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list"); listing.add_argument("--date")
    get = sub.add_parser("get"); get.add_argument("id")
    add = sub.add_parser("add"); add.add_argument("--file", type=Path, help="JSON file; otherwise read stdin")
    edit = sub.add_parser("patch"); edit.add_argument("id"); edit.add_argument("--file", type=Path)
    delete = sub.add_parser("delete"); delete.add_argument("id")
    photo = sub.add_parser("photo"); photo.add_argument("id"); photo.add_argument("--output", type=Path, required=True)
    upload = sub.add_parser("attach-photo"); upload.add_argument("id"); upload.add_argument("file", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config.exists() else {}
    base = os.environ.get("QINGHENG_URL", config.get("url", "https://whalestuff.site/qingheng/api/v1")).rstrip("/")
    token = os.environ.get("QINGHENG_TOKEN", config.get("token"))
    if not token:
        parser.error("请通过环境变量QINGHENG_TOKEN或私有配置文件提供访问凭证")

    def request(path, method="GET", data=None, binary=False):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode() if data is not None else None
        call = Request(base + path, body, method=method, headers={"Authorization": "Bearer " + token,
                       "Content-Type": "image/jpeg" if isinstance(data, bytes) else "application/json"})
        with urlopen(call, timeout=90) as response:
            raw = response.read()
            return raw if binary else json.loads(raw)

    if args.command == "list":
        result = request("/foods" + ("?" + urlencode({"date": args.date}) if args.date else ""))
    elif args.command in ("get", "delete"):
        result = request("/foods/" + args.id, "DELETE" if args.command == "delete" else "GET")
    elif args.command in ("add", "patch"):
        data = json.loads(args.file.read_text(encoding="utf-8-sig") if args.file else sys.stdin.read())
        result = request("/foods" + ("/" + args.id if args.command == "patch" else ""), "PATCH" if args.command == "patch" else "POST", data)
    elif args.command == "attach-photo":
        image = request("/photos", "POST", args.file.read_bytes())
        result = request("/foods/" + args.id, "PATCH", {"photo": image["photo"]})
    else:
        food = request("/foods/" + args.id)
        if not food.get("photo"):
            parser.error("这条记录没有照片")
        args.output.write_bytes(request("/photos/" + food["photo"], binary=True))
        result = {"file": str(args.output)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except HTTPError as error:
        print(error.read().decode("utf-8"), file=sys.stderr)
        raise SystemExit(1)
