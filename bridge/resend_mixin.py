# -*- coding: utf-8 -*-
"""发送失败的回复补发队列：只有真的发出去才算完。

2026-12-12 的故障链：用户在前台连续打字 → Windows 前台锁定 →
后台通道报 foreground_required、UIA 判「发不出去」、键盘通道「抢不到前台」
→ 整条回复判失败。而 backlog 补回只按「有没有实时回复过」判断，
这条消息早已被写成 live，于是永远不会有人再发它，回复就这么丢了。

这里补的是「已经生成好、但没送进微信输入框」的回复：
- 只收「确定没进过输入框」的失败（uncertain / 可能已发 一律不收，宁可丢也不重发）；
- 落盘 data/resend-queue.json，桥接重启后继续重试；
- 最多 3 次，退避 90s / 5min / 10min（第 2 次刻意跨过「连续失败停 5 分钟」）；
- 超过 15 分钟作废——重发一条十几分钟前的回复只会更尴尬，也容易和新对话错位；
- 每轮只发一条，失败堆积时不刷屏。
"""
import hashlib
import json
import os
import threading
import time


class ResendMixin:
    """没送出去的回复，排队等下一次机会。"""

    def _resend_path(self):
        root = getattr(self, "ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(root, "data", "resend-queue.json")

    def _resend_lock_obj(self):
        lock = getattr(self, "_resend_lock", None)
        if lock is None:
            lock = threading.RLock()
            self._resend_lock = lock
        return lock

    def _resend_load(self):
        path = self._resend_path()
        try:
            with open(path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
        except Exception:
            return []
        items = loaded.get("items") if isinstance(loaded, dict) else loaded
        return [it for it in (items or []) if isinstance(it, dict)]

    def _resend_save(self, items):
        path = self._resend_path()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"version": 1, "updatedAt": time.time(), "items": items},
                          fh, ensure_ascii=False, indent=0)
            os.replace(tmp, path)
        except Exception:
            # 队列写不进去不能影响聊天本身。
            pass

    @staticmethod
    def _resend_key(chat, text):
        raw = ("%s\x00%s" % (chat or "", text or "")).encode("utf-8")
        return hashlib.sha1(raw).hexdigest()[:16]

    def resend_enqueue(self, chat_username, chat_display_name, text, reason=""):
        """把一条「确定没发出去」的回复排进补发队列。"""
        try:
            import engine as G
        except Exception:
            return False
        try:
            if not bool(getattr(G, "RESEND_ENABLED", True)):
                return False
            text = str(text or "").strip()
            if not text:
                return False
            key = self._resend_key(chat_username, text)
            now = time.time()
            delay = float(getattr(G, "RESEND_FIRST_DELAY_SEC", 90) or 90)
            limit = max(1, int(getattr(G, "RESEND_QUEUE_LIMIT", 20) or 20))
            with self._resend_lock_obj():
                items = self._resend_load()
                for it in items:
                    if it.get("key") == key and it.get("state") == "pending":
                        return False
                items.append({
                    "key": key,
                    "chat": str(chat_username or ""),
                    "name": str(chat_display_name or ""),
                    "text": text,
                    "chars": len(text),
                    "ts": now,
                    "attempts": 0,
                    "nextAt": now + delay,
                    "reason": str(reason or ""),
                    "state": "pending",
                })
                pending = [it for it in items if it.get("state") == "pending"]
                if len(pending) > limit:
                    pending.sort(key=lambda x: float(x.get("ts") or 0))
                    drop = set(id(x) for x in pending[:len(pending) - limit])
                    items = [it for it in items if id(it) not in drop]
                self._resend_save(items)
            G.log("[resend] stage=enqueue chat=%s chars=%d reason=%s"
                  % (G.safe_id(chat_username), len(text), reason or "-"))
            return True
        except Exception as exc:
            try:
                G.log("[resend] 入队失败：%r" % (exc,))
            except Exception:
                pass
            return False

    def resend_pending_count(self):
        try:
            return len([it for it in self._resend_load() if it.get("state") == "pending"])
        except Exception:
            return 0

    def _resend_tick(self):
        import engine as G
        items = self._resend_load()
        if not items:
            return
        now = time.time()
        max_age = float(getattr(G, "RESEND_MAX_AGE_SEC", 1800) or 1800)
        max_attempts = max(1, int(getattr(G, "RESEND_MAX_ATTEMPTS", 3) or 3))
        backoff = tuple(getattr(G, "RESEND_BACKOFF_SEC", (90, 360, 900)) or (90, 360, 900))
        alive, dirty = [], False
        for it in items:
            if it.get("state") != "pending":
                dirty = True
                continue
            age = now - float(it.get("ts") or 0)
            if age > max_age:
                G.log("[resend] stage=expire chat=%s age=%dmin" % (G.safe_id(it.get("chat")), int(age / 60)))
                dirty = True
                continue
            if int(it.get("attempts") or 0) >= max_attempts:
                G.log("[resend] stage=drop chat=%s attempts=%d" % (G.safe_id(it.get("chat")), int(it.get("attempts") or 0)))
                dirty = True
                continue
            alive.append(it)
        if dirty or len(alive) != len(items):
            with self._resend_lock_obj():
                self._resend_save(alive)
        ready = []
        for it in alive:
            if float(it.get("nextAt") or 0) > now:
                continue
            # 会话还在「连续失败停 5 分钟」里就别硬撞，等暂停过去再发；
            # 补发本身也不计入 fail_streak，免得重试自己把自己停掉。
            try:
                if self.chat_paused(str(it.get("chat") or "")):
                    continue
            except Exception:
                pass
            ready.append(it)
        if not ready:
            return
        item = min(ready, key=lambda x: float(x.get("nextAt") or 0))
        attempt = int(item.get("attempts") or 0) + 1
        chat = str(item.get("chat") or "")
        name = str(item.get("name") or "") or chat
        text = str(item.get("text") or "")
        G.log("[resend] stage=retry chat=%s attempt=%d/%d chars=%d"
              % (G.safe_id(chat or name), attempt, max_attempts, len(text)))
        ok = False
        try:
            self.fail_streak.pop(chat, None)
        except Exception:
            pass
        try:
            ok = bool(self.send_text(text, name, chat))
        except Exception as exc:
            G.log("[resend] stage=retry_error chat=%s err=%r" % (G.safe_id(chat or name), exc))
            ok = False
        try:
            self.fail_streak.pop(chat, None)
        except Exception:
            pass
        with self._resend_lock_obj():
            latest = self._resend_load()
            if ok:
                latest = [it for it in latest if it.get("key") != item.get("key")]
                self._resend_save(latest)
                G.log("[resend] stage=success chat=%s attempt=%d chars=%d"
                      % (G.safe_id(chat or name), attempt, len(text)))
                return
            for it in latest:
                if it.get("key") != item.get("key"):
                    continue
                it["attempts"] = attempt
                wait = backoff[min(attempt - 1, len(backoff) - 1)]
                it["nextAt"] = time.time() + float(wait)
            self._resend_save(latest)
        G.log("[resend] stage=still_failed chat=%s attempt=%d next=%ss"
              % (G.safe_id(chat or name), attempt, backoff[min(attempt - 1, len(backoff) - 1)]))

    def resend_watch(self):
        import engine as G
        if not bool(getattr(G, "RESEND_ENABLED", True)):
            G.log("[resend] 已关闭")
            return
        # 等 listener、UIA 和内核都稳定后再开工，避免和启动补回抢同一条。
        G.time.sleep(max(5, int(getattr(G, "RESEND_START_DELAY_SEC", 25) or 25)))
        pending = self.resend_pending_count()
        if pending:
            G.log("[resend] 启动时发现 %d 条没送出去的回复，继续重试" % pending)
        while True:
            try:
                self._resend_tick()
            except Exception as exc:
                G.log_throttled("resend-tick-fail", "[resend] 队列异常：%r" % (exc,), ttl=300)
            G.time.sleep(max(10, int(getattr(G, "RESEND_SCAN_EVERY_SEC", 15) or 15)))
