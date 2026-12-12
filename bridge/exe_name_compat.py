# -*- coding: utf-8 -*-
"""映像名兼容补丁：兼容主程序名为 WeChat.exe 的微信 4.x 安装包。

背景
----
wechatauto-replica 1.2.10 的进程探测（tasklist / psutil）只认 ``Weixin.exe``，
但部分微信 4.1 安装包（本机 4.1.0.34，安装目录 E:\\WeChat）主程序映像名是
``WeChat.exe``。结果数据库密钥扫描找不到进程，报：

    未检测到 Weixin.exe，请先登录微信再运行

本补丁把进程名判据放宽为 ``Weixin.exe`` / ``WeChat.exe`` 同时识别，
不改 site-packages，启动时由 app.py 调用 :func:`install`，幂等。
"""

from __future__ import annotations

import logging
import subprocess
from typing import List

log = logging.getLogger("wechatauto.exe_name_compat")

_APPLIED = False
# 两个映像名都认；tasklist 映像名不区分大小写，这里按原样列。
_WECHAT_IMAGES = ("Weixin.exe", "WeChat.exe")


def _find_pids() -> List[int]:
    """枚举正在运行的微信主进程 PID（Weixin.exe / WeChat.exe 都认）。"""
    pids: List[int] = []
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for image in _WECHAT_IMAGES:
        try:
            r = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq %s" % image, "/FO", "CSV", "/NH"],
                capture_output=True, text=True, encoding="gbk", errors="replace",
                creationflags=creationflags,
            )
        except OSError:
            continue
        for line in (r.stdout or "").strip().splitlines():
            parts = line.strip('"').split('","')
            if len(parts) >= 2 and parts[1].isdigit():
                pids.append(int(parts[1]))
    # psutil 兜底：tasklist 被策略禁用或 PATH 异常时仍能找到进程。
    try:
        import psutil
        for proc in psutil.process_iter(["name"]):
            name = (proc.info.get("name") or "").lower()
            if name in ("weixin.exe", "wechat.exe"):
                pids.append(proc.pid)
    except Exception:
        pass
    return sorted(set(pids))


def install() -> bool:
    """打补丁（幂等）。wechatauto 没装时返回 False，不抛异常。"""
    global _APPLIED
    if _APPLIED:
        return True
    try:
        from wechatauto import db as _db
    except Exception as e:  # noqa: BLE001
        log.debug("exe_name_compat: 没有可用的 wechatauto，跳过：%r", e)
        return False

    # ① 数据库密钥扫描用的进程发现：三处调用（extract_keys / extract_master_key /
    #    _all_key_candidates）都走这个方法，换掉即可全部覆盖。
    _db.WeChatDB._find_weixin_pids = lambda self: _find_pids()

    # ② UIA 运行判据：原方法的 tasklist / psutil 只认 weixin.exe；
    #    窗口标题判据多数情况能兜底，这里再用放宽后的 PID 列表兜一层。
    try:
        from wechatauto import uia_driver as _ud
        _orig_is_running = _ud.WeChatUIA.is_running.__func__

        def _is_running(self):
            try:
                if _orig_is_running(self):
                    return True
            except Exception:
                pass
            return bool(_find_pids())

        _ud.WeChatUIA.is_running = _is_running
    except Exception as e:  # noqa: BLE001
        log.debug("exe_name_compat: UIA 运行判据补丁跳过：%r", e)

    _APPLIED = True
    log.warning("exe_name_compat: 已兼容 WeChat.exe / Weixin.exe 映像名（PIDs=%s）",
                _find_pids())
    return True
