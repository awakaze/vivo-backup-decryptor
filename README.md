# vivo 备份解密工具

🔓 解密 vivo/iQOO 备份中的加密文件

### 📥 下载地址

**[👉 点此下载最新打包版 (双击即用 .exe) 👈](https://github.com/awakaze/vivo-backup-decryptor/releases/latest)**

> **⚠️ 注意与支持**：
> 现在 Release 里的打包版已经初步可用，但由于目前缺乏更多样本，并没有进行深度的优化测试。如果有用户不能正常解密，可以通过提交 GitHub Issue 或者联系 **B站 ID：GoogleLLC** 免费协助处理。

### 📖 使用文档

**[👉 快速开始指南：安装 / 命令行参数 / Web 界面 / 常见问题 👈](QUICKSTART.md)**

| 文档 | 内容 |
|---|---|
| [QUICKSTART.md](QUICKSTART.md) | **怎么用**：安装、参数表、Web 界面、排错、更新日志 |
| README.md（本文） | **为什么能解**：加密算法、文件格式、索引结构、密钥链、容器解析 |
| [README_EN.md](README_EN.md) | English version |

### 🖥️ 两种使用方式

| | Web 版（图形界面） | 命令行版 |
|---|---|---|
| 入口 | 双击 Release 打包版 `web.exe`，或 `python web.py` | `python decrypt.py` / `python decrypt_suite.py` |
| 适合 | 不熟悉命令行、单个中小型备份 | 大备份、需要日志、需要精确控制 |
| 状态 | ⚠️ **可能不完善** | ✅ 推荐 |

Web 版已知的不完善之处（细节见 [QUICKSTART](QUICKSTART.md#4-web-界面不完善说明)）：

- 结果直接写进 `<备份文件夹>/_已解密`，**不打包 ZIP、不提供下载链接**，需要备份所在磁盘有足够的剩余空间
- 定位为本机工具（`127.0.0.1:5000`），不是上传式的在线服务
- 没有命令行版的 `--log` / `--only` / `--keep-hash-names`，输出位置固定不可选
- 提示信息（回退命名 / 降级 / 容器失败）只展示前 5 条，完整列表见服务端窗口
- 几十 GB 以上的备份建议走命令行版：可以 `--log` 落盘日志、可以 `--only` 按容器分批跑、中断后直接重跑

<div align="center">

![Python](https://img.shields.io/badge/Python-3.6+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)

[English](README_EN.md) | 简体中文

</div>

> ## ⚠️ 两种备份格式，两个独立工具
>
> | | 老版互传（PhoneClone） | 新版办公套件（vivo Suite） |
> |---|---|---|
> | 入口 | `decrypt.py` | `decrypt_suite.py` |
> | 结构 | 哈希文件名 + `db/` LevelDB | `app/ common/ personal/ settings/ special/` 目录 |
> | 加密 | **XOR**（固定 8 字节密钥） | **AES-256-GCM**（密码派生密钥） |
> | 需要密码 | 否 | 是（创建备份时设置的密码） |
> | 解密原理 | 见下文「工作原理」 | 见下文「新版 vivo 办公套件备份解密」 |
>
> **两种格式完全不同、相互独立**，请根据备份目录结构选择对应工具：
> 目录含 `db/` 文件夹、文件名是 40 位十六进制 → 用 `decrypt.py`；
> 目录含 `app/ common/ personal/` 子目录和 `metadata` → 用 `decrypt_suite.py`。

## ✨ 功能特点

- 🚀 **快速简单** - 纯 Python 实现，命令行工具无第三方依赖
- 📁 **智能恢复** - 自动还原原始文件名和文件夹结构
- 🎯 **多格式支持** - 支持 JPEG、WebP、PNG、MP4 等多种格式
- 🖥️ **Web 界面** - 提供易用的浏览器图形界面
- 🔍 **自动识别** - 自动检测文件类型
- 📝 **可留痕** - 支持将控制台输出写入日志文件（`--log`）

## 📋 支持设备

本工具适用于以下设备创建的备份：

- **vivo** 手机（X 系列、S 系列、Y 系列等）
- **iQOO** 手机（iQOO 系列、Neo 系列、Z 系列等）
- **OPPO** 手机（部分型号的互传功能）
- **Realme** 手机（部分型号的互传功能）

✅ 已在备份格式版本 2 (`backupPackageVer: 2`) 上测试通过

## 📂 备份文件结构

**老版互传（PhoneClone，`decrypt.py`）：**

```
备份文件夹/
├── .backup                 # JSON 元数据（设备型号、时间戳）
├── db/                     # LevelDB 索引（文件名映射）
│   ├── 000005.ldb
│   ├── CURRENT
│   └── MANIFEST-XXXXXX
├── 11fdb14d89dc...         # SHA-1 命名的加密数据文件
├── 00a5097ee4db...
└── ...
```

**新版办公套件（vivo Suite，`decrypt_suite.py`）：**

```
备份目录/
├─ metadata       明文 JSON（d1..d6 密钥材料 + 机型/账号）
├─ manifest       加密，解密后为 JSON 索引
├─ business_info  加密，解密后为 JSON（备份说明）
├─ result_info / device_info / status_temp(_temp) / backup_log
├─ app/ common/ personal/ settings/ special/   ← 加密数据记录
└─ .nomedia
```

## 🔐 工作原理

### 加密算法

vivo 备份使用简单的 XOR 循环加密，密钥固定为 8 字节：

```
密钥: 5b 9d 2e f4 7f a3 c8 e1
```

加密公式：
```
密文[i] = 明文[i] XOR 密钥[i % 8]
```

### 文件格式类型

#### 类型 0/1 - 带魔术头的 JPEG

```
[4 字节: 80 7b 37 XX] + [XOR 加密数据]
```

- `807b3700` → JPEG with Exif (FFD8FFE1)
- `807b3701` → JPEG with JFIF (FFD8FFE0)

#### 无头部 - WebP/其他格式

```
[从 key[4] 开始的 XOR 加密数据]
```

使用密钥偏移 4 加密的文件，包括 WebP、PNG、MP4 等。

### 索引解析与文件名还原（最容易踩坑的部分）

文件名不是存在文件本身，而是存在 `db/*.ldb`（LevelDB）里。本工具的做法是**把 `.ldb` 当原始字节流整体扫描**，用正则提取 `40位哈希 → "filename":"..."` 映射：

```
pattern = ([0-9a-f]{40}).{0,200}"filename":"([^"]+)"
```

这个做法的代价：

- LevelDB 是块存储 + 前缀压缩，块内会出现**长度前缀字节**（如 `\x1d\x0c`）
- 极少数条目会把这类字节一起扫进 `filename`，得到形如
  `Pictures/Screenshots\x1d\x0ct_20250114_181553.jpg` 的路径
- Windows 不允许文件名含控制字符，写盘直接报 `[Errno 22] Invalid argument`

本工具的处理策略：

1. 清洗路径：控制字符与 Windows 非法字符 `<>:"/\|?*` 替换为 `_`，并去掉每段结尾的点和空格
2. 若清洗后仍无法写入（或路径无效），**回退成 `<哈希>.jpg`** 并在行尾标注 `(原名不可用: ...)`

> ⚠️ 受影响的文件**内容是完整的**，只是名字无法从索引还原。因为索引本身被污染，哈希与原始名的对应关系也不再可靠。

## 🔬 技术细节

### XOR 加密的安全性问题

该备份方案使用的 XOR 加密存在以下弱点：

1. **固定密钥** - 所有备份使用相同密钥，一旦破解即可解密所有文件
2. **无初始化向量(IV)** - 相同明文加密后结果相同
3. **已知明文攻击** - JPEG 头部固定，可轻易推导密钥
4. **频率分析** - 字节分布特征未被隐藏
5. **尾部泄露** - 零填充区域直接暴露密钥

**与现代加密对比：**
- AES-256-GCM：密钥空间 2^256，带认证，抗已知明文攻击
- ChaCha20-Poly1305：流式加密，每次使用不同的 nonce

### 为什么厂商使用弱加密？

可能的原因：
1. **性能优先** - XOR 运算极快，适合大文件加密
2. **向后兼容** - 老设备性能有限
3. **安全需求较低** - 备份数据通常存储在用户自己的电脑上
4. **混淆而非加密** - 主要目的是防止普通用户直接查看，而非抵御专业攻击

## 📝 支持的文件类型

| 格式 | 扩展名 | 检测特征 |
|------|--------|----------|
| JPEG | `.jpg` | `FFD8FF` |
| PNG | `.png` | `89504E47` |
| GIF | `.gif` | `GIF8` |
| WebP | `.webp` | `RIFF...WEBP` |
| MP4 | `.mp4` | 偏移 4 处的 `ftyp` |
| ZIP | `.zip` | `PK\x03\x04` |
| PDF | `.pdf` | `%PDF` |
| MP3 | `.mp3` | `FFFB/FFF3` |

## 🤝 贡献

欢迎贡献！请随时提交问题或拉取请求。

### 开发

```bash
# 克隆仓库
git clone https://github.com/awakaze/vivo-backup-decryptor.git
cd vivo-backup-decryptor

# 运行测试（如果有）
python -m pytest

# 运行代码检查
python -m pylint decrypt.py
```

## 📄 许可证

MIT License - 详见 [LICENSE](LICENSE) 文件

## ⚠️ 免责声明

本工具仅供教育和个人数据恢复目的使用。用户有责任确保他们有权解密数据。作者对滥用不承担任何责任。

## 🙏 致谢

- 逆向工程和密码分析社区
- 分享备份样本的 vivo/iQOO 用户

## 📚 参考资料

- [XOR 密码 - 维基百科](https://en.wikipedia.org/wiki/XOR_cipher)
- [JPEG 文件格式](https://en.wikipedia.org/wiki/JPEG)
- [WebP 规范](https://developers.google.com/speed/webp/docs/riff_container)
- [LevelDB 文档](https://github.com/google/leveldb)

## 📖 更多文档

- [快速开始指南](QUICKSTART.md) - 安装、参数、Web 界面、排错
- [English README](README_EN.md) - English version

---

# 新版 vivo 办公套件备份解密（`decrypt_suite.py`）

> 解密 **vivo 办公套件（vivo Suite / PC 端互传套件）** 生成的新版备份。
> 与上面的 `decrypt.py`（老版互传，XOR）**相互独立**，选择依据见顶部对比表。
> 本节只讲原理，用法与参数见 [QUICKSTART.md](QUICKSTART.md#3-命令行办公套件-decrypt_suitepy)。

## 密钥链（破解的关键）

```
密码 = 创建备份时设置的密码

① KEK = PBKDF2-HMAC-SHA256( 密码, 盐=base64解码(metadata.d5), 迭代=10000, 输出=32字节 )
        metadata.d5 是 32 字节【盐】
② K   = AES-256-GCM 解密( KEK, nonce=d1[0:12], 密文+标签=d1[12:44]+d1[44:60] )
        metadata.d1 = 60 字节 = [12 nonce][32 密文][16 标签]
        K 即"内容密钥"，同一备份内所有记录共用
```

逆向依据：反编译手机端「备份与恢复」`com.vivo.backuprestore`（`VivoEncryptionUtil.generateStrongPasswordHash` = PBKDF2-HmacSHA256，`VivoDecryptor.beginDecryption`，`EncryptedOutputStream.writeBuffer`）。

## 记录格式（最容易踩的坑）

每个加密文件 = 多条记录：

```
[4字节 大端 len] [12字节 iv] [AES-GCM 密文（len 字节 = 密文 + 16字节标签）]
```

- 完整记录 `len = 3276816 (0x320010)`（缓冲 3,276,800 字节 + 16 标签）。
- 每个 ~1GB 分块 ≈ 328 条记录。
- **每条记录有自己的随机 iv**。

⚠️ **必须逐记录用各自的 iv 解密**。若用第一条 iv 解整块，
只有第一条对，其余全成乱码（曾被误判为"二次加密/不可恢复"）。

```
每条记录：
  nonce = record[4:16]
  明文 = AES-256-GCM 解密(K, nonce, 密文和 16 字节认证标签)
```

每条记录均验证认证标签。记录截断或认证失败时会报告当前容器失败。
需要从已中断的备份里抢救内容时，加 `--salvage` 跳过标签校验，按 CTR 解出已写入的部分（可能含乱码）。

## 解密后的容器类型

| 容器 | 内容 | 类型 |
|---|---|---|
| pzv / kbv / qbv | 微信 / QQ / 企业微信数据 | Android Backup (.ab) tar |
| abv / prv / usv / ... | 相册、我的文件、App 等 | 流式 ZIP |

- **tar（.ab）**：`"ANDROID BACKUP\n5\n0\nnone\n"` + ustar tar。条目名 = `apps/<包名>/...`。
  解析要点：校验 checksum、跳过文件数据的 512 对齐填充。
- **流式 ZIP** 支持带或不带中央目录的条目。部分容器在每块数据前写入 4 字节大端长度。先按长度拼接负载，再解析本地头、解压 Deflate 数据并核对文件大小和可用的 CRC32。
- **辅助数据** 在完整解密时保存至 `_aux/`，包括应用图标、设置和备份清单。

大文件按 ~1GB 分块：`基名` + `基名__sub1..__subN`，每块内含多条记录。tar 与流式 ZIP 容器都边解密边解析，不落中间临时文件。

## 文件名处理与写入错误

容器里的条目名来自手机真实路径，可能直接违反 Windows 命名规则。工具侧的规则：

| 情况 | 处理 |
|---|---|
| `<>:"/\|?*` 与控制字符 | 替换为 `_`（不是删除，避免 `Документ.pdf` → `.pdf` 变成隐藏文件）|
| 每段结尾的点和空格 | 去掉（否则 Windows 静默截断导致撞名）|
| `CON / PRN / AUX / NUL / COM1-9 / LPT1-9` | 前面加 `_` |
| 其他 Unicode（中文、重音字母、西里尔文等）| 原样保留 |
| 清洗后重名 | 在同一容器内追加 `__2`、`__3` 等序号 |
| 路径无法写入 | 报告该容器失败，继续处理其他容器 |

## 实际恢复成果（156GB 主备份示例）

| 容器 | 恢复量 |
|---|---|
| abv | 1564 个 MP4 视频 / 52GB（1563 个可播放）|
| prv | 28707 个文件（28036 张 JPG，27971 张有效）|
| kbv | 70331 个文件（QQ 数据）|
| xbv | 2001 个文档（942 docx、520 doc、178 xlsx、146 pdf）|
| qbv / pzv | 企业微信 8010 个文件 / 微信数十万文件 |

---

<div align="center">

**用 ❤️ 为数据恢复而生**

[报告问题](https://github.com/awakaze/vivo-backup-decryptor/issues) · [请求功能](https://github.com/awakaze/vivo-backup-decryptor/issues)

</div>