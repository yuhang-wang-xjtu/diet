# 服务器应用更新

## 使用

正式版和小版本统一在[轻衡版本发布页](https://whalestuff.site/qingheng/releases/)提供，包含安装包、SHA-256 文件、更新说明和历史版本。源码继续同步到 GitHub，今后的更新分发不依赖 GitHub Releases。

0.1.16 及更早版本仍使用旧更新源，需要从上述页面下载一次新版并直接覆盖安装；不要先卸载，以保留已有记录。0.1.17 起无需配置更新源，在“设置 → 应用更新”点“检查更新”即可从 whalestuff.site 检查和下载新版。

应用请求 `https://whalestuff.site/qingheng/releases/latest.json`，使用递增的 Android versionCode 判断是否可更新，展示更新说明与安装包大小。仅接受该服务器版本目录内的 HTTPS APK 地址，大小为 1–200 MiB，必须带完整 SHA-256。

下载交给系统 DownloadManager，在后台可继续；返回应用可查看状态，失败后可清除并重试。下载完成后检查实际大小、SHA-256、包名 `cn.qingheng.app`、与发布信息一致且高于当前版本的 versionCode、最低 Android 版本，以及与当前应用一致的签名。通过后使用 FileProvider 交给系统安装器。安装需要允许轻衡“安装未知应用”，并由用户最终确认；不支持静默安装或签名轮换。

检查失败不影响本机记录。不会定期在后台检查更新。升级成功后清除该次更新下载，不修改健康数据、菜品、图片和饮食云连接。

## 发布新版本

1. 递增 `app/build.gradle.kts` 中的 versionName 和 versionCode。当前为 **0.1.17 / 20**。沿用既有签名构建完整 APK，保留覆盖安装能力；密钥不能提交到公开仓库。
2. 在 `docs/releases/` 编写只包含用户可见变化的更新说明。提交修改并同步 GitHub 源码。
3. 使用 Android SDK 的 aapt、apksigner 和已有 SSH 登录权限发布：

   ```powershell
   python scripts/publish-release.py --apk app/build/outputs/apk/debug/app-debug.apk --notes docs/releases/0.1.17.md --ssh-key <SSH私钥路径>
   ```

   设置好 JAVA_HOME 和 ANDROID_HOME；默认使用 build-tools 35.0.0，也可用 `--build-tools` 指定目录。已配置 SSH 默认密钥时可省略 `--ssh-key`。

4. 脚本读取 APK 中实际版本，验证包名和原签名，确认源码已同步 GitHub，生成安装包元数据及 SHA-256 文件后通过 SSH 上传。服务器禁止覆盖旧版本，要求版本号及 versionCode 同时增加；完整版本目录就绪后，最后原子替换 `latest.json`，避免手机发现尚未上传完整的新版。
5. 确认发布页、latest.json、APK 下载及校验文件可通过 HTTPS 访问。只需构建一次必要的安装包，不做例行全量测试和重复构建。

版本目录形如 `/qingheng/releases/0.1.17/`，内有 `index.html`、`manifest.json`、`qingheng-0.1.17.apk` 和 `.apk.sha256`。历史版本继续保留。

服务器发布脚本在 `server/publish_release.py`，部署到 `/opt/qingheng/publish_release.py`；公开文件存放于 `/var/www/qingheng/releases/`，由 Nginx 直接提供，不需要饮食访问凭证。安装包与更新说明均为公开内容，饮食数据和照片仍通过原有私有 API 访问。

## 更新清单

latest.json 和各版本的 manifest.json 使用相同结构，包含 version、version_code、package_name、published_at、notes、source_commit、certificate_sha256，以及 apk 对象中的 name、url、size 和 sha256。sha256 为64位十六进制文本，size 为字节数，notes 为纯文本。客户端使用 version_code 判断升级，以实际安装包验证版本和签名。

## 数据与权限

更新检查和下载仅向 whalestuff.site 发起普通 HTTPS 请求，不携带饮食云凭证或上传健康记录。饮食与本次照片仅在用户连接饮食云同步后通过私有 API 同步。下载使用应用目录，不请求共享存储权限；安装使用 REQUEST_INSTALL_PACKAGES 及系统安装授权。
