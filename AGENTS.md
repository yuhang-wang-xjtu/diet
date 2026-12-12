# 维护要求

- 每次完成应用更新，都要同步源码到 GitHub；正式 Release 和小版本统一发布到 whalestuff.site/qingheng/releases/，包含可安装 APK、SHA-256 文件和用户可见的更新说明，并更新 latest.json。今后不再依赖 GitHub Releases 分发更新。使用 scripts/publish-release.py 发布，详见 docs/app-updates.md。递增 versionName 和 versionCode，沿用原签名以保留覆盖安装能力。
- 发布说明只描述用户可见的变化，不包含本机路径、仓库迁移、验证过程或无关项目描述。
- 保留已有健康记录、自定义食物、图片和数值精度；修改显示格式或输入方式时，不改写未修改的历史数据。

- 不要写无意义的测试代码，只在非常必要的前提下写，否则宁可出现错误也不要提前防御。避免例行的全量测试、截图断言和重复构建检查。
