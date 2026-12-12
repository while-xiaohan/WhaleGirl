import pathlib, shutil, datetime
p = pathlib.Path(r"E:\AI\whale-cover(翻唱)\whale-plugin\breeze-prep.mjs")
stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
shutil.copy2(p, p.with_name(p.name + ".bak-cut-" + stamp))
s = p.read_text(encoding="utf-8")

old_cut = """function cutChorus(source, output) {
  // 从 30% 处切 SECONDS 秒，避开歌曲开头的铺垫段
  const ffmpeg = ffmpegPath();
  const result = spawnSync(ffmpeg, [
    '-y', '-i', source,
    '-ss', '30%',
    '-t', String(SECONDS),
    '-ac', '1', '-ar', '44100',
    output,
  ], { encoding: 'utf8' });
  return result.status === 0 && fs.existsSync(output);
}
"""
new_cut = """function ffprobePath() {
  const candidates = [
    FFMPEG_DIR ? path.join(FFMPEG_DIR, 'ffprobe.exe') : '',
    path.join(path.dirname(DATA), 'tools', 'ffmpeg', 'ffprobe.exe'),
  ].filter(Boolean);
  for (const file of candidates) { try { if (fs.existsSync(file)) return file; } catch { /* ignore */ } }
  return 'ffprobe';
}

function sourceDuration(source) {
  const probe = spawnSync(ffprobePath(), [
    '-v', 'error', '-show_entries', 'format=duration',
    '-of', 'default=nw=1:nk=1', source,
  ], { encoding: 'utf8', timeout: 30000 });
  const seconds = Number(String(probe.stdout || '').trim());
  return Number.isFinite(seconds) && seconds > 0 ? seconds : 0;
}

function cutChorus(source, output) {
  // 从 30% 处切 SECONDS 秒，避开歌曲开头的铺垫段。
  // 旧版写 -ss 30%（ffmpeg 不认百分比），导致原曲一直没切成 wav，render 直接失败。
  const ffmpeg = ffmpegPath();
  const duration = sourceDuration(source);
  const start = duration > 0 ? Math.max(0, Math.floor(duration * 0.3)) : 0;
  const result = spawnSync(ffmpeg, [
    '-y', '-i', source,
    '-ss', String(start),
    '-t', String(SECONDS),
    '-ac', '1', '-ar', '44100',
    output,
  ], { encoding: 'utf8', timeout: 120000 });
  return result.status === 0 && fs.existsSync(output);
}
"""
assert old_cut in s
s = s.replace(old_cut, new_cut)

old_render = """  log('render with ' + target);
  const result = spawnSync(process.execPath, [CLI, 'render', id, '--engine', 'seedvc', '--source', target, '--json'], {
    encoding: 'utf8',
    maxBuffer: 64 * 1024 * 1024,
  });
  log('render exit=' + result.status + ' out=' + String(result.stdout || '').slice(0, 200));
  if (result.status === 0) writeStatus('done', { source: target });
  else writeStatus('error', { error: '渲染失败' });
"""
new_render = """  log('render with ' + target);
  const result = spawnSync(process.execPath, [CLI, 'render', id, '--engine', 'seedvc', '--source', target, '--json'], {
    encoding: 'utf8',
    timeout: 20 * 60 * 1000,
    maxBuffer: 64 * 1024 * 1024,
  });
  log('render exit=' + result.status + ' out=' + String(result.stdout || '').slice(0, 200));
  let renderOk = false;
  try {
    const parsed = JSON.parse(String(result.stdout || '').trim());
    renderOk = Boolean(parsed && parsed.ok);
  } catch { /* 没有 JSON 就按失败处理 */ }
  if (result.status === 0 && renderOk) writeStatus('done', { source: target });
  else writeStatus('error', { error: '渲染失败' });
"""
assert old_render in s
s = s.replace(old_render, new_render)

p.write_text(s, encoding="utf-8")
print("patched", p, "backup", p.with_name(p.name + ".bak-cut-" + stamp))
