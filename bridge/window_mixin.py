# -*- coding: utf-8 -*-
"""Bridge runtime mixin: WindowMixin."""
import engine as G


class WindowMixin:

    def foreground_is_moments(self):
        # 仅查询原生窗口类，不遍历 UIA；朋友圈切页时控件树可能正被销毁。
        try:
            import win32gui
            return win32gui.GetClassName(win32gui.GetForegroundWindow()) == 'mmui::SNSWindow'
        except Exception:
            return False

    def foreground_is_fullscreen(self):
        """前台是不是「真全屏」程序（全屏游戏、全屏视频）。

        3.9 起「打游戏就休息/排队」的行为已经删掉，这个检测只剩一个用途：
        主动发起的消息（主动搭话、提醒、表情包）在全屏时先跳过，
        免得抢焦点；被动回复不再看它。

        不能拿屏幕尺寸判断：Windows 上最大化窗口的 GetWindowRect 带 DWM 隐形边框，
        实测 2560x1440 的屏幕，最大化浏览器返回 rect=(-8,-8,2568,1448)，
        旧的 `r[2] >= sw-2 and r[3] >= sh-2` 会把它当全屏 ——
        表现就是「用户把窗口一最大化，她就不理人了」（3.3.1 实测复现）。

        改成两条一起判：
          ① 盖住整个显示器（MonitorFromWindow 取 rcMonitor，不是屏幕尺寸）；
          ② 没有标题栏和边框（真全屏游戏/无边框视频都是 WS_POPUP）。
        最大化窗口带 WS_CAPTION|WS_THICKFRAME，因此被正确排除。
        """
        try:
            import ctypes
            import ctypes.wintypes as wt
            import psutil
            import win32con
            import win32gui
            import win32process
            h = win32gui.GetForegroundWindow()
            if not h:
                return False
            _, pid = win32process.GetWindowThreadProcessId(h)
            name = psutil.Process(pid).name().lower()
            if name.startswith('weixin'):
                return False
            style = win32gui.GetWindowLong(h, win32con.GWL_STYLE)
            if style & win32con.WS_CAPTION and style & win32con.WS_THICKFRAME:
                return False

            class _MONITORINFO(ctypes.Structure):
                _fields_ = [('cbSize', wt.DWORD), ('rcMonitor', wt.RECT), ('rcWork', wt.RECT), ('dwFlags', wt.DWORD)]
            user32 = ctypes.windll.user32
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            hmon = user32.MonitorFromWindow(h, 2)
            if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                return False
            mon = mi.rcMonitor
            r = win32gui.GetWindowRect(h)
            return r[0] <= mon.left + 1 and r[1] <= mon.top + 1 and (r[2] >= mon.right - 1) and (r[3] >= mon.bottom - 1)
        except Exception:
            return False

    def find_weixin_hwnd(self):
        try:
            import win32gui
            import win32con
            import win32process
            import psutil
        except Exception:
            return 0
        found = []
        BAD_CLASS = ('trayicon', 'messagewindow', 'msctf', 'sopy', 'sogou', 'hintwnd', 'default ime', 'notifyicon', 'login')

        def cb(h, _):
            try:
                title = win32gui.GetWindowText(h) or ''
                _, pid = win32process.GetWindowThreadProcessId(h)
                if pid <= 0:
                    return
                cls = win32gui.GetClassName(h) or ''
                low = cls.lower()
                if any((bad in low for bad in BAD_CLASS)):
                    return
                rect = win32gui.GetWindowRect(h)
                area = max(0, rect[2] - rect[0]) * max(0, rect[3] - rect[1])
                if win32gui.IsIconic(h):
                    try:
                        rc = win32gui.GetWindowPlacement(h)[4]
                        area = max(0, rc[2] - rc[0]) * max(0, rc[3] - rc[1]) or area
                    except Exception:
                        pass
                is_main_title = G.uia_boot.is_wechat_main_title(title)
                if area < 300 * 250 and not is_main_title:
                    return
                try:
                    name = psutil.Process(pid).name().lower()
                except Exception:
                    return
                if not name.startswith('weixin'):
                    return
                if '发送' in title or '助手' in title:
                    return
                try:
                    style = win32gui.GetWindowLong(h, win32con.GWL_STYLE)
                    has_min_box = bool(style & win32con.WS_MINIMIZEBOX)
                except Exception:
                    has_min_box = False
                looks_main_class = 'qwindowicon' in low or 'mmui::mainwindow' in low
                score = area
                if is_main_title:
                    score += 10 ** 9
                if looks_main_class:
                    score += 10 ** 8
                if has_min_box:
                    score += 10 ** 7
                found.append((score, 1 if is_main_title else 0, h))
            except Exception:
                pass
        try:
            win32gui.EnumWindows(cb, None)
        except Exception:
            return 0
        if not found:
            return 0
        found.sort(reverse=True)
        return found[0][2]

    def wechat_window_alive(self):
        """微信主窗现在是否还存在（每次现找，不缓存 —— 微信窗口回收/更新后，缓存句柄会失效）。

        长时间挂着不管时，微信可能半夜自更新、或把窗口拆了重开，此时 uiautomation
        手里还攥着旧窗口的 COM 指针 / 句柄，再碰一次就直接 0xC0000005（访问违规），
        Python 的 try/except 拦不住，进程当场死掉 —— 也就是「Bridge exited with code
        -1073741819」。这些 UIA 调用前先问一句窗口还在不在，就能把这种崩溃挡在外面。
        """
        try:
            import win32gui
            h = int(self.ACCOUNT.get('hwnd') or 0)
            if not h and not getattr(self, 'acct', ''):
                h = self.find_weixin_hwnd()
            return bool(h and win32gui.IsWindow(h))
        except Exception:
            return False

    def wechat_window_state(self):
        """心跳上报的窗口现场：主窗在不在、可见/最小化/托盘。纯只读，不动窗口。

        排查「她不回消息」时第一个要看的就是这个：窗口缩进托盘、被自更新回收、
        或者双开时钉错了号，日志里一眼能看出来。
        """
        try:
            import win32gui
            h = int(self.ACCOUNT.get('hwnd') or 0)
            if not h:
                if getattr(self, 'acct', ''):
                    return '等待确认所选账号窗口（请打开该账号主窗）'
                h = self.find_weixin_hwnd()
                if not h:
                    return '没有微信主窗（未登录或已退出）'
            if not win32gui.IsWindow(h):
                return '主窗句柄失效（微信可能自更新/重启过）'
            if win32gui.IsIconic(h):
                return '已最小化'
            if not win32gui.IsWindowVisible(h):
                return '在托盘（窗口隐藏）'
            return '可见'
        except Exception as e:
            return '读不到窗口状态（%s）' % type(e).__name__

    def normalize_window(self, hwnd):
        """不再按固定 1320×900 放大微信窗口。

        以前这里只要发现窗口小于 1080×760，就会改成 1320×900 并挪到 (40,20)；
        用户把微信缩成小窗放在左上角时，每发送一次就被“突然变大”。UI 自动化
        实测在 580×450 左右的小窗里也能正常点按，布局校准会自己适配，不需要
        改窗口尺寸。这里只做最小兜底：窗口完全在屏幕外时按原尺寸挪回可见区，
        否则一律不动位置和大小。
        """
        try:
            import win32gui
            import win32con
            import win32api
            sw, sh = (win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1))
            rect = win32gui.GetWindowRect(hwnd)
            x, y, w, h = (rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1])
            if win32gui.IsIconic(hwnd):
                return
            if not win32gui.IsWindowVisible(hwnd):
                return
            if w <= 0 or h <= 0:
                return
            # 只有整个窗口被挪到可见区域之外时才挪回来；尺寸保持原样。
            if x < -200 or y < -200 or x + w < 40 or y + h < 40:
                win32gui.SetWindowPos(
                    hwnd, win32con.HWND_TOP, max(0, min(40, sw - w)), max(0, min(20, sh - h)),
                    w, h, win32con.SWP_SHOWWINDOW,
                )
                G.log('微信窗口在屏幕外，按原尺寸挪回 %dx%d @(%d,%d)' % (w, h, max(0, min(40, sw - w)), max(0, min(20, sh - h))))
                G.time.sleep(0.3)
        except Exception as e:
            G.log_window_problem('检查微信窗口位置失败（继续发送）', e)

    def force_send_foreground(self, fn, *, require_foreground=False):
        """把微信拉到前台再发送（真正的兜底路径）。

        注意：实测下来大多数时候**不需要**这条路 —— 微信最小化、被别的窗口挡住、
        甚至前台是全屏程序时，UIA 都能正常发送（见 docs/接入微信.md 的实测数据）。
        所以它只作为「后台发送失败后」的第二次尝试。
        """
        hwnd = int(self.ACCOUNT.get('hwnd') or 0)
        if not hwnd:
            if require_foreground:
                G.log('前台发送：找不到已选微信窗口，本次未发送')
                return False
            hwnd = self.find_weixin_hwnd()
        was_topmost = False
        touched = False
        try:
            import win32gui
            import win32con
            if hwnd:
                try:
                    if win32gui.IsIconic(hwnd) or (not win32gui.IsWindowVisible(hwnd)):
                        from window_activation import activate
                        activate(hwnd)
                        if win32gui.IsIconic(hwnd):
                            G.log('微信处于最小化，已先唤醒再发送')
                        else:
                            G.log('微信在托盘里，已把主窗口拉出来再发送')
                        G.time.sleep(0.4)
                except Exception as e:
                    G.log('拉出微信窗口失败：', repr(e))
                self.normalize_window(hwnd)
                try:
                    fg = win32gui.GetForegroundWindow()
                except Exception:
                    fg = 0
                if fg != hwnd:
                    touched = True
                    self.force_foreground(hwnd)
                    ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
                    was_topmost = bool(ex & win32con.WS_EX_TOPMOST)
                    try:
                        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
                    except Exception as e:
                        G.log_window_problem('窗口置顶失败（继续发送）', e)
                    from window_activation import activate
                    activate(hwnd)
                    G.time.sleep(0.2)
            if require_foreground and win32gui.GetForegroundWindow() != hwnd:
                # 再给一次强抢机会：用户在前台连续打字时，普通 activate 会被
                # 前台锁无声拒绝，这里补上关锁 + 合并输入队列的兜底。
                self.force_foreground_hard(hwnd)
                G.time.sleep(0.25)
            if require_foreground and win32gui.GetForegroundWindow() != hwnd:
                G.log('前台发送：微信未进入前台，本次未发送')
                return False
            return fn()
        finally:
            try:
                if touched and hwnd and (not was_topmost):
                    import win32gui
                    import win32con
                    win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
            except Exception:
                pass

    def with_window_on_top(self, fn, *, require_foreground=False):
        """发送前确保能发出去。

        默认**不长期占用前台**（backgroundSend=true）：
          1. 先直接让 UIA 在后台发（微信最小化/被遮挡也能发，实测 18/18）；
          2. 准备失败的恢复由发送层统一预算决定，本包装器不重播业务回调；
          3. 不管成功失败，**发完都把窗口状态还原**（该最小化的重新最小化、前台还给原来的窗口），
             这样你在用电脑时最多看到它闪一下。
        引用等明确需要鼠标焦点的操作显式要求前台。
        把 wechat.backgroundSend 设成 false 就退回以前的「每次先抢前台、发完不管」。
        """
        # 2026-12-15：不再因为「朋友圈发表开着」就全局强制前台——那会让每一条
        # 普通回复都去抢前台，用户正在敲字时必失败。需要前台的调用自己传
        # require_foreground=True（朋友圈发表流程本身会核验前台）。
        require_foreground = bool(require_foreground)
        restore_after = bool(G.BACKGROUND_SEND)
        snap = self.snapshot_win_state() if restore_after else None
        try:
            if require_foreground:
                return self.force_send_foreground(fn, require_foreground=True)
            if restore_after:
                return fn()
            return self.force_send_foreground(fn)
        finally:
            if restore_after:
                self.restore_win_state(snap)

    def force_foreground(self, hwnd):
        """前台锁拒绝时返回失败，不合并微信和其他窗口的输入队列。"""
        from window_activation import activate
        ok = activate(hwnd)
        if ok:
            return True
        return self.force_foreground_hard(hwnd)

    def force_foreground_hard(self, hwnd):
        """前台锁死时的强抢：临时关掉前台锁超时 + 合并输入队列 + ALT 解锁。

        2026-12-12 的故障：用户在豆包/浏览器里连续打字时，Windows 的
        「前台锁定」会把桥接的 SetForegroundWindow/activate 全部拒掉，
        日志表现成「前台发送：微信未进入前台，本次未发送」→「键盘通道：抢不到前台」
        →整条回复被判发送失败。原来只有拍一拍走这套强抢逻辑，正常发消息没有，
        于是明明窗口可见也发不出去。这里把它抽成通用兜底，发送路径也用它。
        """
        try:
            import ctypes
            import win32api
            import win32con
            import win32gui
            if not hwnd or not win32gui.IsWindow(hwnd):
                return False
            user32 = ctypes.windll.user32
            if user32.GetForegroundWindow() == hwnd:
                return True
            prev_lock = ctypes.c_uint32(0)
            got_lock = user32.SystemParametersInfoW(0x2000, 0, ctypes.byref(prev_lock), 0)
            user32.SystemParametersInfoW(0x2001, 0, ctypes.c_void_p(0), 0)
            try:
                for _ in range(6):
                    if user32.GetForegroundWindow() == hwnd:
                        break
                    fg = user32.GetForegroundWindow()
                    tid_fg = user32.GetWindowThreadProcessId(fg, None) if fg else 0
                    tid_t = user32.GetWindowThreadProcessId(hwnd, None)
                    if tid_fg:
                        user32.AttachThreadInput(tid_fg, tid_t, True)
                    try:
                        if win32gui.IsIconic(hwnd):
                            user32.ShowWindow(hwnd, 9)   # SW_RESTORE
                        else:
                            user32.ShowWindow(hwnd, 4)   # SW_SHOWNOACTIVATE：只显示不夺焦
                        user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0,
                                            0x2 | 0x1 | 0x40)  # TOPMOST|NOSIZE|SHOW
                        user32.SetForegroundWindow(hwnd)
                        user32.SetActiveWindow(hwnd)
                        user32.BringWindowToTop(hwnd)
                    finally:
                        if tid_fg:
                            user32.AttachThreadInput(tid_fg, tid_t, False)
                    if user32.GetForegroundWindow() != hwnd:
                        try:
                            win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
                            win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
                        except Exception:
                            pass
                        try:
                            user32.SetForegroundWindow(hwnd)
                        except Exception:
                            pass
                    G.time.sleep(0.3)
                if user32.GetForegroundWindow() != hwnd:
                    try:
                        user32.SwitchToThisWindow(hwnd, True)
                    except Exception:
                        pass
                    G.time.sleep(0.2)
            finally:
                if got_lock:
                    user32.SystemParametersInfoW(0x2001, 0, ctypes.c_void_p(prev_lock.value), 0)
            ok = user32.GetForegroundWindow() == hwnd
            if not ok:
                G.log_window_problem('强抢前台仍失败（用户正在操作前台窗口）', None)
            return ok
        except Exception as exc:
            G.log_window_problem('强抢前台异常', exc)
            return False

    def _input_value(self, u):
        """尽量读出输入框当前文字；读不到返回空串。"""
        try:
            e = u._chat_input()
            if e is None:
                return ''
            for name in ('get_value', 'value'):
                try:
                    v = getattr(e, name)
                    v = v() if callable(v) else v
                    if v is not None:
                        return str(v)
                except Exception:
                    pass
            try:
                return str(e.iface_value.Value)
            except Exception:
                pass
        except Exception:
            pass
        return ''

    def press_enter(self, with_ctrl=False):
        """用底层按键补发 Enter（UIA 的 SendKeys 有时不触发发送）。"""
        try:
            import win32api
            import win32con
            hwnd = int(self.ACCOUNT.get('hwnd') or 0) or self.find_weixin_hwnd()
            if hwnd:
                self.force_foreground(hwnd)
            G.time.sleep(0.1)
            if with_ctrl:
                win32api.keybd_event(17, 0, 0, 0)
            win32api.keybd_event(13, 0, 0, 0)
            win32api.keybd_event(13, 0, win32con.KEYEVENTF_KEYUP, 0)
            if with_ctrl:
                win32api.keybd_event(17, 0, win32con.KEYEVENTF_KEYUP, 0)
            G.time.sleep(0.25)
            return True
        except Exception as e:
            G.log('手动回车失败：', repr(e))
            return False

    def keep_window_parked(self):
        """常亮小窗：微信被最小化/缩托盘时，用「显示但不激活」摆回原位。

        为什么需要它：微信一旦最小化，Qt 会把 UI 子树的渲染面销毁，控件树变成
        空壳（日志「控件树只有 0 个节点」），后台通道每次都得重新物化 2~5 秒。
        让它常亮、但始终不激活，控件树一直是活的，每条消息就是纯后台、几十毫秒。
        全程只用 SW_SHOWNOACTIVATE + SWP_NOACTIVATE，不动前台。
        """
        try:
            if not G.BG_SEND.get('keepVisible'):
                return False
        except Exception:
            return False
        try:
            hwnd = int(self.ACCOUNT.get('hwnd') or 0) or self.find_weixin_hwnd()
            if not hwnd:
                return False
            import win32gui
            import win32con
            if not (win32gui.IsIconic(hwnd) or (not win32gui.IsWindowVisible(hwnd))):
                return False
            rect = G.BG_SEND.get('parkedRect') or [0, 0, 760, 760]
            x, y, w, h = [int(v) for v in (list(rect) + [0, 0, 760, 760])[:4]]
            win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOP, x, y, w, h,
                                  win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW)
            G.log('常亮模式：微信被最小化，已摆回 %dx%d@(%d,%d)（不激活）' % (w, h, x, y))
            return True
        except Exception as e:
            G.log('常亮模式：摆窗口失败', repr(e))
            return False

    def snapshot_win_state(self):
        """记下发送前的「窗口长什么样」，发完要原样还原。

        这里只信当前 GetWindowRect，不信 GetWindowPlacement 的 rcNormalPosition：
        微信（Qt）的 NormalPosition 经常残留成旧的 1327×905，窗口本身却已经是
        604×452 的小窗；拿它还原反而会把小窗重新放大。最小化/托盘时也不强行改
        尺寸，只保持原状态，避免把用户的小窗放大。
        """
        snap = {'hwnd': 0, 'iconic': False, 'visible': True, 'zoomed': False, 'fg': 0, 'rect': None}
        try:
            import ctypes
            import win32gui
            snap['hwnd'] = int(self.ACCOUNT.get('hwnd') or 0) or self.find_weixin_hwnd() or 0
            if snap['hwnd']:
                snap['iconic'] = bool(win32gui.IsIconic(snap['hwnd']))
                # 缩在托盘时窗口 visible=False 且不是「最小化」——必须单独记，否则
                # 还原时只把前台还回去，微信会一直留在桌面上（看起来像「弹出来没回去」）。
                snap['visible'] = bool(win32gui.IsWindowVisible(snap['hwnd']))
                try:
                    snap['zoomed'] = bool(ctypes.windll.user32.IsZoomed(snap['hwnd']))
                except Exception:
                    snap['zoomed'] = False
                try:
                    snap['rect'] = win32gui.GetWindowRect(snap['hwnd'])
                except Exception:
                    snap['rect'] = None
            snap['fg'] = win32gui.GetForegroundWindow() or 0
        except Exception:
            pass
        return snap

    def restore_win_state(self, snap):
        """把窗口状态还原：尺寸/位置、最小化/托盘、前台都回到发送前。

        只在窗口原本可见且不是最小化时按保存的 GetWindowRect 还原尺寸；最小化/
        托盘状态只恢复状态，不碰尺寸，避免拿陈旧的 NormalPosition 放大窗口。
        """
        if not snap:
            return
        try:
            import ctypes
            import win32gui
            import win32con
            import win32api
            wx = snap.get('hwnd')
            if wx and win32gui.IsWindow(wx):
                rect = snap.get('rect')
                if rect and snap.get('visible') is not False and not snap.get('iconic'):
                    try:
                        l, t, r, b = rect
                        win32gui.SetWindowPos(
                            wx, 0, l, t, max(1, r - l), max(1, b - t),
                            win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE,
                        )
                    except Exception as e:
                        G.log('还原微信窗口矩形失败：%r' % (e,))
                    G.time.sleep(0.12)
                if snap.get('zoomed'):
                    try:
                        win32gui.ShowWindow(wx, win32con.SW_MAXIMIZE)
                    except Exception:
                        pass
                    G.time.sleep(0.12)
            if wx and snap.get('iconic'):
                try:
                    win32gui.ShowWindow(wx, win32con.SW_MINIMIZE)
                except Exception:
                    pass
                G.time.sleep(0.12)
            elif wx and snap.get('visible') is False:
                # 原来是「缩在托盘 / 隐藏」：发完直接藏回去，尺寸保持窗口自己的状态。
                try:
                    win32gui.ShowWindow(wx, win32con.SW_HIDE)
                except Exception:
                    pass
                G.time.sleep(0.12)
            fg = snap.get('fg')
            if not fg or fg == wx or (not win32gui.IsWindow(fg)):
                return
            for attempt in range(3):
                try:
                    win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
                    win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
                    G.time.sleep(0.04)
                    ctypes.windll.user32.SetForegroundWindow(fg)
                except Exception as _e:
                    G.log('还原前台重试 %d/3：%r' % (attempt + 1, _e))
                G.time.sleep(0.12)
                if ctypes.windll.user32.GetForegroundWindow() == fg:
                    return
                try:
                    ctypes.windll.user32.SwitchToThisWindow(fg, True)
                except Exception:
                    pass
                G.time.sleep(0.12)
                if ctypes.windll.user32.GetForegroundWindow() == fg:
                    return
            G.log_window_problem('还原前台失败（窗口已最小化，不影响使用）', None)
        except Exception as e:
            G.log_window_problem('还原窗口状态失败', e)

    def install_quiet_uia(self, u):
        """让 UIA 引擎「别抢前台」。

        wechatauto 的 WeChatUIA.ensure_window() 每次都会调 _activate() →
        _force_foreground()/ShowWindow(9)，也就是把微信窗口恢复并抢到最前面。
        实测 18/18：微信最小化、被遮挡、前台全屏时其实都能发，所以这步纯属多余，
        代价是你正在用的电脑被反复打断。

        这里给引擎实例打个补丁：quiet_mode 打开时 _activate 直接返回。
        不改第三方库文件，随桥接一起走；万一后台发不出去，force_send_foreground()
        会显式把窗口拉出来，不依赖这个补丁。
        """
        try:
            import types
            if getattr(u, '_whale_quiet_patch', False):
                u.quiet_mode = True
                return
            orig = u._activate

            def patched(self, win, _orig=orig):
                if getattr(self, 'quiet_mode', False):
                    return
                return _orig(win)
            u._activate = types.MethodType(patched, u)
            u._whale_quiet_patch = True
            u.quiet_mode = True
        except Exception as e:
            G.log('后台模式补丁没打上（不影响发送）：', repr(e))

    def _bg_hwnd(self):
        try:
            hwnd = int(self.ACCOUNT.get('hwnd') or 0)
            if hwnd:
                return hwnd
            # 指定了账号但窗口还没确认时，绝不按标题兜底找第一个「微信」，
            # 否则双开会把消息打进另一个号；返回 0 让后台通道失败即可。
            if getattr(self, 'acct', ''):
                return 0
            return self.find_weixin_hwnd()
        except Exception:
            return 0

    def _require_chat_identity(self, u, who, keys, where):
        """发送前硬闸：当前开着的会话必须真是目标会话，对不上就整条不发。

        日志里永远打一行「目标 / 当前 / 结论」：串会话时能一眼看出是谁发到了谁家。
        抛 ChatIdentityError 让 send_text 直接放弃 —— 换通道救不了，因为换哪条
        通道都是往「当前那个会话」的输入框里打字。

        刚点完会话行时标题可能还没刷新，所以读不到/对不上都先重试 3 次（每次 0.3 秒），
        仍然对不上才拒绝 —— 别把「还没刷出来」误判成「发错人」把正常发送全堵死。
        """
        from send_attempt import operation_for_call
        from send_state import chat_identity_fact
        operation = operation_for_call()
        cur = ''
        lvl = None
        for attempt in range(3):
            try:
                cur = u.current_chat()
            except Exception as e:
                cur = ''
                if attempt == 2:
                    G.log_error('%s 会话核对：读不到当前会话名（%r），这条不发' % (where, e))
            lvl = G._chat_identity_level(cur, keys)
            if lvl is not None:
                lvl = chat_identity_fact(cur, keys, operation.target_username, operation.known_chats)['level']
            if lvl is not None:
                break
            G.time.sleep(0.3)
        G.log('[核对] %s 目标=%s 当前=%s → %s' % (where, G.safe_name(who), G.safe_name(cur), '通过' if lvl is not None else '不是目标，拒绝发送'))
        if lvl is None:
            raise G.ChatIdentityError('当前会话 %s 不是目标 %s' % (G.safe_name(cur), G.safe_name(who)))
        return cur
