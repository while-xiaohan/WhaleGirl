// 把 breeze-lyric 从「念副歌」改成「发歌卡片链接」；并给 breeze-sing 指好 cover CLI 路径
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const dir = 'E:\\AI\\WhaleGirl\\data\\plugins';

function load(name) { return JSON.parse(fs.readFileSync(path.join(dir, name), 'utf8')); }
function save(name, obj) { const s = JSON.stringify(obj); fs.writeFileSync(path.join(dir, name), s); return crypto.createHash('sha256').update(fs.readFileSync(path.join(dir, name))).digest('hex'); }
function grant(id, hash, enabled, settings) {
  const g = { hash, enabled, fullAccess: true, settings: settings || {} };
  fs.writeFileSync(path.join(dir, id + '.flow-grant.json'), JSON.stringify(g));
  fs.writeFileSync(path.join(dir, id + '.enabled'), '1');
}

// ---- breeze-lyric：改成发链接 ----
const lyric = load('breeze-lyric.flow.json');
let js = lyric.javascript;
const start = js.indexOf('async function deliver(');
const end = js.indexOf('module.exports');
if (start < 0 || end < 0) { console.error('找不到 deliver 段'); process.exit(1); }
const newDeliver = `async function deliver(whale, state, order) {
  const found = await searchSong(order.song, order.artist);
  const target = targetOf(order);
  if (!found) {
    await say(whale, order, '《' + order.song + '》没搜到，换个写法再试。');
    return;
  }
  const singer = Array.isArray(found.artists) && found.artists.length
    ? found.artists.map((a) => a && a.name).filter(Boolean).join('/') : (order.artist || '');
  const link = 'https://music.163.com/song?id=' + found.id;
  const head = '《' + order.song + '》' + (singer ? ' - ' + singer : '');
  // 微信里发纯文本链接就是可点的链接卡片样式，点一下直接在微信内置浏览器听
  await whale.sendText(target.id, head + '\\n听歌：' + link, { name: target.name, chatType: target.chatType });
}

`;
js = js.slice(0, start) + newDeliver + js.slice(end);
js = js.replace(/一会儿用语音给你念副歌/g, '一会儿把歌的链接发给你');
js = js.replace(/我就用语音给你念一段副歌/g, '我就把这首歌的链接发给你');
lyric.javascript = js;
const h1 = save('breeze-lyric.flow.json', lyric);
grant('breeze-lyric', h1, true, {});
console.log('breeze-lyric 已改成发链接, hash=' + h1);

// ---- breeze-sing：指定 cover CLI + 保持启用 ----
const sing = load('breeze-sing.flow.json');
const h2 = crypto.createHash('sha256').update(fs.readFileSync(path.join(dir, 'breeze-sing.flow.json'))).digest('hex');
let oldSettings = {};
try { oldSettings = JSON.parse(fs.readFileSync(path.join(dir, 'breeze-sing.flow-grant.json'), 'utf8')).settings || {}; } catch {}
const settings = Object.assign({}, oldSettings, {
  coverCli: 'E:\\AI\\whale-cover(翻唱)\\tools\\cover.mjs',
  engine: 'seedvc',
  maxSeconds: 54,
});
grant('breeze-sing', h2, true, settings);
console.log('breeze-sing 已指向 E:\\AI\\whale-cover, hash=' + h2);
