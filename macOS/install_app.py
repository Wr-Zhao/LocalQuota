"""Swap a verified build into place on the same macOS volume."""
import ctypes
import os
from pathlib import Path
import plistlib
import subprocess
import sys

def verify(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError('目标不是普通应用目录')
    with (path/'Contents/Info.plist').open('rb') as stream:
        if plistlib.load(stream)['CFBundleIdentifier'] != 'local.mac.LocalQuota':
            raise ValueError('目标位置已有其他应用')
    subprocess.run(['/usr/bin/codesign','--verify','--strict',str(path)],check=True)

def replace(staged,target):
    verify(staged)
    swap=ctypes.CDLL(None,use_errno=True).renamex_np
    swap.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint]
    swap.restype=ctypes.c_int
    def rename(flags):
        if swap(os.fsencode(staged),os.fsencode(target),flags):
            err=ctypes.get_errno()
            raise OSError(err,os.strerror(err))
    if not os.path.lexists(target):
        rename(4)  # RENAME_EXCL
        return
    verify(target)
    rename(2)  # RENAME_SWAP
    try:
        verify(target)
    except Exception:
        rename(2)
        raise

if __name__=='__main__':
    replace(Path(sys.argv[1]),Path(sys.argv[2]))
