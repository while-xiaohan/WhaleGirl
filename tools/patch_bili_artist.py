import pathlib
p = pathlib.Path(r"E:\AI\whale-cover(翻唱)\whale-plugin\breeze-prep.mjs")
s = p.read_text(encoding="utf-8")

old = """    '-H', 'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    url,"""
new = """    '-H', 'User-Agent: Mozilla/5.0',
    '-H', 'Accept: application/json',
    url,"""
assert old in s
s = s.replace(old, new)

old = """function downloadSong(wanted, wantedArtist) {
  try { fs.mkdirSync(SONGS, { recursive: true }); } catch { /* ignore */ }
  const query = [wanted, wantedArtist].filter(Boolean).join(' ');
  const rows = searchBilibili(query);"""
new = """function guessArtist(wanted) {
  const url = 'https://music.163.com/api/search/get/web?s=' + encodeURIComponent(wanted) + '&type=1&limit=5';
  const result = spawnSync('curl.exe', [
    '-sS', '--max-time', '15',
    '-H', 'Referer: https://music.163.com/',
    '-H', 'User-Agent: Mozilla/5.0',
    url,
  ], { encoding: 'utf8', timeout: 20000, maxBuffer: 8 * 1024 * 1024 });
  if (result.status !== 0 || !result.stdout) return '';
  try {
    const data = JSON.parse(result.stdout);
    const rows = data && data.result && Array.isArray(data.result.songs) ? data.result.songs : [];
    const want = norm(wanted);
    const match = rows.find((row) => norm(row.name) === want) || rows.find((row) => norm(row.name).includes(want));
    const artist = match && Array.isArray(match.artists) ? match.artists.find((a) => a && a.name) : null;
    return artist ? String(artist.name).trim() : '';
  } catch { return ''; }
}

function downloadSong(wanted, wantedArtist) {
  try { fs.mkdirSync(SONGS, { recursive: true }); } catch { /* ignore */ }
  let artist = String(wantedArtist || '').trim();
  if (!artist) artist = guessArtist(wanted);
  const query = [wanted, artist].filter(Boolean).join(' ');
  const rows = searchBilibili(query);
  if (!rows.length && artist) {
    const fallbackRows = searchBilibili(wanted);
    if (fallbackRows.length) rows.push(...fallbackRows);
  }"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("ok")
