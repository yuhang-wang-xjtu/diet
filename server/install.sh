#!/bin/sh
set -eu
cd "$(dirname "$0")"
site=${1:?Provide the HTTPS nginx site configuration}
test -f "$site"
getent passwd qingheng >/dev/null || useradd --system --home-dir /var/lib/qingheng --shell /usr/sbin/nologin qingheng
install -d -m 755 /opt/qingheng
install -d -o qingheng -g qingheng -m 700 /var/lib/qingheng
install -m 644 app.py /opt/qingheng/app.py
install -m 644 publish_release.py /opt/qingheng/publish_release.py
install -d -m 755 /var/www/qingheng/releases
install -m 644 qingheng.service /etc/systemd/system/qingheng.service
install -m 644 nginx-location.conf /etc/nginx/snippets/qingheng-location.conf
backup="$site.qingheng-$(date +%Y%m%d%H%M%S)"
cp -p "$site" "$backup"
if ! grep -Fq 'include /etc/nginx/snippets/qingheng-location.conf;' "$site"; then
    python3 - "$site" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1]); source = p.read_text()
needle = 'server_name whalestuff.site;'
assert source.count(needle) == 1, 'Select the single HTTPS virtual host for whalestuff.site'
p.write_text(source.replace(needle, needle + '\n    include /etc/nginx/snippets/qingheng-location.conf;'))
PY
fi
if ! nginx -t; then cp -p "$backup" "$site"; exit 1; fi
systemctl daemon-reload
systemctl enable --now qingheng.service
systemctl restart qingheng.service
systemctl reload nginx
