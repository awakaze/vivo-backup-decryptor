import io
import struct
import tempfile
import tarfile
import os
import decrypt_suite as suite
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
import unittest
import zipfile
from pathlib import Path

from decrypt_suite import parse_stream_zip, write_container_stream


def frame(data):
    return struct.pack(">I", len(data)) + data


class SuiteStreamTests(unittest.TestCase):
    def test_framed_zip(self):
        audio = bytes(range(256)) * 32
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("Record/test.m4a", audio)
            archive.writestr("Record/next.wav", b"next")
        raw = stream.getvalue()[:archive.start_dir]
        framed = frame(raw[:79]) + frame(raw[79:500]) + frame(raw[500:]) + frame(b"")
        # 记录边界可落在长度头或音频内部。
        for step in (1, 7, 84, len(framed)):
            with self.subTest(step=step):
                out = io.BytesIO()
                records = [framed[i:i+step] for i in range(0, len(framed), step)]
                self.assertEqual(write_container_stream(records, out), len(records))
                self.assertEqual(out.getvalue(), raw)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stream"
            path.write_bytes(out.getvalue())
            self.assertEqual(parse_stream_zip(path, tmp), (2, len(audio) + 4))
            self.assertEqual((Path(tmp) / "Record/test.m4a").read_bytes(), audio)

    def test_unframed(self):
        for raw in (b"", b"abc", b"PK\x03\x04" + bytes(30), b"ANDROID BACKUP\n5\n0\nnone\n"):
            out = io.BytesIO()
            write_container_stream([raw[:2], raw[2:]], out)
            self.assertEqual(out.getvalue(), raw)

    def test_truncated(self):
        for tail in (b"\x00\x00", frame(b"abc")[:-1]):
            with self.assertRaises(ValueError):
                write_container_stream([frame(b"PK\x03\x04") + tail], io.BytesIO())

    def test_deflate_descriptor_and_empty(self):
        class Pipe(io.BytesIO):
            def seek(self, *args):
                raise io.UnsupportedOperation()

        stream = Pipe()
        payload = b"hello" * 400000
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("folder/", b"")
            archive.writestr("folder/data", payload)
            archive.writestr("empty", b"")
        with tempfile.TemporaryDirectory() as tmp:
            reader = io.BufferedReader(io.BytesIO(stream.getvalue()))
            self.assertEqual(suite.extract_zip_stream(reader, tmp), (2, len(payload)))
            self.assertEqual((Path(tmp) / "folder/data").read_bytes(), payload)

    def test_tar_multi_volume(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as tar:
            for name, content in (("a:b", b"one"), ("a?b", b"two")):
                item = tarfile.TarInfo(name)
                item.size = len(content)
                tar.addfile(item, io.BytesIO(content))
        data = b"ANDROID BACKUP\n5\n0\nnone\n" + stream.getvalue()
        key = AESGCM.generate_key(256)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "common").mkdir()
            for part, block in (("tar", data[:3]), ("tar__sub1", data[3:])):
                nonce = os.urandom(12)
                ct = AESGCM(key).encrypt(nonce, block, None)
                path = root / "common" / part
                path.write_bytes(struct.pack(">I", len(ct)) + nonce + ct)
            self.assertEqual(suite.decrypt_container(tmp, "tar", key, tmp), (2, 6, 2, "tar"))
            self.assertEqual((root / "tar/a_b").read_bytes(), b"one")
            self.assertEqual((root / "tar/a_b__2").read_bytes(), b"two")
            path.write_bytes(path.read_bytes()[:-1] + bytes([ct[-1] ^ 1]))
            with self.assertRaises(InvalidTag):
                suite.decrypt_container(tmp, "tar", key, tmp)

    def test_raw_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = frame(b'{"ok":') + frame(b'true}') + frame(b"")
            self.assertEqual(suite.save_payload(data, tmp, "info"), (1, 11))
            self.assertEqual((Path(tmp) / "info.json").read_bytes(), b'{"ok":true}')
