import json, hashlib, pathlib, sys

flow_path = pathlib.Path(r"E:\AI\WhaleGirl\data\plugins\breeze-sing.flow.json")
flow = json.loads(flow_path.read_text(encoding="utf-8"))
js = flow["javascript"]
orig = js

# 1) add holdText after okText
anchor = "function okText(order, position) {"
idx = js.index(anchor)
# find end of okText function by matching braces from idx
start = js.index("{", idx)
depth = 0
for i in range(start, len(js)):
    if js[i] == "{":
        depth += 1
    elif js[i] == "}":
        depth -= 1
        if depth == 0:
            end = i + 1
            break
insert_at = end
hold = "\nfunction holdText(song) {\n  return `主人稍等，我去找《${song}》的原曲，切 35～40 秒再换声，大概 3～5 分钟，好了直接发你。`;\n}\n"
if "function holdText" not in js:
    js = js[:insert_at] + hold + js[insert_at:]

# 2) createCoverOrder options parameter
old_sig = "async function createCoverOrder(whale, message, settings, parsed) {"
new_sig = "async function createCoverOrder(whale, message, settings, parsed, options = {}) {"
assert js.count(old_sig) == 1, js.count(old_sig)
js = js.replace(old_sig, new_sig)

# 3) failure / success reply with silent support
old_block = """  if (!out || !out.ok) {
    await reply(whale, message, '这张单没接住，等会儿再试一次。');
    return true;
  }
  await reply(whale, message, okText(out.order, out.position));
  return true;
}"""
new_block = """  if (!out || !out.ok) {
    if (!options.silent) await reply(whale, message, '这张单没接住，等会儿再试一次。');
    return false;
  }
  if (options.silent) return out;
  await reply(whale, message, okText(out.order, out.position));
  return out;
}"""
assert old_block in js, "failure block not found"
js = js.replace(old_block, new_block)

# 4) handleSing no-target branch: always order, prep will fetch online if needed
old_branch = """  // 没有成品，但本地曲库有原曲：落单，让 timer 去渲染。
  if (!target && want && !anaphora) {
    const source = resolveSource({ song: want, source: '' }, settings);
    if (source) {
      await createCoverOrder(whale, message, settings, { song: want, artist: '' });
      return;
    }
    await reply(whale, message, '本地曲库没有《' + want + '》，先把音频放进 ' + songsDirs(settings)[0] + ' 再试；文件名用歌名。');
    return;
  }"""
new_branch = """  // 没有成品就落单；本地没有原曲时由 prep 去 B 站找源，找不到再提示补音频。
  if (!target && want && !anaphora) {
    const created = await createCoverOrder(whale, message, settings, { song: want, artist: '' }, { silent: true });
    if (!created) {
      await reply(whale, message, '这张单没接住，等会儿再试一次。');
      return;
    }
    await reply(whale, message, holdText(want));
    return;
  }"""
assert old_branch in js, "handleSing branch not found"
js = js.replace(old_branch, new_branch)

assert js != orig
flow["javascript"] = js
flow_path.write_text(json.dumps(flow, ensure_ascii=False, indent=2), encoding="utf-8")
new_hash = hashlib.sha256(json.dumps(flow, ensure_ascii=False).encode("utf-8")).hexdigest()

grant_path = pathlib.Path(r"E:\AI\WhaleGirl\data\plugins\breeze-sing.flow-grant.json")
grant = json.loads(grant_path.read_text(encoding="utf-8"))
grant["hash"] = new_hash
if "settings" in grant:
    grant["settings"]["maxSeconds"] = 38
grant_path.write_text(json.dumps(grant, ensure_ascii=False, indent=2), encoding="utf-8")
print("hash", new_hash)
print("maxSeconds", grant.get("settings", {}).get("maxSeconds"))


