# vivo Backup Decryptor

🔓 Decrypt encrypted files from vivo/iQOO backups

### 📥 Download

**[👉 Download the latest prebuilt package (double-click .exe) 👈](https://github.com/awakaze/vivo-backup-decryptor/releases/latest)**

> **⚠️ Notes & support**:
> The packaged build in Releases is usable, but since we still lack enough samples it has not been heavily optimized or tested. If decryption does not work for you, please open a GitHub Issue, or contact **Bilibili ID: GoogleLLC** for free help.

### 📖 Documentation

**[👉 Quick Start: install / CLI options / web UI / troubleshooting 👈](QUICKSTART.md)**

| Document | Content |
|---|---|
| [QUICKSTART.md](QUICKSTART.md) | **How to use it**: install, options, web UI, troubleshooting, changelog |
| README_EN.md (this file) | **How it works**: cipher, file formats, index layout, key chain, container parsing |
| [README.md](README.md) | 中文说明 |

### 🖥️ Two ways to run it

| | Web UI | Command line |
|---|---|---|
| Entry | Double-click the packaged `web.exe`, or `python web.py` | `python decrypt.py` / `python decrypt_suite.py` |
| Best for | Users who avoid the terminal, small-to-medium backups | Large backups, logging, precise control |
| Status | ⚠️ **May be incomplete** | ✅ Recommended |

Known limitations of the web UI (details in [QUICKSTART](QUICKSTART.md#4-web-界面不完善说明)):

- Results are written to `<backup folder>/_已解密` — **no ZIP packaging and no download link**, so the backup drive needs enough free space
- It is a local-only tool (`127.0.0.1:5000`), not an upload-based online service
- It has no equivalent of `--log` / `--only` / `--keep-hash-names`, and the output location is fixed
- Only the first 5 notices (fallback naming / downgraded dumps / container failures) are shown in the UI; the full list goes to the server console
- For anything above tens of GB, use the CLI: `--log` for logs, `--only` to process one container at a time, re-runnable after an interruption

<div align="center">

![Python](https://img.shields.io/badge/Python-3.6+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)

English | [简体中文](README.md)

</div>

> **Two independent formats:**
> - `decrypt.py` — old **PhoneClone (互传)** backups: SHA-1 hash filenames + LevelDB index + **XOR** encryption (this README).
> - `decrypt_suite.py` — new **vivo Suite (办公套件)** backups: `app/common/personal/` dirs + **AES-256-GCM** encryption (password-derived key). See the [vivo Suite section](README.md#新版-vivo-办公套件备份解密decrypt_suitepy) in the Chinese README.
>
> Pick the tool by looking at the backup directory:
> contains `db/` with 40-hex filenames → `decrypt.py`; contains `metadata` with `app/ common/ personal/` → `decrypt_suite.py`.

## ✨ Features

- 🚀 **Fast & Simple** - Pure Python, no dependencies required for the CLI
- 📁 **Smart Recovery** - Restores original filenames and folder structure
- 🎯 **Multi-format** - Supports JPEG, WebP, PNG, MP4, and more
- 🖥️ **Web Interface** - Easy-to-use browser-based GUI
- 🔍 **Auto-detection** - Identifies file types automatically
- 📝 **Traceable** - Console output can be mirrored to a log file (`--log`)

## 📋 Supported Devices

This tool works with backups created by:

- **vivo** phones (X series, S series, Y series, etc.)
- **iQOO** phones (iQOO series, Neo series, Z series, etc.)
- **OPPO** phones (some models with PhoneClone)
- **Realme** phones (some models with PhoneClone)

✅ Tested on backup format version 2 (`backupPackageVer: 2`)

## 📂 Backup Structure

**Old PhoneClone (`decrypt.py`):**

```
backup_folder/
├── .backup                 # JSON metadata (device model, timestamp)
├── db/                     # LevelDB index (filename mappings)
│   ├── 000005.ldb
│   ├── CURRENT
│   └── MANIFEST-XXXXXX
├── 11fdb14d89dc...         # SHA-1 named encrypted files
├── 00a5097ee4db...
└── ...
```

**New vivo Suite (`decrypt_suite.py`):**

```
backup_dir/
├─ metadata       plaintext JSON (d1..d6 key material + device info)
├─ manifest       encrypted (JSON index after decrypt)
├─ business_info  encrypted
├─ app/ common/ personal/ settings/ special/   ← encrypted data records
└─ .nomedia
```

## 🔐 How It Works

### Encryption Algorithm

vivo backups use a simple XOR cipher with a fixed 8-byte key:

```
Key: 5b 9d 2e f4 7f a3 c8 e1
```

Encryption formula:
```
ciphertext[i] = plaintext[i] XOR key[i % 8]
```

### File Format Types

#### Type 0/1 - JPEG with Magic Header

```
[4 bytes: 80 7b 37 XX] + [XOR encrypted data]
```

- `807b3700` → JPEG with Exif (FFD8FFE1)
- `807b3701` → JPEG with JFIF (FFD8FFE0)

#### No Header - WebP/Other Formats

```
[XOR encrypted data starting from key[4]]
```

Files encrypted with key offset 4, includes WebP, PNG, MP4, etc.

### Index Parsing and Filename Recovery (the easiest place to get burned)

Filenames are not stored inside the data files — they live in `db/*.ldb` (LevelDB).
This tool scans the raw bytes of those files and regex-extracts the mapping:

```
pattern = ([0-9a-f]{40}).{0,200}"filename":"([^"]+)"
```

The price of that shortcut:

- LevelDB stores data in blocks with prefix compression, so **length-prefix bytes**
  (e.g. `\x1d\x0c`) appear in the byte stream
- A handful of entries end up with those bytes glued into the `filename`, producing
  paths like `Pictures/Screenshots\x1d\x0ct_20250114_181553.jpg`
- Windows rejects control characters in filenames, so writing fails with
  `[Errno 22] Invalid argument`

How the CLI handles it:

1. Sanitize the path: control characters and Windows-illegal characters `<>:"/\|?*`
   become `_`, and trailing dots/spaces are stripped per path segment
2. If it still cannot be written, **fall back to `<hash>.jpg`** and append
   `(原名不可用: ...)` on that line

> ⚠️ The affected files are **byte-for-byte complete**; only their names cannot be
> recovered. And because the index itself is corrupted, the hash → original-name
> mapping is no longer trustworthy for those entries.

## 📊 Examples

```bash
$ python decrypt.py "vivo S16 20260806_202318"

Found 114 file mappings in index

  ✓ IMG_20260720_164053.jpg
  ✓ Screenshot_20240202_184845.webp
  ...

==================================================
Decryption Complete
==================================================
Success: 16 files
Failed:  0 files
Output:  vivo S16 20260806_202318_decrypted
```

All CLI options and web UI usage: see [QUICKSTART.md](QUICKSTART.md).

## 🛠️ Advanced Usage

### Python API

```python
from decrypt import decrypt_file, parse_file_index

# Decrypt single file
data, ext = decrypt_file('11fdb14d89dc23ae...')
if data:
    with open(f'output{ext}', 'wb') as f:
        f.write(data)

# Parse file index
hash_map = parse_file_index('backup/db')
print(hash_map['11fdb14d89dc23ae...'])
# Output: storage/emulated/0/DCIM/Camera/IMG_20260720.jpg
```

### Logging to a file

```bash
python decrypt.py "backup_folder" "output_folder" --log run.log
```

## ❓ FAQ

### Why are some files missing original names?

The backup may have been interrupted (`.backup` shows `"success": false`). Files can still be decrypted but will use hash names. The same happens when a single index entry is corrupted — see "Index Parsing" above.

### Can I decrypt contacts/SMS/app data?

Yes, theoretically. These are stored in SQLite databases using the same encryption. You'll need to identify and parse the database structure after decryption.

### Is this legal?

✅ Decrypting **your own** backup data - Legal  
✅ Data recovery and migration - Legal  
❌ Accessing others' data without permission - Illegal  
❌ Any malicious use - Illegal

### Why does vivo use weak encryption?

Possible reasons:
- **Performance** - XOR is extremely fast for large files
- **Compatibility** - Works on older/low-end devices
- **Use case** - Backups are typically stored on user's own computer
- **Obfuscation** - Prevents casual viewing, not designed for high security

## 🔬 Technical Details

### Security Analysis

The XOR encryption has several weaknesses:

1. **Fixed key** - Same key for all backups
2. **No IV** - Identical plaintext produces identical ciphertext
3. **Known plaintext** - JPEG headers are predictable
4. **Frequency analysis** - Byte distribution patterns visible
5. **Zero padding** - File padding directly reveals the key

### Comparison with Modern Encryption

| Feature | vivo XOR | AES-256-GCM |
|---------|----------|-------------|
| Key space | 2^64 | 2^256 |
| Known plaintext resistant | ❌ | ✅ |
| Authenticated | ❌ | ✅ |
| Speed | Very fast | Fast |
| Security | Low | High |

## 📝 File Type Support

| Format | Extension | Detection |
|--------|-----------|-----------|
| JPEG | `.jpg` | `FFD8FF` |
| PNG | `.png` | `89504E47` |
| GIF | `.gif` | `GIF8` |
| WebP | `.webp` | `RIFF...WEBP` |
| MP4 | `.mp4` | `ftyp` at offset 4 |
| ZIP | `.zip` | `PK\x03\x04` |
| PDF | `.pdf` | `%PDF` |
| MP3 | `.mp3` | `FFFB/FFF3` |

## 🤝 Contributing

Contributions are welcome! Please feel free to submit issues or pull requests.

### Development

```bash
# Clone repository
git clone https://github.com/awakaze/vivo-backup-decryptor.git
cd vivo-backup-decryptor

# Run tests (if available)
python -m pytest

# Run linter
python -m pylint decrypt.py
```

---

# vivo Suite Backup Decryption (`decrypt_suite.py`)

Decrypts the **new vivo Suite (办公套件 / PC suite)** backup format (AES-256-GCM).
Independent from the PhoneClone XOR tool above. **Requires the backup password.**
This section covers the internals; usage and options are in
[QUICKSTART.md](QUICKSTART.md#3-命令行办公套件-decrypt_suitepy).

## Backup directory structure

```
backup_dir/
├─ metadata       plaintext JSON (d1..d6 key material + device info)
├─ manifest       encrypted (JSON index after decrypt)
├─ business_info  encrypted
├─ app/ common/ personal/ settings/ special/   ← encrypted data records
└─ .nomedia
```

Large files are chunked into ~1GB parts: `base` + `base__sub1` … `base__subN`.

## Key chain

```
password = the backup password

① KEK = PBKDF2-HMAC-SHA256(password, salt=base64decode(metadata.d5), iterations=10000, dklen=32)
② K   = AES-256-GCM-decrypt(KEK, nonce=d1[0:12], ct+tag=d1[12:44]+d1[44:60])
        d1 = 60 bytes = [12 nonce][32 ct][16 tag]; K = content key for all records
```

Reverse-engineered from `com.vivo.backuprestore` (`VivoEncryptionUtil.generateStrongPasswordHash`,
`VivoDecryptor.beginDecryption`, `EncryptedOutputStream.writeBuffer`).

## Record format (the critical part)

Each encrypted file is a sequence of records written by `EncryptedOutputStream.writeBuffer`:

```
[4-byte big-endian len][12-byte iv][AES-GCM ciphertext (len bytes = ct + 16-byte tag)]
```

- Full record len = `3276816 (0x320010)` (3,276,800 buffer + 16 tag).
- Each ~1GB part ≈ 328 records.
- **Each record has its OWN random iv.**

⚠️ You MUST decrypt each record with its own iv. Using the first record's iv for the
whole block yields valid output only for record 0 — everything after is garbage
(which is why earlier tools wrongly concluded the bulk was a second encryption layer).

```
per record:
  nonce = record[4:16]
  plaintext = AES-256-GCM-decrypt(K, nonce, ciphertext + 16-byte tag)
```

A truncated record or failed authentication stops extraction of the affected container.
Pass `--salvage` to skip tag verification and recover what an interrupted backup already wrote (output may contain garbage).

## Decrypted container types

| Container | Content | Type |
|---|---|---|
| pzv / kbv / qbv | WeChat / QQ / WeWork data | Android Backup (.ab) tar |
| abv / prv / usv / ... | Albums, My Files, Apps | Streaming ZIP |

- **tar (.ab):** `"ANDROID BACKUP\n5\n0\nnone\n"` + ustar tar. Entries named `apps/<pkg>/...`.
  Parse: validate checksum, skip 512-padding after file data.
- **Streaming ZIP** entries can appear with or without a central directory. Some streams use a four-byte big-endian length before each block. The extractor strips these lengths before processing stored and Deflate entries, then verifies sizes and available CRC32 values.
- Full restores save auxiliary data and backup manifests under `_aux/`.

If an older build produced unplayable M4A files, extract them again from the original backup into an empty directory using the updated [web.exe](web.exe) or Python script.

tar and streaming-ZIP containers are parsed while decrypting, without a temporary file.

## Filename handling and write errors

Entry names come from real on-device paths and can violate Windows naming rules.
The rules applied:

| Case | Handling |
|---|---|
| `<>:"/\|?*` and control characters | replaced with `_` (not deleted, otherwise `Документ.pdf` → `.pdf`, a hidden file) |
| Trailing dots/spaces per segment | stripped (Windows silently truncates them, causing name collisions) |
| `CON / PRN / AUX / NUL / COM1-9 / LPT1-9` | prefixed with `_` |
| Other Unicode (CJK, accented Latin, Cyrillic, …) | kept as-is |
| Duplicate sanitized names within a container | append `__2`, `__3`, etc. |
| Unwritable output path | report the affected container as failed and continue with other containers |

## Example recovery (156GB backup)

| Container | Recovered |
|---|---|
| abv | 1564 MP4 videos / 52GB (1563 playable) |
| prv | 28707 files (28036 JPG, 27971 valid) |
| kbv | 70331 files (QQ data) |
| xbv | 2001 documents (942 docx, 520 doc, 178 xlsx, 146 pdf) |
| qbv / pzv | WeWork 8010 files / WeChat hundreds of thousands |

## 📄 License

MIT License - see [LICENSE](LICENSE) file for details

## ⚠️ Disclaimer

This tool is for educational and personal data recovery purposes only. Users are responsible for ensuring they have the right to decrypt the data. The authors assume no liability for misuse.

## 🙏 Acknowledgments

- Reverse engineering and cryptanalysis community
- vivo/iQOO users who shared backup samples

## 📚 References

- [XOR Cipher - Wikipedia](https://en.wikipedia.org/wiki/XOR_cipher)
- [JPEG File Format](https://en.wikipedia.org/wiki/JPEG)
- [WebP Specification](https://developers.google.com/speed/webp/docs/riff_container)
- [LevelDB Documentation](https://github.com/google/leveldb)

## 📖 More Documentation

- [Quick Start Guide](QUICKSTART.md) - install, options, web UI, troubleshooting
- [中文 README](README.md) - 中文版说明文档

---

<div align="center">

**Made with ❤️ for data recovery**

[Report Bug](https://github.com/awakaze/vivo-backup-decryptor/issues) · [Request Feature](https://github.com/awakaze/vivo-backup-decryptor/issues)

</div>