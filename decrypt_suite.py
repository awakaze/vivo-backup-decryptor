#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vivo 办公套件（vivo Suite / PC 端互传套件）备份解密工具
========================================================

本项目包含两个**相互独立**的备份解密功能：

- `decrypt.py`        → 老版互传（PhoneClone）备份（XOR 加密 + LevelDB 索引）
- `decrypt_suite.py`  → 新版办公套件备份（AES-256-GCM 加密）

依赖: `pip install cryptography`

用法:
    python decrypt_suite.py <备份目录> [输出目录] [备份密码]

示例:
    python decrypt_suite.py "1787299407451-xxxx"  out_restored  Wangyanke0120
"""

import argparse
import base64
import json
import os
import struct
import sys


class Tee:
    """同时写入多个流（控制台 + 日志文件）。"""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, data):
        for stream in self.streams:
            stream.write(data)
            stream.flush()

    def flush(self):
        for stream in self.streams:
            stream.flush()

# ---------------------------------------------------------------- 密钥链 ---

def load_metadata(backup_dir):
    """读取备份目录下的明文 `metadata` JSON，返回密钥材料。"""
    path = os.path.join(backup_dir, "metadata")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def b64decode(s):
    """Base64 解码（自动补 '=' 填充）。"""
    return base64.b64decode(s + "=" * ((4 - len(s) % 4) % 4))


def derive_keys(password, metadata):
    """
    从密码 + metadata 派生加密密钥链，返回内容密钥 K（bytes，32 字节）。

    ```
    ① KEK = PBKDF2-HMAC-SHA256(密码, 盐=metadata.d5, 迭代=10000, 输出=32字节)
             其中 d5 = base64 解码 metadata["d5"]（32 字节盐）

    ② K   = AES-256-GCM 解密( KEK, nonce=d1[0:12], 密文+标签=d1[12:44]+d1[44:60] )
             其中 d1 = 60 字节 = [12字节 nonce][32字节 密文][16字节 标签]
             K 即"内容密钥"，同一备份内所有记录共用。
    ```
    """
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes

    d1 = b64decode(metadata["d1"])       # 60 字节：nonce(12) + ct(32) + tag(16)
    d5 = b64decode(metadata["d5"])       # 32 字节：PBKDF2 盐

    kek = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=d5,
        iterations=10000,
    ).derive(password.encode("utf-8"))

    nonce, ct_tag = d1[:12], d1[12:]
    K = AESGCM(kek).decrypt(nonce, ct_tag, None)
    return K


# ---------------------------------------------------------------- 记录流 ---

def list_sub_parts(backup_dir, container):
    """返回容器 `container` 的所有分块：基名 + 基名__sub1 .. __subN。

    大容器（如 pzv、abv）会按 ~1GB 分块存储：
        common/pzv, common/pzv__sub1, common/pzv__sub2, ...
    每条分块是一个独立文件，内部由若干条 GCM 记录组成。
    """
    common = os.path.join(backup_dir, "common")
    parts = [container]
    i = 1
    while os.path.exists(os.path.join(common, f"{container}__sub{i}")):
        parts.append(f"{container}__sub{i}")
        i += 1
    return parts


def iter_records(backup_dir, container, decrypt=None):
    """
    遍历容器（含全部 __subN 分块）的每一条加密记录，产出 (iv, ct)。

    记录格式（EncryptedOutputStream.writeBuffer 写出的格式）:
        [4字节 大端长度 len] [12字节 iv] [AES-GCM 密文 len 字节 = 密文 + 16字节标签]

    关键点: **每条记录都有自己的 iv**，必须用各自的 iv 解密。
            若用第一条记录的 iv 去解全部记录，只有第一条正确，
            其余全部解成乱码（早期工具正是栽在这里）。
    """
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    common = os.path.join(backup_dir, "common")
    for part in list_sub_parts(backup_dir, container):
        path = os.path.join(common, part)
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            off = 0
            while off < size:
                f.seek(off)
                hdr = f.read(16)
                if len(hdr) < 16:
                    break
                ln = struct.unpack(">I", hdr[:4])[0]   # 记录密文长度
                iv = hdr[4:16]                         # 本条记录自己的 iv
                if ln <= 0 or ln > 200_000_000:
                    break
                ct = f.read(ln)                        # 密文 + 16 字节标签
                if len(ct) < ln:
                    break
                off += 16 + ln
                if decrypt is None:
                    yield iv, ct
                else:
                    yield decrypt(iv, ct)


def make_decryptor(K):
    """返回一个按记录解密函数：输入 (iv, ct)，输出明文。

    用 CTR 模式解密（不看末尾 16 字节标签）：
        AES-256-GCM-CTR(K, nonce=iv, counter起点=iv||0x00000002)
    因为备份若被中断，末尾标签校验必然失败，但 CTR 能解出已写入内容。
    """
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    def dec(iv, ct):
        counter = iv + b"\x00\x00\x00\x02"   # GCM 计数器从 nonce||2 开始
        return Cipher(algorithms.AES(K), modes.CTR(counter)).decryptor().update(ct[:-16])
    return dec


def decrypt_container_stream(backup_dir, container, K, out_stream):
    """把容器所有记录解密后按顺序写入 out_stream（流式，避免超大内存/临时文件）。"""
    dec = make_decryptor(K)
    n = 0
    for chunk in iter_records(backup_dir, container, decrypt=dec):
        out_stream.write(chunk)
        n += 1
    return n


# ---------------------------------------------------------------- tar 解析 ---

AB_HEADER_LEN = len(b"ANDROID BACKUP\n5\n0\nnone\n")   # 24 字节 .ab 头

INVALID_CHARS = set('<>:"|?*\\\'')
# Windows 保留设备名（含扩展名时同样非法，如 AUX.jpg）
RESERVED_NAMES = ({"CON", "PRN", "AUX", "NUL"}
                  | {"COM%d" % i for i in range(1, 10)}
                  | {"LPT%d" % i for i in range(1, 10)})


def sanitize_name(name):
    """把 tar/zip 条目名清洗成合法的相对路径。

    - 非法字符（Windows 禁用字符 + 控制字符）替换为 `_`，而不是丢弃，
      否则首字符被删的名字（如 `Документ.pdf` → `.pdf`）会变成隐藏文件
    - 去掉每段结尾的点和空格（Windows 会静默截断，导致撞名）
    - 规避保留设备名，避免写盘 OSError
    - 丢弃 `.`/`..` 段，防路径穿越
    """
    name = name.replace("\\", "/")
    name = "".join("_" if (c in INVALID_CHARS or ord(c) < 32 or ord(c) == 127) else c
                   for c in name)

    parts = []
    for part in name.split("/"):
        if part in ("", ".", ".."):
            continue
        part = part.rstrip(". ")
        if not part:
            continue
        if part.split(".")[0].upper() in RESERVED_NAMES:
            part = "_" + part
        parts.append(part)
    return "/".join(parts) if parts else None


def tar_checksum_ok(hdr):
    """校验 ustar tar 头部 checksum 字段（hdr[148:156]）。"""
    if len(hdr) < 512:
        return False
    try:
        stored = int(hdr[148:156].split(b"\x00")[0].strip() or b"0", 8)
    except ValueError:
        return False
    total = sum(hdr[:148]) + sum(b" " * 8) + sum(hdr[156:])
    return stored == total


def extract_tar_stream(read_exact, out_dir):
    """
    从字节流（read_exact 函数）解析 ustar tar 并提取文件。

    容器 pzv/kbv/qbv 是 Android Backup (.ab) 格式：
        "ANDROID BACKUP\\n5\\n0\\nnone\\n" + ustar tar 流
    tar 条目名 = 手机内真实路径（apps/<包名>/...）。
    """
    n = 0
    wbytes = 0

    def put(rel, size, data):
        nonlocal n, wbytes
        dest = os.path.join(out_dir, rel.replace("/", os.sep))
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as w:
                w.write(data)
        except OSError as e:
            # 名字非法 / 路径过长等 → 降级到 _flat 目录，但不静默
            alt = os.path.join(out_dir, "_flat", "%d_%s" % (n, os.path.basename(rel) or "x"))
            try:
                os.makedirs(os.path.dirname(alt), exist_ok=True)
                with open(alt, "wb") as w:
                    w.write(data)
                print("  ! 降级: %s -> _flat/%s (%s)" % (rel, os.path.basename(alt), e),
                      flush=True)
            except OSError as e2:
                print("  !! 写入失败，已跳过 %s (%s)" % (rel, e2), flush=True)
                return
        n += 1
        wbytes += size

    read_exact(AB_HEADER_LEN)   # 跳过 Android Backup 头
    while True:
        hdr = read_exact(512)
        if len(hdr) < 512:
            break
        if hdr == b"\x00" * 512:
            if read_exact(512) == b"\x00" * 512:
                break                       # 两个零块 = tar 结束标记
            continue
        if not tar_checksum_ok(hdr):        # 非法头（如数据流里误判）→ 停止
            break
        name = hdr[0:100].split(b"\x00")[0].decode("utf-8", "replace")
        prefix = hdr[345:500].split(b"\x00")[0].decode("utf-8", "replace")
        if prefix:
            name = prefix + "/" + name
        try:
            size = int(hdr[124:136].split(b"\x00")[0].strip() or b"0", 8)
        except ValueError:
            break
        typef = chr(hdr[156]) if hdr[156] else "0"
        rel = sanitize_name(name)
        if typef == "0" and rel:
            data = read_exact(size)
            if len(data) < size:
                break
            put(rel, size, data)
            read_exact((512 - size % 512) % 512)   # 跳过 512 对齐填充
        else:
            read_exact(((size + 511) // 512) * 512)  # 目录/符号链接/扩展头
    return n, wbytes


# ---------------------------------------------------------------- ZIP 解析 ---

def valid_entry_name(name_b):
    """过滤假阳性 PK 头：真实条目名是合法 UTF-8 路径（含 '/' 或 '.'）。"""
    try:
        s = name_b.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if not s:
        return False
    if any(ord(c) < 32 for c in s):
        return False
    return "/" in s or "." in s


def parse_stream_zip(path, out_dir, scan_chunk=1 << 20):
    """
    解析"流式 ZIP"并提取文件。

    解密后的容器（abv/prv/usv/...）是连续拼接的 PK\\x03\\x04 局部文件头，
    **没有中央目录 / EOCD**，普通 unzip 会报"不是 zip"。
    用绝对游标（seek/read）定位，支持数 GB 单条目，多条目流式写盘。
    """
    import re as _re
    rec = 0
    wbytes = 0
    fsize = os.path.getsize(path)
    with open(path, "rb") as fh:
        def dump(dest, data_off, csize):
            """把当前条目的数据写入 dest，返回实际写出的字节数。"""
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            fh.seek(data_off)
            written = 0
            remaining = csize
            with open(dest, "wb") as w:
                while remaining > 0:
                    chunk = fh.read(min(scan_chunk, remaining))
                    if not chunk:
                        break
                    w.write(chunk)
                    written += len(chunk)
                    remaining -= len(chunk)
            return written

        pos = 0
        while pos < fsize:
            fh.seek(pos)
            probe = fh.read(16 * 1024 * 1024)
            if not probe:
                break
            idx = probe.find(b"PK\x03\x04")
            if idx == -1:
                pos += max(1, len(probe))
                continue
            hdr_off = pos + idx
            fh.seek(hdr_off)
            hdr = fh.read(30)
            if len(hdr) < 30:
                break
            flags = struct.unpack_from("<H", hdr, 6)[0]
            csize = struct.unpack_from("<I", hdr, 18)[0]
            nlen, elen = struct.unpack_from("<HH", hdr, 26)
            if not (1 <= nlen <= 8192 and elen <= 8192):
                pos = hdr_off + 1
                continue
            ne = fh.read(nlen + elen)
            if len(ne) < nlen + elen:
                break
            name_b = ne[:nlen]
            if not valid_entry_name(name_b):
                pos = hdr_off + 1
                continue
            name = name_b.decode("utf-8", "replace")
            data_off = hdr_off + 30 + nlen + elen
            has_descr = bool(flags & 0x08)
            if has_descr or csize == 0:
                sp = data_off
                nxt = -1
                while sp < fsize:
                    fh.seek(sp)
                    blk = fh.read(scan_chunk)
                    if not blk:
                        break
                    j = blk.find(b"PK\x03\x04")
                    if j != -1:
                        nxt = sp + j
                        break
                    sp += len(blk)
                if nxt == -1:
                    nxt = fsize
                csize = nxt - data_off
                if has_descr and csize >= 16:
                    csize -= 16
            csize = min(csize, fsize - data_off)
            rel = sanitize_name(name)
            if not rel:
                pos = hdr_off + 1
                continue
            dest = os.path.join(out_dir, rel.replace("/", os.sep))
            try:
                wbytes += dump(dest, data_off, csize)
            except OSError as e:
                # 名字非法 / 路径过长等 → 降级到 _flat 目录，但不静默
                alt = os.path.join(out_dir, "_flat", "%d_%s" % (rec, os.path.basename(rel)))
                try:
                    wbytes += dump(alt, data_off, csize)
                    print("  ! 降级: %s -> _flat/%s (%s)" % (rel, os.path.basename(alt), e),
                          flush=True)
                except OSError as e2:
                    print("  !! 写入失败，已跳过 %s (%s)" % (rel, e2), flush=True)
                    pos = data_off + csize
                    continue
            rec += 1
            pos = data_off + csize
    return rec, wbytes


# ---------------------------------------------------------------- 主流程 ---

def detect_container_type(path):
    """根据解密后流开头判断容器类型：'tar'（.ab）或 'zip'（流式 ZIP）。"""
    with open(path, "rb") as f:
        head = f.read(32)
    if head.startswith(b"ANDROID BACKUP"):
        return "tar"
    return "zip"


def decrypt_container(backup_dir, container, K, out_dir):
    """
    解密一个容器并提取文件。

    流程:
      1. 逐记录解密（各用各的 iv）写入临时流
      2. 检测类型（tar / zip）
      3. 提取文件到 out_dir/<container>/
    """
    import tempfile

    sub = os.path.join(out_dir, container)
    os.makedirs(sub, exist_ok=True)

    tmp_fd, tmp_path = tempfile.mkstemp(prefix="_" + container, suffix=".redo", dir=out_dir)
    try:
        with os.fdopen(tmp_fd, "wb") as tmp:
            nrec = decrypt_container_stream(backup_dir, container, K, tmp)
        kind = detect_container_type(tmp_path)
        if kind == "tar":
            # 流式 tar：直接边解密边解析（大容器不落中间文件）
            if os.path.getsize(tmp_path) > 4 * 1024**3:
                os.remove(tmp_path)
                n, w = _stream_tar_from_records(backup_dir, container, K, sub)
                return n, w, nrec, kind
            with open(tmp_path, "rb") as f:
                def re(nb):
                    return f.read(nb)
                n, w = extract_tar_stream(re, sub)
        else:
            n, w = parse_stream_zip(tmp_path, sub)
        return n, w, nrec, kind
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def _stream_tar_from_records(backup_dir, container, K, out_dir):
    """超大 tar 容器：逐记录解密直接喂给 tar 解析器，不写中间临时文件。"""
    dec = make_decryptor(K)
    buf = b""

    def read_exact(nb):
        nonlocal buf
        while len(buf) < nb:
            try:
                buf += dec(*next(iter_records(backup_dir, container)))
            except StopIteration:
                break
        out, buf = buf[:nb], buf[nb:]
        return out

    return extract_tar_stream(read_exact, out_dir)


def list_containers(backup_dir):
    """列出备份目录 common/ 下所有容器基名（排除 __subN 分块与配置文件）。"""
    common = os.path.join(backup_dir, "common")
    bases = set()
    for fn in os.listdir(common):
        if fn.endswith(".xml") or fn.endswith(".nomedia") or fn.startswith("."):
            continue
        bases.add(__import__("re").sub(r"__sub\d+$", "", fn))
    return sorted(bases)


def decrypt_backup(backup_dir, out_dir, password, only=None):
    """
    解密整个备份目录。

    - only: 指定只解某个容器（如 "pzv"），默认解全部
    """
    metadata = load_metadata(backup_dir)
    K = derive_keys(password, metadata)
    print("密钥派生成功: K = %s" % K.hex(), flush=True)

    containers = list_containers(backup_dir)
    if only:
        containers = [c for c in containers if c == only]

    grand_n = grand_b = 0
    for c in containers:
        print(f"\n=== 容器 {c} ===", flush=True)
        try:
            n, w, nrec, kind = decrypt_container(backup_dir, c, K, out_dir)
        except Exception as e:
            print(f"  !! 失败: {e}", flush=True)
            continue
        print(f"  {kind}: {nrec} 条记录 -> {n} 个文件 / {w/1e6:.1f} MB", flush=True)
        grand_n += n
        grand_b += w
    print(f"\n总计: {grand_n} 个文件 / {grand_b/1e6:.1f} MB")
    print(f"输出目录: {os.path.abspath(out_dir)}")


def main():
    parser = argparse.ArgumentParser(
        description="vivo 办公套件备份解密工具（AES-256-GCM，逐记录 iv）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n  python decrypt_suite.py \"备份目录\" out_restored Wangyanke0120\n"
               "  python decrypt_suite.py \"备份目录\" out_restored Wangyanke0120 --only pzv\n"
               "  python decrypt_suite.py \"备份目录\" out_restored Wangyanke0120 --log suite.log",
    )
    parser.add_argument("backup_dir", help="备份目录（含 metadata、common/ 等）")
    parser.add_argument("out_dir", nargs="?", help="输出目录（默认 <backup_dir>_restored）")
    parser.add_argument("password", nargs="?", help="备份密码（创建备份时设置的密码）")
    parser.add_argument("--only", help="只解密指定容器基名（如 pzv）")
    parser.add_argument("--log", metavar="FILE", help="同时把控制台输出写入日志文件")
    args = parser.parse_args()

    if not os.path.isdir(args.backup_dir):
        print("错误: 备份目录不存在:", args.backup_dir)
        sys.exit(1)
    if not args.password:
        print("错误: 需要备份密码。该格式密钥由密码派生，无法省略。")
        sys.exit(1)
    out_dir = args.out_dir or (args.backup_dir.rstrip("/\\") + "_restored")
    os.makedirs(out_dir, exist_ok=True)

    # 控制台输出同时写入日志文件
    log_file = None
    if args.log:
        log_file = open(args.log, "w", encoding="utf-8")
        sys.stdout = Tee(sys.__stdout__, log_file)
    try:
        decrypt_backup(args.backup_dir, out_dir, args.password, only=args.only)
    finally:
        if log_file:
            sys.stdout = sys.__stdout__
            log_file.close()


if __name__ == "__main__":
    main()
