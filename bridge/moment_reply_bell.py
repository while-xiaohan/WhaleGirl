# -*- coding: utf-8 -*-
"""朋友圈评论自动回复：走朋友圈「铃铛消息 → 详情页」这条路（微信 4.2.0.13）。

为什么不用 wechatauto 的 ReplyComment、也不依赖 UIA 控件树：
  * ReplyComment（时间线滚动 + OCR）在 4.2.0.13 返回「未能定位评论区控件」；
  * 微信 4.2 的 UIA 控件树会反复退化成 Qt 空壳（只剩 2 个节点），写 gate 字节
    也只能救回 20~30 秒，写回后很快又掉回去 —— 长驻的桥接轮询没法靠它。
所以整条路改成「固定坐标 + 截图 OCR」：

  1. 左侧「发现」tab → 发现页点「朋友圈」入口 → 朋友圈时间线；
  2. 点工具栏铃铛「消息」(321,58) → 弹出 XPopover 消息列表（每项 64px 高，
     首项中心 (321,157)）→ OCR 找评论者名字在哪几条 → 取最上面（最新）的
     那条 → 点它；
  3. 进「详情」页 → 列表区 (70,81)-(428,439) → 滚到底；
  4. OCR（放大 2 倍）找评论者名字行 → 点它下面那行（评论正文，名字行下 27px）
     → 底部出现回复框（有「发送」两字）；
  5. 剪贴板粘贴文案 → 点「发送」；
  6. 是否真发出去由调用方重新读数据库确认（OCR 认不出「大肥鱼」这类短文本）。

坐标是窗口 441x452、左上角在屏幕 (1,0) 时量得的；代码按当前窗口位置换算。
OCR 必须放子进程：桥接进程 import 过 uiautomation（COM）之后，进程内 WinRT
OCR 的 async 会永久卡住；干净进程里 0.2 秒出结果。原图直接 OCR 会把
「含糖量为零℃」错认成「量为零。C」，放大 2 倍就能认对，所以统一 2x 再识别。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

# 参考坐标系：窗口 441x452、左上角在屏幕 (1,0) 时量得的坐标
REF_W, REF_H = 441, 452

_OCR_SRC = r'''
import asyncio, json, os, sys, tempfile
from PIL import Image, ImageGrab
from winsdk.windows.storage import StorageFile
from winsdk.windows.graphics.imaging import BitmapDecoder
from winsdk.windows.media.ocr import OcrEngine

x0, y0, x1, y1 = (int(v) for v in sys.argv[1:5])
scale = int(sys.argv[5]) if len(sys.argv) > 5 else 2
img = ImageGrab.grab(bbox=(x0, y0, x1, y1))
if scale > 1:
    img = img.resize((img.width * scale, img.height * scale), Image.LANCZOS)
fd, path = tempfile.mkstemp(suffix=".png", prefix="mc_ocr_")
os.close(fd)
img.save(path)

async def main():
    f = await StorageFile.get_file_from_path_async(path)
    s = await f.open_async(0)
    try:
        dec = await BitmapDecoder.create_async(s)
        bmp = await dec.get_software_bitmap_async()
        eng = OcrEngine.try_create_from_user_profile_languages()
        if eng is None:
            return []
        res = await eng.recognize_async(bmp)
        out = []
        for line in res.lines:
            xs, ys, xr, yb = [], [], [], []
            for w in line.words:
                r = w.bounding_rect
                xs.append(r.x); ys.append(r.y)
                xr.append(r.x + r.width); yb.append(r.y + r.height)
            if not xs:
                continue
            out.append([line.text.replace(" ", ""),
                        int(min(xs) // scale), int(min(ys) // scale),
                        int((max(xr) - min(xs)) // scale), int((max(yb) - min(ys)) // scale)])
        return out
    finally:
        s.close()

try:
    print(json.dumps(asyncio.run(main()), ensure_ascii=False))
finally:
    try:
        os.remove(path)
    except OSError:
        pass
'''


def ocr_bbox(bbox, timeout=25, scale=2):
    """对屏幕区域 bbox=(l,t,r,b) 做 2 倍放大 OCR，返回 [(text, x, y, w, h)]（1x 屏幕坐标）。"""
    x0, y0, x1, y1 = (int(v) for v in bbox)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return []
    try:
        r = subprocess.run(
            [sys.executable, '-X', 'utf8', '-c', _OCR_SRC,
             str(x0), str(y0), str(x1), str(y1), str(int(scale))],
            capture_output=True, text=True, encoding='utf-8', errors='replace',
            timeout=timeout,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except Exception:
        return []
    out = []
    for ln in (r.stdout or '').strip().splitlines():
        ln = ln.strip()
        if not ln.startswith('['):
            continue
        try:
            data = json.loads(ln)
        except Exception:
            continue
        for item in data:
            try:
                t, x, y, w, h = str(item[0]), int(item[1]), int(item[2]), int(item[3]), int(item[4])
            except Exception:
                continue
            if t:
                out.append((t, x0 + x, y0 + y, w, h))
    return out


# --------------------------------------------------------------------- 基础动作
def _click(x, y):
    import win32api
    import win32con
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.08)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.05)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def _wheel(x, y, delta):
    """在 (x,y) 处滚轮：delta<0 往下，>0 往上；单位 120。"""
    import win32api
    import win32con
    steps = max(1, abs(int(delta)) // 120)
    sign = 1 if delta > 0 else -1
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.05)
    for _ in range(steps):
        win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, sign * 120, 0)
        time.sleep(0.03)


def _set_clipboard(text):
    import win32clipboard
    import win32con
    for _ in range(6):
        try:
            win32clipboard.OpenClipboard()
            break
        except Exception:
            time.sleep(0.1)
    else:
        return False
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        try:
            win32clipboard.CloseClipboard()
        except Exception:
            pass
    return True


def _ctrl_v():
    import win32api
    import win32con
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    time.sleep(0.03)
    win32api.keybd_event(0x56, 0, 0, 0)          # V
    time.sleep(0.03)
    win32api.keybd_event(0x56, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.03)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)


def _is_foreground(hwnd):
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow() == int(hwnd)
    except Exception:
        return False


def _ensure_foreground(gui, hwnd):
    if _is_foreground(hwnd):
        return True
    try:
        if hasattr(gui, 'bring_to_front'):
            gui.bring_to_front()
    except Exception:
        pass
    time.sleep(0.25)
    if _is_foreground(hwnd):
        return True
    try:
        import win32gui
        win32gui.SetForegroundWindow(int(hwnd))
    except Exception:
        pass
    time.sleep(0.25)
    return _is_foreground(hwnd)


def _norm(s):
    return ''.join(str(s or '').split())


def _find_line(lines, *needles):
    """找同时包含所有 needle 的 OCR 行（子串匹配，去空白后比较）。"""
    for t, x, y, w, h in lines:
        tt = _norm(t)
        if all(_norm(n) in tt for n in needles if n):
            return x, y, w, h
    return None


# --------------------------------------------------------------------- 主流程
def reply_to_comment(gui, *, commenter, content, log=None):
    """铃铛「消息」→ 那条通知 → 详情页 → 点评论 → 粘贴 → 发送。

    Returns:
        True  = 已点「发送」（是否送达请调用方查数据库确认）；
        字符串 = 固定失败码。
    """
    def trace(msg):
        if log:
            try:
                log('朋友圈评论回复：%s' % msg)
            except Exception:
                pass

    def fail(code):
        trace('失败 %s' % code)
        return code

    hwnd = int(getattr(gui, 'main_hwnd', 0) or 0)
    if not hwnd:
        return fail('no_window')
    try:
        import win32gui
        if not win32gui.IsWindow(hwnd):
            return fail('no_window')
        wl, wt, wr, wb = win32gui.GetWindowRect(hwnd)
    except Exception:
        return fail('no_window')
    if wr - wl < 300 or wb - wt < 300:
        return fail('window_too_small')
    if not _ensure_foreground(gui, hwnd):
        return fail('not_foreground')
    try:
        import win32gui as _wg
        trace('窗口可见=%s 前台=%s rect=%s' % (
            bool(_wg.IsWindowVisible(hwnd)), bool(_is_foreground(hwnd)),
            _wg.GetWindowRect(hwnd)))
    except Exception:
        pass

    def S(x, y):
        """参考坐标（窗口左上角在 (1,0) 时量得）→ 当前屏幕坐标。"""
        return int(wl + x - 1), int(wt + y)

    # 注意：这里千万不要按 ESC / 任何键！微信主窗收到 ESC 会把自己隐藏到托盘
    # （IsWindowVisible→0），之后所有点击都落空、OCR 读到的是背后其它窗口。

    # ---- 1) 打开朋友圈：点「发现」tab → 发现页点「朋友圈」入口
    _click(*S(39, 248))
    time.sleep(0.7)
    lines = ocr_bbox((wl, wt, wr, wb))
    # 注意：OCR 常把「朋友圈」认成「朋友固」，所以只认前两个字。
    hit = None
    for t, x, y, w, h in lines:
        tt = _norm(t)
        if '朋友' in tt and 2 <= len(tt) <= 4:
            hit = (x, y, w, h)
            break
    if hit is not None:
        trace('发现页找「朋友圈」@(%d,%d)' % (hit[0] + hit[2] // 2, hit[1] + hit[3] // 2))
        _click(hit[0] + hit[2] // 2, hit[1] + hit[3] // 2)
    else:
        trace('发现页 OCR 没找到「朋友圈」，按固定坐标点')
        _click(*S(249, 105))
    time.sleep(0.9)

    # ---- 2) 点铃铛「消息」→ 弹层 → OCR 找评论者那条
    # 中途前台可能被其它窗口（豆包/DSH）抢走 → 弹层前再确认一次前台
    _ensure_foreground(gui, hwnd)
    _click(*S(321, 58))
    time.sleep(0.8)
    pop_bbox = (wl + 116, wt + 55, wl + 524, wt + 503)
    lines = ocr_bbox(pop_bbox)
    trace('弹层 OCR 行数=%d' % len(lines))
    want = _norm(commenter)
    idxs = []
    for t, x, y, w, h in lines:
        if want and want in _norm(t):
            idx = (y - (wt + 125)) // 64
            if idx >= 0:
                idxs.append(int(idx))
    if not idxs:
        trace('弹层里没找到评论者「%s」，前几行：%s' % (
            commenter, ' | '.join(l[0][:14] for l in lines[:6])))
        _click(*S(321, 58))        # 收起弹层
        return fail('notification_not_found')
    idx = min(idxs)
    trace('弹层匹配到第 %d 条 → 点它' % idx)
    _click(*S(321, 125 + 64 * idx + 32))
    time.sleep(0.9)

    # ---- 3) 详情页：滚到底，OCR 找评论者名字行
    bbox = (wl + 69, wt + 81, wl + 427, wt + 439)
    cx, cy = (bbox[0] + bbox[2]) // 2, (bbox[1] + bbox[3]) // 2
    _wheel(cx, cy, -120 * 30)
    time.sleep(0.5)

    # 评论者名字行：短行（含「量为零」即可——OCR 常把「含糖量为零℃」认成
    # 「量为零℃」；长的「回复含糖量为零℃：…」是我自己的回复行，要排除）。
    hits = []
    lines = []
    for attempt in range(6):
        lines = ocr_bbox(bbox)
        hits = []
        for l in lines:
            tt = _norm(l[0])
            if len(tt) <= 8 and '量为零' in tt:
                hits.append(l)
        trace('详情 OCR 第%d次 行=%d 名字行=%d' % (attempt, len(lines), len(hits)))
        if hits:
            break
        _wheel(cx, cy, 120 * 3)
        time.sleep(0.35)
    if not hits:
        return fail('comment_not_found')

    # 取最下面（最新）那条的名字行；评论正文在它正下方最近的一行 → 点那行的中间
    name_line = max(hits, key=lambda l: l[2])
    ny = name_line[2]
    below = [l for l in lines if l[2] > ny + name_line[4] - 2 and l[2] < ny + 60]
    if below:
        cl = min(below, key=lambda l: (l[2], l[1]))
        tx = cl[1] + cl[3] // 2
        ty = cl[2] + cl[4] // 2
    else:
        tx = name_line[1] + 20
        ty = name_line[2] + name_line[4] + 14
    trace('点评论 (%d,%d)（正文行=%s）' % (tx, ty, (below[0][0][:12] if below else '')))
    _ensure_foreground(gui, hwnd)
    _click(tx, ty)
    time.sleep(0.9)

    # ---- 4) 回复框出现（底部有「发送」）
    lines = ocr_bbox(bbox)
    send = _find_line(lines, '发送')
    if send is None:
        time.sleep(0.5)
        lines = ocr_bbox(bbox)
        send = _find_line(lines, '发送')
    if send is None:
        return fail('reply_box_not_found')

    # ---- 5) 粘贴文案
    # 点完评论后输入框已经拿到焦点，直接粘；**不要**再点别的行（之前误点「回…」的
    # 评论正文行会把焦点带走，Ctrl+V 就粘不进去了 —— 02:30 那次失败就是这原因）。
    if not _set_clipboard(content):
        return fail('clipboard_failed')
    _ensure_foreground(gui, hwnd)     # Ctrl+V 前确认前台还是微信
    _ctrl_v()
    time.sleep(0.5)
    lines = ocr_bbox(bbox)
    snippet = _norm(content)[:4]
    if snippet and not any(snippet in _norm(l[0]) for l in lines):
        # 没粘上：点一下输入框区域（发送按钮左上方的框内）再粘一次
        trace('粘贴后 OCR 未见文案 → 点输入框再粘一次')
        s = send or _find_line(lines, '发送')
        if s:
            _click(s[0] + s[2] // 2 - 70, s[1] + s[3] // 2 - 45)
            time.sleep(0.25)
            _ctrl_v()
            time.sleep(0.5)
            lines = ocr_bbox(bbox)

    # ---- 6) 点「发送」
    send = _find_line(lines, '发送') or send
    _click(send[0] + send[2] // 2, send[1] + send[3] // 2)
    time.sleep(1.0)
    trace('已点发送')
    return True