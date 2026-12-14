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
import io
import shutil
import tarfile
import itertools
import zlib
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


def iter_records(backup_dir, container, decrypt=None, salvage=False):
    """
    遍历容器（含全部 __subN 分块）的每一条加密记录，产出 (iv, ct)。

    记录格式（EncryptedOutputStream.writeBuffer 写出的格式）:
        [4字节 大端长度 len] [12字节 iv] [AES-GCM 密文 len 字节 = 密文 + 16字节标签]

    关键点: **每条记录都有自己的 iv**，必须用各自的 iv 解密。
            若用第一条记录的 iv 去解全部记录，只有第一条正确，
            其余全部解成乱码（早期工具正是栽在这里）。
    """
    common = os.path.join(backup_dir, "common")
    for part in list_sub_parts(backup_dir, container):
        path = os.path.join(common, part)
        with open(path, "rb") as f:
            yield from read_records(f, decrypt, salvage)


def read_records(reader, decrypt, salvage=False):
    """按记录读出明文；salvage=True 时容忍截断，尽力输出已写入的部分。"""
    while True:
        header = reader.read(16)
        if not header:
            return
        if len(header) < 16:
            if salvage:
                return
            raise EOFError("Incomplete record header")
        size = int.from_bytes(header[:4], "big")
        if not 16 <= size <= 200_000_000:
            if salvage:
                return
            raise ValueError(f"Invalid record size {size}")
        iv = header[4:]
        ciphertext = reader.read(size)
        truncated = len(ciphertext) < size
        if truncated and not salvage:
            raise EOFError(f"Missing {size - len(ciphertext)} bytes")
        yield (iv, ciphertext) if decrypt is None else decrypt(iv, ciphertext)
        if truncated:
            return


def make_decryptor(K):
    """逐条校验 GCM 标签，拒绝输出损坏的记录。"""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    aes = AESGCM(K)
    return lambda iv, ct: aes.decrypt(iv, ct, None)


def make_salvage_decryptor(K):
    """抢救模式：跳过标签校验，用 CTR 解出已写入的内容（尾部可能不完整）。"""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    def dec(iv, ct):
        counter = iv + b"\x00\x00\x00\x02"   # GCM 计数器从 nonce||2 开始
        return Cipher(algorithms.AES(K), modes.CTR(counter)).decryptor().update(ct[:-16])
    return dec


def describe_error(exc):
    """把底层异常翻译成可读提示（密码错误/校验失败不再只显示 InvalidTag()）。"""
    from cryptography.exceptions import InvalidTag
    if isinstance(exc, InvalidTag):
        return "AES-GCM 校验失败：密码错误，或备份数据损坏/截断"
    text = str(exc)
    return text or type(exc).__name__


def iter_unframed(records, salvage=False, counter=None):
    """移除部分 Suite ZIP 流的分块长度头。分块与加密记录的边界相互独立。"""
    header = bytearray()
    framed = None
    remaining = 0
    for chunk in records:
        if counter is not None:
            counter[0] += 1
        data = memoryview(chunk)
        if framed is None:
            take = min(8 - len(header), len(data))
            header.extend(data[:take])
            data = data[take:]
            if len(header) < 8:
                continue
            framed = header[4:] == b"PK\x03\x04" and header[:4] != b"PK\x03\x04"
            if framed:
                remaining = struct.unpack_from(">I", header)[0]
                if remaining < 4:
                    raise ValueError("ZIP 首块长度异常")
                remaining -= 4
                yield bytes(header[4:])
            else:
                yield bytes(header)
            header.clear()
        if not framed:
            yield data
            continue

        while data:
            if not remaining:
                take = min(4 - len(header), len(data))
                header.extend(data[:take])
                data = data[take:]
                if len(header) < 4:
                    break
                remaining = struct.unpack(">I", header)[0]
                header.clear()
                # 长度 0 是结束标记，没有负载。
                continue
            take = min(remaining, len(data))
            yield data[:take]
            data = data[take:]
            remaining -= take
    if framed is None:
        yield bytes(header)
    elif framed and (header or remaining) and not salvage:
        raise ValueError("ZIP 分块被截断")


class FrameReader(io.RawIOBase):
    """把去头后的负载暴露为字节流，同时统计已消费的记录条数。"""
    def __init__(self, records, salvage=False):
        self._counter = [0]
        self._blocks = iter(iter_unframed(records, salvage, self._counter))
        self._pending = b""

    @property
    def count(self):
        return self._counter[0]

    def readable(self):
        return True

    def readinto(self, buffer):
        while not self._pending:
            block = next(self._blocks, None)
            if block is None:
                return 0
            self._pending = block
        n = min(len(buffer), len(self._pending))
        buffer[:n] = self._pending[:n]
        self._pending = self._pending[n:]
        return n


def write_container_stream(records, out_stream, salvage=False):
    """把去掉分块长度头后的字节写入 out_stream，返回记录条数。"""
    counter = [0]
    for block in iter_unframed(records, salvage, counter):
        out_stream.write(block)
    return counter[0]


def decrypt_container_stream(backup_dir, container, K, out_stream, salvage=False):
    dec = make_salvage_decryptor(K) if salvage else make_decryptor(K)
    return write_container_stream(iter_records(backup_dir, container, dec, salvage),
                                  out_stream, salvage)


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


def output_path(root, name, seen):
    rel = sanitize_name(name)
    if not rel:
        raise ValueError("Empty output path")
    path = os.path.join(root, *rel.split("/"))
    base, ext = os.path.splitext(path)
    n = 1
    while os.path.normcase(path) in seen:
        n += 1
        path = f"{base}__{n}{ext}"
    seen.add(os.path.normcase(path))
    if os.name == "nt" and not path.startswith("\\\\?\\"):
        absolute = os.path.abspath(path)
        # UNC 路径必须写成 \\?\UNC\server\share，直接加 \\?\ 会变成非法路径。
        path = ("\\\\?\\UNC\\" + absolute[2:] if absolute.startswith("\\\\")
                else "\\\\?\\" + absolute)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


class RecordReader(io.RawIOBase):
    """按顺序消费记录，跨记录读取时只保留当前记录的剩余部分。"""
    def __init__(self, records):
        self.records = iter(records)
        self.pending = memoryview(b"")
        self.count = 0

    def readable(self):
        return True

    def readinto(self, buffer):
        while not self.pending:
            chunk = next(self.records, None)
            if chunk is None:
                return 0
            self.count += 1
            self.pending = memoryview(chunk)
        n = min(len(buffer), len(self.pending))
        buffer[:n] = self.pending[:n]
        self.pending = self.pending[n:]
        return n


def extract_tar_stream(reader, out_dir, salvage=False):
    if reader.read(AB_HEADER_LEN) != b"ANDROID BACKUP\n5\n0\nnone\n":
        raise ValueError("Unsupported Android Backup header")
    seen = set()
    total = 0
    try:
        with tarfile.open(fileobj=reader, mode="r|", bufsize=256 * 1024) as archive:
            for member in archive:
                if not member.isfile():
                    continue
                dest = output_path(out_dir, member.name, seen)
                with archive.extractfile(member) as source, open(dest, "wb") as target:
                    shutil.copyfileobj(source, target, 1024 * 1024)
                    written = target.tell()
                if written != member.size:
                    if not salvage:
                        raise ValueError("Incomplete tar member")
                    total += written
                    break
                total += member.size
            # 读完尾部记录以校验最后一条 GCM 标签。
            if not salvage:
                while tail := archive.fileobj.read(1024 * 1024):
                    if tail.strip(b"\x00"):
                        raise ValueError(f"Unexpected tar trailer at {archive.offset}: {tail[:8].hex()}")
    except (tarfile.TarError, EOFError) as e:
        if not salvage:
            raise
        print(f"  ! 抢救模式：tar 数据中断（{describe_error(e)}），已保留已解出的文件", flush=True)
    return len(seen), total


# ---------------------------------------------------------------- ZIP 解析 ---

def read_exact(reader, size):
    data = reader.read(size)
    if len(data) != size:
        raise EOFError(f"Missing {size - len(data)} bytes")
    return data


def extract_zip_stream(reader, out_dir, chunk_size=1 << 20, salvage=False):
    """逐条解析本地头。容器可缺少中央目录，或在中央目录之后继续写入。"""
    seen = set()
    total = 0
    while True:
        signature = reader.read(4)
        if not signature:
            return len(seen), total
        try:
            if signature == b"PK\x01\x02":
                central = read_exact(reader, 42)
                read_exact(reader, sum(struct.unpack_from("<HHH", central, 24)))
                continue
            if signature == b"PK\x05\x06":
                end = read_exact(reader, 18)
                read_exact(reader, int.from_bytes(end[-2:], "little"))
                continue
            if signature != b"PK\x03\x04":
                if salvage:
                    print(f"  ! 抢救模式：ZIP 头损坏（{signature.hex()}），停止解析当前容器", flush=True)
                    return len(seen), total
                raise ValueError(f"Invalid ZIP header {signature.hex()} after {len(seen)} files")
            hdr = read_exact(reader, 26)
            flags, method, _, crc, size, raw, n, e = struct.unpack_from("<HHIIIIHH", hdr, 2)
            name = read_exact(reader, n).decode("utf-8", "replace")
            extra = read_exact(reader, e)
            if size == 0xffffffff or raw == 0xffffffff:
                import zipfile
                info = zipfile.ZipInfo(name)
                info.extra, info.compress_size, info.file_size = extra, size, raw
                info._decodeExtra()
                size, raw = info.compress_size, info.file_size
            descriptor = flags & 8
            if method not in (0, 8) or flags & 1 or (descriptor and method == 0 and not size):
                if salvage:
                    print(f"  ! 抢救模式：跳过不支持的条目（flags={flags}, method={method}）", flush=True)
                    return len(seen), total
                raise ValueError(f"Unsupported ZIP flags={flags}, method={method}")
            dest = os.devnull if name.endswith("/") else output_path(out_dir, name, seen)
            checksum = written = consumed = 0
            with open(dest, "wb") as target:
                def put(data):
                    nonlocal checksum, written
                    target.write(data)
                    written += len(data)
                    checksum = zlib.crc32(data, checksum)

                if method == 0:
                    while consumed < size:
                        block = reader.read(min(size - consumed, chunk_size))
                        if not block:
                            if salvage:
                                break
                            raise EOFError(f"Missing {size - consumed} bytes")
                        put(block)
                        consumed += len(block)
                else:
                    decoder = zlib.decompressobj(-15)
                    while not decoder.eof:
                        block = reader.peek(1)[:chunk_size]
                        if not block:
                            if salvage:
                                break
                            raise EOFError("Truncated deflate stream")
                        put(decoder.decompress(block, chunk_size))
                        used = len(block) - len(decoder.unused_data or decoder.unconsumed_tail)
                        read_exact(reader, used)
                        consumed += used
                if descriptor and consumed == size:
                    first = read_exact(reader, 4)
                    if first == b"PK\x07\x08":
                        first = read_exact(reader, 4)
                    crc, size, raw = struct.unpack("<III", first + read_exact(reader, 8))
                if consumed != size or written != raw or ((crc or descriptor) and checksum != crc):
                    if not salvage:
                        raise ValueError(f"ZIP size or CRC mismatch at entry {len(seen)}")
                total += written
        except (EOFError, zlib.error) as e:
            if not salvage:
                raise
            print(f"  ! 抢救模式：ZIP 数据中断（{describe_error(e)}），已保留已解出的文件", flush=True)
            return len(seen), total


def payload_framed(path):
    """长度前缀序列是否恰好覆盖整个文件（是则可去掉分块头）。"""
    size = os.path.getsize(path)
    if size < 8:
        return False
    with open(path, "rb") as f:
        if f.read(1) != b"\0":
            return False
        f.seek(0)
        pos = 0
        while pos < size:
            f.seek(pos)
            head = f.read(4)
            if len(head) < 4:
                return False
            pos += 4 + struct.unpack(">I", head)[0]
    return pos == size


def strip_framing_file(path):
    """去掉分块长度头并覆写回 path。"""
    with open(path, "rb") as src, open(path + ".tmp", "wb") as dst:
        while head := src.read(4):
            dst.write(read_exact(src, struct.unpack(">I", head)[0]))
    os.replace(path + ".tmp", path)


def sniff_ext(path):
    """按内容推断扩展名。"""
    with open(path, "rb") as f:
        head = f.read(16)
        ext = next((suffix for prefix, suffix in (
            (b"<?xml", ".xml"), (b"BEGIN:VCARD", ".vcf"), (b"\x89PNG", ".png"),
            (b"SQLite format", ".sqlite"), (b"\xac\xed", ".ser"),
        ) if head.startswith(prefix)), ".bin")
        if head.startswith((b"{", b"[")):
            f.seek(0)
            try:
                json.loads(f.read())
                ext = ".json"
            except (UnicodeError, ValueError):
                ext = ".txt"
    return ext


def save_payload(reader, folder, name):
    """流式保存非归档负载；长度序列完整时去掉分块头，仅在原名无扩展名时补后缀。"""
    os.makedirs(folder, exist_ok=True)
    part = os.path.join(folder, ".%s.part" % name)
    with open(part, "wb") as target:
        shutil.copyfileobj(reader, target, 1024 * 1024)
    if not os.path.getsize(part):
        os.remove(part)
        return 0, 0
    if payload_framed(part):
        strip_framing_file(part)
    if not os.path.splitext(name)[1]:
        name += sniff_ext(part)
    dest = os.path.join(folder, name)
    os.replace(part, dest)
    return 1, os.path.getsize(dest)


def decrypt_container(backup_dir, container, K, out_dir, salvage=False):
    sub = os.path.join(out_dir, container)
    os.makedirs(sub, exist_ok=True)
    dec = make_salvage_decryptor(K) if salvage else make_decryptor(K)
    records = iter_records(backup_dir, container, dec, salvage)
    prefix = []
    head = b""
    for chunk in records:
        prefix.append(chunk)
        head += chunk[:16 - len(head)]
        if len(head) >= 16:
            break
    if not head:
        return 0, 0, len(prefix), "empty"
    records = itertools.chain(prefix, records)
    if head[4:8] == b"PK\x03\x04":
        # 分块流：边去长度头边解析，不再落临时文件。
        framed = FrameReader(records, salvage)
        with io.BufferedReader(framed, 256 * 1024) as reader:
            n, w = extract_zip_stream(reader, sub, salvage=salvage)
        return n, w, framed.count, "zip"
    raw = RecordReader(records)
    with io.BufferedReader(raw, 256 * 1024) as reader:
        if head.startswith(b"ANDROID BACKUP"):
            kind = "tar"
            n, w = extract_tar_stream(reader, sub, salvage)
        elif head.startswith(b"PK\x03\x04"):
            kind = "zip"
            n, w = extract_zip_stream(reader, sub, salvage=salvage)
        else:
            kind = "raw"
            n, w = save_payload(reader, sub, container)
    return n, w, raw.count, kind


def decrypt_auxiliary(backup_dir, out_dir, K, salvage=False):
    from pathlib import Path
    dec = make_salvage_decryptor(K) if salvage else make_decryptor(K)
    count = total = 0
    base = Path(backup_dir)
    files = [(base / name, Path("index")) for name in ("manifest", "business_info")]
    for folder in ("app", "settings", "personal", "special"):
        files.extend((p, p.parent.relative_to(base)) for p in (base / folder).rglob("*"))
    for path, folder in files:
        if not path.is_file() or not path.stat().st_size or path.name == ".nomedia":
            continue
        with path.open("rb") as source:
            raw = RecordReader(read_records(source, dec, salvage))
            with io.BufferedReader(raw, 256 * 1024) as reader:
                n, w = save_payload(reader, Path(out_dir) / "_aux" / folder, path.name)
        count += n
        total += w
    return count, total


def list_containers(backup_dir):
    """列出备份目录 common/ 下所有容器基名（排除 __subN 分块与配置文件）。"""
    common = os.path.join(backup_dir, "common")
    bases = set()
    for fn in os.listdir(common):
        if fn.endswith(".xml") or fn.endswith(".nomedia") or fn.startswith("."):
            continue
        bases.add(__import__("re").sub(r"__sub\d+$", "", fn))
    return sorted(bases)


def decrypt_backup(backup_dir, out_dir, password, only=None, salvage=False):
    """
    解密整个备份目录。

    - only: 指定只解某个容器（如 "pzv"），默认解全部
    - salvage: 抢救模式，跳过 GCM 标签校验，尽量恢复中断/损坏备份已写入的内容
    """
    from cryptography.exceptions import InvalidTag

    metadata = load_metadata(backup_dir)
    try:
        K = derive_keys(password, metadata)
    except InvalidTag:
        raise ValueError("密码错误：无法解开 metadata 中的内容密钥")
    print("密码验证成功", flush=True)
    if salvage:
        print("!! 抢救模式：跳过 GCM 校验，输出可能包含乱码或不完整文件", flush=True)

    containers = list_containers(backup_dir)
    if only:
        containers = [c for c in containers if c == only]

    failures = []
    grand_n = grand_b = 0
    for c in containers:
        print(f"\n=== 容器 {c} ===", flush=True)
        try:
            n, w, nrec, kind = decrypt_container(backup_dir, c, K, out_dir, salvage)
        except Exception as e:
            failures.append(c)
            print(f"  !! 失败: {describe_error(e)}", flush=True)
            continue
        print(f"  {kind}: {nrec} 条记录 -> {n} 个文件 / {w/1e6:.1f} MB", flush=True)
        grand_n += n
        grand_b += w
    if not only:
        n, w = decrypt_auxiliary(backup_dir, out_dir, K, salvage)
        grand_n += n
        grand_b += w
    print(f"\n总计: {grand_n} 个文件 / {grand_b/1e6:.1f} MB")
    print(f"输出目录: {os.path.abspath(out_dir)}")
    if failures:
        raise RuntimeError("未完整解密的容器: " + ", ".join(failures))


def main():
    parser = argparse.ArgumentParser(
        description="vivo 办公套件备份解密工具（AES-256-GCM，逐记录 iv）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n  python decrypt_suite.py \"备份目录\" out_restored Wangyanke0120\n"
               "  python decrypt_suite.py \"备份目录\" out_restored Wangyanke0120 --only pzv\n"
               "  python decrypt_suite.py \"备份目录\" out_restored Wangyanke0120 --log suite.log\n"
               "  python decrypt_suite.py \"备份目录\" out_restored Wangyanke0120 --salvage",
    )
    parser.add_argument("backup_dir", help="备份目录（含 metadata、common/ 等）")
    parser.add_argument("out_dir", nargs="?", help="输出目录（默认 <backup_dir>_restored）")
    parser.add_argument("password", nargs="?", help="备份密码（创建备份时设置的密码）")
    parser.add_argument("--only", help="只解密指定容器基名（如 pzv）")
    parser.add_argument("--log", metavar="FILE", help="同时把控制台输出写入日志文件")
    parser.add_argument("--salvage", action="store_true",
                        help="抢救模式：跳过 GCM 标签校验，尽量解出中断/损坏备份已写入的内容（可能产生乱码）")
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
        decrypt_backup(args.backup_dir, out_dir, args.password,
                       only=args.only, salvage=args.salvage)
    except (ValueError, RuntimeError, EOFError, OSError) as e:
        print("错误: %s" % describe_error(e), flush=True)
        sys.exit(1)
    finally:
        if log_file:
            sys.stdout = sys.__stdout__
            log_file.close()


if __name__ == "__main__":
    main()
