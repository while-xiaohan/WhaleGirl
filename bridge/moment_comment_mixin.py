# -*- coding: utf-8 -*-
"""朋友圈评论自动回复：和好友申请轮询同一拍（friend_watch 每 20 秒）。

好友在鲸鲸的朋友圈动态下评论后，微信「朋友圈」那边会亮红点。
这里直接读 sns.db 的 SnsMessage_tmp3（别人给我朋友圈的点赞/评论通知），
比去点界面看红点省事，也不动 UI：

  1. 读 `MomentDB.get_interactions()`：type=2 是评论、1 是赞；只看评论；
  2. 按 local_id 记 seen（data/moment-comments.json）——第一次运行把已有
     记录全部记成已见，不追旧账；之后新出现的才处理；
  3. feed_id 是有符号 int64，转无符号就是 SnsTimeLine 里的 <id>；只在
     「自己的朋友圈」里找对应动态（别人的动态被评论不归这里管）；
  4. 让内核用鲸鲸的语气写一句回复（POST /api/moments/reply-draft）；
  5. 走和聊天里「朋友圈互动」同一条路：
     moments_actions.perform(..., 'reply', ...) —— 打开朋友圈 → OCR 找到
     那条评论 → 点它 → 输入回复 → 发送。
"""
import json
import os
import re
import time


def _feed_id_to_moment_id(feed_id):
    """SnsMessage.feed_id 是有符号 int64，转成 SnsTimeLine <id> 的无符号十进制串。"""
    try:
        n = int(str(feed_id).strip())
    except Exception:
        return ''
    if n < 0:
        n += 1 << 64
    return str(n)


class MomentCommentMixin:
    """朋友圈评论提醒 → 自动回复（桥接侧）。"""

    # ------------------------------------------------------------------ 状态
    def _moment_comment_path(self):
        root = getattr(self, 'ROOT', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(root, 'data', 'moment-comments.json')

    def _moment_comment_load(self):
        try:
            with open(self._moment_comment_path(), 'r', encoding='utf-8') as fh:
                st = json.load(fh)
            if isinstance(st, dict):
                st.setdefault('seen', {})
                st.setdefault('attempted', {})
                return st
        except Exception:
            pass
        return {'seen': {}, 'attempted': {}}

    def _moment_comment_save(self, st):
        try:
            from runtime_json import atomic_write_json
            atomic_write_json(self._moment_comment_path(), st)
        except Exception as e:
            import engine as G
            G.log_warn('朋友圈评论：状态保存失败', repr(e))

    # ------------------------------------------------------------------ 轮询
    def moment_comment_poll_once(self):
        """扫一遍朋友圈互动通知：有新评论就回。返回处理了几条。"""
        import engine as G
        st = self._moment_comment_load()
        # 暂停开关：调试期间（流程在桥接里还不稳、会把微信点乱）置 paused=true 就整段跳过。
        if st.get('paused'):
            return 0
        seen = st['seen']
        try:
            from wechatauto import MomentDB
            md = MomentDB(self.db)
            items = md.get_interactions(limit=30) or []
        except Exception as e:
            G.log_throttled('moment-comment-read-fail',
                            '朋友圈评论：读互动通知失败 type=%s' % type(e).__name__, ttl=600)
            return 0
        me = str(getattr(self.db, 'wxid', '') or '')
        # 第一次运行（状态文件还没有/是空的）：把现有互动全部记成已见，不追旧账。
        # 不然一上线就会翻出几天前的旧评论挨个去回。
        if not seen:
            for it in items:
                lid = str(it.get('local_id') or '')
                if lid:
                    seen[lid] = time.time()
            self._moment_comment_save(st)
            return 0
        fresh = []
        changed = False
        for it in items:
            lid = str(it.get('local_id') or '')
            if not lid or lid in seen:
                continue
            seen[lid] = time.time()
            changed = True
            if int(it.get('deleted') or 0):
                continue
            if int(it.get('type') or 0) != 2:      # 1=赞，只回评论
                continue
            if me and str(it.get('from_username') or '') == me:
                continue                           # 自己回的评论不处理
            fresh.append(it)
        # 同一个人连发几条内容一模一样的评论（比如测试时连点几下）：只回最新那条，
        # 其余的同组评论算已处理，避免一次回复刷出好几条重复内容。
        if len(fresh) > 1:
            newest = {}
            for it in fresh:
                key = (str(it.get('feed_id') or ''), str(it.get('from_username') or ''),
                       str(it.get('content') or ''))
                prev = newest.get(key)
                if prev is None or int(it.get('local_id') or 0) > int(prev.get('local_id') or 0):
                    newest[key] = it
            keep = set(id(v) for v in newest.values())
            fresh = [it for it in fresh if id(it) in keep]
        if changed and not fresh:
            self._moment_comment_save(st)
        if not fresh:
            return 0
        done = 0
        for it in reversed(fresh):                 # 旧 → 新，按时间顺序回
            lid = str(it.get('local_id') or '')
            try:
                ok = self._moment_comment_reply_one(md, it)
            except Exception as e:
                ok = False
                G.log_throttled('moment-comment-err:%s' % lid,
                                '朋友圈评论：处理异常 %s' % repr(e), ttl=120)
            st['attempted'][lid] = {'at': time.time(), 'ok': bool(ok)}
            self._moment_comment_save(st)
            if ok:
                done += 1
        return done

    # ------------------------------------------------------------------ 单条
    def _moment_comment_commenter_name(self, it):
        """评论在朋友圈里显示的名字：备注优先（和评论行 OCR 前缀一致），没有再用通知里的昵称。"""
        un = str(it.get('from_username') or '').strip()
        name = ''
        if un:
            try:
                name = str(self.db.get_nickname(un) or '').strip()
            except Exception:
                name = ''
        if not name or name == un:
            name = str(it.get('from_nickname') or '').strip()
        return name

    def _moment_comment_reply_one(self, md, it):
        import engine as G
        lid = it.get('local_id')
        from_name = G.safe_name(self._moment_comment_commenter_name(it))
        comment = str(it.get('content') or '').strip()
        mid = _feed_id_to_moment_id(it.get('feed_id'))
        if not mid:
            return False
        mine = None
        for m in (md.get_my_moments(limit=60) or []):
            if str(m.get('id') or '') == mid:
                mine = m
                break
        if mine is None:
            G.log('朋友圈评论：动态不在我的朋友圈里，跳过（comment=%s）' % G.safe_id(str(lid)))
            return False
        text = str(mine.get('text') or '').strip()
        keyword = re.sub(r'\s+', ' ', text).strip()[:20]
        publisher = str(mine.get('nickname') or '').strip()
        reply_to = self._moment_comment_commenter_name(it)
        if not text or not keyword or not publisher or not reply_to:
            G.log('朋友圈评论：定位信息不全，跳过（comment=%s）' % G.safe_id(str(lid)))
            return False

        # 1) 让内核用鲸鲸的语气写一句回复
        draft = self._moment_comment_draft(text, reply_to, comment)
        if not draft:
            G.log('朋友圈评论：没拿到回复文案，先不回（comment=%s）' % G.safe_id(str(lid)))
            return False

        # 2) 走铃铛「消息」→ 详情页 → 点评论 → 粘贴 → 发送（坐标 + OCR，不依赖 UIA）
        outcome = self._moment_comment_perform_bell(reply_to, draft)
        if outcome is True:
            if not self._moment_comment_verify_reply(md, draft):
                outcome = 'send_unverified'
        G.log('朋友圈评论：%s 的评论「%s」→ %s（%s）' % (
            from_name, G.safe_text(comment[:40]),
            '已回' if outcome is True else ('失败:%s' % outcome), G.safe_text(draft[:40])))
        return outcome is True

    def _moment_comment_draft(self, moment_text, commenter, comment):
        import engine as G
        base = str(getattr(self, 'bot_url', '') or '').rsplit('/webhook', 1)[0]
        token = str(getattr(self, 'token', '') or '')
        if not base:
            return ''
        try:
            resp = G.LOCAL_HTTP.post(
                base + '/api/moments/reply-draft',
                json={'momentText': moment_text[:600], 'commenter': commenter, 'comment': comment[:300]},
                headers={'x-bot-token': token, 'x-whale-bridge': '1'},
                timeout=30,
            )
            data = resp.json() if resp.status_code == 200 else {}
        except Exception as e:
            G.log_throttled('moment-comment-draft-fail', '朋友圈评论：回复文案接口异常 %s' % type(e).__name__, ttl=300)
            return ''
        return str((data or {}).get('text') or '').strip()

    def _moment_comment_relax_next_check(self):
        """放宽「下一条必须是别人发的动态」的判据（wechatauto 1.3.0.2）。

        原判据 _has_next_moment_below 把「发布者与目标相同」的 cell 一律跳过。
        鲸鲸自己连着发几条动态时（自己→自己），评论区下面永远是自己的动态，
        它就永远认为没滚到位：8 屏循环 + OCR 一次都不做，跑 2 分多钟后失败
        （2026-12-24 00:01 实测：定位=found → 2m48s 后 interaction_failed）。
        这里只在桥接进程里换掉这个判断：只排除「目标这条自己」（名字完全相同），
        同作者的下一条也算到位。
        """
        try:
            from wechatauto import moment as wm
        except Exception:
            return
        M = getattr(wm, 'Moment', None)
        if M is None or getattr(M._has_next_moment_below, '_whale_relaxed', False):
            return
        orig = M._has_next_moment_below

        def relaxed(self, item, below_top):
            parent = None
            try:
                parent = item.control.GetParentControl()
            except Exception:
                parent = None
            if parent is None:
                try:
                    parent = item.control.GetParent()
                except Exception:
                    parent = None
            if parent is None:
                return False
            vp = self._parent_list_box(item)
            vp_bottom = vp[3] if vp is not None else None
            try:
                sibs = parent.GetChildren()
            except Exception:
                return False
            try:
                target_name = (item.control.Name or '').strip()
            except Exception:
                target_name = ''
            best_top = None
            for sib in sibs:
                try:
                    ctype = sib.ControlTypeName or ''
                except Exception:
                    ctype = ''
                if 'List' in ctype and 'Item' in ctype:
                    cell_name = sib.Name or ''
                    if not M._is_moment_cell_name(cell_name):
                        continue
                    try:
                        br = sib.BoundingRectangle
                    except Exception:
                        continue
                    if br.top < below_top - 5:
                        continue
                    if target_name and cell_name.strip() == target_name:
                        continue  # 只排除目标这一条自己；同作者的下一条也算「下一条」
                    if best_top is None or br.top < best_top:
                        best_top = br.top
            if best_top is None:
                return False
            if vp_bottom is not None and best_top > vp_bottom + 8:
                return False
            return True

        relaxed._whale_relaxed = True
        M._has_next_moment_below = relaxed
        try:
            orig._whale_relaxed = False
        except Exception:
            pass

    def _moment_comment_perform_bell(self, reply_to, draft):
        """走铃铛「消息」→ 详情页 → 点评论 → 粘贴 → 发送（坐标 + OCR，不依赖 UIA）。

        为什么不用 moments_actions.perform(..., 'reply', ...)：wechatauto 的
        ReplyComment 在 4.2.0.13 返回「未能定位评论区控件」；而且微信 4.2 的 UIA
        控件树会反复退化成 Qt 空壳，长驻轮询撑不到它。详见 moment_reply_bell.py。
        """
        import engine as G
        try:
            from moment_reply_bell import reply_to_comment as _bell_reply
            with self.send_lock:
                if self.foreground_is_fullscreen() or (not self.account_send_allowed('朋友圈')):
                    return 'blocked'
                with self.gui_lock:
                    if self.gui is None:
                        # 桥接平时只在发消息时才建 gui；轮询触发时可能还没有，这里补建
                        try:
                            self.gui = self.new_window_driver()
                        except Exception as e:
                            G.log('朋友圈评论：创建窗口驱动失败 %r' % (e,))
                            return 'no_gui'
                    self.bind_gui_window(self.gui)
                    return _bell_reply(self.gui, commenter=reply_to, content=draft, log=G.log)
        except Exception as e:
            G.log('朋友圈评论：回复执行异常 %r' % (e,))
            return 'error'

    def _moment_comment_verify_reply(self, md, draft):
        """发出后重新读数据库确认：我的动态评论里出现了这句回复。"""
        key = (draft or '').strip()[:8]
        if not key:
            return True
        for _ in range(4):
            try:
                for m in (md.get_my_moments(limit=5) or []):
                    for c in (m.get('comments') or []):
                        if key in str(c.get('content') or ''):
                            return True
            except Exception:
                pass
            time.sleep(0.8)
        return False