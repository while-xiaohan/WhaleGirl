# -*- coding: utf-8 -*-
"""不合并输入队列的窗口激活兼容层。"""


def activate(hwnd):
    import ctypes
    from ctypes import wintypes
    import time
    import win32gui
    import win32api
    import win32con

    if not hwnd or not win32gui.IsWindow(hwnd):
        return False
    # 同步恢复 + 合并输入队列会等待目标 GUI 线程；双开时会把另一个微信也拖住。
    user32 = ctypes.windll.user32
    show = user32.ShowWindowAsync
    show.argtypes = [wintypes.HWND, ctypes.c_int]
    show.restype = wintypes.BOOL
    # 前台锁偶尔会拦住 SetForegroundWindow；放开本进程的限制并重试几次。
    try:
        user32.AllowSetForegroundWindow(0xFFFFFFFF)
    except Exception:
        pass
    for attempt in range(3):
        if win32gui.IsIconic(hwnd):
            show(hwnd, 9)
            # ShowWindowAsync 只是把恢复请求排进微信的 GUI 线程，立刻抢前台会抢空；
            # 之前最小化窗口在 0.12 秒内连试 3 次全部失败，就是差这段等待。
            time.sleep(0.28)
        elif not win32gui.IsWindowVisible(hwnd):
            show(hwnd, 4)
            time.sleep(0.18)
        try:
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
        if win32gui.GetForegroundWindow() == hwnd:
            return True
        if attempt < 2:
            # 用户正在操作别的窗口时前台锁会拒绝；按一下 ALT 再抢一次。
            try:
                win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
                win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
                time.sleep(0.05)
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
            if win32gui.GetForegroundWindow() == hwnd:
                return True
            time.sleep(0.18)
    return False


def install():
    from wechatauto.guia import WeChatGUI
    from wechatauto.uia_driver import WeChatUIA

    def bring_to_front(self, keep_topmost=False):
        # 不能为抢焦点改全机前台锁，也不能把两个账号的输入线程绑在一起。
        return activate(self.main_hwnd)

    WeChatGUI.bring_to_front = bring_to_front
    WeChatUIA._force_foreground = staticmethod(activate)

    def activate_control(self, win):
        # 原来的 _activate 在失败后还会同步 ShowWindow/SetActive，不能再落回旧路径。
        return activate(win.NativeWindowHandle)

    WeChatUIA._activate = activate_control
