"""Separate opt-in Windows integration probe, not part of automated discovery.

Creates exactly one synthetic Generic Credential with a random test-only ID.
Never accesses, outputs or modifies a real API key. Run only with TESTER's
approved permissions. Always try to remove the exact synthetic record.
"""
import ctypes
import os
import subprocess
import sys
from uuid import uuid4

from backend.secret_store import CredentialKeySource, EncryptedKeyStore


def main():
    if os.name!="nt":
        print("NOT_EXECUTED: Windows required")
        return 2
    source=CredentialKeySource()
    instance="probe-"+uuid4().hex
    if source._read(instance) is not None:
        raise RuntimeError("Unexpected pre-existing synthetic credential")
    lib,_,_=source._api()
    try:
        encrypted,identity=EncryptedKeyStore(source).encrypt_and_identify(
            instance,"synthetic-probe-value",create=True)
        assert EncryptedKeyStore(CredentialKeySource()).decrypt(instance,encrypted)=="synthetic-probe-value"
        child=subprocess.run([sys.executable,"-B","-c",
            "import sys; from backend.secret_store import EncryptedKeyStore; "
            "assert EncryptedKeyStore().decrypt(sys.argv[1],sys.stdin.buffer.read())=='synthetic-probe-value'",
            instance],input=encrypted,capture_output=True,timeout=20,check=False)
        if child.returncode!=0:
            raise RuntimeError("Independent process could not decrypt synthetic credential")
        print("PASS: synthetic Credential Manager write/read and independent process decrypt")
    finally:
        if not lib.CredDeleteW(source.PREFIX+instance,1,0) and ctypes.get_last_error()!=1168:
            raise RuntimeError("Synthetic credential cleanup failed")
        if source._read(instance) is not None:
            raise RuntimeError("Synthetic credential still present")
        print("PASS: only synthetic credential removed")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
