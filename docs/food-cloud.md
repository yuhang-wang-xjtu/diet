# 饮食服务器与AI脚本

服务器：`https://whalestuff.site/qingheng/api/v1`。

## App使用

安装新版后，在“设置 → 饮食云同步”输入一次性连接码。连接后同步已有饮食记录，打开App、保存或删除食物时自动同步；也可在首页点“同步饮食 / 本次照片”。断网时记录仍保存在本机，稍后打开App或点同步继续上传。

每次记餐都可以“拍摄本次食物”或“从相册选图”，快捷食物、重复食物和手动录入都支持。照片属于这一次的饮食记录，不修改快捷菜品封面；编辑历史饮食可更换或移除照片。点击录入页封面可查看已添加的本次照片。

上传内容包括饮食日期、餐次、名称、热量、已填营养、份量快照、说明及本次照片。运动、体重、步数和快捷菜品库不上传。餐品封面与本次照片独立；没有主动给本次饮食添加照片时，不会把菜品封面当作实拍上传。

## AI脚本

脚本为 `scripts/qingheng.py`，只使用Python标准库。默认从未提交的 `.qingheng/access.json` 读取凭证，也可用 `--config` 指定私有配置，或设置 `QINGHENG_URL`、`QINGHENG_TOKEN` 环境变量。凭证不在公开源码和APK中。

```sh
python scripts/qingheng.py list --date 2026-12-12
python scripts/qingheng.py get <记录UUID>
python scripts/qingheng.py photo <记录UUID> --output meal.jpg
python scripts/qingheng.py patch <记录UUID> --file correction.json
python scripts/qingheng.py add --file new-food.json
python scripts/qingheng.py attach-photo <记录UUID> meal.jpg
python scripts/qingheng.py delete <记录UUID>
```

新增食物JSON示例，营养是本次实际摄入总量；`kcal`为千卡，蛋白质、脂肪、碳水为克，钠为毫克，未知营养用`null`：

```json
{
  "date": "2026-12-12",
  "meal": "lunch",
  "name": "米饭",
  "kcal": 176.73,
  "protein": 3.9,
  "fat": 0.45,
  "carbs": 38.85,
  "sodium": null,
  "details": "AI根据本次照片核对后填写"
}
```

修改文件只需包含要改的字段，例如 `{"kcal":200,"protein":8}`。修改营养但没有提供新的`portion`份量快照时，服务器会清除旧快照，避免App再次用旧参考营养覆盖AI修正的总量；照片和未修改字段保留。App下次同步时读回这些修改。

每条饮食使用独立UUID，重复名称不会合并。只上传本机发生实际修改的记录，服务器按记录处理新增、修改和删除；同时修改同一条记录时，后提交到服务器的修改生效。因此AI修改前应先读取最新记录，并避免与手机同时编辑同一条饮食。

## HTTP接口

除健康检查和连接码兑换外，接口需 `Authorization: Bearer <凭证>`。照片同样需要鉴权，不提供公开相册。

| 方法与路径 | 用途 |
| --- | --- |
| `GET /health` | 服务状态 |
| `POST /pair` | 用一次性连接码兑换App访问凭证 |
| `GET /foods?date=YYYY-MM-DD` | 按日期读取饮食，不传日期读取全部 |
| `GET /foods/<id>` | 读取一条记录 |
| `POST /foods` | 新增记录，不传id时生成UUID |
| `PATCH /foods/<id>` | 修改指定字段 |
| `DELETE /foods/<id>` | 删除记录并保留同步删除标记 |
| `POST /photos` | 上传JPEG或PNG图片，返回照片标识 |
| `GET /photos/<标识>` | 鉴权读取图片 |
| `POST /sync` | App上传变化并读取上次游标之后的服务器变化 |

## 服务维护

服务端位于 `server/`，使用Python标准库和SQLite。`install.sh`接受服务器HTTPS站点配置文件作为参数，安装专用systemd服务及Nginx接口路径；服务只监听本机回环端口。照片、数据库和访问凭证应保存在服务器私有目录，备份时一并备份。

管理员可用 `sudo -u qingheng python3 /opt/qingheng/app.py create-access --account owner` 生成脚本访问凭证和一次性连接码。应将输出重定向到权限为600的私有文件，不提交到GitHub。连接码14天内有效且仅能兑换一次；新手机需要重新生成连接码。已有记录不受生成新连接码影响。
