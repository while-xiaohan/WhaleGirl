# -*- coding: utf-8 -*-
"""启动/断线后的补回：只要还有没回过的未读消息就补，不按时限卡。

设计边界：
- 判断依据是「没回过的未读消息」：水位（handledAt）之后还有对方发来、
  鲸鲸没处理过的消息就补，不限多久以前（maxAgeMinutes=0 表示不限）。
  不再按「只补 12 小时内」卡时间，旧消息只要是漏读/没回的照样补。
- 私聊默认开启；群聊默认关闭，开启后也只补明确 @/叫她 的消息。
- 鲸鲸自己的发言不再当「已处理」的标记：断线期间她自己可能发过主动搭话，
  真正没回过的入站消息按水位（handledAt）判断，照样补。
- 每条补回会落盘 ``data/backlog-reply-state.json``，同一个消息簇只尝试一次；
  正常监听处理过的消息也会写入 handledAt，避免同一条既走实时又走补回。
- 没有水位的会话（第一次见/状态被删）仍只补最近 12 小时，避免把旧历史全翻出来。
- 不只看文本：未读里的语音（先转文字）、图片（先看图）、表情包（先识图）也补，
  和实时链路一样先转成文字描述再交给模型。
"""
import json
import os
import threading
import time


class BacklogReplyMixin:
    """把「桥接没启动/监听漏读」期间没回的消息补一次。"""

    def _backlog_path(self):
        return os.path.join(getattr(self, "ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "backlog-reply-state.json")

    def _backlog_ensure_state(self):
        lock = getattr(self, "_backlog_lock", None)
        if lock is None:
            lock = threading.RLock()
            self._backlog_lock = lock
        state = getattr(self, "_backlog_state", None)
        if state is not None:
            return state
        with lock:
            state = getattr(self, "_backlog_state", None)
            if state is not None:
                return state
            path = self._backlog_path()
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                if not isinstance(loaded, dict):
                    loaded = {}
            except Exception:
                loaded = {}
            if not isinstance(loaded.get("chats"), dict):
                loaded["chats"] = {}
            loaded.setdefault("version", 1)
            self._backlog_state = loaded
            self._backlog_saved_at = 0.0
            return loaded

    def _backlog_save(self, force=False):
        state = getattr(self, "_backlog_state", None)
        if state is None:
            return
        now = time.time()
        if not force and now - float(getattr(self, "_backlog_saved_at", 0.0) or 0.0) < 3.0:
            return
        lock = getattr(self, "_backlog_lock", None)
        if lock is None:
            return
        with lock:
            path = self._backlog_path()
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(state, fh, ensure_ascii=False, indent=0)
                os.replace(tmp, path)
                self._backlog_saved_at = now
            except Exception:
                # 补回状态写不进去不能影响聊天本身；下次扫描会重新尝试。
                pass

    @staticmethod
    def _backlog_key(msg):
        return "%s:%s" % (msg.get("shard") or "", msg.get("local_id") or "")

    def _backlog_record(self, chat):
        state = self._backlog_ensure_state()
        rec = state["chats"].get(chat)
        if not isinstance(rec, dict):
            rec = {}
            state["chats"][chat] = rec
        return rec

    def backlog_note_live(self, username, msg):
        """正常监听已经接手这条消息：记下水位，补回扫描不再碰它。"""
        if not bool(getattr(__import__("engine"), "BACKLOG_REPLY_ENABLED", True)):
            return
        if not username:
            return
        try:
            sender = str(msg.get("sender_username") or "")
            me = str(getattr(self, "me", "") or getattr(self, "self_wxid", "") or "")
            # 自己发出的消息不是“对方在等回复”，不能把补回水位往前推。
            if sender and me and sender == me:
                return
            ts = float(msg.get("create_time") or time.time())
            key = self._backlog_key(msg)
            now = time.time()
            self._backlog_ensure_state()
            with self._backlog_lock:
                rec = self._backlog_record(username)
                rec["lastInboundAt"] = max(float(rec.get("lastInboundAt") or 0), ts)
                rec["handledAt"] = max(float(rec.get("handledAt") or 0), ts)
                rec["attemptKey"] = key
                rec["attemptAt"] = now
                rec["result"] = "live"
                self._backlog_state["updatedAt"] = now
                self._backlog_save()
        except Exception:
            pass

    def _backlog_text(self, msg, chat):
        content = str(msg.get("content") or "").strip()
        if not content:
            return ""
        if chat.endswith("@chatroom"):
            import engine as G
            content = G._GROUP_SENDER_PREFIX_RE.sub("", content, count=1).strip()
        return content

    def _backlog_media_text(self, chat, msg):
        """未读的语音/图片/表情也补：和实时链路一样先把媒体转成文字描述。"""
        import engine as G
        mtype = msg.get("type") or ""
        m = dict(msg)
        m["username"] = chat
        try:
            from receiver_mixin import run_media_with_timeout
        except Exception:
            run_media_with_timeout = None

        def _run(fn, kind):
            if run_media_with_timeout is not None:
                return run_media_with_timeout(fn, kind, m, G.log) or ""
            try:
                return fn() or ""
            except Exception:
                return ""

        try:
            if mtype == "语音":
                said = _run(lambda: self.transcribe_voice(m), "语音")
                if said:
                    return "（一条语音，转成文字是：%s）" % said
                return ("（对方发了一条语音，但这边没能把语音转成文字、听不到内容。"
                        "不要编造对方说了什么；自然地回一句，比如「没听清，你再说一遍」"
                        "或者让对方打成文字）")
            if mtype == "图片":
                desc = _run(lambda: self.describe_image(m), "图片")
                if desc:
                    return "（对方发了一张图片，图里是：%s）" % desc
                return ("（对方发了一张图片，但这边没取到、也看不清。"
                        "不要编造图里的内容；可以自然地回一句，比如问对方图怎么了、"
                        "或让对方再发一次 / 说说图里是什么）")
            if mtype in ("表情", "动画表情"):
                desc = _run(lambda: self.describe_emoji(m), "表情")
                if desc:
                    return "（对方发了一个表情包，画面是：%s）" % desc
                return ""
        except Exception as exc:
            G.log_throttled("backlog-media:%s:%s" % (mtype, chat),
                            "补回媒体识别失败：%s %r" % (mtype, exc), ttl=300)
            return ""
        return ""

    def _backlog_is_system(self, chat, msg):
        try:
            text = self._backlog_text(msg, chat)
            sender = msg.get("sender_username") or ""
            try:
                nickname = self.db.get_nickname(sender) or ""
            except Exception:
                nickname = ""
            return bool(text and __import__("engine").is_system_notice(chat, nickname, text))
        except Exception:
            return False

    def _backlog_is_addressed(self, chat, text):
        """群聊补回必须明确叫到鲸鲸，不能把群里的闲聊翻出来重发。"""
        try:
            import engine as G
            names = self.self_mention_names(chat)
            mention = G.mention.analyze(text, names, self.display_name(chat))
            return bool(mention.get("addressed"))
        except Exception:
            return False

    def _backlog_pick(self, chat, sessions):
        """返回 (pending, latest, age)。pending 为新→旧排列。

        自己发出的消息要「透明穿过」而不是直接 break：断线漏读期间鲸鲸
        可能自己发过别的消息（比如主动搭话），如果一看到自己的发言就当
        「已处理」，真正没回过的入站消息就被盖住了，永远补不回来。
        只认水位（handledAt）之后还没处理过的入站消息。
        """
        try:
            msgs = self.db.get_messages(chat, limit=16)
        except Exception as exc:
            __import__("engine").log_throttled("backlog-read:" + chat, "补回读取失败：%s %r" % (chat, exc), ttl=120)
            return [], None, 0
        if not msgs:
            return [], None, 0
        cutoff = 0.0
        try:
            cutoff = float(self._backlog_record(chat).get("handledAt") or 0)
        except Exception:
            cutoff = 0.0
        pending = []
        for msg in msgs:
            sender = str(msg.get("sender_username") or "")
            if sender and sender == getattr(self, "me", ""):
                continue
            ts = float(msg.get("create_time") or 0)
            if ts and ts <= cutoff:
                break
            pending.append(msg)
        if not pending:
            return [], None, 0
        latest = pending[0]
        age = time.time() - float(latest.get("create_time") or 0)
        return pending, latest, age

    def backlog_scan_once(self):
        """扫一轮最近会话，最多补 BACKLOG_MAX_CHATS 个。"""
        import engine as G
        if not bool(getattr(G, "BACKLOG_REPLY_ENABLED", True)):
            return 0
        self._backlog_ensure_state()
        if getattr(self, "_backlog_scanning", False):
            return 0
        self._backlog_scanning = True
        attempted = 0
        try:
            # 0 = 不限时：判断依据是「水位之后还有没有没回过的消息」，不再按 12 小时卡。
            max_age = float(getattr(G, "BACKLOG_MAX_AGE_SEC", 0) or 0)
            min_age = float(getattr(G, "BACKLOG_MIN_AGE_SEC", 45) or 0)
            first_seen_age = float(getattr(G, "BACKLOG_FIRST_SEEN_AGE_SEC", 43200) or 43200)
            max_chats = max(1, int(getattr(G, "BACKLOG_MAX_CHATS", 4) or 4))
            now = time.time()
            sessions = self.db.get_sessions(limit=60) or []
            for session in sessions:
                chat = str(session.get("username") or "")
                if not chat or chat == "filehelper" or chat.startswith("gh_"):
                    continue
                if chat == getattr(self, "me", ""):
                    continue
                if chat in getattr(self, "dead_chats", set()):
                    continue
                if float(getattr(self, "dead_chat_until", {}).get(chat, 0) or 0) > now:
                    continue
                is_group = chat.endswith("@chatroom")
                if is_group and not bool(getattr(G, "BACKLOG_ALLOW_GROUPS", False)):
                    continue
                pending, latest, age = self._backlog_pick(chat, session)
                if not pending or latest is None:
                    continue
                # 未读的都补：文本照旧合并；语音/图片/表情先转成文字描述再一起合并
                # （以前只补文本，一条未读语音就永远没反应）。
                parts = []
                ids = []
                latest_text_ts = 0.0
                for msg in reversed(pending):
                    mtype = (msg.get("type") or "")
                    if mtype not in ("文本", "语音", "图片", "表情", "动画表情"):
                        continue
                    if self._backlog_is_system(chat, msg):
                        continue
                    if mtype == "文本":
                        text = self._backlog_text(msg, chat)
                    else:
                        text = self._backlog_media_text(chat, msg)
                    if not text:
                        continue
                    parts.append(text)
                    ids.append(self._backlog_key(msg))
                    latest_text_ts = max(latest_text_ts, float(msg.get("create_time") or 0))
                if not parts:
                    continue
                text_age = max(0.0, now - latest_text_ts) if latest_text_ts else age
                if text_age < min_age:
                    continue
                # 有水位的老会话：只要有没回的消息就补，不管消息多旧（max_age>0 才按时限截断）。
                # 没有水位的会话（第一次见/状态被删）：只补 12 小时内的，免得翻出整段旧历史。
                has_watermark = float(self._backlog_record(chat).get("handledAt") or 0) > 0
                if has_watermark:
                    if max_age > 0 and text_age > max_age:
                        continue
                elif text_age > first_seen_age:
                    continue
                age = text_age
                merged_text = "\n".join(parts)
                if is_group and not self._backlog_is_addressed(chat, merged_text):
                    continue
                key = "|".join(ids)
                latest_ts = float(latest.get("create_time") or 0)
                with self._backlog_lock:
                    rec = self._backlog_record(chat)
                    if float(rec.get("handledAt") or 0) >= latest_ts:
                        continue
                    if rec.get("attemptKey") == key and now - float(rec.get("attemptAt") or 0) < 1800:
                        continue
                    # 尝试前先落盘，防止补回过程中桥接重启后同一条再发一次。
                    rec.update({
                        "attemptKey": key,
                        "attemptAt": now,
                        "handledAt": max(latest_ts, latest_text_ts),
                        "lastInboundAt": max(float(rec.get("lastInboundAt") or 0), latest_ts, latest_text_ts),
                        "result": "queued",
                    })
                    self._backlog_state["updatedAt"] = now
                    self._backlog_save(force=True)
                # 只发一次「补回」，不再额外发“我刚刚没看到”的第二条。
                payload_msg = dict(latest)
                payload_msg["username"] = chat
                payload_msg["type"] = "文本"
                payload_msg["content"] = merged_text
                payload_msg["local_id"] = key
                payload_msg["_backlog"] = True
                payload_msg["_backlog_count"] = len(parts)
                payload_msg["_backlog_age"] = int(age)
                try:
                    queued = self.pipeline.submit(chat, self.on_message_inner, payload_msg, self.listener)
                except Exception as exc:
                    queued = False
                    G.log("补回入队失败：%s %r" % (G.safe_id(chat), exc))
                if not queued:
                    with self._backlog_lock:
                        rec["result"] = "queue_failed"
                        self._backlog_save(force=True)
                    G.log("补回没有排上队：%s" % G.safe_id(chat))
                    continue
                attempted += 1
                G.log("[backlog] stage=queued chat=%s count=%d age=%ds key=%s"
                      % (G.safe_id(chat), len(parts), int(age), key[-48:]))
                if attempted >= max_chats:
                    break
            return attempted
        finally:
            self._backlog_scanning = False

    def backlog_watch(self):
        import engine as G
        if not bool(getattr(G, "BACKLOG_REPLY_ENABLED", True)):
            G.log("补回：已关闭")
            return
        # 等 listener、UIA 和内核都稳定后再扫，避免和启动时的实时消息抢同一条。
        G.time.sleep(max(5, int(getattr(G, "BACKLOG_START_DELAY_SEC", 20) or 20)))
        while True:
            try:
                self.backlog_scan_once()
            except Exception as exc:
                G.log_throttled("backlog-scan-fail", "补回扫描失败：%r" % (exc,), ttl=600)
            G.time.sleep(max(30, int(getattr(G, "BACKLOG_SCAN_EVERY_SEC", 60) or 60)))
