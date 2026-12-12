# -*- coding: utf-8 -*-
"""一次性自检：备份当前草稿 → 清空 → 后台发一条到「文件传输助手」→ 还原草稿。

只对固定的自助会话发一条自检文本，避免碰真实联系人。
"""
import sys
import time

sys.path.insert(0, r"E:\AI\WhaleGirl\bridge")
import bg_sender as b  # noqa: E402

hwnd = b.find_hwnd()
info = b.read_ui(hwnd)
draft = info.get("value")
edit = info.get("edit")
print("原始草稿:", repr(draft))

saved = draft if isinstance(draft, str) else None


def set_value(v):
    edit.GetValuePattern().SetValue(v)


if saved and not b._is_blank(saved):
    set_value("")
    time.sleep(0.4)
    print("清空后:", repr(b.read_ui(hwnd).get("value")))

try:
    ok, why = b.send("后台自检-4.1.15", chat="文件传输助手", log=print, char_mode="utf16")
    print("后台发送:", ok, why)
finally:
    time.sleep(0.5)
    print("发送后输入框:", repr(b.read_ui(hwnd).get("value")))
    if saved and not b._is_blank(saved):
        try:
            # 发送过程中会切会话、重建控件树，之前抓到的 edit 句柄已经过期，
            # 必须重新读一次，否则"还原草稿"是空操作，用户的草稿会被清掉。
            edit2 = b.read_ui(hwnd).get("edit")
            edit2.GetValuePattern().SetValue(saved)
            time.sleep(0.4)
            got = b.read_ui(hwnd).get("value")
            print("已还原草稿:", repr(got), "| 一致 =", bool(got == saved))
        except Exception as e:            # noqa: BLE001
            print("还原草稿失败:", repr(e))
