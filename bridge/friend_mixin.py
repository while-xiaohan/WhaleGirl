# -*- coding: utf-8 -*-
"""好友：好友申请提醒/通过 + 让鲸鲸去加群里的好友。

现场结论（2026-12-24 实测微信 4.2.0.13）：
- 电脑版微信**没有**「搜索微信号/手机号加好友」那条路（搜手机号/微信号只会出
  「搜索网络结果」→ 搜一搜网页）；主动加人只能走**群聊成员资料卡 → 添加到通讯录**
  （wechatauto.group_friend.GroupAddFriendOps 已实测）。
- 好友申请（别人加我）落在 general.db:FMessageTable：type_=37、is_sender_=0。
  该表自己不分「待处理 / 已处理」——已处理的人会出现在 contact.db:contact 里。
- 「新的朋友」列表在 通讯录 tab → 点「新的朋友」行（ContactsCellGroupView）→
  列表里出现 ContactsCellNewFriendView 条目，名字是「昵称+验证消息+状态」拼起来的
  （已处理完的末尾带「已添加」）。

功能：
1. friend_watch 线程轮询 FMessageTable，有新申请 → 记到 data/friend-requests.json
   → 给主人（persona.master.wxids[0]）发微信问要不要通过。
2. 主人在私聊里回「通过」/「拒绝」（多个可带序号「通过 2」/ 名字）→ UI 通过验证。
3. 主人在私聊里说「加好友 名字」→ 在群成员里找这个人 → 资料卡 → 添加到通讯录。

只认主人私聊：群聊、别人私聊说这些话都不触发。
"""
import os
import re
import time as _time

import engine as G


def _parse_decision(text):
    """解析「通过/拒绝」指令。返回 (act, index, name) 或 None；act='accept'|'reject'。"""
    s = str(text or '').strip()
    s = re.sub(r'[\s。！!~～.…]+', ' ', s).strip()
    s = s.strip('，,')
    if not s or len(s) > 30:
        return None
    yes = re.match(
        r'^(?:我)?(?:同意|通过|接受)(?:一下|了吧|吧|了)?'
        r'(?:他的|她的|这个人的|这个|那个)?(?:好友申请|好友验证|好友请求|好友|申请|验证消息|验证)?'
        r'(?:第)?(?:\s*(\d+))?(?:个)?$', s)
    no = re.match(
        r'^(?:我)?(?:不同意|不通过|不接受|拒绝|驳回|别通过|别同意|不要通过)(?:一下|了吧|吧|了)?'
        r'(?:他的|她的|这个人的|这个|那个)?(?:好友申请|好友验证|好友请求|好友|申请|验证消息|验证)?'
        r'(?:第)?(?:\s*(\d+))?(?:个)?$', s)
    if yes:
        return ('accept', int(yes.group(1)) if yes.group(1) else 0, '')
    if no:
        return ('reject', int(no.group(1)) if no.group(1) else 0, '')
    # 「通过 great」「同意 great」这种带名字的
    m = re.match(r'^(通过|同意|接受|拒绝|不同意|不通过|驳回)[\s:：,，]*(\S.{0,20})$', s)
    if m:
        act = 'reject' if m.group(1) in ('拒绝', '不同意', '不通过', '驳回') else 'accept'
        return (act, 0, m.group(2).strip())
    return None


def _parse_add_command(text):
    """解析「加好友 xxx」指令，返回要加的人名/关键词，或 None。"""
    s = str(text or '').strip()
    if not s or len(s) > 40:
        return None
    s = re.sub(r'[\s。！!~～.…]+$', '', s)
    patterns = (
        r'^(?:帮我|给我|你|请)?\s*(?:加|添加)(?:个|一个|一下)?(?:微信)?好友(?:呗|吧|呀|啊)?[\s:：,，]*\s*(.+)$',
        r'^把\s*(.+?)\s*(?:加为|加一下|加成|加个|设为)?好友(?:呗|吧|呀|啊)?$',
        r'^加\s*(.+?)\s*(?:为|成为)好友(?:呗|吧|呀|啊)?$',
    )
    for pat in patterns:
        m = re.match(pat, s)
        if m:
            q = m.group(1).strip().strip('「」『』“”"\'')
            # 「加好友吧」/「加好友」没带名字的不算指令
            if not q or q in ('吧', '呗', '呀', '啊', '一下', '个'):
                return None
            return q
    return None


class FriendMixin:
    """好友申请轮询 + 通过/拒绝 + 群成员加好友。"""

    # ------------------------------------------------------------------ 状态
    def _friend_path(self):
        return os.path.join(G.ROOT, 'data', 'friend-requests.json')

    def _friend_load(self):
        try:
            with open(self._friend_path(), 'r', encoding='utf-8') as fh:
                st = G.json.load(fh)
            if not isinstance(st, dict):
                return {'seen': {}, 'pending': []}
            st.setdefault('seen', {})
            st.setdefault('pending', [])
            return st
        except Exception:
            return {'seen': {}, 'pending': []}

    def _friend_save(self, st):
        try:
            from runtime_json import atomic_write_json
            atomic_write_json(self._friend_path(), st)
        except Exception as e:
            G.log_warn('好友申请状态保存失败：', repr(e))

    # ------------------------------------------------------------------ 读库
    def _friend_open(self, rel):
        return self.db._open(rel)

    def _friend_contacts(self):
        """当前通讯录里的 wxid 集合（已加上的人）。"""
        out = set()
        con = None
        try:
            con = self._friend_open(r'contact\contact.db')
            cur = con.cursor()
            cur.execute('select username from contact')
            for r in cur.fetchall():
                try:
                    out.add(str(r[0]))
                except Exception:
                    pass
        except Exception as e:
            G.log_throttled('friend-contacts-fail', '好友申请：读通讯录失败 type=%s' % type(e).__name__, ttl=600)
        finally:
            # 必须关：sqlite 连接会一直占着解密副本的句柄，库一变（微信 checkpoint）
            # 重建时 os.replace 就会 WinError 5，轮询悄悄失效。
            try:
                if con is not None:
                    con.close()
            except Exception:
                pass
        return out

    def _friend_read_requests(self):
        """general.db:FMessageTable 里的好友申请（含自己发出的）。"""
        rows = []
        con = None
        try:
            con = self._friend_open(r'general\general.db')
            cur = con.cursor()
            cur.execute('select user_name_, timestamp_, content_, is_sender_ from FMessageTable where type_=37 order by timestamp_ asc')
            for r in cur.fetchall():
                try:
                    rows.append({
                        'username': str(r[0] or ''),
                        'ts': int(r[1] or 0),
                        'content': str(r[2] or ''),
                        'is_sender': int(r[3] or 0),
                    })
                except Exception:
                    continue
        except Exception as e:
            detail = ''
            try:
                import traceback as _tb
                detail = ' | ' + _tb.format_exc()[-480:].replace('\n', ' ⏎ ')
            except Exception:
                pass
            G.log_throttled('friend-fmsg-fail', '好友申请：读好友申请表失败 type=%s %s%s' % (type(e).__name__, repr(e), detail), ttl=600)
        finally:
            try:
                if con is not None:
                    con.close()
            except Exception:
                pass
        return rows

    def _friend_name_of(self, username, content=''):
        """申请人的显示名：备注/昵称，读不到就用验证消息里的「我是xxx」兜底。"""
        un = str(username or '').strip()
        try:
            nm = str(self.db.get_nickname(un) or '').strip()
        except Exception:
            nm = ''
        if nm and nm != un and not nm.endswith('@stranger'):
            return nm
        m = re.search(r'我是(.+)$', str(content or ''))
        if m:
            return m.group(1).strip()
        return un

    # ------------------------------------------------------------------ 轮询
    def friend_watch(self):
        """好友申请 + 朋友圈评论 轮询线程：每 20 秒同一拍扫一次。"""
        G.time.sleep(12)
        first = True
        while True:
            try:
                self.friend_poll_once()
                if first:
                    st = self._friend_load()
                    G.log('好友申请轮询已启动：已见 %d 条记录，待处理 %d 条' % (
                        len(st.get('seen') or {}), len(st.get('pending') or [])))
                    first = False
            except Exception as e:
                G.log_throttled('friend-poll-fail', '好友申请轮询异常：%r' % (e,), ttl=300)
            # 朋友圈评论也搭这一拍：读 sns.db 的互动通知，有新评论就让鲸鲸去回。
            try:
                self.moment_comment_poll_once()
            except Exception as e:
                G.log_throttled('moment-comment-poll-fail', '朋友圈评论轮询异常：%r' % (e,), ttl=300)
            G.time.sleep(20)

    def friend_poll_once(self):
        st = self._friend_load()
        seen = st.setdefault('seen', {})
        pending = st.setdefault('pending', [])
        rows = self._friend_read_requests()
        contacts = None
        changed = False
        for r in rows:
            key = '%s|%s' % (r['username'], r['ts'])
            if key in seen:
                continue
            seen[key] = G.time.time()
            changed = True
            if r['is_sender']:
                continue  # 自己发出去的申请，不用问主人
            if contacts is None:
                contacts = self._friend_contacts()
            if r['username'] in contacts:
                continue  # 已经是好友了（表里旧记录）
            if any(str(p.get('username')) == r['username'] and str(p.get('ts')) == str(r['ts']) for p in pending):
                continue
            pending.append({
                'id': 'fr_%s' % r['ts'],
                'username': r['username'],
                'name': self._friend_name_of(r['username'], r['content']),
                'message': r['content'],
                'ts': r['ts'],
                'askedAt': 0,
                'status': 'new',
            })
            G.log('好友申请：发现新申请 %s' % G.safe_text(pending[-1].get('name') or ''))
        # 新的申请 → 问主人
        fresh = [p for p in pending if p.get('status') == 'new']
        if fresh:
            if self._friend_notify_master(pending, fresh):
                now = G.time.time()
                for p in fresh:
                    p['status'] = 'asked'
                    p['askedAt'] = now
                changed = True
            else:
                # 没发出去：留着下一轮再试
                pass
        if changed:
            self._friend_save(st)

    def _friend_notify_master(self, pending, fresh):
        master = str(getattr(G, 'MASTER_WXID', '') or '').strip()
        if not master:
            G.log_throttled('friend-no-master', '好友申请：没配主人（persona.master.wxids），没法去问', ttl=1800)
            return False
        name = self.ui_chat_name(master)
        if not name:
            G.log_throttled('friend-no-master-name', '好友申请：主人 wxid 在本地通讯录里读不到名字，发不了消息', ttl=1800)
            return False
        asked = [p for p in pending if p.get('status') in ('asked', 'new')]
        if len(asked) <= 1:
            p = fresh[0]
            text = ('主人～有人申请加你好友：\n名字：%s\n验证消息：%s\n要同意吗？回我「通过」就行，不想加就回「拒绝」。'
                    % (p.get('name') or p.get('username'), p.get('message') or '（没写验证消息）'))
        else:
            lines = ['主人～有 %d 个人申请加你好友：' % len(asked)]
            for i, p in enumerate(asked, 1):
                lines.append('%d. %s：%s' % (i, p.get('name') or p.get('username'), p.get('message') or '（没写验证消息）'))
            lines.append('回我「通过 1」或「拒绝 1」这样（带序号）。')
            text = '\n'.join(lines)
        G.log('好友申请 → 问主人：%s' % G.safe_text(text))
        try:
            ok = self.send_text(text, name, master)
        except Exception as e:
            G.log('好友申请提醒发送失败：%r' % (e,))
            return False
        if not ok:
            G.log_throttled('friend-notify-fail', '好友申请：问主人的消息没发出去，下一轮再试', ttl=300)
        return bool(ok)

    # ------------------------------------------------------------------ 指令入口
    def friend_try_command(self, msg):
        """主人在私聊里下的好友指令（通过/拒绝/加好友）。命中返回 True（这条不再走模型）。"""
        try:
            username = str((msg or {}).get('username') or '')
            if not username or username.endswith('@chatroom'):
                return False
            master = str(getattr(G, 'MASTER_WXID', '') or '').strip()
            if not master or username != master:
                return False
            if (msg.get('type') or '') != '文本':
                return False
            content = G.fix_garbled((msg.get('content') or '').strip())
            if not content:
                return False
            # 合并消息里换行连着的，当空格处理
            flat = re.sub(r'\s*\n\s*', ' ', content).strip()

            st = self._friend_load()
            pending = [p for p in (st.get('pending') or []) if p.get('status') == 'asked']
            # 超过 24 小时的旧申请不再当「待回答」（避免很久后一句「通过」突然生效）
            now = G.time.time()
            pending = [p for p in pending if now - float(p.get('ts') or 0) < 86400 * 2]
            if pending:
                dec = _parse_decision(flat)
                if dec:
                    self._friend_handle_decision(st, pending, dec)
                    return True

            q = _parse_add_command(flat)
            if q:
                self._friend_handle_add(q)
                return True
        except Exception as e:
            G.log('好友指令处理异常：%r' % (e,))
            return False
        return False

    def _friend_say(self, text):
        """给主人回一句。"""
        master = str(getattr(G, 'MASTER_WXID', '') or '').strip()
        try:
            if text:
                self.send_text(text, self.ui_chat_name(master), master)
        except Exception as e:
            G.log('好友指令回话失败：%r' % (e,))

    # ------------------------------------------------------------------ 通过 / 拒绝
    def _friend_handle_decision(self, st, pending, dec):
        act, idx, who = dec
        target = None
        if who:
            for p in pending:
                nm = str(p.get('name') or '')
                msg = str(p.get('message') or '')
                if who and (who == nm or who in nm or who in msg or who == p.get('username')):
                    target = p
                    break
        elif idx:
            if 1 <= idx <= len(pending):
                target = pending[idx - 1]
        elif len(pending) == 1:
            target = pending[0]
        if target is None:
            if len(pending) > 1 and not who:
                lines = ['现在有 %d 个好友申请等着：' % len(pending)]
                for i, p in enumerate(pending, 1):
                    lines.append('%d. %s：%s' % (i, p.get('name'), p.get('message') or '（没写验证消息）'))
                lines.append('你说「通过 1」或「拒绝 1」这样就行。')
                self._friend_say('\n'.join(lines))
            else:
                self._friend_say('没找到你说的那条好友申请…可能已经被处理了。')
            return
        label = str(target.get('name') or target.get('username') or '')
        G.log('好友指令：%s %s' % ('通过' if act == 'accept' else '拒绝', G.safe_name(label)))
        if act == 'reject':
            target['status'] = 'rejected'
            self._friend_save(st)
            self._friend_say('好，那「%s」这个申请我就不通过了。' % label)
            return
        ok, code = self._friend_ui_accept(target)
        G.log('好友申请通过结果：ok=%s code=%s' % (ok, code))
        if ok:
            target['status'] = 'accepted'
            self._friend_save(st)
            if code == 'already':
                self._friend_say('「%s」已经是好友啦～' % label)
            else:
                self._friend_say('通过啦～「%s」现在是我的好友了。' % label)
        else:
            tips = {
                'no-uia': '微信窗口这边没拿到（UIA 不可用），等会儿再试一次吧',
                'no-tab': '没找到微信的通讯录页…',
                'no-entry': '通讯录里没找到「新的朋友」',
                'not-found': '在「新的朋友」里没翻到这条申请，可能已经处理过了',
                'no-button': '点进这条申请后没找到「通过」按钮，你看一眼微信里的状态',
                'unconfirmed': '点了通过，但没等到「已添加」的回执——你看一眼微信里过没过',
            }
            self._friend_say('没通过成功：%s' % tips.get(code, '出了点问题（%s）' % code))

    def _friend_ui_accept(self, rec):
        """在微信里把这条好友申请点「通过」。返回 (ok, code)。"""
        try:
            with self.send_lock:
                with self.gui_lock:
                    if not self.account_send_allowed('好友申请'):
                        return False, 'account-not-allowed'
                    if self.gui is None:
                        self.gui = self.new_window_driver()
                    self.bind_gui_window(self.gui)
                    u = self.gui._get_uia()
                    if u is None or not u.ensure_window():
                        return False, 'no-uia'
                    return self._friend_ui_accept_inner(u, rec)
        except Exception as e:
            G.log('好友申请通过异常：%r' % (e,))
            return False, 'exception'

    def _friend_walk(self, root, max_depth=30):
        out = []
        stack = [(root, 0)]
        while stack and len(out) < 4000:
            c, d = stack.pop()
            if c is None or d > max_depth:
                continue
            out.append(c)
            try:
                kids = list(c.GetChildren())
            except Exception:
                kids = []
            for k in reversed(kids):
                stack.append((k, d + 1))
        return out

    def _friend_find(self, root, pred):
        for c in self._friend_walk(root):
            try:
                if pred(c):
                    return c
            except Exception:
                continue
        return None

    def _friend_back_to_chat_tab(self, u):
        try:
            tab = self._friend_find(u._win, lambda c: (c.ClassName or '').endswith('XTabBarItem') and (c.Name or '').strip() == '微信')
            if tab is not None:
                u._click_ctrl(tab)
                _time.sleep(0.4)
        except Exception:
            pass

    def _friend_ui_accept_inner(self, u, rec):
        win = u._win
        msg = str(rec.get('message') or '').strip()
        nm = str(rec.get('name') or '').strip()
        uname = str(rec.get('username') or '').strip()

        def matches(text):
            t = str(text or '')
            if msg and msg in t:
                return True
            if nm and nm in t:
                return True
            return bool(uname and uname in t)

        tab = self._friend_find(win, lambda c: (c.ClassName or '').endswith('XTabBarItem') and (c.Name or '').strip() == '通讯录')
        if tab is None:
            return False, 'no-tab'
        u._click_ctrl(tab)
        _time.sleep(1.2)
        row = self._friend_find(win, lambda c: 'ContactsCellGroupView' in (c.ClassName or '') and (c.Name or '').strip() == '新的朋友')
        if row is None:
            self._friend_back_to_chat_tab(u)
            return False, 'no-entry'
        u._click_ctrl(row)
        _time.sleep(1.2)

        def items_now():
            return [c for c in self._friend_walk(win) if 'ContactsCellNewFriendView' in (c.ClassName or '')]

        items = []
        for _ in range(12):
            items = items_now()
            if items:
                break
            _time.sleep(0.35)
        if not items:
            self._friend_back_to_chat_tab(u)
            return False, 'not-found'

        target = None
        for it in items:
            t = it.Name or ''
            if ('已添加' in t) or ('已拒绝' in t) or ('已过期' in t):
                continue
            if matches(t):
                target = it
                break
        if target is None:
            for it in items:
                if ('已添加' in (it.Name or '')) and matches(it.Name or ''):
                    self._friend_back_to_chat_tab(u)
                    return True, 'already'
            self._friend_back_to_chat_tab(u)
            return False, 'not-found'

        u._click_ctrl(target)
        _time.sleep(1.0)
        btn_names = ('通过验证', '通过', '接受', '同意', '通过验证消息', '接受申请', '添加')
        btn = None
        for _ in range(8):
            btn = self._friend_find(win, lambda c: ('Button' in (c.ClassName or '') or 'Button' in (c.ControlTypeName or ''))
                                    and (c.Name or '').strip() in btn_names)
            if btn is not None:
                break
            _time.sleep(0.35)
        if btn is None:
            btn = self._friend_find(target, lambda c: 'Button' in (c.ClassName or '')
                                    and (c.Name or '').strip() in btn_names)
        if btn is None:
            self._friend_back_to_chat_tab(u)
            return False, 'no-button'
        u._click_ctrl(btn)
        _time.sleep(1.2)
        # 有的版本点完会弹确认框（新顶层小窗，主窗树里没有）——找 确定/完成 点一下
        try:
            self._friend_confirm_popup(u)
        except Exception:
            pass
        # 复核：列表里那条变成「已添加」
        ok = False
        for _ in range(10):
            _time.sleep(0.4)
            for it in items_now():
                t = it.Name or ''
                if ('已添加' in t) and matches(t):
                    ok = True
                    break
            if ok:
                break
        self._friend_back_to_chat_tab(u)
        if ok:
            return True, 'ok'
        return False, 'unconfirmed'

    def _friend_confirm_popup(self, u):
        """点在主窗之外的确认小窗里找「确定/完成/通过」并点一下（有就点，没有就算）。"""
        try:
            import win32gui
            import win32process
            import uiautomation as auto
        except Exception:
            return False
        try:
            main_h = int(u._win.NativeWindowHandle)
            _, pid = win32process.GetWindowThreadProcessId(main_h)
        except Exception:
            return False
        found = []

        def cb(h, _):
            try:
                if h != main_h and win32gui.IsWindowVisible(h):
                    _, p = win32process.GetWindowThreadProcessId(h)
                    if p == pid:
                        found.append(h)
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(cb, None)
        except Exception:
            return False
        for h in found:
            try:
                c = auto.ControlFromHandle(h)
            except Exception:
                continue
            btn = self._friend_find(c, lambda x: 'Button' in (x.ClassName or '') and (x.Name or '').strip() in ('确定', '完成', '通过', '通过验证', '发送'))
            if btn is not None:
                try:
                    u._click_ctrl(btn)
                    _time.sleep(0.6)
                    return True
                except Exception:
                    continue
        return False

    # ------------------------------------------------------------------ 加好友（群成员）
    def _friend_verify_text(self):
        try:
            with open(os.path.join(G.ROOT, 'data', 'config.json'), 'r', encoding='utf-8') as fh:
                cfg = G.json.load(fh)
            nm = str(((cfg.get('persona') or {}).get('name') or '')).strip() or '大肥鱼'
        except Exception:
            nm = '大肥鱼'
        return '我是%s' % nm

    def _friend_group_candidates(self, query):
        """在群成员里按名字/备注找候选：[(群名, 显示名, wxid)]。"""
        q = str(query or '').strip()
        if not q:
            return []
        out = []
        seen = set()
        try:
            groups = self.db.get_groups() or []
        except Exception as e:
            G.log('好友指令：读群列表失败 %r' % (e,))
            return []
        for g in groups:
            gname = str(g.get('name') or g.get('username') or '')
            for m in (g.get('members') or []):
                un = str(m.get('username') or '')
                if not un or un == self.self_wxid:
                    continue
                names = [str(m.get('remark') or '').strip(), str(m.get('nick_name') or '').strip()]
                hit = False
                for n in names:
                    if not n:
                        continue
                    if n == q or q in n or (len(n) >= 2 and n in q):
                        hit = True
                        break
                if hit and un not in seen:
                    seen.add(un)
                    out.append((gname, names[0] or names[1] or un, un))
        return out

    def _friend_handle_add(self, query):
        q = str(query or '').strip()
        cands = self._friend_group_candidates(q)
        if not cands:
            self._friend_say('群成员里没找到「%s」…\n电脑版微信不能按微信号/手机号搜着加好友（只有手机微信可以），我能加的是同一个群里的成员。你把我拉进有 TA 的群，或者让 TA 直接向你发好友申请，我就能处理啦。' % q)
            return
        if len(cands) > 1:
            lines = ['有好几个叫「%s」的：' % q]
            for i, (gname, disp, un) in enumerate(cands, 1):
                lines.append('%d. %s（群：%s）' % (i, disp, gname))
            lines.append('你说清楚点：说「加好友 群名 名字」就行。')
            self._friend_say('\n'.join(lines))
            return
        gname, disp, un = cands[0]
        contacts = self._friend_contacts()
        if un in contacts:
            self._friend_say('「%s」已经是好友啦～' % disp)
            return
        ok, code = self._friend_ui_group_add(gname, disp)
        G.log('群成员加好友结果：ok=%s code=%s' % (ok, code))
        if ok:
            self._friend_say('好啦，已经给「%s」发好友申请了（在「%s」群里找到的）。' % (disp, gname))
        else:
            tips = {
                'already-friend': '「%s」已经是好友啦～' % disp,
                'no-uia': '微信窗口这边没拿到（UIA 不可用），等会儿再试',
                'not-found': '在「%s」群里没搜到「%s」' % (gname, disp),
            }
            self._friend_say('这次没加上：%s' % tips.get(code, '微信那边没走通（%s），你瞄一眼微信里的状态' % code))

    def _friend_ui_group_add(self, group_name, member_name):
        try:
            with self.send_lock:
                with self.gui_lock:
                    if not self.account_send_allowed('加好友'):
                        return False, 'account-not-allowed'
                    if self.gui is None:
                        self.gui = self.new_window_driver()
                    self.bind_gui_window(self.gui)
                    u = self.gui._get_uia()
                    if u is None or not u.ensure_window():
                        return False, 'no-uia'
                    from wechatauto.group_friend import GroupAddFriendOps
                    ops = GroupAddFriendOps(uia=u, db=self.db)
                    res = ops.add(group_name, member_name, message=self._friend_verify_text())
                    reason = str((res or {}).get('reason') or '')
                    if res.get('ok') and res.get('added'):
                        return True, 'ok'
                    if reason == 'already-friend':
                        return False, 'already-friend'
                    if reason.startswith('no-result') or 'no-result' in reason:
                        return False, 'not-found'
                    return False, reason or 'failed'
        except Exception as e:
            G.log('群成员加好友异常：%r' % (e,))
            return False, 'exception'