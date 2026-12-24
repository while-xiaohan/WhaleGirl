# 下一版本补丁说明

这些 patch 都用 **WhaleGirl 根目录** 作为工作目录，路径是 `bridge/...`、`src/...`，不是 `WhaleGirl/...`。

## 文件

- `鲸鲸-下一版本-补回功能.patch`
  只包含本次「启动/断线补回」功能：新文件 `bridge/backlog_mixin.py`、启动线程、水位去重、配置项、prompt 补回提示和说明文档。适合鲸鲸更新后只把这一项加回去。

- `鲸鲸-下一版本-自定义汇总.patch`
  当前工作区相对 git 基线的全部自定义改动，包含语音回复、窗口尺寸保护、电池晚安、补回、表情包只收可爱（可爱度 ≥4 分）等。适合整机迁移或重装后一次性恢复。
  这是「补回功能」的超集，二选一应用即可，不要两个都打。

- `鲸鲸-朋友圈聊天互动.patch`
  聊天里让鲸鲸去朋友圈点赞/评论（`给 yy. 点赞`），以及手动互动遇到任务占用时排队等待。
  新增 `src/core/momentsCommand.js`，改动 `src/pipeline/chat.js`、`src/services/moments.js`、`src/http/routes/moments.js`。
  与上面两个补丁互不重叠，可以单独应用。

## 应用

```powershell
cd E:\AI\WhaleGirl
git apply --check "patches\鲸鲸-下一版本-补回功能.patch"
git apply --3way "patches\鲸鲸-下一版本-补回功能.patch"
```

如果上游下一版改过同一段代码，`--3way` 会留下冲突标记，按冲突处保留「补回」逻辑即可。不要直接 `--force` 覆盖。

## 应用后

1. 重启桥接（启动器「微信 · 桥接」页 → 重启桥接）。
2. 等 20 秒以上，日志出现 `[backlog] stage=queued` 即生效。
3. `data/backlog-reply-state.json` 会记录每个会话的补回水位；删掉它等于允许下一轮重新判断，通常不需要动。
4. 想暂时关闭：在 `data/config.json` 的 `wechat.backlogReply.enabled` 设为 `false`，或把整段删掉（默认开启）。

## 注意

- 补回原来只补纯文本，现在未读里只要是文本 / 语音 / 图片 / 表情包都补（2026-12-24 改：语音先转文字、图片先看图、表情先识图描述，再和文本合并成一条）。卡片/链接/文件这类还没适配的类型仍只跳过它自己。
- 群聊默认不补；开启后也只补明确 @/叫到鲸鲸的消息。
- 补回是「补一次」，不是「一直重试」；发送失败不会每分钟反复轰炸。

## 朋友圈聊天互动补丁

```powershell
cd E:\AI\WhaleGirl
git apply --check "patches\鲸鲸-朋友圈聊天互动.patch"
git apply --3way "patches\鲸鲸-朋友圈聊天互动.patch"
```

- 应用后**重启内核**（启动器「内核」页 → 重启）才生效，这个功能在内核进程里。
- 升级后如果 `src/pipeline/chat.js` 的 `_handleOnce` 开头被改过，冲突只会落在
  「拍拍我」分支后面那一段；保住 `parseMomentsCommand` + `runMomentsCommand` 两处即可。
  `src/core/momentsCommand.js` 是新文件，永远不会冲突。
- 想改触发范围：只改 `src/core/momentsCommand.js`（认哪些说法）和
  `chat.js` 里的 `MOMENTS_COMMAND_QUEUE_MS` / `MOMENTS_COMMAND_TIMEOUT_MS`（等多久）。
- 只在**主人私聊**生效，群聊和别人说话都不会触发；名字对不上朋友圈快照时按普通聊天处理。
- 主人身份按 **wxid** 认（`persona.master.wxids`）。只填昵称时这个指令不会触发
  （昵称不算凭据，日志里会留 `[moments] 指令未执行 gate={...,"owner":false}`）。
- 已经赞过的动态不会再点一次：微信浮层在已赞动态上只有「取消」，重复点赞必然失败，
  所以先看快照里的 `likedByMe`，赞过就直接回「早赞过啦」。
- 桥接侧不用改：执行仍走 `bridge/moments_actions.py`，那一层已经在上游之外改好了
  （发布者名字解析、点赞免正文关键词、`data/moments-aliases.json` 别名表）。

## 朋友圈发表修复补丁（2026-12-16）

```powershell
cd E:\AI\WhaleGirl
git apply --check "patches\鲸鲸-朋友圈发表修复.patch"
git apply --3way "patches\鲸鲸-朋友圈发表修复.patch"
```

- 修的是什么：「立即发表一条」点下去没反应。原因是模型写草稿偶尔不按 JSON 输出
  （写成 `text: ... emotion: ...` 的普通文本，或回 `{"text":null}`），旧代码一次不合格
  就直接 `filtered`，不重试也不写原因。现在 `src/services/momentsPublisher.js` 会容错解析
  （标准 JSON / 代码块 / `text: ...` 懒人格式 / 中文心情），草稿不合格最多重试 3 次
  （把上一次哪里不合格反馈给模型），最终失败也会把原因写进 `publish-state.json` 的 `error`。
- 顺带：`bridge/moments_publish.py` 打开右键菜单时如果被别的窗口抢走焦点（`focus changed`），
  会把微信拉回前台、重开菜单，最多 3 轮，不再直接报 `ocr_transport_error`。
- `手机远程控制/server.js` + `public/app.js`：发表状态显示中文状态和失败原因（手机页面展示层，
  重启手机远程控制服务/启动器后才会刷新）。
- 应用后**重启内核** + **重启桥接** 才生效。

## 点歌翻唱插件修复（data/plugins/breeze-sing）

- `鲸鲸-点歌翻唱插件修复.md`
  记录两处改动：① 聊天触发词收窄为只认「翻唱 歌名」（原来裸「唱」会把「唱错了」当成点歌《错了》）；② 修复 `deliverReady` 里 `sent is not defined` 导致语音每 10 秒重发。
  插件在 `data/plugins/`（gitignore），升级不会覆盖它；如果重装/换机，照文档改 flow.json 并重算 flow-grant.json 的 hash 即可。

## 好友申请提醒/通过 + 群成员加好友（2026-12-24）

```powershell
cd E:\AI\WhaleGirl
git apply --check "patches\鲸鲸-好友申请与加好友.patch"
git apply --3way "patches\鲸鲸-好友申请与加好友.patch"
```

- 改了什么：新增 `bridge/friend_mixin.py`；`bridge/app.py` 挂 `FriendMixin` + 起 `friend-watch`
  线程；`bridge/receiver_mixin.py` 的 `flush_chat` 里先过 `friend_try_command(msg)`（命中就不发给
  鲸鲸服务端）。**全在桥接进程里，内核不用动**；应用后重启桥接才生效。
- 好友申请：每 20 秒读 `general.db:FMessageTable`（`type_=37`、`is_sender_=0`）的新申请 →
  记到 `data/friend-requests.json` → 给主人（`persona.master.wxids[0]`）私聊发消息问
  「要同意吗？回我『通过』」→ 主人回「通过」/「拒绝」（多个可带序号「通过 2」/名字）→
  通讯录 → 新的朋友 → 点中那条 → 点「通过验证/接受」→ 看条目变「已添加」复核。
- 加好友：主人私聊说「加好友 名字」→ 在群成员里按昵称/备注找人 →
  `wechatauto.group_friend.GroupAddFriendOps`（群成员资料卡 → 添加到通讯录，验证消息
  「我是<persona.name>」）。电脑版微信没有「搜微信号/手机号加好友」的入口（实测 4.2.0.13
  搜手机号/微信号只会开搜一搜），能加的只有同群成员；找不到会照实回主人。
- 只认主人私聊（wxid 绑定）；群聊/别人说这些话不触发。
- 状态文件 `data/friend-requests.json`（`seen` / `pending`）；删掉等于把旧申请当新申请重问一遍。
- 读库连接用完就关（`_friend_contacts` / `_friend_read_requests` 都 `finally: con.close()`）。不关会
  一直占着临时解密库（`%TEMP%\wechatauto_db\...`）的句柄；微信重启后主库一变要重建副本时
  `os.replace` 报 WinError 5（拒绝访问），轮询就悄悄失效了（2026-12-24 已修）。
- 排查：`bridge.log` 里搜「好友申请」「好友指令」「群成员加好友」。`[resend]` 那套没动。

## 朋友圈评论自动回复（2026-12-24）

```powershell
cd E:\AI\WhaleGirl
git apply --check "patches\鲸鲸-朋友圈评论自动回复.patch"
git apply --3way "patches\鲸鲸-朋友圈评论自动回复.patch"
```

- 改了什么：新增 `bridge/moment_comment_mixin.py`；`bridge/app.py` 挂 `MomentCommentMixin`；
  `bridge/friend_mixin.py` 的 `friend_watch` 每 20 秒同一拍多调一次 `moment_comment_poll_once()`
  （好友申请和朋友圈评论共用一条轮询线程）。内核加了 `POST /api/moments/reply-draft`（桥接 token），
  用模型写一句回复文案；`src/services/moments.js` 加 `draftCommentReply()`。**应用后重启内核 + 桥接才生效。**
- 检测：读 `sns.db` 的 `SnsMessage_tmp3`（别人给鲸鲸朋友圈的点赞/评论通知，
  `MomentDB.get_interactions`），只看评论（type=2）、跳过自己的和已删的、只认自己的动态
  （feed_id 是有符号 int64，转无符号就是 `SnsTimeLine` 的 `<id>`）。`local_id` 记在
  `data/moment-comments.json` 的 `seen`；**第一次运行（状态文件不存在/为空）把已有记录全部记已见，不追旧账**。
- 回复：新评论 → `POST /api/moments/reply-draft` 让模型按鲸鲸语气写一句 → 交 `bridge/moment_reply_bell.py`
  的 `reply_to_comment()`。**2026-12-25 改版**：不再用 `moments_actions.perform(..., 'reply', ...)`
  （4.2.0.13 上一直报「未能定位评论区控件」）。现在走：点「发现」→「朋友圈」→ 工具栏铃铛「消息」→
  弹层里匹配评论者那条 → 「详情」页滚到底 → 找评论者名字行（含「量为零」，OCR 常认成「量为零℃」）→
  点它正下方的评论正文行 → 回复框出现后 Ctrl+V 粘文案 → 点「发送」→ 回读数据库确认
  （`send_unverified` = 点了发送但库里没见到）。全程固定坐标 + 截图 OCR（子进程 2 倍放大），不依赖 UIA。
- 踩过的坑（改动处有注释，别再踩）：**千万别给微信主窗发 ESC**（会把主窗藏到托盘，之后点击全落空）；
  点铃铛前 / 点评论前 / Ctrl+V 前要先 `_ensure_foreground`（前台常被豆包等窗口抢走）；
  弹层开着时不要判前台（XPopover 是另一个顶层窗）；OCR 要放子进程（同进程 import 过 uiautomation 会卡死）；
  OCR 统一 2 倍放大，坐标除回 2。
- 排查：日志搜「朋友圈评论」；状态文件 `data/moment-comments.json`（seen / attempted）。
