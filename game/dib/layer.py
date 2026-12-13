"""Per-pixel alpha for the toolbar window.

Tk cannot make a window truly see-through: ``-alpha`` fades the labels together with the
panel and ``-transparentcolor`` only keys out one flat colour, which leaves hard edges on
rounded corners. A layered window fed through ``UpdateLayeredWindow`` shows the desktop
through every semi-transparent pixel instead, so the toolbar can be a real glass sheet
laid over whatever is behind it.

The DIB is rebuilt whenever the frame size changes, which is what the folded tab needs.
"""
from __future__ import annotations

import ctypes
import struct
from ctypes import wintypes as W

import win32con
import win32gui


class LayeredSurface:
    """Push RGBA frames straight to a window's pixels, bypassing WM_PAINT."""

    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.size = None
        self.bitmap = None
        self.old = None
        self.bits = ctypes.c_void_p()
        self.dc = win32gui.CreateCompatibleDC(0)

    @classmethod
    def attach(cls, root):
        """Make ``root`` layered and return a surface for it, or ``None`` if Windows refuses."""
        hwnd = win32gui.GetAncestor(root.winfo_id(), win32con.GA_ROOT)
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if not style & win32con.WS_EX_LAYERED:
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, style | win32con.WS_EX_LAYERED)
        return cls(hwnd)

    def _resize(self, size):
        if size == self.size:
            return
        self._release_bitmap()
        width, height = size
        header = ctypes.create_string_buffer(struct.pack('<IiiHHIIiiII', 40, width, -height, 1, 32, 0,
                                                         width * height * 4, 0, 0, 0, 0))
        create = ctypes.windll.gdi32.CreateDIBSection
        create.argtypes = [W.HDC, ctypes.c_void_p, W.UINT, ctypes.POINTER(ctypes.c_void_p), W.HANDLE, W.DWORD]
        create.restype = W.HBITMAP
        bitmap = create(self.dc, header, 0, ctypes.byref(self.bits), None, 0)
        if not bitmap:
            raise ctypes.WinError()
        self.old = win32gui.SelectObject(self.dc, bitmap)
        self.bitmap = bitmap
        self.size = size

    def present(self, frame, x, y):
        """Show ``frame`` with its top-left corner at screen position ``(x, y)``."""
        self._resize(frame.size)
        data = frame.convert('RGBa').tobytes('raw', 'BGRa')
        ctypes.memmove(self.bits, data, len(data))
        win32gui.UpdateLayeredWindow(self.hwnd, 0, (int(x), int(y)), self.size, self.dc, (0, 0), 0,
                                     (0, 0, 255, 1), 2)

    def _release_bitmap(self):
        if self.old:
            win32gui.SelectObject(self.dc, self.old)
            self.old = None
        if self.bitmap:
            win32gui.DeleteObject(self.bitmap)
            self.bitmap = None
        self.size = None

    def close(self):
        self._release_bitmap()
        if self.dc:
            win32gui.DeleteDC(self.dc)
            self.dc = None