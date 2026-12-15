"""Windows DPAPI, current-user scope; no external dependencies."""
import ctypes
import os
from ctypes import wintypes


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]


def _crypt(data, decrypt=False):
    if os.name != 'nt':
        raise OSError('Хранилище MAX доступно только в Windows')
    if not isinstance(data, bytes) or not data:
        raise ValueError('Пустые данные DPAPI')
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    blob_p = ctypes.POINTER(_Blob)
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    fn.argtypes = [blob_p, ctypes.c_void_p, blob_p, ctypes.c_void_p,
                   ctypes.c_void_p, wintypes.DWORD, blob_p]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)))
    result = _Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN; default protection is current Windows user.
        if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        ctypes.memset(buf, 0, len(data))
        if result.pbData:
            ctypes.memset(result.pbData, 0, result.cbData)
            kernel.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))


def protect(data):
    return _crypt(data)


def unprotect(data):
    return _crypt(data, decrypt=True)
