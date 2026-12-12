import pathlib, shutil, datetime
p = pathlib.Path(r"E:\AI\whale-cover(翻唱)\whale-plugin\breeze-prep.mjs")
stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
shutil.copy2(p, p.with_name(p.name + ".bak-acfun-" + stamp))
s = p.read_text(encoding="utf-8")

anchor = """function downloadSong(wanted, wantedArtist) {"""
addition = r'''function searchAcfun(query) {
  const url = 'https://www.acfun.cn/rest/pc-direct/search/video?keyword='
    + encodeURIComponent(query) + '&page=1&pageSize=10';
  const result = spawnSync('curl.exe', [
    '-sS', '--max-time', '20',
    '-H', 'Referer: https://www.acfun.cn/',
    '-H', 'User-Agent: Mozilla/5.0',
    '-H', 'Accept: application/json',
    url,
  ], { encoding: 'utf8', timeout: 25000, maxBuffer: 8 * 1024 * 1024 });
  if (result.status !== 0 || !result.stdout) return [];
  try {
    const data = JSON.parse(result.stdout);
    const rows = data && Array.isArray(data.videoList) ? data.videoList : [];
    return rows.map((row) => ({
      url: row && row.contentId ? 'https://www.acfun.cn/v/ac' + String(row.contentId) : '',
      title: plainTitle(row && row.title || ''),
      duration: parseDuration(row && row.playDuration),
    })).filter((row) => row.url && row.duration >= 45 && row.duration <= 1200);
  } catch (error) {
    log('acfun json failed: ' + String(error && error.message || error));
    return [];
  }
}

function chooseSourceRow(rows, wanted) {
  const want = norm(wanted);
  const exact = rows.filter((row) => norm(row.title).includes(want));
  const score = (row) => {
    const title = norm(row.title);
    const base = title === want ? 3 : (title.startsWith(want) ? 2 : 1);
    return base * 10000 - row.title.length;
  };
  return [...(exact.length ? exact : rows)].sort((a, b) => score(b) - score(a))[0] || null;
}

function downloadSong(wanted, wantedArtist) {'''
assert anchor in s
s = s.replace(anchor, addition)

old = """  const query = [wanted, artist].filter(Boolean).join(' ');
  const rows = searchBilibili(query);
  if (!rows.length && artist) {
    const fallbackRows = searchBilibili(wanted);
    if (fallbackRows.length) rows.push(...fallbackRows);
  }
  if (!rows.length) {
    log('bilibili no result for ' + query);
    return '';
  }
  const want = norm(wanted);
  const exact = rows.filter((row) => norm(row.title).includes(want));
  const score = (row) => {
    const title = norm(row.title);
    const base = title === want ? 3 : (title.startsWith(want) ? 2 : 1);
    return base * 10000 - row.title.length;
  };
  const pick = [...(exact.length ? exact : rows)].sort((a, b) => score(b) - score(a))[0];
"""
new = """  const query = [wanted, artist].filter(Boolean).join(' ');
  let rows = searchAcfun(query);
  if (!rows.length && artist) rows = searchAcfun(wanted);
  if (!rows.length) rows = searchBilibili(query);
  if (!rows.length && artist) rows = searchBilibili(wanted);
  const pick = chooseSourceRow(rows, wanted);
  if (!pick) {
    log('online no result for ' + query);
    return '';
  }
"""
assert old in s, "download selection block not found"
s = s.replace(old, new)

old = """  const template = path.join(SONGS, safe + '.%(ext)s');
  log('download from bilibili ' + pick.bvid + ' title=' + pick.title);"""
new = """  const template = path.join(SONGS, safe + '.%(ext)s');
  log('download from ' + pick.url + ' title=' + pick.title);"""
assert old in s
s = s.replace(old, new)

old = """    '--output', template,
    'https://www.bilibili.com/video/' + pick.bvid,
  ], { encoding: 'utf8', timeout: 180000, maxBuffer: 16 * 1024 * 1024 });"""
new = """    '--output', template,
    pick.url,
  ], { encoding: 'utf8', timeout: 180000, maxBuffer: 16 * 1024 * 1024 });"""
assert old in s
s = s.replace(old, new)

p.write_text(s, encoding="utf-8")
print("patched", p, "backup", p.with_name(p.name + ".bak-acfun-" + stamp))
