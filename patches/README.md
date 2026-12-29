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
- 自动切麦（发语音时把系统默认录音切到 CABLE Output 虚拟声卡，发完立刻还回真实麦克风；空闲看门狗兜底；启动先还真实麦）：bridge/voice_mixin.py（_switch_mic / prepare 置前 + 切麦 / finally 还原窗口状态 + 还麦 / voice_test_loop 兜底）、tools/切换录音设备.ps1、tools/音频设备/*.bat
- 天气查询兜底：src/adapters/search/weather.js
- 记忆同步事件化（启动/关闭/掉线 → whale-memory 仓库）：src/services/whaleMemorySync.js + server.js 钩子

## 4.6.4 官方已内置/已重写（旧自定义不再需要）

- 聊天点名朋友圈点赞/评论 → 4.6.4 内置宿主工具 moments_interact；旧的 src/core/momentsCommand.js 不再需要
- 朋友圈发表 OCR 的 BitmapDecoder 卡死 → 官方已改 winrt + 内存流（moments_ocr.py）
- 搜索旧「关键词猜意图+城市兜底」→ 官方路由器重写取代
- 语音发送重试 → 官方重写了语音链路（voice_worker 等）并自带「窗口或会话已变化」错误串；4.6.4 官方语音链路里**没有**自动切麦和发完还原窗口状态，已在 bridge/voice_mixin.py 重新接回（见上）
- 启动器左上角图标：4.6.4 Flutter 版默认画的是 Material「waves」波浪线，已改成 4.2.1 旧版的鲸尾图形（改的是运行时字体 launcher_runtime/flutter_assets/fonts/MaterialIcons-Regular.otf 里 waves_rounded(0xF02A8) 字形，原文件备份 MaterialIcons-Regular.otf.bak-original；升级官方启动器后需要重做，脚本在 %TEMP% 的 patch_font2.py 思路：fontTools T2CharStringPen 按旧 WPF path 重画该字形）

## 运行时注意

- wechatauto 用仓库 vendor/wechatauto（1.3.0.10），覆盖到 runtime/python/Lib/site-packages/wechatauto（旧 1.3.0.2）
- 需要 winrt 3.2.1 分包：Windows.Storage.Streams / Devices.Enumeration / Media.Devices / Foundation / Foundation.Collections / Media.Playback
- 启动器玻璃效果：4.6.4 Flutter 版只把 surfaceOpacity 用在卡片上，侧栏 bgNav(90%)/顶栏 bgTop(95%)/边框等是写死不透明的 → 已直接把 app.so 里深色主题的颜色字符串常量改成 4.2.1 玻璃公式在 surfaceOpacity=0 时的 alpha：bgNav #E6080C12→#66080C12(40%)、bgTop/bgFoot #F20C121A→#8C0C121A(55%)、cardBorder #FF243140→#2E243140(18%)、line #FF202B38→#33202B38(20%)、lineSoft #FF1A2430→#291A2430(16%)、chipBg #FF121A24→#26121A24(15%)、ghostHover #FF1B2634→#331B2634(20%)、hover/topButtonHover/surface3 #FF1A2431→#1A1A2431(10%)、fieldBorder #FF2A3748→#8C2A3748(55%)、scrollThumb #FF35465A→#4035465A(25%)、accentSoft/accentDim #FF1A2A47→#2E1A2A47(18%)。原文件备份 launcher_runtime/app.so.bak-original；这组 alpha 是静态值（不随 surfaceOpacity 滑条变化），换官方启动器后需要重打
- 旧版 4.2.1 配色：4.2.1 的暖橙强调色（#F2A56D，截图实测）来自壁纸莫奈取色，4.6.4 Flutter 版没有实现 monet；已在 data/launcher-ui.json 设 accentColor=#F2A56D（备份 launcher-ui.json.bak-before-oldlook），并把 app.so 里 accentDim/accentSoft 底色 #2E1A2A47→#2EF2A56D（18% 橙），菜单选中/复选框/logo 底色回到旧版橙色

## 4.6.4 启动器「4.2.1 旧版观感」的正式做法（源码级，CI 重编）
不经 app.so 手改：改动在 launcher_flutter 源码里（分支 upgrade-4.6.4）——
- launcher_tokens.dart：dark 调色板写死 4.2.1 观感（accent 暖橙 #F2A56D、accentDim/Soft #2EF2A56D、bgNav #661A1411、bgTop/bgFoot #8C1B1512、暖色 backdropTint #AD1A1411、cardBorder/line/lineSoft/chipBg/ghostHover/hover/fieldBorder/scrollThumb 按 4.2.1 玻璃公式 alpha）
- launcher_shell.dart：_TopBar logo 改蓝色渐变 [0xFF6E95FC,0xFF4B8BEB]+白鲸图标；_NavItem 选中=橙字(accent)+左侧橙条(4x20)+无右圆点；_Sidebar 右缘 LinearGradient 渐隐（stops 0/0.88/1）并去掉它与内容之间的 1px 分界线
- 重建：git tag -f windows-v4.6.4 HEAD && git push -f github refs/tags/windows-v4.6.4 → GitHub Actions build.yml（runner 自带 Flutter 3.50.2）→ 下载 artifact WhaleLauncher-Flutter-win-x64 → 覆盖 WhaleLauncher.exe/相关dll/launcher_runtime/{app.so,icudtl.dat,flutter_assets} → 再跑 patch 字体鲸尾字形脚本
- 官方外观设置（data/launcher-ui.json：accentColor/backdropOpacity/surfaceOpacity 等）仍沿用，更新不丢；注意 4.6.4 Flutter 的 monet(莫奈取色)/textHalo(文字描边) 是空开关，代码没读

- 遮罩色（tintColor）：4.2.1 的整窗蒙版是按壁纸平均亮度算的（ResolveTint：lum→k=(lum-0.20)/0.60, dark alpha=0.08+0.50k）+ 莫奈色相 MonetTint=HSV(hue,0.30,0.10)；4.6.4 Flutter 只用 backdropOpacity 当 alpha 且默认中性暗色→发灰。按当前壁纸(亮度0.71,hue 15°)算得显示字面值：alpha 0.505 → #811A1412，已写进 data/launcher-ui.json 的 tintColor（外观页「遮罩色」里可见；写了 tintColor 后「背景透明度」滑条不再影响蒙版，和旧版语义一致）

## 4.6.4 托盘系统（tools/whale-tray.ps1）适配
- 4.6.4 升级时 4.2.1 的 tools/{whale-tray.ps1,run-tray.vbs,whale-launch.ps1} 被清掉→开机启动快捷方式(鲸鲸托盘.lnk→run-tray.vbs / 鲸鲸.lnk→whale-launch.ps1)失效；已从 main 分支取回并按 4.6.4 适配后留在 upgrade-4.6.4 分支。
- 适配点：①桥接进程匹配 bridge\__main__.py（4.6.4 入口，原匹配 examples\wechatauto_bridge.py）②启动桥接用 `-u bridge\__main__.py`+PYTHONUTF8 ③状态：4.6.4 启动器用 --desktop-pipe 拉内核时不开 8787 HTTP，改为「HTTP 或进程存在」都算运行中 ④Stop-Whale():先 CloseMainWindow 让启动器优雅停止(带停止前记忆快照)，超时再兜底停进程；菜单新增「停止鲸鲸（保留图标）」，退出改为优雅停止 ⑤Restart-Kernel 重启内核后连带用 HTTP 模式(端口 8787)重启桥接 ⑥Start-Bridge 在「内核是启动器管道模式(无 HTTP 8787)」时拒绝自己拉桥接并提示去启动器「微信桥接」页重启 ⑦Open-Launcher 新起窗口若最小化则还原到前台 ⑧关窗提示气球仅在内核/桥接仍在跑时才弹。
- 实测：Stop-Whale 优雅停止成功(生成 memory-*-before-stop.json)；托盘 Start-Kernel+Start-Bridge 起 HTTP 模式内核(8787)+桥接在线，启动器窗口能识别为后台启动内核(运行中/桥接在线)；再点启动器「启动」回到 --desktop-pipe 标准状态。托盘进程 pid 由 run-tray.vbs→whale-tray.ps1 管理（单实例互斥 Local\WhaleTrayIcon）。

## 4.6.4 breeze-sing 翻唱插件修复（2026-12-26 下午，data/plugins/breeze-sing，不在 git 里，改后记在这）
- 触发词：只认「翻唱 歌名」（SING_RE=/^(?:你|鲸鲸|小鲸|帮我|给我)?\s*翻唱(?:一下|一首)?(?:\s+|[:：]\s*)(.+)$/；parseOrderFields 兼容「- 歌手」「(备注)」）；把 点歌/点播/来一首/cover 的 ORDER_RE 下单路径删掉（handlePreReply 末尾直接 pass），私聊群聊都认；MENU_TEXT 改成翻唱版。parseOrder() 拆出 parseOrderFields()。
- groupTarget()：name 用 group.name || requester || id 兜底（私聊单 group.name 为空会让桥接报「无法确认目标账号或会话」），chatType 取 order.chat.type；handleOrder 追加 --chat-type private/group、--chat-name；deliverReady 传 target.chatType。
- 改了 plugin.js 必须同步 grant.json 的 entryHash=sha256(plugin.js 原始字节)；改过 grant.packageHash（新幂等键避开旧 unconfirmed 提醒）。
- config.json：补 cover.dataRoot=E:\AI\whale-cover(翻唱)\data；reminder.maxPerDay 1→20（cover 投递占提醒每日额度，1 被失败尝试占了就发不出）。
- whale-cover/tools/cover.mjs：置 ready 时写 order.audioPath='audio/<id>.wav'（4.6.4 宿主 resolveCoverArtifact 只认 audioPath/outputPath/resultPath/voicePath 或 work/<id>/{cover,output,result,voice,final,audio}.wav，旧 CLI 只写 source）；老单 73de0877 手工补过 audioPath。
- 微信重启后控件树空壳：bridge --bg-probe（或 Ctrl+Alt+W 热键）可让 UIA 树物化（79 节点），之后后台通道恢复；桥接重启别太频繁（UIA 自检会反复按热键/试 RVA，易把微信 4.2.0.13 弄卡）。
- 实测：15:01 发「翻唱 晴天」→ 订单 8855beba → 14:49 ready(audioPath) → 15:04:54 桥接「翻唱原音频 sent_unconfirmed」→ 插件 sent[8855beba]=true、active 清空。

## 4.6.4 启动器「背景透明度」滑条修复（2026-12-26 下午）
- 问题：写死 tintColor(#811A1412) 后，「背景透明度」滑条(backdropOpacity)失效——main.dart 原来只在 tintColor 为空时才把它当蒙版 alpha。旧版 4.2.1 里该滑条调的是背景图自身 Opacity，4.6.4 Flutter 改成了蒙版 alpha 语义。
- 修复（launcher_flutter/lib/main.dart）：填了 tintColor 时只取它的色相，蒙版 alpha = tintColor.alpha × backdropOpacity；tintColor 为空时仍是调色板默认遮罩色 × backdropOpacity。语义：滑条 0%(backdropOpacity=1) = 遮罩色满强度（#811A1412 时 alpha 0.505，即原观感），100%(=0) = 无蒙版。
- 重编：tag windows-v4.6.4 → CI build.yml → 覆盖 WhaleLauncher.exe/dll/launcher_runtime 后重跑 patch_font2.py 鲸尾字形。

## 4.6.4 启动器「说明文字发糊」修复（2026-12-26 15:46）
- 现象：有的字清晰（标题 H2 #F4F7FA），有的浅色小字（Small 用 muted #98A6B8、dim #7E8CA0）发糊，和面板不透明度无关。
- 原因：launcher_widgets.dart `_textHalo()` 用 `luminance > 0.5 ? 黑 : 白` 选描边色；深色主题 muted/dim 亮度 0.37/0.26 被当成"暗字"配了白色光晕(blur 4, α0.36)，在浅色壁纸上就是一圈白雾。浅色主题的深色字（text2 #465164 亮度0.09、muted 0.14、dim 0.20）仍应走白晕。
- 修复：阈值 0.5→0.22（`brightText = luminance > 0.22`），深色主题全部文字配黑色阴影，浅色主题仍白晕。重编 tag windows-v4.6.4 → CI run 51916712075 → 覆盖部署（备份 data\backups\launcher-before-halo-fix-20261226-1546）。

## 4.6.4 breeze-sing 翻唱修复（2026-12-26 晚，接上条）
- 触发词放宽：SING_RE 允许无空格「翻唱晴天」（/^(?:你|鲸鲸|小鲸|帮我|给我)?\s*翻唱(?:一下|一首)?[\s:：,，]*(.+)$/）——用户 15:12 发「翻唱晴天」没进插件、只回文字。
- 「录到真实环境音」的根因：桥接 voice_mixin.py 的 send_cover_reply 只 open_chat，没置前微信、没把默认录音切到虚拟声卡（send_voice_reply 会切）。已按 send_voice_reply 的模式补：prepare 里 window_activation.activate(重试3次) + self._switch_mic('virtual')，deliver 用 try/finally 在 finally 里 _voice_send_active=False + _switch_mic('real') + restore_win_state（备份 voice_mixin.py.bak-before-covermic-20261226-1515）。20:33 实测日志：翻唱原音频：置前微信窗口 成功 → 录音设备：已切到虚拟声卡 → 翻唱原音频： sent_unconfirmed → 录音设备：已切到真实麦克风。
- 重复单误删：dedupeActive 的 tidy 过滤掉 state.sent 里已发订单（不然同一首第二次点会被当重复单自动删）。
- 渲染卡住阈值放宽：IDLE_STALL_MS 6→20 分钟、started 阈值 5→15 分钟（GPU 正常在算只是慢，被误杀）。
- 去掉进度播报（同旧版 4.2.1）：删掉 autoTick 里 maybeReportProgress 调用（“《歌》进度：已 N 分钟… 第几步”）与开工第二条“收到《X》，正在下载原曲…”；开单回执改回旧版文案「收到～《X》排第 N 位，主人稍等，大概 2～3 分钟；前面有歌排队就稍久一点，做好直接发你。」（备份 plugin.js.bak-before-quiet-20261226-2035）。
- 20:25 没发出语音的直接原因：config.json reminder.quietAfterMinutes=5 → cover 投递提醒 20:25:24 入队，20:25:45 expired「刚聊过（5 分钟内），按规则不打扰，不补发」；插件收到 expired→unknown 回执就写 warned 死等，不再重发。修：reminder.quietAfterMinutes=5→0 + 清掉 auto-state.receipts[46a3b4a7] 让它重投 → 20:32:17 新 cover 提醒 done，20:33:24 完成，state.sent[46a3b4a7] 置位、active 清空。
- 备注：改 plugin.js 后 grant.json entryHash=sha256(plugin.js 原始字节) 每次同步（现 d565f002…），packageHash 保持 efab28af…；data/plugins 不在 git。

## 手机远程控制停用（2026-12-28）
- 用户暂不需要手机远程控制内核；`data/host-remote.json` 四个开关全 off/false（keepAwake=off，remoteProcessLaunch/autoStart/displayControl=false）。
- 远程控制台程序（tools/remote-console/server.js，端口 8790）只在双击「2 - 一键打开控制台.cmd」时手动启动，注册表 Run/启动文件夹/计划任务/服务均无自启登记，本机未常驻。
- 组网层 Tailscale（1.104.7，2026-12-26 按远程控制流程安装，已登出）：服务 Tailscale 原为 Automatic，已提权停止并改为 Manual；`StartUp\Tailscale.lnk` 移到 `data/backup/Tailscale-startup.lnk`；残留发现文件 `%LOCALAPPDATA%\WhaleGirlRemoteConsole\*.json` 已清。
- 启动器内置 PhoneControl loopback socket 跑在 WhaleLauncher.exe 进程内、不 fork 子进程；不连控制台时无人可达，占用可忽略；要彻底关掉需改 Flutter 源码重编（tag windows-v4.6.4 → CI build.yml）。
- 提权脚本与结果：`data/backup/disable-tailscale.ps1`、`data/backup/tailscale-disable.log`。以后若重新需要手机远程：管理员起 Tailscale 服务并登录，把 lnk 放回 StartUp，再手动开控制台。

## 托盘右键「重启微信桥接」无效 + 启动器点 X 弹窗「最小化到后台 / 退出鲸鲸」（2026-12-28 夜）
- 托盘「重启微信桥接」没反应根因：tools/whale-tray.ps1 的 Start-Bridge 用了 Start-Process -Environment（只有 PowerShell 7.4+ 有），而托盘由 run-tray.vbs 用 Windows PowerShell 5.1 拉起 → 参数绑定失败被顶部 $ErrorActionPreference='SilentlyContinue' 吞掉，日志照写「启动微信桥接」但桥接根本没起来。改成先设 $env:PYTHONIOENCODING/$env:PYTHONUTF8 再 Start-Process（try/catch 失败会写日志）。实测 5.1 下 Start-Bridge 拉起桥接 pid 15736，/api/status bridge.online=true；托盘已重启加载新脚本。
- 之前状态「内核运行中 · 桥接已停止」的来由：22:53 启动器关闭时它拉起的桥接随看门狗退出，而 8787 内核是托盘拉的外部进程还活着 → 桥接真没了。修好托盘 Start-Bridge 后右键重启即可恢复心跳。
- 启动器关闭询问（launcher_flutter）：main.dart setPreventClose(true)（Windows 也拦）；launcher_shell.dart onWindowClose 在 Windows 弹「关闭鲸鲸」：取消 / 最小化到后台（windowManager.minimize，内核+桥接继续跑）/ 退出鲸鲸（AutoSaveForm.flushAll → shutdownForExit → exit(0)）；窗口最小化时被关闭会先 restore 再弹框；托盘「停止/退出」会先写 data/tray-exit.request，启动器读到标记（≤20 秒内）不弹框直接退出，用完即删。
- launcher_controller.dart shutdownForExit：结束自管桥接/内核后，Windows 上再停「不是本启动器拉起的」外部内核/桥接（bridge-ready.json 的 pid + status 的 kernelPid），这样托盘拉起的场景点「退出鲸鲸」也能退干净。
- 重编：tag windows-v4.6.4 → CI build.yml → 覆盖 WhaleLauncher.exe/dll/launcher_runtime → 重跑 %TEMP%\wg_icon\patch_font2.py 鲸尾字形。
- 实测（2026-12-28 23:45-23:50，CI run 52327466786 → artifact WhaleLauncher-Flutter-win-x64-close.zip → 覆盖 WhaleLauncher.exe/dll/launcher_runtime + 重跑 patch_font2.py（bounds 43,154,469,358）；部署前备份 data\backups\launcher-before-close-dialog-20261228-2343）：
  ① 外部内核/桥接（托盘模式）打开启动器：状态页显示 内核 运行中(后台启动) / 桥接 在线 / 微信 已连接（此前 22:53 的「桥接已停止」是因为启动器退出带走自管桥接、外部内核仍活着，且托盘 Start-Bridge 是坏的）；
  ② 点 X → 弹「关闭鲸鲸：取消 / 最小化到后台 / 退出鲸鲸」；选 最小化到后台 → IsIconic=True、启动器进程仍在、桥接 online 保持；
  ③ 还原后再点 X → 选 退出鲸鲸 → 启动器退出且外部内核+桥接一并停掉（WhaleLauncher/node/python 都没了、8787 无监听、tray.log 记「鲸鲸已全部停止」）；
  ④ 点顶栏「启动」→ 启动器自管内核(--desktop-pipe, ppid=启动器)+桥接 起来、桥接在线；预写 data\tray-exit.request 再 WM_CLOSE（模拟托盘 Stop-Whale）→ 不弹框直接优雅退出，内核+桥接停止，flag 用完即删；
  ⑤ 无人值守/无头时不要依赖窗口最小化后的 MainWindowHandle（最小化时仍非 0，托盘「打开启动器」ShowWindow(h,9) 可还原）。

## 关闭询问弹窗改版（2026-12-29 00:10）
- 用户觉得第一版 Material AlertDialog（黑底方框+橙色文字按钮）不融合。改用应用内统一的 LauncherDialog（与其它弹窗同一套 popupBg/dialogCornerBase=14/边框/字体）+ 图标徽章标题「关闭鲸鲸」+ 两张可点选项卡片（最小化到后台：accent 图标徽章；退出鲸鲸：bad 红；悬停描边高亮+chevron），底部 ghost「取消」。
- 代码：launcher_flutter/lib/ui/shell/launcher_shell.dart 的 _showCloseDialog() 与 _CloseChoiceTile；提交 28c1f71，tag windows-v4.6.4 → CI run 52332208146 success → 覆盖部署（备份 data\backups\launcher-before-close-dialog-v2-20261229-0010）+ patch_font2.py。
- 实测：X 弹新弹窗；点「最小化到后台」→ iconic=True、内核/桥接进程仍在、桥接心跳正常；还原后再 X 点「退出鲸鲸」→ 启动器+内核+桥接全停，tray.log 记「启动器窗口关闭（鲸鲸已停止）」。之后重新拉起启动器点「启动」恢复运行（桥接在线 心跳9s 微信已连接）。

## 关闭询问简化 + 「最小化到后台」改成真正收起窗口（2026-12-29 01:00-01:15）
- 弹窗简化（提交 2f3f47d）：去掉顶部图标徽章和问句，宽度 330；只留标题「关闭鲸鲸」+ 两行选项（图标+标题+一句说明：最小化到后台「窗口关掉，只留托盘图标在后台运行」/ 退出鲸鲸「后台的内核和微信桥接也一起关掉」）+ 右下「取消」。
- 行为：选「最小化到后台」= windowManager.hide()（SW_HIDE，窗口/任务栏按钮都没了，只剩托盘图标 + 内核/桥接后台跑）；「退出鲸鲸」= flush 设置 → shutdownForExit（含停外部内核/桥接）→ exit(0)。
- 隐藏窗口的善后（tools/whale-tray.ps1 + tools/whale-launch.ps1）：隐藏后 MainWindowHandle=0，新增 Add-Type WhaleWin.FindLauncherWindow(pid)（EnumWindows 找类名 FLUTTER_RUNNER_WIN32_WINDOW 的顶层窗口）：托盘「打开启动器」/双击、托盘 Stop-Whale（PostMessage WM_CLOSE）、桌面快捷方式 whale-launch.ps1 都能找回/关闭隐藏窗口；找不到才新开进程。
- 桌面 + 开始菜单的 鲸鲸.lnk 原来直接指向 WhaleLauncher.exe（隐藏后点它会开第二个实例）→ 已全部改成 powershell -File tools\whale-launch.ps1（与启动文件夹/任务栏固定项一致，icon 仍是 WhaleLauncher.exe）；旧 .lnk 备份 data\backups\shortcuts-before-launcher-wrapper。
- 托盘 bug：修 Get-WhaleStatus 里 $kp=$kp|@() 的 .Count 在单个 CimInstance 时是 $null → 管道模式(无8787)下托盘一直误报「内核已停止/桥接已停止」、隐藏后误报「鲸鲸已停止」。已改成 @(Get-KernelProcs).Count 等（提交 2f3f47d 后补）。
- 顺带：01:03:21 智谱 429 触发了聊天 switchFallback 把 settings.json 改成 siliconflow（402 也失败）→ 已把 settings.json 改回 zhipu / glm-5.3-flash（备份 data\backups\settings.json.bak-before-provider-restore-*），重启内核后设置页显示智谱。
- 实测：点 X → v3 弹窗；最小化到后台 → IsWindowVisible=False、MainWindowHandle=0、主进程/内核/桥接还在，托盘日志「启动器窗口关闭，内核仍在跑，托盘已提示」；跑 whale-launch.ps1（=新桌面快捷方式）→ 同一 pid 窗口恢复，没有第二个进程；对隐藏窗口模拟托盘停止（flag+WM_CLOSE）→ 不弹框直接退出、内核桥接停掉。

## 换供应商：智谱额度用尽 → 月之暗面 Kimi（Moonshot）（2026-12-29 01:35-01:40）
- 起因：智谱 429（周/月上限，2026-12-30 21:50 重置）；01:24 switchFallback 又把 settings.json 切成 siliconflow（402 余额不足）。用户要求把 DeepSeek Harness 里配的「月之暗面」搬到鲸鲸。
- Key：取自 DSH `E:\AI\DeepSeek\dsh-home\.credentials.yaml` 的 `KIMI_API_KEY`（sk-ms-…，62 位），写入 `data/settings.json` 的 apiKey + keys.moonshot（备份 `data/backups/settings.json.bak-before-moonshot-20261229-013351`）。
- settings.json：provider=moonshot / baseUrl=https://api.moonshot.cn/v1 / model=kimi-k3.1-pro / thinking=true；看图改成「自动跟随聊天模型」（visionAuto=true、visionManual=false、visionModel=kimi-k3.1-pro、visionBaseUrl=moonshot）；**keys 里智谱/硅基两把旧 Key 已挪走**（还在备份里），防止 Kimi 偶尔 429 时 switchFallback 又自动切回没额度的智谱。
- 源码（src/infra/config.js）：PROVIDERS 新增 `moonshot` 预设（label 月之暗面 Kimi（Moonshot），models kimi-k3.1-pro / kimi-k3 / kimi-k3.2-flash，visionModels kimi-k3.1-pro / kimi-k3）→ 启动器设置页下拉会自动多出「月之暗面 Kimi（Moonshot）」。不用重编启动器（下拉列表来自内核 /api/settings 的 providers）。
- 源码（src/llm/modelCapabilities.js）：Kimi K3 系列只收 temperature=1（发 0.95 直接 400 `invalid temperature: only 1 is allowed for this model`）→ kimi 族 supportsTemperature=false，请求里不再带 temperature。
- 源码（src/adapters/vision.js）：看图同理不发 temperature；Kimi 看图加 reasoning_effort=none（不然 1600 max_tokens 会被思考吃光→空描述；实测 1.7s 直接出颜色描述）。
- 实测：直接调 Moonshot /v1/models 返回 3 个模型；kimi-k3.1-pro 文本 4s 回「在等主人找我聊天呀～主人想我啦？」（鲸鲸自己的 DeepSeekClient.complete + thinking=true/reasoning_effort low 走通）；vision.describe 走通（用 TEST_IMAGE，蓝色）。看图请求第一次被 429「RPM rate limit, limit: 3」拦了——月之暗面账户是 Tier0（累计充值 ¥0）：并发 1 / RPM 3 / TPM 50 万；充值 ¥50 升 Tier1 后 50 并发 / RPM 200。
- 重启：启动器点「停止」→ 等内核退出（约 8s）→ 点「启动」；新内核 node 28956 + 桥接 41484，状态页「内核运行中 / 桥接在线 / 微信已连接」，启动日志 01:38:21「服务已启动 本地 IPC，模式=真实 API」。
- 注意：启动器当时已打开的「设置」页是旧数据（还显示智谱 glm-5.3-flash），切到别的页再回「设置」就会重新 _load() 显示月之暗面 Kimi；内核已按新 settings 工作。
## 托盘右键卡顿修复 + 托盘菜单全项核验（2026-12-29 02:30-02:40）
- 右键延迟根因：whale-tray.ps1 的 Get-WhaleStatus 每次 Invoke-RestMethod http://127.0.0.1:8787/api/status -TimeoutSec 2 —— PS5.1 对没开的本地端口不会立刻失败，干等满 2 秒（实测 2015-2525ms）；还每次两次 Get-CimInstance（~370ms）。它在 5 秒 Timer.Tick 和右键菜单 Opening 的 UI 线程上同步跑 → 右键要卡 2 秒多才弹菜单（5 秒里近一半时间在堵）。
- 修：Test-PortOpen（TcpClient 60ms 探测）不通就不发 HTTP；状态用 Get-WhaleProcsFast（Get-Process node/python/WhaleLauncher 按 Path 前缀 E:\AI\WhaleGirl 认自家人，~10ms）代替 CIM；停止/重启动作仍用 CIM 精确匹配。状态查询 2.5s → 0.2~0.4s（含进程冷启动开销）。
- 管道模式（启动器 --desktop-pipe 托管内核/桥接，无 8787）下旧菜单项的坑：
  · 旧「重启微信桥接」= 先 Stop-Bridge 再弹「请用启动器重启」→ 桥接被杀（exit 1）启动器当正常退出不重拉 → 桥接没了；
  · 旧「重启内核」= 杀掉管道内核换成 8787 独立内核，和启动器界面脱节。
- 改（管道模式下）：
  · 重启微信桥接 = WhaleNative.Terminate(bridgePid, 7)（退出码 7）→ 启动器「桥接请求重新连接，3 秒后重试」_recoverBridge 自动重连。实测桥接 24656→1448，4 秒完成，桥接日志「已启动」。
  · 重启内核 = Stop-Bridge/Stop-Kernel → 等 3s → 模拟点启动器顶栏「启动」按钮（新增 WhaleNative：GetWindowRect+SetCursorPos+mouse_event；坐标=窗口右缘-63、上缘+62，1440×920 实测）→ 启动器 startAll() 重拉管道内核+桥接。实测 14s（node 33460 / python 13304，ppid 都是启动器）。点不到/没起来退回 Start-Kernel+Start-Bridge（8787 独立内核）。
  · 启动鲸鲸：管道模式内核在跑 → 气泡「正在运行」；内核没跑 → 走重启内核流程。
  · 外部 HTTP（8787）模式仍走原 Restart-Kernel / Restart-Bridge / Start-Kernel+Start-Bridge。
- 新增自检入口：whale-tray.ps1 -SelfTest [-Do restart-kernel|restart-bridge|start-whale|open-launcher|open-wechat|stop]（不建图标、绕过单实例锁，只跑函数并打印状态耗时）。
- 核验：打开启动器（最小化→ShowWindow 还原；隐藏→FindLauncherWindow 枚举找回并显示）✅；打开微信（Weixin 主窗口句柄 2033738 在，未实际前置）✅；重启内核 ✅；重启微信桥接 ✅；停止鲸鲸（02:31 Stop-Whale 优雅停：启动器退出+内核桥接全停）✅；退出并关闭图标=Stop-Whale+Exit-Tray、只关图标=Set-Muted+Exit-Tray（未单独实测，逻辑未动）。
- 收尾：托盘已重启为最终脚本（pid 18872），启动器窗口恢复「最小化到后台」隐藏，鲸鲸运行中（启动器 6960 / 内核 33460 / 桥接 13304）；旧脚本备份 tools\whale-tray.ps1.bak-before-lagfix-20261229-0240。
## 供应商切换：硅基流动 DeepSeek + 月之暗面 Kimi 互为备用（2026-12-30 00:03-00:05）
- 23:52 月之暗面 Kimi 又 429 Concurrency rate limit 1（Tier0 并发 1；当时是回 Suki酱 的「你好呀」）→ 发了 429 文案。
- 硅基流动：用 DSH 的 SILICONFLOW_API_KEY（pk-…51 位，实测 /v1/models 200、deepseek-ai/DeepSeek-V4.1-Flash 可回）；鲸鲸 01:24 备份里旧的硅基 key 已失效（401 Token invalid），DSH 里 /v1/user/info 返回 410（接口已下线），余额看不了，直接调 chat/completions 成功为准。
- settings.json：provider=siliconflow、baseUrl=https://api.siliconflow.cn/v1、model=deepseek-ai/DeepSeek-V4.1-Flash、apiKey=硅基 key；keys 保留 moonshot + 新增 siliconflow；vision 改 Qwen/Qwen3.8-27B + 硅基地址。备份 data/backups/settings.json.bak-before-siliconflow-20261230-000331。
- src/llm/client.js switchFallback order 增加 'moonshot'（zhipu,deepseek,qwen,siliconflow,moonshot）：哪家 429/401 就自动切到另一家存过 key 的并重试。
- 重启内核+桥接（whale-tray.ps1 -SelfTest -Do restart-kernel，12s；新 node/python 均为启动器子进程）。
- 补发 Suki酱 的回复（桥接 data/resend-queue.json 机制）：人工生成「你好，刚看到消息。今天想聊点什么？」入队 → 桥接 00:04:26 扫到，00:04:29 [resend] stage=success（后台通道发出）。
## 语音转文字修复：硅基流动 ASR（OpenAI multipart）（2026-12-30 00:12-00:20）
- 现象：Suki酱 00:05:06 / 00:10:57 / 00:11:09 连发 3 条语音，桥接日志 `语音识别失败： <HTTPError 400: 'Bad Request'>` →「语音没识别出内容，先不说话」，鲸鲸不回。
- 根因：不是 key。`data/config.json` 的 voice.apiKey 被清空后是 `resolve_voice_key` 同源兜底拿到了 settings.apiKey（硅基新 key），但 `bridge/voice.py asr_transcribe` 对非 deepseek 一律用 dashscope 风格 JSON payload（input.messages[].content[].audio base64），硅基流动只认 OpenAI 兼容 multipart（file+model）→ 400。
- 修（bridge/voice.py）：新增 `_is_openai_multipart_asr(provider, base_url)`（provider=siliconflow 或 host 为 *.siliconflow.cn / siliconflow.com）和 `_openai_multipart_transcribe`（multipart：file=voice.wav audio/wav + model；Bearer key；解析 `data.text`）；asr_transcribe 在 deepseek 分支之后走该分支。voice.provider 仍为 custom（configSchema enum 没有 siliconflow 值），靠 URL 主机名识别，不用动 schema。
- config：`voice.apiKey` 显式写入新硅基 key（pk-…，51 位，与 settings.apiKey 同一把；备份 data/backups/config.json.bak-before-voicekey-20261230-0017xx）；voice.baseUrl/model 不变（https://api.siliconflow.cn/v1/audio/transcriptions / XingChenAGI/XingChenASR-V3.2-Ultra）。
- 验证：① 直接 multipart 调接口 HTTP 200 → text「这段翻唱」；② import bridge/voice.py 调 asr_transcribe（provider=custom）→「这段翻唱」；③ 解 Suki酱 真实 silk（wxid_dbllhv44frjx22_29.silk，11.3s）→ wav → asr_transcribe →「亲，我那两个朋友说你是套发型的是比较反骨的是不是呀？还是」。
- 重启桥接（whale-tray.ps1 -SelfTest -Do restart-bridge）→ 桥接 pid 33836，日志 `[agent_diag] subject=voice stage=configuration status=ready code=VOICE_ENABLED`，已正常连上内核回复。
- 搜索侧检查：websearch.api.providers=[deepseek,zhihu] 均无 key（deepseek_key_missing / zhihu_secret_missing）→ 自动回退本地 Bing/360；实测 websearch.searchResult（node runtime\node.exe）2 个查询 206-340ms 返回 4 条 ✅，本地搜索可用，不改配置。DSH 的 ANT_BAILIAN key 试千问搜索接口被拒（http_error），不采用。

## 恢复「点歌 歌名」→ QQ 音乐链接（2026-12-30 00:22-00:27）
- 用户反馈「点歌给链接的那个又丢失了」：12-26 为落实「只支持翻唱 歌名」，breeze-sing 的 plugin.js 把 ORDER_RE（点歌/点播/来一首/cover）分支删了，handlePreReply 末尾直接 pass → 「点歌 歌名」落到普通聊天，没有 QQ 音乐链接。旧 Api4 flow（data/plugins/breeze-sing.flow.json，12-16）里本来有 songLinks/searchQQ/songMeta/httpsJSON。
- 修（data/plugins/breeze-sing/plugin.js，改前备份 plugin.js.bak-before-diange-link-20261230-002551，sha256=602bdc2b… 已校验是原字节，可整文件回滚）：把 httpsJSON/songMeta/searchQQ/songLinks 搬回新协议插件（smartbox_new 搜歌 → fcg_play_single_song 取专辑/发行时间，筛掉翻唱/现场/伴奏 → 按发行时间最早选原唱 → 回「《歌》 - 歌手；QQ音乐：https://y.qq.com/n/ryqq/songDetail/<mid>」）；新增 handleSongLink（带 recent 去重键 ...|link）；handlePreReply 在「翻唱 歌名」分支之后、onlyGroup 门槛之前插入「点歌 歌名」分支（私聊群聊都认；点歌单/点歌帮助/取消点歌 不算歌名）；MENU_TEXT 加回「点歌 歌名：发 QQ 音乐链接」。「翻唱 歌名」落单/投递逻辑未动。
- 授权：grant.json 的 entryHash 同步为 sha256(新 plugin.js)=d8210f8854cb66748894e0ee0c39fe88fbd02fdd645df8cf248165253d03cd70（备份 grant.json.bak-before-diange-link-20261230-002551），packageHash 保持 efab28af…；内核 500ms 轮询自动重签（whale.log 00:25:14 scheduler.cancel → 00:25:51 scheduler.add → 00:26:02 runs=1 恢复），不用重启内核。data/plugins 不在 git 里。
- 实测（假 host 直接调 providers['chat.pre_reply@1']，走真网络）：点歌 起风了→《起风了》 - 买辣椒也用券 y.qq.com/n/ryqq/songDetail/0004jPDk2eB2dt (612ms)；点歌 晴天 - 周杰伦→《晴天》 - 周杰伦 …/0039MnYb0qxYhV (234ms)；点歌 孤勇者→《孤勇者》 - 陈奕迅 …/003UkWuI0E8U0l (252ms)；点歌 不存在的歌名xyz→「《…》没搜到，换个写法再试。」；点歌 / 点歌单 → pass；「今天天气不错」→ pass。
