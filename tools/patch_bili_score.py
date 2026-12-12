import pathlib
p = pathlib.Path(r"E:\AI\whale-cover(翻唱)\whale-plugin\breeze-prep.mjs")
s = p.read_text(encoding="utf-8")
old = """  const exact = rows.filter((row) => norm(row.title).includes(want));
  const pick = (exact.length ? exact : rows)[0];"""
new = """  const exact = rows.filter((row) => norm(row.title).includes(want));
  const score = (row) => {
    const title = norm(row.title);
    const base = title === want ? 3 : (title.startsWith(want) ? 2 : 1);
    return base * 10000 - row.title.length;
  };
  const pick = [...(exact.length ? exact : rows)].sort((a, b) => score(b) - score(a))[0];"""
assert old in s
p.write_text(s.replace(old, new), encoding="utf-8")
print("ok")
