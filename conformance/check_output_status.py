import ctypes as c
import hashlib
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

if len(sys.argv) != 2:
    raise SystemExit("Usage: python check_output_status.py PATH_TO_SOFTSDF_DLL")
library_path = Path(sys.argv[1]).resolve(strict=True)
case = json.loads(Path(__file__).with_name("gbt17964_b3_case.json").read_text(encoding="utf-8"))[0]
lib = c.CDLL(str(library_path))
handle, uint, pointer, bytes_arg = c.c_void_p, c.c_uint32, c.POINTER, c.c_char_p
algorithm = 0x402
export = {"dll_sha256": hashlib.sha256(library_path.read_bytes()).hexdigest(),
          "expected_null_output_status": "0x0100001e"}

def call(name, types, *args):
    function = getattr(lib, name)
    function.argtypes = types
    function.restype = c.c_int32
    status = function(*args)
    export[name] = f"0x{status & 0xffffffff:08x}"
    if status != 0:
        raise RuntimeError(f"{name}: {export[name]}")

key, iv, plain, cipher = (bytes.fromhex(case[name]) for name in ("key", "iv", "pt", "ct"))
dev, session, key_handle = handle(), handle(), handle()
export["SDF_ImportKey_exported"] = hasattr(lib, "SDF_ImportKey")
with tempfile.TemporaryDirectory(prefix="sdf-day0-") as directory:
    previous = Path.cwd()
    os.chdir(directory)
    try:
        call("SDF_OpenDevice", [pointer(handle)], c.byref(dev))
        call("SDF_OpenSession", [handle, pointer(handle)], dev, c.byref(session))
        kek = secrets.token_bytes(16)
        Path("kek-1.key").write_bytes(kek)
        wrap_iv = secrets.token_bytes(16)
        encryptor = Cipher(algorithms.SM4(kek), modes.CBC(wrap_iv)).encryptor()
        wrapped = wrap_iv + encryptor.update(key + bytes([16]) * 16) + encryptor.finalize()
        call("SDF_ImportKeyWithKEK", [handle, uint, uint, bytes_arg, uint, pointer(handle)],
             session, algorithm, 1, wrapped, len(wrapped), c.byref(key_handle))
        assert key_handle.value, "Import returned no key handle"
        transform = [handle, handle, uint, bytes_arg, bytes_arg, uint,
                     bytes_arg, pointer(uint)]
        for name, data, expected in [("SDF_Encrypt", plain, cipher), ("SDF_Decrypt", cipher, plain)]:
            output, length = c.create_string_buffer(128), uint(128)
            call(name, transform, session, key_handle, algorithm, c.create_string_buffer(iv),
                 data, len(data), output, c.byref(length))
            actual = output.raw[:length.value]
            export[name + "_bytes"] = length.value
            export[name + "_hex"] = actual.hex()
            export[name + "_match"] = actual == expected
            query_length = uint(0)
            status = getattr(lib, name)(
                session, key_handle, algorithm, c.create_string_buffer(iv), data,
                len(data), None, c.byref(query_length))
            export[name + "_null_output"] = {
                "status": f"0x{status & 0xffffffff:08x}",
                "reported_length": query_length.value,
                "conformance_match": status == 0x0100001e,
            }
        if not all(export[name + "_match"] for name in ("SDF_Encrypt", "SDF_Decrypt")):
            raise RuntimeError("B.3 known-answer mismatch")
    finally:
        try:
            if key_handle.value:
                call("SDF_DestroyKey", [handle, handle], session, key_handle)
            if session.value:
                call("SDF_CloseSession", [handle], session)
            if dev.value:
                call("SDF_CloseDevice", [handle], dev)
        finally:
            os.chdir(previous)
            print(json.dumps(export, indent=2))

if any(not export[name + "_null_output"]["conformance_match"]
       for name in ("SDF_Encrypt", "SDF_Decrypt")):
    sys.exit(1)
