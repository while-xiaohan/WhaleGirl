import pathlib, shutil, datetime

p = pathlib.Path(r"E:\AI\whale-cover(翻唱)\whale-plugin\breeze-prep.mjs")
stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
shutil.copy2(p, p.with_name(p.name + ".bak-online-" + stamp))
text = p.read_text(encoding="utf-8")

old_header = """ * 本地重写版：只在 data/songs 里按歌名找文件，切一段副歌，然后调 cover render。
 * 找不到就写 prep-status 的 error，让插件在群里把原因说清楚。
"""
new_header = """ * 先在 data/songs 里按歌名找文件；本地没有就去 B 站搜同歌名视频，
 * 用 yt-dlp 只抓音频，切一段 35～40 秒副歌，然后调 cover render。
 * 在线源也找不到时，才写 prep-status 的 error，让插件在群里提示补音频。
"""
assert old_header in text
text = text.replace(old_header, new_header)

# add functions after ffmpegPath() closing
anchor = """  for (const file of candidates) { try { if (fs.existsSync(file)) return file; } catch { /* ignore */ } }
  return 'ffmpeg';
}
"""
assert anchor in text
addition = anchor + r'''
const YTDLP_CANDIDATES = [
  process.env.BREEZE_YTDLP || '',
  'E:\\Python\\Scripts\\yt-dlp.exe',
  path.join(DATA, 'tools', 'yt-dlp.exe'),
  'yt-dlp',
].filter(Boolean);

function ytdlpPath() {
  for (const candidate of YTDLP_CANDIDATES) {
    if (candidate === 'yt-dlp') return candidate;
    try { if (fs.existsSync(candidate)) return candidate; } catch { /* ignore */ }
  }
  return '';
}

function parseDuration(value) {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  const parts = String(value || '').split(':').map(Number);
  if (parts.some((n) => !Number.isFinite(n))) return 0;
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  return parts[0] || 0;
}

function plainTitle(value) {
  return String(value || '').replace(/<[^>]+>/g, '').replace(/&quot;/g, '"').replace(/&amp;/g, '&').trim();
}

function searchBilibili(query) {
  const url = 'https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword='
    + encodeURIComponent(query) + '&page=1';
  const result = spawnSync('curl.exe', [
    '-sS', '--max-time', '20',
    '-H', 'Referer: https://www.bilibili.com/',
    '-H', 'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    url,
  ], { encoding: 'utf8', timeout: 25000, maxBuffer: 8 * 1024 * 1024 });
  if (result.status !== 0 || !result.stdout) {
    log('bilibili search failed: ' + String(result.stderr || result.error || '').slice(0, 120));
    return [];
  }
  try {
    const data = JSON.parse(result.stdout);
    const rows = data && data.data && Array.isArray(data.data.result) ? data.data.result : [];
    return rows.map((row) => ({
      bvid: String(row && row.bvid || ''),
      title: plainTitle(row && row.title || ''),
      duration: parseDuration(row && row.duration),
    })).filter((row) => row.bvid && row.duration >= 45 && row.duration <= 1200);
  } catch (error) {
    log('bilibili json failed: ' + String(error && error.message || error));
    return [];
  }
}

function downloadSong(wanted, wantedArtist) {
  try { fs.mkdirSync(SONGS, { recursive: true }); } catch { /* ignore */ }
  const query = [wanted, wantedArtist].filter(Boolean).join(' ');
  const rows = searchBilibili(query);
  if (!rows.length) {
    log('bilibili no result for ' + query);
    return '';
  }
  const want = norm(wanted);
  const exact = rows.filter((row) => norm(row.title).includes(want));
  const pick = (exact.length ? exact : rows)[0];
  const ytdlp = ytdlpPath();
  if (!ytdlp) {
    log('yt-dlp not found');
    return '';
  }
  const safe = String(wanted || 'song').replace(/[\\/:*?"<>|\r\n]/g, '_').replace(/^\.+/, '').slice(0, 80) || 'song';
  const template = path.join(SONGS, safe + '.%(ext)s');
  log('download from bilibili ' + pick.bvid + ' title=' + pick.title);
  const result = spawnSync(ytdlp, [
    '--no-playlist', '--no-warnings', '--no-progress',
    '--format', 'bestaudio/best',
    '--output', template,
    'https://www.bilibili.com/video/' + pick.bvid,
  ], { encoding: 'utf8', timeout: 180000, maxBuffer: 16 * 1024 * 1024 });
  if (result.status !== 0) {
    log('yt-dlp failed: ' + String(result.stderr || result.error || '').slice(0, 160));
    return '';
  }
  for (const ext of SONG_EXTS) {
    const file = path.join(SONGS, safe + ext);
    try { if (fs.existsSync(file) && fs.statSync(file).size > 100000) return file; } catch { /* ignore */ }
  }
  log('yt-dlp output missing');
  return '';
}

function fetchSong(wanted, wantedArtist) {
  const local = findSong(wanted);
  if (local) return local;
  writeStatus('running', { stage: '下载原曲' });
  log('local miss, try online: ' + wanted);
  return downloadSong(wanted, wantedArtist);
}
'''
text = text.replace(anchor, addition)

old_block = """  const found = findSong(song);
  if (!found) {
    const tip = '没找到原曲，先把《' + song + '》的音频放进 ' + SONGS + '（文件名用歌名），再点一次';
    writeStatus('error', { error: tip });
    log(tip);
    return;
  }
"""
new_block = """  const found = fetchSong(song, artist);
  if (!found) {
    const tip = '本地和在线都没找到《' + song + '》的原曲，先把音频放进 ' + SONGS + '（文件名用歌名）再点一次';
    writeStatus('error', { error: tip });
    log(tip);
    return;
  }
"""
assert old_block in text
text = text.replace(old_block, new_block)

p.write_text(text, encoding="utf-8")
print("patched", p, "backup", p.with_name(p.name + ".bak-online-" + stamp))
