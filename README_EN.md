# vivo Backup Decryptor

🔓 Decrypt encrypted files from vivo/iQOO backups

> **Two independent formats:**
> - `decrypt.py` — old **PhoneClone (互传)** backups: SHA-1 hash filenames + LevelDB index + **XOR** encryption (this README).
> - `decrypt_suite.py` — new **vivo Suite (办公套件)** backups: `app/common/personal/` dirs + **AES-256-GCM** encryption (password-derived key). See the [vivo Suite section](README.md#新版-vivo-办公套件备份解密decrypt_suitepy) in the Chinese README.

<div align="center">

![Python](https://img.shields.io/badge/Python-3.6+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)

English | [简体中文](README.md)

</div>

## ✨ Features

- 🚀 **Fast & Simple** - Pure Python, no dependencies required
- 📁 **Smart Recovery** - Restores original filenames and folder structure
- 🎯 **Multi-format** - Supports JPEG, WebP, PNG, MP4, and more
- 🖥️ **Web Interface** - Easy-to-use browser-based GUI
- 🔍 **Auto-detection** - Identifies file types automatically

## 📋 Supported Devices

This tool works with backups created by:

- **vivo** phones (X series, S series, Y series, etc.)
- **iQOO** phones (iQOO series, Neo series, Z series, etc.)
- **OPPO** phones (some models with PhoneClone)
- **Realme** phones (some models with PhoneClone)

✅ Tested on backup format version 2 (`backupPackageVer: 2`)

## 🚀 Quick Start

### Command Line

```bash
# Basic usage
python decrypt.py "backup_folder"

# Specify output directory
python decrypt.py "backup_folder" "output_folder"

# Verbose mode
python decrypt.py "backup_folder" -v

# Keep hash filenames
python decrypt.py "backup_folder" --keep-hash-names
```

### Web Interface

```bash
# Start web server
python web.py

# Open browser
# http://localhost:5000
```

Then drag & drop your backup folder or select it using the file picker.

## 📦 Installation

### Requirements

- Python 3.6 or higher
- No external dependencies for CLI tool
- Flask required for web interface (optional)

### Clone Repository

```bash
git clone https://github.com/Martlnez/vivo-backup-decryptor.git
cd vivo-backup-decryptor
```

### Install Web Interface Dependencies (Optional)

```bash
pip install flask
```

## 📂 Backup Structure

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

## 📊 Examples

### Example 1: Basic Decryption

```bash
$ python decrypt.py "vivo S16 20260806_202318"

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

### Example 2: Verbose Output

```bash
$ python decrypt.py "backup" "restored" -v

Backup Info:
  Model: HONOR 30
  Version: 2
  Success: False

Found 114 file mappings in index

  ✓ IMG_20260720_164053.jpg
  ...
```

## 🌐 Web Interface

The web interface provides a user-friendly way to decrypt backups:

1. **Upload** - Drag & drop or browse for backup folder
2. **Process** - Automatic decryption with progress tracking
3. **Download** - Get your files back in original structure

### Features

- 📤 Drag & drop upload
- 📊 Real-time progress tracking
- 🎨 Modern dark theme UI
- 📱 Mobile responsive design
- 💾 Batch processing support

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

## ❓ FAQ

### Why are some files missing original names?

The backup may have been interrupted (`.backup` shows `"success": false`). Files can still be decrypted but will use hash names.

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
git clone https://github.com/yourusername/vivo-backup-decryptor.git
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

## Quick start

```bash
pip install cryptography

# Decrypt whole backup (password = the one set when the backup was created)
python decrypt_suite.py "<backup dir>" "<output dir>" Wangyanke0120

# Decrypt a single container (e.g. WeChat data pzv)
python decrypt_suite.py "<backup dir>" "<output dir>" Wangyanke0120 --only pzv
```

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
  plaintext = AES-256-GCM-CTR(K, nonce=iv, counter=iv||0x00000002, data=ct minus trailing 16-byte tag)
```

CTR mode (ignoring the tag) makes decryption resilient to interrupted backups.

## Decrypted container types

| Container | Content | Type |
|---|---|---|
| pzv / kbv / qbv | WeChat / QQ / WeWork data | Android Backup (.ab) tar |
| abv / prv / usv / ... | Albums, My Files, Apps | Streaming ZIP |

- **tar (.ab):** `"ANDROID BACKUP\n5\n0\nnone\n"` + ustar tar. Entries named `apps/<pkg>/...`.
  Parse: validate checksum, skip 512-padding after file data.
- **Streaming ZIP:** concatenated `PK\x03\x04` local headers, no central directory.
  Parse: absolute cursor, filename validity filter to drop false-positive PK.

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

- [Quick Start Guide](QUICKSTART.md) - Detailed usage instructions
- [中文 README](README.md) - 中文版说明文档

---

<div align="center">

**Made with ❤️ for data recovery**

[Report Bug](https://github.com/Martlnez/vivo-backup-decryptor/issues) · [Request Feature](https://github.com/Martlnez/vivo-backup-decryptor/issues)

</div>
