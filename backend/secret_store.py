"""Fernet with the encryption key outside SQLite.

Windows: per-database Generic Credential under the actual OS user. On other
platforms an explicitly supplied runtime environment secret is required.
No plaintext fallback; no generated keys for already encrypted records.
"""
import ctypes
from ctypes import wintypes
import os
import hmac
import hashlib

from cryptography.fernet import Fernet, InvalidToken


class SecretUnavailable(RuntimeError):
    pass


class CredentialKeySource:
    PREFIX = "Codex.Lesson08/Fernet/"

    def __init__(self):
        # Lazy platform binding: no access to the owner's credential store
        # on import or startup, and no secret in process configuration logs.
        pass

    @staticmethod
    def _api():
        if os.name != "nt":
            raise SecretUnavailable("Хранилище Windows недоступно.")
        class Credential(ctypes.Structure):
            _fields_ = [
                ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
                ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
                ("LastWritten", wintypes.FILETIME),
                ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
                ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR),
            ]
        lib = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
        ptr = ctypes.POINTER(Credential)
        lib.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ptr)]
        lib.CredReadW.restype = wintypes.BOOL
        lib.CredWriteW.argtypes = [ptr, wintypes.DWORD]
        lib.CredWriteW.restype = wintypes.BOOL
        lib.CredFree.argtypes = [ctypes.c_void_p]
        lib.CredFree.restype = None
        lib.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        lib.CredDeleteW.restype = wintypes.BOOL
        return lib, Credential, ptr

    def _read(self, instance_id):
        lib, _, ptr = self._api()
        result = ptr()
        if not lib.CredReadW(self.PREFIX + instance_id, 1, 0, ctypes.byref(result)):
            if ctypes.get_last_error() == 1168:  # ERROR_NOT_FOUND
                return None
            raise SecretUnavailable("Не удалось прочитать Credential Manager.")
        try:
            item = result.contents
            if item.CredentialBlobSize != 44 or not item.CredentialBlob:
                raise SecretUnavailable("Некорректная запись ключа шифрования.")
            return ctypes.string_at(item.CredentialBlob, item.CredentialBlobSize)
        finally:
            lib.CredFree(result)

    def get(self, instance_id, *, create=False):
        if os.name != "nt":
            secret = os.environ.get("LESSON08_FERNET_KEY")
            if not secret:
                raise SecretUnavailable("Не настроен защищённый ключ шифрования среды.")
            try:
                return secret.encode("ascii")
            except UnicodeError:
                raise SecretUnavailable("Некорректный ключ шифрования.") from None
        existing = self._read(instance_id)
        if existing is not None:
            return existing
        if not create:
            raise SecretUnavailable("Ключ шифрования отсутствует; прежние данные не изменены.")
        # Called under the single app's settings lock. Unique database ID;
        # never overwrite an existing credential on read error.
        key = Fernet.generate_key()
        lib, credential, _ = self._api()
        buffer = (ctypes.c_ubyte * len(key)).from_buffer_copy(key)
        value = credential()
        value.Type = 1  # CRED_TYPE_GENERIC
        value.TargetName = self.PREFIX + instance_id
        value.CredentialBlobSize = len(key)
        value.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
        value.Persist = 2  # CRED_PERSIST_LOCAL_MACHINE, current user
        value.UserName = "Lesson08 encryption key"
        try:
            if not lib.CredWriteW(ctypes.byref(value), 0):
                raise SecretUnavailable("Не удалось сохранить ключ шифрования.")
        finally:
            ctypes.memset(ctypes.addressof(buffer), 0, len(key))
        saved = self._read(instance_id)
        if saved != key:
            raise SecretUnavailable("Сохранение ключа шифрования не подтверждено.")
        return saved


class EncryptedKeyStore:
    def __init__(self, source=None):
        self.source = source if source is not None else CredentialKeySource()

    def _cipher(self, instance_id, create=False):
        try:
            return Fernet(self.source.get(instance_id, create=create))
        except SecretUnavailable:
            raise
        except Exception:
            raise SecretUnavailable("Защищённое хранилище недоступно или ключ повреждён.") from None

    def encrypt_and_identify(self, instance_id, value, *, create=False):
        try:
            secret = self.source.get(instance_id, create=create)
            raw = value.encode("ascii")
            ciphertext = Fernet(secret).encrypt(raw)
            # Stable, non-reversible per-database identity, never a plain
            # digest of the API key. Re-adding the same key keeps accounting.
            identity = hmac.new(secret, b"lesson08/key-id/v1:" + raw, hashlib.sha256).hexdigest()
            return ciphertext, identity
        except SecretUnavailable:
            raise
        except Exception:
            raise SecretUnavailable("Не удалось зашифровать API-ключ.") from None

    def decrypt(self, instance_id, ciphertext):
        try:
            return self._cipher(instance_id).decrypt(ciphertext).decode("ascii")
        except (InvalidToken, ValueError, UnicodeError, TypeError):
            raise SecretUnavailable("Не удалось расшифровать сохранённый API-ключ.") from None
