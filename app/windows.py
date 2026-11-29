INSTALLER_MUTEX = "GoldCoin.Desktop"


def register_installer_mutex():
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    if not kernel.CreateMutexW(None, False, INSTALLER_MUTEX):
        raise ctypes.WinError(ctypes.get_last_error())
