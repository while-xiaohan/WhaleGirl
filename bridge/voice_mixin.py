# -*- coding: utf-8 -*-
"""Bridge runtime mixin: VoiceMixin."""
import os
import time

import engine as G
try:
    import cover_audio
except ImportError:
    from . import cover_audio


class VoiceMixin:

    def send_voice_reply(self, text, who, username, cancelled=None, outcome=None, diagnostic=None, turn=None, test_id=None):
        if not self.group_is_alive(username) or not self.account_send_allowed('自动语音'):
            if diagnostic is not None:
                diagnostic('voice', 'resolve_target', 'failed', 'VOICE_ACCOUNT_OR_CHAT_NOT_READY')
            return False
        if not self.send_policy_allows(username, who):
            return False
        if cancelled is not None and cancelled():
            if outcome is not None:
                outcome.update(Status='failed', Error='语音测试已取消')
            return False
        hwnd = int(self.ACCOUNT.get('hwnd') or 0)
        if not hwnd:
            return False

        def prepare():
            if not self.send_policy_allows(username, who):
                return ''
            if (not self.group_is_alive(username) or not self.sticker_quarantine_allows(username, who) or (not self.account_send_allowed('自动语音发送前'))) or int(self.ACCOUNT.get('hwnd') or 0) != hwnd:
                return ''
            with self.gui_lock:
                if self.gui is None:
                    self.gui = self.new_window_driver()
                self.bind_gui_window(self.gui)
                u = self.gui._get_uia()
                if u is None:
                    return ''
                keys = self.aliases_for(username, who)
                if u.current_chat() not in keys and (not u.open_chat(keys)):
                    return ''
                current = str(u.current_chat() or '')
                if current not in keys:
                    return ''
                # 录音发送要求目标会话真的在微信前台：UIA 后台切完会话后补一次置前并回读。
                # 前台锁偶尔会抢不过别的窗口，重试几次；仍然失败就不要假装发成功，
                # 让上层回退成文字，避免发出去一条没有声音的语音。
                import window_activation as _wa
                brought = False
                for attempt in range(3):
                    try:
                        brought = bool(_wa.activate(hwnd))
                    except Exception as exc:      # noqa: BLE001
                        G.log('自动语音：置前异常', repr(exc))
                        brought = False
                    if brought:
                        break
                    if attempt < 2:
                        time.sleep(0.15)
                G.log('自动语音：置前微信窗口 %s' % ('成功' if brought else '失败'))
                if not brought:
                    return ''
                # 只在这里（马上要让工作进程播放并录进微信）才切虚拟声卡。
                # 合成要几秒到十几秒，这段时间系统默认录音要一直保持真实麦克风，
                # 豆包语音输入、系统听写才录得到东西。
                self._voice_send_active = True
                if not self._switch_mic('virtual'):
                    self._voice_send_active = False
                    return ''
                return current

        # 语音必须把微信置前（prepare 里 activate）才能录音；记录发送前窗口状态，
        # 录完立刻还原：该最小化的重新最小化 / 托盘隐藏的藏回去 / 前台还给原来的窗口。
        snap = None
        try:
            snap = self.snapshot_win_state()
        except Exception as exc:      # noqa: BLE001
            G.log('自动语音：记录窗口状态失败', repr(exc))
        kwargs = {'diagnostic': diagnostic} if diagnostic is not None else {}
        if test_id is not None:
            kwargs['test_id'] = test_id
        # 录音前的「会话验」偶尔会被别的发送打断：同一时刻进来一条新消息，桥把微信
        # 切去回它，工作进程复核发现会话变了就取消。这时一个字都没录进去，重开一次
        # 会话再录就行 —— 只重试一次，避免真的抢不到前台时无限重来。
        try:
            for attempt in range(2):
                try:
                    sent = G.voice_reply.deliver(G.ROOT, text, hwnd, prepare, G.log, cancelled=cancelled,
                                                 outcome=outcome, send_lock=self.send_lock, turn=turn, **kwargs)
                finally:
                    self._voice_send_active = False
                if sent:
                    return sent
                error = str((outcome or {}).get('Error') or '')
                interrupted = '窗口或会话已变化' in error
                if attempt == 0 and interrupted:
                    G.log('自动语音：会话被别的发送打断，重开会话后再录一次')
                    if outcome is not None:
                        outcome.pop('Status', None)
                        outcome.pop('Error', None)
                    try:
                        time.sleep(0.8)
                    except Exception:                 # noqa: BLE001
                        pass
                    continue
                return sent
            return False
        finally:
            # 重试期间保持虚拟声卡，只在真正收尾时切回一次。
            # 每切一次系统默认录音设备，正在用麦克风的程序都会被打断一次。
            self._switch_mic('real')
            if snap:
                try:
                    self.restore_win_state(snap)
                except Exception as exc:          # noqa: BLE001
                    G.log('自动语音：还原窗口状态失败', repr(exc))

    def _switch_mic(self, target):
        """鲸鲸录音走虚拟声卡（CABLE Output），其余时间把默认录音还给真实麦克风。"""
        import subprocess
        script = os.path.join(str(G.ROOT), 'tools', '切换录音设备.ps1')
        if not os.path.exists(script):
            G.log('录音设备切换脚本缺失：%s' % script)
            return False
        try:
            proc = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                                   '-File', script, '-Target', target],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if getattr(proc, 'returncode', 0) != 0:
                G.log('录音设备切换失败（退出码 %s）' % proc.returncode)
                return False
            self._mic_on_virtual = (target == 'virtual')
            G.log('录音设备：已切到%s' % ('虚拟声卡' if target == 'virtual' else '真实麦克风'))
            return True
        except Exception as exc:      # noqa: BLE001
            G.log('录音设备切换失败', repr(exc))
            return False

    def send_cover_reply(self, cover_id, cover_artifact, cover_sha256, cover_size,
                         who, username, cancelled=None, outcome=None):
        if not self.group_is_alive(username) or not self.account_send_allowed('翻唱原音频'):
            return False
        if not self.send_policy_allows(username, who):
            return False
        if cancelled is not None and cancelled():
            if outcome is not None:
                outcome.update(Status='failed', Error='翻唱原音频已取消')
            return False
        hwnd = int(self.ACCOUNT.get('hwnd') or 0)
        if not hwnd:
            return False
        try:
            configured = cover_audio.configured_root(G.CURRENT_CONFIG)
        except Exception:
            if outcome is not None:
                outcome.update(Status='failed', Error='宿主未授权 cover.dataRoot')
            return False

        def prepare():
            if not self.send_policy_allows(username, who):
                return ''
            if (not self.group_is_alive(username) or not self.sticker_quarantine_allows(username, who)
                    or (not self.account_send_allowed('翻唱原音频发送前'))
                    or int(self.ACCOUNT.get('hwnd') or 0) != hwnd):
                return ''
            with self.gui_lock:
                if self.gui is None:
                    self.gui = self.new_window_driver()
                self.bind_gui_window(self.gui)
                u = self.gui._get_uia()
                if u is None:
                    return ''
                keys = self.aliases_for(username, who)
                if u.current_chat() not in keys and (not u.open_chat(keys)):
                    return ''
                current = str(u.current_chat() or '')
                if current not in keys:
                    return ''
                # 4.6.4 修复：翻唱原音频和「自动语音」一样，要把微信置前并临时把默认录音切到虚拟声卡
                # （CABLE Output），否则微信录进去的是真实麦克风的环境音；录完在 finally 里切回。
                import window_activation as _wa
                brought = False
                for attempt in range(3):
                    try:
                        brought = bool(_wa.activate(hwnd))
                    except Exception as exc:      # noqa: BLE001
                        G.log('翻唱原音频：置前异常', repr(exc))
                        brought = False
                    if brought:
                        break
                    if attempt < 2:
                        time.sleep(0.15)
                G.log('翻唱原音频：置前微信窗口 %s' % ('成功' if brought else '失败'))
                if not brought:
                    return ''
                self._voice_send_active = True
                if not self._switch_mic('virtual'):
                    self._voice_send_active = False
                    return ''
                return current

        snap = None
        try:
            snap = self.snapshot_win_state()
        except Exception as exc:      # noqa: BLE001
            G.log('翻唱原音频：记录窗口状态失败', repr(exc))
        try:
            return cover_audio.deliver(
                G.ROOT, cover_id, configured, cover_artifact, cover_sha256, cover_size,
                hwnd, prepare, G.log, cancelled=cancelled, outcome=outcome, send_lock=self.send_lock,
            )
        finally:
            self._voice_send_active = False
            self._switch_mic('real')
            if snap:
                try:
                    self.restore_win_state(snap)
                except Exception as exc:      # noqa: BLE001
                    G.log('翻唱原音频：还原窗口状态失败', repr(exc))

    def voice_test_loop(self):
        # 启动兜底：上一轮可能是发语音时进程被重启/杀掉，finally 没跑到，系统默认录音
        # 会一直停在 CABLE Output 上，别的程序（豆包语音、系统听写）就全录不到东西。
        try:
            self._switch_mic('real')
        except Exception:
            pass
        while True:
            try:
                G.voice_send_test.process_pending(G.ROOT, self.send_voice_reply)
            except Exception:
                pass
            # 空闲兜底：切过虚拟但已经不在发送状态，说明收尾没执行到，立刻还回真实麦克风。
            try:
                if getattr(self, '_mic_on_virtual', False) and not G.SEND_STATE.get('active') and not getattr(self, '_voice_send_active', False):
                    self._switch_mic('real')
            except Exception:
                pass
            G.time.sleep(0.25)