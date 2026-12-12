# -*- coding: utf-8 -*-
"""手动拉起微信桥接（runtime\python 带隔离 _pth，不能直接 -m bridge）。"""
import os
import sys
import runpy

HOME = os.environ.get("WHALE_GIRL_HOME") or r"E:\AI\WhaleGirl"
sys.path.insert(0, HOME)
os.chdir(HOME)
sys.argv = ["bridge"] + sys.argv[1:]
runpy.run_module("bridge", run_name="__main__")
