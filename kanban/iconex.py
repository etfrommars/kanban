"""
iconex.py - Windows 图标提取模块

提供:
  extract_icon(path, out_png, size=96)  从文件/exe 的 shell 关联图标提取并保存 PNG
  make_keyboard_icon(out_png, size=96)  用 Pillow 画一个通用键盘图标作为兜底

仅依赖标准库 ctypes + Pillow。导入无副作用。
"""

from __future__ import annotations

import ctypes
import os

__all__ = ["extract_icon", "make_keyboard_icon"]

# ----------------------------------------------------------------------------
# ctypes 结构体定义
# ----------------------------------------------------------------------------

class SHFILEINFOW(ctypes.Structure):
    """SHGetFileInfoW 使用的结构体。"""
    _fields_ = [
        ("hIcon", ctypes.c_void_p),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", ctypes.c_uint),
        ("szDisplayName", ctypes.c_wchar * 260),
        ("szTypeName", ctypes.c_wchar * 80),
    ]


class ICONINFO(ctypes.Structure):
    """GetIconInfo 返回的图标信息。"""
    _fields_ = [
        ("fIcon", ctypes.c_int),
        ("xHotspot", ctypes.c_uint),
        ("yHotspot", ctypes.c_uint),
        ("hbmMask", ctypes.c_void_p),
        ("hbmColor", ctypes.c_void_p),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        # 单个颜色项占位，实际通过缓冲区传递
        ("bmiColors", ctypes.c_uint32 * 1),
    ]


# flags
SHGFI_ICON = 0x000000100
SHGFI_LARGEICON = 0x000000000
LR_DEFAULTSIZE = 0x00000040

DIB_RGB_COLORS = 0
BI_RGB = 0

# ----------------------------------------------------------------------------
# Win32 句柄封装
# ----------------------------------------------------------------------------

def _get_user32():
    try:
        return ctypes.windll.user32
    except Exception:
        return None


def _get_shell32():
    try:
        return ctypes.windll.shell32
    except Exception:
        return None


def _get_gdi32():
    try:
        return ctypes.windll.gdi32
    except Exception:
        return None


def _set_windll_argtypes():
    """设置部分函数的 argtypes/restype，避免 64 位下指针截断。"""
    try:
        user32 = _get_user32()
        shell32 = _get_shell32()
        if shell32 is not None:
            shell32.SHGetFileInfoW.argtypes = [
                ctypes.c_wchar_p,
                ctypes.c_uint,
                ctypes.POINTER(SHFILEINFOW),
                ctypes.c_uint,
                ctypes.c_uint,
            ]
            shell32.SHGetFileInfoW.restype = ctypes.c_size_t
        if user32 is not None:
            user32.ExtractIconExW.argtypes = [
                ctypes.c_wchar_p,
                ctypes.c_int,
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.c_uint,
            ]
            user32.ExtractIconExW.restype = ctypes.c_uint
            user32.DestroyIcon.argtypes = [ctypes.c_void_p]
            user32.DestroyIcon.restype = ctypes.c_int
            user32.GetIconInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(ICONINFO)]
            user32.GetIconInfo.restype = ctypes.c_int
        gdi32 = _get_gdi32()
        if gdi32 is not None:
            gdi32.GetDIBits.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.POINTER(BITMAPINFO),
                ctypes.c_uint,
            ]
            gdi32.GetDIBits.restype = ctypes.c_int
            gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
            gdi32.DeleteObject.restype = ctypes.c_int
    except Exception:
        pass


_set_windll_argtypes()


# ----------------------------------------------------------------------------
# HICON -> PIL Image
# ----------------------------------------------------------------------------

def _get_bitmap_size(gdi32, hdc, hbm):
    """用 GetObjectW 拿位图尺寸，失败返回 None。"""
    class BITMAP(ctypes.Structure):
        _fields_ = [
            ("bmType", ctypes.c_long),
            ("bmWidth", ctypes.c_long),
            ("bmHeight", ctypes.c_long),
            ("bmWidthBytes", ctypes.c_long),
            ("bmPlanes", ctypes.c_uint16),
            ("bmBitsPixel", ctypes.c_uint16),
            ("bmBits", ctypes.c_void_p),
        ]
    try:
        bmp = BITMAP()
        n = gdi32.GetObjectW(hbm, ctypes.sizeof(bmp), ctypes.byref(bmp))
        if n == 0:
            return None
        return bmp.bmWidth, bmp.bmHeight
    except Exception:
        return None


def _hicon_to_pil(hicon, size):
    """把 HICON 转成 PIL RGBA Image，并缩放到 size x size。失败返回 None。"""
    try:
        from PIL import Image
    except Exception:
        return None

    user32 = _get_user32()
    gdi32 = _get_gdi32()
    if user32 is None or gdi32 is None:
        return None

    hdc_mem = None
    hbm_mask = None
    hbm_color = None
    data = None
    try:
        ii = ICONINFO()
        if not user32.GetIconInfo(hicon, ctypes.byref(ii)):
            return None
        hbm_mask = ii.hbmMask
        hbm_color = ii.hbmColor

        hdc_screen = user32.GetDC(None)
        if not hdc_screen:
            return None
        hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
        user32.ReleaseDC(None, hdc_screen)
        if not hdc_mem:
            return None

        # 确定尺寸：优先 hbmColor，否则 hbmMask
        if hbm_color:
            dims = _get_bitmap_size(gdi32, hdc_mem, hbm_color)
        else:
            dims = None
        if dims is None and hbm_mask:
            dims = _get_bitmap_size(gdi32, hdc_mem, hbm_mask)
        if dims is None:
            return None
        w, h_raw = dims
        # mask 高度是 color 的两倍；统一取 abs
        h = abs(h_raw) if hbm_color else abs(h_raw) // 2
        if w <= 0 or h <= 0:
            return None

        # 用 32bpp BGRA 读 color bitmap（若存在）
        if hbm_color:
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h  # 负数表示 top-down
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = BI_RGB
            buf_len = w * h * 4
            buf = ctypes.create_string_buffer(buf_len)
            scan_lines = gdi32.GetDIBits(
                hdc_mem, hbm_color, 0, h, buf, ctypes.byref(bmi), DIB_RGB_COLORS
            )
            if scan_lines == 0:
                return None
            data = buf.raw

            img = Image.frombytes("RGBA", (w, h), data, "raw", "BGRA")
            # 若 alpha 全 0，用 mask 重建 alpha
            alpha = img.getchannel("A")
            if alpha.getextrema() == (0, 0):
                img = _apply_mask_alpha(img, gdi32, hdc_mem, hbm_mask, w, h)
        else:
            # 只有 mask，构造黑白图
            img = _mask_only_image(gdi32, hdc_mem, hbm_mask, w, h)
            if img is None:
                return None

        # 缩放（图标通常方形，用 LANCZOS 质量较好）
        if size and size > 0 and (img.width != size or img.height != size):
            img = img.resize((size, size), Image.LANCZOS)

        return img
    except Exception:
        return None
    finally:
        try:
            if hdc_mem:
                gdi32.DeleteDC(hdc_mem)
        except Exception:
            pass
        try:
            if hbm_mask:
                gdi32.DeleteObject(hbm_mask)
        except Exception:
            pass
        try:
            if hbm_color:
                gdi32.DeleteObject(hbm_color)
        except Exception:
            pass


def _apply_mask_alpha(img, gdi32, hdc_mem, hbm_mask, w, h):
    """当 color bitmap alpha 全 0 时，从 mask 读取 alpha。"""
    try:
        mask_buf_len = w * h * 4  # 1bpp，每行对齐到 WORD
        row_bytes = ((w + 15) // 16) * 2
        mask_buf_len = row_bytes * h
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 1
        bmi.bmiHeader.biCompression = BI_RGB
        buf = ctypes.create_string_buffer(mask_buf_len)
        n = gdi32.GetDIBits(hdc_mem, hbm_mask, 0, h, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        if n == 0:
            return img
        raw = buf.raw
        px = img.load()
        for y in range(h):
            row_off = y * row_bytes
            for x in range(w):
                byte_val = raw[row_off + (x >> 3)]
                bit = (byte_val >> (7 - (x & 7))) & 1
                # mask bit 0 = 不透明, 1 = 透明
                a = 0 if bit else 255
                r, g, b, _ = px[x, y]
                px[x, y] = (r, g, b, a)
        return img
    except Exception:
        return img


def _mask_only_image(gdi32, hdc_mem, hbm_mask, w, h):
    """只有 mask 句柄时，构造黑白 RGBA 图。"""
    try:
        from PIL import Image
        row_bytes = ((w + 15) // 16) * 2
        buf_len = row_bytes * h * 2  # mask 高度是双倍
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -(h * 2)
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 1
        bmi.bmiHeader.biCompression = BI_RGB
        buf = ctypes.create_string_buffer(buf_len)
        n = gdi32.GetDIBits(hdc_mem, hbm_mask, 0, h * 2, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        if n == 0:
            return None
        raw = buf.raw
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        px = img.load()
        # 前 h 行是 AND mask，后 h 行是 XOR(颜色) mask
        for y in range(h):
            and_off = y * row_bytes
            xor_off = (h + y) * row_bytes
            for x in range(w):
                and_byte = raw[and_off + (x >> 3)]
                and_bit = (and_byte >> (7 - (x & 7))) & 1
                xor_byte = raw[xor_off + (x >> 3)]
                xor_bit = (xor_byte >> (7 - (x & 7))) & 1
                if and_bit == 0 and xor_bit == 0:
                    px[x, y] = (0, 0, 0, 255)
                elif and_bit == 0 and xor_bit == 1:
                    px[x, y] = (255, 255, 255, 255)
                # 其他情况透明
        return img
    except Exception:
        return None


# ----------------------------------------------------------------------------
# 公共 API
# ----------------------------------------------------------------------------

def extract_icon(path, out_png, size=96):
    """
    从文件/exe 的 shell 关联图标提取图标，保存为 PNG。

    参数:
        path:    Windows 文件路径（exe 或任意文件）
        out_png: 输出 PNG 路径
        size:    输出图像边长（默认 96）

    返回:
        True 成功，False 失败（任何异常均不抛出）。
    """
    hicon = None
    try:
        if not path:
            return False
        path = os.path.abspath(os.path.expanduser(str(path)))
        if not os.path.exists(path):
            return False

        user32 = _get_user32()
        shell32 = _get_shell32()
        if user32 is None or shell32 is None:
            return False

        # 首选 SHGetFileInfoW
        try:
            sfi = SHFILEINFOW()
            cb = ctypes.sizeof(sfi)
            flags = SHGFI_ICON | SHGFI_LARGEICON
            res = shell32.SHGetFileInfoW(path, 0, ctypes.byref(sfi), cb, flags)
            if res and sfi.hIcon:
                hicon = sfi.hIcon
        except Exception:
            hicon = None

        # 备选 ExtractIconExW
        if not hicon:
            try:
                large = ctypes.c_void_p(0)
                small = ctypes.c_void_p(0)
                n = user32.ExtractIconExW(
                    path, 0, ctypes.byref(large), ctypes.byref(small), 1
                )
                if n > 0 and large.value:
                    hicon = large.value
                elif n > 0 and small.value:
                    hicon = small.value
            except Exception:
                hicon = None

        if not hicon:
            return False

        try:
            img = _hicon_to_pil(hicon, size)
        finally:
            try:
                user32.DestroyIcon(hicon)
            except Exception:
                pass
            hicon = None

        if img is None:
            return False

        out_png = os.path.abspath(os.path.expanduser(str(out_png)))
        out_dir = os.path.dirname(out_png)
        if out_dir and not os.path.isdir(out_dir):
            os.makedirs(out_dir, exist_ok=True)
        img.save(out_png, "PNG")
        return os.path.isfile(out_png) and os.path.getsize(out_png) > 0
    except Exception:
        return False


def make_keyboard_icon(out_png, size=96):
    """
    用 Pillow 画一个通用键盘图标，作为快捷键型按钮的兜底。

    参数:
        out_png: 输出 PNG 路径
        size:    输出图像边长（默认 96）

    返回:
        True 成功，False 失败。
    """
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return False

    try:
        S = max(16, int(size))
        # 高分辨率画布，最后缩放到 size
        scale = 4
        W = S * scale
        img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        cyan = (34, 211, 238, 255)  # #22d3ee

        # 圆角矩形键盘轮廓
        pad = int(W * 0.08)
        radius = int(W * 0.12)
        box = [pad, int(W * 0.22), W - pad, W - pad]
        outline_w = max(2, int(W * 0.045))
        draw.rounded_rectangle(box, radius=radius, outline=cyan, width=outline_w)

        # 键点行
        inner_pad = int(W * 0.08)
        left = box[0] + inner_pad
        right = box[2] - inner_pad
        usable_w = right - left
        rows = 4
        top = box[1] + int(W * 0.08)
        bottom = box[3] - int(W * 0.08)
        row_gap = (bottom - top) / rows
        key_r = max(1, int(W * 0.022))

        for r in range(rows):
            cols = 5 - (r % 2)  # 每行键数略有变化，模拟真实键盘
            cy = top + row_gap * (r + 0.5)
            gap = usable_w / cols
            for c in range(cols):
                cx = left + gap * (c + 0.5)
                draw.ellipse(
                    [cx - key_r, cy - key_r, cx + key_r, cy + key_r],
                    fill=cyan,
                )

        # 空格键：底部一条圆角横条
        space_y = bottom - int(W * 0.02)
        space_h = max(2, int(W * 0.035))
        space_w = int(usable_w * 0.5)
        cx = W // 2
        draw.rounded_rectangle(
            [cx - space_w // 2, space_y - space_h,
             cx + space_w // 2, space_y],
            radius=space_h // 2,
            fill=cyan,
        )

        img = img.resize((S, S), Image.LANCZOS)

        out_png = os.path.abspath(os.path.expanduser(str(out_png)))
        out_dir = os.path.dirname(out_png)
        if out_dir and not os.path.isdir(out_dir):
            os.makedirs(out_dir, exist_ok=True)
        img.save(out_png, "PNG")
        return os.path.isfile(out_png) and os.path.getsize(out_png) > 0
    except Exception:
        return False


if __name__ == "__main__":
    # 仅在直接运行时做最小自检，导入本模块无副作用。
    import tempfile
    tmp = tempfile.gettempdir()
    p1 = os.path.join(tmp, "iconex_selftest_keyboard.png")
    print("make_keyboard_icon:", make_keyboard_icon(p1, 96))
