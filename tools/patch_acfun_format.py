import pathlib
p = pathlib.Path(r"E:\AI\whale-cover(翻唱)\whale-plugin\breeze-prep.mjs")
s = p.read_text(encoding="utf-8")
old = """    '--format', 'bestaudio/best',
    '--output', template,
"""
new = """    '--format', pick.url.includes('acfun.cn') ? '0' : 'bestaudio/best',
    '--ffmpeg-location', FFMPEG_DIR || path.dirname(ffmpegPath()),
    '--output', template,
"""
assert old in s
p.write_text(s.replace(old, new), encoding="utf-8")
print("ok")
