# -*- coding: utf-8 -*-
"""迁移后统一改路径：
- E:\\AI\\WhaleGirl\\WhaleGirl 下的文件里：E:\\AI\\WhaleGirl -> E:\\AI\\WhaleGirl，E:\\AI\\WhaleGirl -> E:\\AI\\WhaleGirl\\WhaleGirl
- E:\\AI\\WhaleGirl 下其它应用（DeepSeek / dsh-fish-house / Lively ...）里：E:\\AI\\WhaleGirl -> E:\\AI\\WhaleGirl
同时兼容 JSON 里的双反斜杠写法（E:\\\\AI）。
"""
import os
import sys

EXTS = {".json", ".js", ".cjs", ".mjs", ".py", ".md", ".ps1", ".bat", ".cmd",
        ".txt", ".ini", ".cfg", ".yaml", ".yml", ".html", ".css", ".toml",
        ".env", ".flow", ".json5", ".conf", ".xml", ".ts", ".jsx", ".vue"}

WHALE = r"E:\AI\WhaleGirl\WhaleGirl"
ROOT = r"E:\AI\WhaleGirl"


def rewrite(path, pairs):
    try:
        raw = open(path, "rb").read()
        if b"\x00" in raw[:2000]:
            return False
        text = raw.decode("utf-8")
    except Exception:
        try:
            text = raw.decode("utf-8-sig")
        except Exception:
            return False
    new = text
    for old, rep in pairs:
        new = new.replace(old, rep)
    if new == text:
        return False
    try:
        open(path, "wb").write(new.encode("utf-8"))
    except Exception as exc:
        print("写回失败", path, exc)
        return False
    return True


def walk(base, pairs, skip_prefixes=()):
    changed = 0
    for dirpath, dirnames, filenames in os.walk(base):
        low = dirpath.lower()
        if any(s in low for s in skip_prefixes):
            dirnames[:] = []
            continue
        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if ext not in EXTS:
                continue
            p = os.path.join(dirpath, name)
            if rewrite(p, pairs):
                changed += 1
                print("改", p)
    return changed


def main():
    c1 = walk(WHALE,
              [(r"E:\\AI\\WhaleGirl", r"E:\\AI\\WhaleGirl"), (r"E:\AI\WhaleGirl", r"E:\AI\WhaleGirl"),
               (r"E:\\AI\\WhaleGirl", r"E:\\AI\\WhaleGirl\\WhaleGirl"), (r"E:\AI\WhaleGirl", r"E:\AI\WhaleGirl\WhaleGirl")],
              skip_prefixes=(os.path.join(WHALE, "whale-cover").lower(),))
    c2 = 0
    for sub in ("DeepSeek", "dsh-fish-house", "Lively Wallpaper(网页桌面)", "大肥鱼的图库",
                "给大肥鱼的一封信"):
        p = os.path.join(ROOT, sub)
        if os.path.isdir(p):
            c2 += walk(p, [(r"E:\\AI\\WhaleGirl", r"E:\\AI\\WhaleGirl"), (r"E:\AI\WhaleGirl", r"E:\AI\WhaleGirl")])
    print("完成：WhaleGirl 改 %d 个文件，应用改 %d 个文件" % (c1, c2))


if __name__ == "__main__":
    sys.exit(main())
