# 鲸鲸 4.6.4 · 个性化功能补丁（2026-12-25）

基线：官方 whale_girl 4.6.4（Banan1cee/whale_girl main 快照）。
`鲸鲸-全部自定义功能-4.6.4.patch` = 4.2.1 以来全部个性化功能合并到 4.6.4 后的全量 diff（22 个文件）。

## 用

```powershell
cd E:\AI\WhaleGirl
git apply --check "patches\鲸鲸-全部自定义功能-4.6.4.patch"
git apply --3way  "patches\鲸鲸-全部自定义功能-4.6.4.patch"
```

## 包了什么

- 启动/断线补回（未读就补；语音/图片/表情也补）：bridge/backlog_mixin.py；app.py BacklogReplyMixin + backlog-watch；engine.py / runtime_config.py / config.example.json / config.js / configSchema.js
- 回复发送失败补发队列：bridge/resend_mixin.py；app.py ResendMixin + resend-watch
- 好友申请提醒/通过 + 群成员加好友：bridge/friend_mixin.py；app.py FriendMixin + friend-watch；receiver_mixin.py flush_chat 的 friend_try_command
- 朋友圈评论自动回复（铃铛→详情页→坐标OCR）：bridge/moment_comment_mixin.py、bridge/moment_reply_bell.py；app.py MomentCommentMixin；/api/moments/reply-draft；moments.draftCommentReply
- 朋友圈发表修复（草稿容错解析+重试3次；菜单被抢焦点重试）：src/services/momentsPublisher.js、bridge/moments_publish.py
- 朋友圈手动互动修复（点赞只需发布者昵称、发布者名字解析、别名表、忙时排队 actionWait）：bridge/moments_actions.py、src/services/moments.js、src/http/routes/moments.js
- 窗口/发送/语音（发完还原窗口状态、后台发送通道不被连坐等）：bridge/window_mixin.py、sender_mixin.py、receiver_mixin.py、runtime_config.py
- 天气查询兜底：src/adapters/search/weather.js
- 记忆同步事件化（启动/关闭/掉线 → whale-memory 仓库）：src/services/whaleMemorySync.js + server.js 钩子

## 4.6.4 官方已内置/已重写（旧自定义不再需要）

- 聊天点名朋友圈点赞/评论 → 4.6.4 内置宿主工具 moments_interact；旧的 src/core/momentsCommand.js 不再需要
- 朋友圈发表 OCR 的 BitmapDecoder 卡死 → 官方已改 winrt + 内存流（moments_ocr.py）
- 搜索旧「关键词猜意图+城市兜底」→ 官方路由器重写取代
- 语音发送重试/切麦 → 官方重写了语音链路（voice_worker 等）

## 运行时注意

- wechatauto 用仓库 vendor/wechatauto（1.3.0.10），覆盖到 runtime/python/Lib/site-packages/wechatauto（旧 1.3.0.2）
- 需要 winrt 3.2.1 分包：Windows.Storage.Streams / Devices.Enumeration / Media.Devices / Foundation / Foundation.Collections / Media.Playback
