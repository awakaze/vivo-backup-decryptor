# 快速开始指南

本文件是**唯一的使用文档**：安装、参数、Web 界面、排错都在这里。
想了解加密原理 / 文件格式 / 密钥链，请看 [README.md](README.md)。

---

## 0. 我该用哪个工具？

先看备份目录长什么样：

| 目录里有什么 | 属于哪种备份 | 用哪个脚本 | 需要密码 |
|---|---|---|---|
| `db/` 文件夹 + 40 位十六进制文件名 + `.backup` | 老版互传（PhoneClone） | `decrypt.py` | 否 |
| `metadata` + `app/ common/ personal/ settings/ special/` | 新版办公套件（vivo Suite） | `decrypt_suite.py` | 是 |

两者**格式完全不同、互不通用**，用错脚本会直接报错或解出乱码。

---

## 1. 环境准备

- Python 3.6 或更高版本（`python --version` 可查看）
- 命令行工具本身**无第三方依赖**
- 办公套件版需要 `cryptography`，Web 界面需要 `flask`

```bash
# 克隆仓库
git clone https://github.com/awakaze/vivo-backup-decryptor.git
cd vivo-backup-decryptor

# 按需安装依赖
pip install cryptography      # 办公套件版
pip install -r requirements.txt   # Web 界面（flask + cryptography）
```

如果不装 Python，可直接用 Release 里的打包版 `web.exe`（双击即用，仅 Web 版）。

---

## 2. 命令行：老版互传 decrypt.py

### 参数表

| 参数 | 必需 | 说明 |
|---|---|---|
| `backup_dir` | 是 | 备份文件夹路径 |
| `output_dir` | 否 | 输出目录，默认 `<backup_dir>_decrypted` |
| `-v, --verbose` | 否 | 额外打印机型/版本/备份是否完整，以及失败文件 |
| `--keep-hash-names` | 否 | 用 `<40位哈希>.jpg` 命名，不还原原始文件名与目录 |
| `--log FILE` | 否 | 把控制台输出**同时**写入日志文件（UTF-8，覆盖写）|

### 示例

```bash
# 最常用：输出到 <备份文件夹>_decrypted
python decrypt.py "D:\backup\iQOO Neo9S Pro+ 20260903_175156"

# 指定输出目录（推荐单独建一个，别和备份混在一起）
python decrypt.py "D:\backup\iQOO Neo9S Pro+ 20260903_175156" "D:\backup\out"

# 详细模式 + 落盘日志
python decrypt.py "D:\backup\iQOO Neo9S Pro+ 20260903_175156" "D:\backup\out" -v --log "D:\backup\out.log"

# 只要内容、不要原名
python decrypt.py "D:\backup\iQOO Neo9S Pro+ 20260903_175156" "D:\backup\out" --keep-hash-names
```

**路径写法**：路径含空格或 `+` 等符号时必须用双引号包起来（Windows cmd 与 PowerShell 都一样）。

### 日志输出

两种方式二选一：

| 方式 | 命令 | 特点 |
|---|---|---|
| `--log` | `python decrypt.py "备份" "输出" --log run.log` | 屏幕与文件双写，可实时看进度；**推荐** |
| cmd 重定向 | `python decrypt.py "备份" "输出" > run.log 2>&1` | 不改代码即可用；但屏幕上没有输出 |

`>` 覆盖写、`>>` 追加写，`2>&1` 把报错信息也收进文件。
注意：参数写错（如备份目录不存在）会在日志文件创建之前就退出，这种情况只有 `2>&1` 重定向能抓到错误文本。

---

## 3. 命令行：办公套件 decrypt_suite.py

> 该格式密钥由密码派生，**必须提供创建备份时设置的密码**，没有密码无法解密。

### 参数表

| 参数 | 必需 | 说明 |
|---|---|---|
| `backup_dir` | 是 | 备份目录路径 |
| `out_dir` | 否 | 输出目录，默认 `<backup_dir>_restored` |
| `password` | 是 | 备份密码；不填会直接提示并退出 |
| `--only CONTAINER` | 否 | 只解某个容器基名（如 `pzv` 微信、`abv` 相册、`prv` 图片）|
| `--log FILE` | 否 | 把控制台输出同时写入日志文件（UTF-8，覆盖写）|
| `--salvage` | 否 | 抢救模式：跳过 GCM 标签校验，尽量解出中断/损坏备份已写入的内容（可能含乱码）|

### 示例

```bash
pip install cryptography

# 解密整个备份
python decrypt_suite.py "D:\backup\1787299407451-xxxx" "D:\backup\out" 你的密码

# 只解微信数据，并落盘日志
python decrypt_suite.py "D:\backup\1787299407451-xxxx" "D:\backup\out" 你的密码 --only pzv --log "D:\backup\pzv.log"

# 备份传输中断/分卷损坏，抢救已写入的部分
python decrypt_suite.py "D:\backup\1787299407451-xxxx" "D:\backup\out" 你的密码 --salvage
```

输出会按手机上真实路径重建（`storage/emulated/0/...`、`apps/<包名>/...`）。
大备份建议按容器用 `--only` 分批跑，避免一次占用太久。

---

## 4. Web 界面（不完善说明）

### 启动方式

```bash
pip install flask
python web.py
```

启动后会**自动打开浏览器**访问 `http://127.0.0.1:5000/`；
源码运行需要仓库里的 `templates/`、`static/` 目录；直接双击打包版 `web.exe` 则不需要 Python 环境。

> 本分支的 [web.exe](web.exe) 已包含本次修复（v2.2）。Release v1.1.2 起同步。
> 如果旧版提取的 M4A 无法播放，请保留原始备份，用新版重新解密到空目录。Web 版固定写入 `_已解密`，如需保留旧结果，请先将旧输出目录改名。

### 使用步骤

1. 点「选择文件夹」，在弹出的系统文件夹选择器里选中**备份根目录**（不上传文件，只读本机路径）
2. 备份格式默认「自动检测」：有 `db/` → 互传；有 `metadata` / `common/` → 办公套件
3. 若是办公套件备份，填写**备份密码**
4. 备份传输中断或分卷损坏时，可勾选「抢救模式」（等价于 `--salvage`）：跳过 GCM 校验，尽量抢救已写入的内容
5. 点「开始解密」，等待完成
6. 结果直接写到 **`<备份文件夹>/_已解密`**（不打包 ZIP、不提供下载链接）
7. 结果页会显示文件数、索引条目数，以及提示信息（回退命名 / 降级存放 / 容器失败）

### 已知不足（Web 版目前不完善）

- 结果就地写到备份目录下的 `_已解密`，**需要备份所在磁盘有足够剩余空间**，且不会给你一个压缩包
- 面向本机使用，只监听 `127.0.0.1`，不是可对外提供服务的在线工具
- 没有 `--log` / `--only` / `--keep-hash-names` 这些命令行选项，输出位置也固定不可选
- 提示信息最多展示前 5 条，完整内容在服务端窗口（黑框）里
- 几十 GB 以上的备份建议直接用命令行版：`--log` 留痕、`--only` 分批、中断后重跑

---

## 5. 输出说明

### 命令行成功示例

```
从索引中找到 114 个文件映射

  ✓ IMG_20260720_164053.jpg
  ✓ Screenshot_20240202_184845.webp
  ✓ video_20260115.mp4
  ...

==================================================
Decryption Complete
==================================================
Success: 16 files
Failed:  0 files
Output:  D:\backup\out
```

办公套件版是按容器汇总：

```
=== 容器 abv ===
  zip: 328 条记录 -> 1564 个文件 / 52000.0 MB

总计: 1564 个文件 / 52000.0 MB
输出目录: D:\backup\out
```

### 输出目录结构

解密后会尽可能还原原始目录结构：

```
输出文件夹/
├── DCIM/
│   └── Camera/
│       └── IMG_20260720_164053.jpg
├── Pictures/
│   └── Screenshots/
│       └── Screenshot_20240202.webp
└── Download/
    └── file.zip
```

办公套件版按容器保存文件。脚本会对每条记录验证 AES-GCM 标签，去掉分块长度头，并按 ZIP 条目的压缩方式解包。一次解密中遇到清洗后同名的文件会加 `__2` 等后缀。建议使用新的空目录，避免与旧版输出混在一起。

```
输出文件夹/
├── abv/          # 相册/视频（tar 或流式 ZIP 解出）
├── prv/          # 图片
├── pzv/          # 微信
└── _aux/         # 完整解密时保存应用图标、设置、个人数据和备份清单
```

---

## 6. 常见问题

### ❓ 报错 `[Errno 22] Invalid argument` / 文件名里出现 `\x1d\x0c`

**原因**：互传备份的文件名存在 `db/*.ldb`（LevelDB）里，工具是整体扫描原始字节提取的。LevelDB 的块内前缀压缩会产生长度前缀字节（如 `\x1d\x0c`），极少数条目会把这些字节一起扫进文件名，形成含控制字符的路径，Windows 不允许这类文件名。

**现状**：

- 命令行版（`decrypt.py`）与 Web 版（`web.py` / `web.exe`）都用同一套处理：非法字符替换为 `_`；万一仍写不进去，回退成 `<哈希>.jpg`（命令行在行尾标注 `(原名不可用: ...)`，Web 版在结果页的「提示」区列出），不会丢文件
- 受影响的文件**内容是完整的**，能正常打开，只是名字无法从索引还原
- 只想要干净文件名：加 `--keep-hash-names`

### ❓ 为什么容器会报告失败？

认证标签不匹配、分卷截断或文件写入失败都会使当前容器停止提取。其他容器会继续处理。请检查备份分卷、目标路径和磁盘空间。失败容器中可能已有部分文件，不能视为完整恢复。

如果只是想抢救中断备份里已经写入的内容，可以加 `--salvage`（Web 版勾选「抢救模式」）：跳过 GCM 校验，尽量把能解出的数据写出来，代价是可能产生乱码或不完整的文件。

### ❓ 文件名里的字符被换成了 `_`

清洗规则（只动真正非法的字符）：

| 情况 | 处理 |
|---|---|
| `<>:"/\|?*` 与控制字符 | 替换为 `_` |
| 每段结尾的点和空格 | 去掉 |
| `CON / PRN / AUX / NUL / COM1-9 / LPT1-9` | 前缀加 `_` |
| 中文、重音字母、西里尔文等 Unicode | 原样保留 |

### ❓ 为什么有些文件没有原始文件名？

备份可能被中断（`.backup` 中 `"success": false`）。文件仍可解密，但只能使用哈希值命名。
另外若索引条目本身被污染，对应文件也会退回哈希名。

### ❓ 办公套件版提示需要密码 / 解密时报 `InvalidTag`

- 密码就是**创建备份时设置的密码**，没有绕过方式（密钥由密码派生）
- 报 `InvalidTag` 基本是密码不对（或 `metadata` 文件被改动/不完整）

### ❓ 备份文件夹在哪里？

**Windows：**
- 通常在 `此电脑\手机型号\内部存储\PhoneClone` 或
- 连接手机后在 `MTP设备` 下查找

**Android：**
- `/storage/emulated/0/PhoneClone/`
- `/sdcard/PhoneClone/`

办公套件（PC 套件）的备份一般在套件里设置的备份目录下，目录名常形如 `1787299407451-xxxx`。

### ❓ 解密后的图片能正常打开吗？

可以。解密文件是完整有效的图片/视频，可直接用任何查看器/播放器打开。

### ❓ 能恢复联系人、短信等数据吗？

理论上可以。这些数据通常存储在 SQLite 数据库文件中（同样被加密），用相同方式解密后可以读取，但需要进一步分析数据库结构。

### ❓ 为什么有的备份文件夹只有几个文件？

备份过程可能被中断。`.backup` 中 `"success": false` 表示备份未完成，已传输的文件仍可正常解密。

### ❓ 解密失败怎么办？

1. **确认工具选对了**：`db/` → `decrypt.py`；`metadata` → `decrypt_suite.py`
2. **确认备份完整**：看 `.backup` 的 `success` 字段
3. **确认 Python 版本**：`python --version` ≥ 3.6
4. **办公套件版**：确认密码正确、已 `pip install cryptography`
5. **Web 版报错**：互传版与命令行共用同一套文件名清洗/回退逻辑，套件版单个容器失败也只影响该容器；整体报错时看服务端窗口（黑框）里的完整堆栈，或改用命令行版跑同一个备份来定位

---

## 7. 高级用法

### Python API

```python
from decrypt import decrypt_file, parse_file_index

# 解密单个文件
data, ext = decrypt_file('11fdb14d89dc23ae...')
if data:
    with open(f'output{ext}', 'wb') as f:
        f.write(data)

# 解析文件索引
hash_map = parse_file_index('backup/db')
print(hash_map['11fdb14d89dc23ae...'])
# 输出: storage/emulated/0/DCIM/Camera/IMG_20260720.jpg
```

办公套件版：

```python
from decrypt_suite import load_metadata, derive_keys, list_containers, decrypt_container

K = derive_keys("你的密码", load_metadata(backup_dir))
for c in list_containers(backup_dir):
    n, w, nrec, kind = decrypt_container(backup_dir, c, K, out_dir)
    print(c, kind, n, w)
```

### 只解密特定文件（互传）

命令行版没有"按哈希过滤"的参数。需要的话有两种做法：

- 用 `--keep-hash-names` 输出哈希名，再按需挑文件
- 在 `decrypt.py` 的循环里加一句过滤（属于改源码，注意备份原文件）：

```python
if not filename.startswith('11fdb'):   # 只处理特定哈希
    continue
```

### 保留哈希文件名

```bash
python decrypt.py "备份文件夹" --keep-hash-names
```

输出为 `<40位哈希>.jpg` 形式，不恢复原始文件名与目录结构。

---

## 8. 性能说明

| 文件数量 | 处理时间 | 内存占用 |
|---------|---------|---------|
| 10-50   | < 5 秒   | < 100 MB |
| 100-500 | < 30 秒  | < 200 MB |
| 1000+   | 1-3 分钟 | < 500 MB |

*实际性能取决于文件大小和硬盘速度。办公套件版的容器是流式处理的，内存占用与单个容器大小基本无关，但耗时以小时计（示例：156GB 主备份）。*

---

## 9. 安全说明

✅ **安全的操作：**
- 解密自己的备份数据
- 数据恢复和迁移
- 学习加密算法原理

❌ **禁止的操作：**
- 未经授权访问他人数据
- 用于任何非法目的
- 商业化使用他人数据

⚠️ **关于密码**：办公套件版把密码写在命令行里，会留在 shell 历史记录中。
在公共/共享电脑上操作时注意事后清理历史，或改用 Web 版输入。

---

## 技术支持

- **GitHub Issues**: [提交问题](https://github.com/awakaze/vivo-backup-decryptor/issues)
- **B站 ID**: GoogleLLC（见 [README.md](README.md) 顶部说明）
- **原理文档**: [README.md](README.md)
- **检查更新**: `git pull origin master`

---

## 更新日志

### v1.1.2 (2026-12-14)

- ✨ 新增 `--salvage` 抢救模式（Web 版为「抢救模式」勾选框）：跳过 GCM 标签校验，尽量解出中断/损坏备份已写入的内容
- 🚀 分块 ZIP 容器改为边去长度头边解析，不再把整个容器写成临时文件（省一份磁盘空间、少一轮全量读写）
- 🚀 辅助文件与 raw 容器改为流式写盘，不再把整个文件读进内存
- 🐛 容器失败时给出可读原因（如「AES-GCM 校验失败：密码错误，或备份数据损坏/截断」），不再只显示 `InvalidTag()`
- 🐛 Web 版密码错误时返回明确提示；结果页统计改为容器数，并单独显示文件数
- 🐛 `_aux` 下的文件不再出现 `info.xml.xml` 这类重复扩展名
- 🐛 输出目录位于 UNC 网络路径时不再拼出非法 `\\?\` 前缀
- 📦 重新打包 `web.exe`（v2.2）

### v1.1.2 包含：办公套件解包修复（2026-12-12）

- 修复部分 M4A 等文件无法打开的问题。识别流式 ZIP 的大端分块长度，避免将长度字段写进文件。
- 按顺序读取跨分卷的 Android Backup 数据，修复大于 4 GB 的 tar 容器重复读取首条记录的问题。
- 支持混合存储和 Deflate 压缩的 ZIP 条目，核对长度及可用的 CRC32。逐条验证 AES-GCM 标签，命令行不再打印解密密钥。
- 完整解密时将辅助数据和清单保存至 `_aux`。同一容器内清洗后重名的文件会加序号。
- 更新仓库内的 Windows 程序。

### v1.1.1 (2026-09-29)

- ✨ 新增 `--log FILE`：控制台输出同时写入日志文件（两个脚本都支持）
- 🐛 互传版：修复个别索引条目含控制字符（如 `\x1d\x0c`）导致 `[Errno 22] Invalid argument` 写盘失败
- 🐛 办公套件版：文件名清洗不再删除重音字母、西里尔文等非 CJK 字符，并规避 Windows 保留设备名与结尾的点/空格
- 🐛 办公套件版：写盘失败改为明确提示并降级到 `_flat/`，不再静默；单个文件失败不再中断整个容器
- 🖥️ Web 版：互传分支接入同一套文件名清洗与回退逻辑，单个文件/单个容器失败不再让整批请求失败；结果页新增提示区；修复结果列表文件名显示为空
- 📦 重新打包仓库根目录的 `web.exe`
- 📝 文档：README 聚焦技术分析，使用说明集中到 QUICKSTART

### v1.1.0 (2026-08-24)

- ✨ 新增 vivo 办公套件（vivo Suite）备份解密：`decrypt_suite.py`（AES-256-GCM，逐记录 iv）
- ✨ 支持 `--only` 按容器（pzv / abv / prv 等）解密
- ✨ Web 界面支持自动识别两种格式与密码输入

### v1.0.0 (2026-08-06)

- ✨ 初始版本发布
- ✨ 支持命令行和 Web 界面
- ✨ 自动识别多种文件格式
- ✨ 恢复原始文件名和目录结构
- ✨ 现代化深色主题 UI

---

**祝您数据恢复顺利！** 🎉