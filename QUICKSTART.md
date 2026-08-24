# Quick Start Guide

## 快速开始指南

> 本项目支持**两种独立备份格式**，选择依据：
> - 目录含 `db/` + 40 位哈希文件名 → **互传**（用 `decrypt.py`，XOR，无需密码）
> - 目录含 `metadata` + `app/ common/ personal/` → **办公套件**（用 `decrypt_suite.py`，AES-GCM，需要密码）

### 方法一：命令行工具

#### 1. 克隆仓库
```bash
git clone https://github.com/Martlnez/vivo-backup-decryptor.git
cd vivo-backup-decryptor
```

#### 2. 运行解密 — 互传（PhoneClone，XOR）
```bash
# 基础用法（输出到默认目录）
python decrypt.py "备份文件夹路径"

# 指定输出目录
python decrypt.py "备份文件夹路径" "输出文件夹路径"

# 详细输出模式
python decrypt.py "备份文件夹路径" -v
```

#### 3. 运行解密 — 办公套件（vivo Suite，AES-GCM）
```bash
pip install cryptography

# 解密整个备份（密码 = 创建备份时设置的密码）
python decrypt_suite.py "备份文件夹路径" "输出文件夹路径" Wangyanke0120

# 只解某个容器（如微信数据 pzv）
python decrypt_suite.py "备份文件夹路径" "输出文件夹路径" Wangyanke0120 --only pzv
```

#### 示例
```bash
# Windows
python decrypt.py "C:\Users\YourName\Desktop\vivo S16 20260806_202318"

# 办公套件
python decrypt_suite.py "C:\backup\1787299407451-xxxx" "C:\out" Wangyanke0120
```

---

### 方法二：Web 界面（推荐）

#### 1. 安装依赖
```bash
pip install flask
# 或使用 requirements.txt
pip install -r requirements.txt
```

#### 2. 启动 Web 服务器
```bash
python web.py
```

#### 3. 打开浏览器
访问：`http://localhost:5000`

#### 4. 使用界面
1. 拖拽或选择备份文件夹
2. 选择备份格式（默认"自动检测"，会自动识别是互传还是办公套件）
3. 若是办公套件备份，填写**备份密码**
4. 点击"开始解密"
5. 等待处理完成
6. 下载解密后的 ZIP 文件

---

## 常见问题

### ❓ 备份文件夹在哪里？

**Windows：**
- 通常在 `此电脑\手机型号\内部存储\PhoneClone` 或
- 连接手机后在 `MTP设备` 下查找

**Android：**
- `/storage/emulated/0/PhoneClone/`
- `/sdcard/PhoneClone/`

### ❓ 文件夹结构是什么样的？

**互传（PhoneClone，用 `decrypt.py`）：**
```
备份文件夹/
├── .backup          (JSON 元数据文件)
├── db/              (索引目录)
│   ├── *.ldb
│   └── MANIFEST-*
└── [40位哈希文件]   (加密的数据文件)
```

**办公套件（vivo Suite，用 `decrypt_suite.py`）：**
```
备份文件夹/
├── metadata         (明文 JSON，含 d1..d6 密钥材料)
├── manifest / business_info   (加密)
├── app/ common/ personal/ settings/ special/   (加密数据)
└── .nomedia
```

### ❓ 解密失败怎么办？

1. **确认是 vivo/iQOO 备份**
   - 互传：检查是否有 `.backup` 文件、备份版本是否为 2
   - 办公套件：检查是否有 `metadata` 文件，且已正确填写备份密码

2. **检查文件完整性**
   - 备份是否完整（`.backup` 中 `success: true`）
   - 文件是否损坏

3. **Python 版本**
   - 确保 Python 3.6 或更高版本
   - 运行 `python --version` 检查

---

## 输出说明

### 成功示例
```
Found 114 file mappings in index

  ✓ IMG_20260720_164053.jpg
  ✓ Screenshot_20240202_184845.webp
  ✓ video_20260115.mp4
  ...

==================================================
Decryption Complete
==================================================
Success: 16 files
Failed:  0 files
Output:  vivo S16 20260806_202318_decrypted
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

---

## 高级选项

### 保持哈希文件名
```bash
python decrypt.py "备份文件夹" --keep-hash-names
```
输出将使用 `<hash>.jpg` 格式，不恢复原始文件名。

### 仅解密特定文件
修改 `decrypt.py` 中的过滤条件：
```python
if filename.startswith('.') or len(filename) != 40:
    continue
# 添加自定义过滤
if not filename.startswith('11fdb'):  # 仅处理特定哈希
    continue
```

---

## 性能说明

| 文件数量 | 处理时间 | 内存占用 |
|---------|---------|---------|
| 10-50   | < 5 秒   | < 100 MB |
| 100-500 | < 30 秒  | < 200 MB |
| 1000+   | 1-3 分钟 | < 500 MB |

*实际性能取决于文件大小和硬盘速度*

---

## 安全说明

✅ **安全的操作：**
- 解密自己的备份数据
- 数据恢复和迁移
- 学习加密算法原理

❌ **禁止的操作：**
- 未经授权访问他人数据
- 用于任何非法目的
- 商业化使用他人数据

---

## 技术支持

- **GitHub Issues**: [提交问题](https://github.com/Martlnez/vivo-backup-decryptor/issues)
- **查看文档**: [README.md](README.md)
- **检查更新**: `git pull origin master`

---

## 更新日志

### v1.0.0 (2026-08-06)
- ✨ 初始版本发布
- ✨ 支持命令行和 Web 界面
- ✨ 自动识别多种文件格式
- ✨ 恢复原始文件名和目录结构
- ✨ 现代化深色主题 UI

---

**祝您数据恢复顺利！** 🎉
