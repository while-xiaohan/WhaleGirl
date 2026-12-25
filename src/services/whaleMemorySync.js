'use strict';

/**
 * 鲸鲸 ↔ 云端 MMClaw 记忆仓库同步（事件驱动版）
 *
 * - 鲸鲸启动时：抓取仓库并做一次对账（git pull + 镜像 + 有变化才 push）
 * - 鲸鲸关闭时：同步等待推送完成（最多 25 秒，断网/超时也不阻塞退出）
 * - 桥接掉线时（45 秒没心跳，与 gateway.bridgeStatus 同口径）：后台推一次
 *
 * 真正的动作都在 E:\AI\whale-memory\scripts\export_from_whale.ps1 里，
 * 这里只负责在正确的时机调用它。
 */

const { spawn, spawnSync } = require('node:child_process');

const PS = 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe';
const SCRIPT = 'E:\\AI\\whale-memory\\scripts\\export_from_whale.ps1';

function runSync(trigger, { wait = false } = {}) {
  const args = [
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden',
    '-File', SCRIPT, '-Trigger', String(trigger || 'manual'),
  ];
  try {
    if (wait) {
      const r = spawnSync(PS, args, { timeout: 25000, windowsHide: true, stdio: 'ignore' });
      return r.status === 0;
    }
    // 注意：不能 detached:true —— Windows 下 detached + stdio ignore 的组合在这里起不来（静默失败），
    // 用普通子进程 + unref 即可（父进程活着它就能跑完）。
    const child = spawn(PS, args, { windowsHide: true, stdio: 'ignore' });
    child.on('error', () => {});
    child.unref();
    return true;
  } catch (err) {
    try { console.error('[memory-sync] ' + (err && err.message ? err.message : err)); } catch { /* ignore */ }
    return false;
  }
}

function install(runtime) {
  // 1) 启动时抓取仓库（拉取 + 对账；失败不影响启动）
  runSync('start');

  // 2) 掉线检测：桥接 45 秒没心跳算掉线（和 gateway.bridgeStatus 同一个口径）
  let wasOnline = null;
  let offlineSynced = false;
  const timer = setInterval(() => {
    try {
      const gw = runtime && runtime.gateways && runtime.gateways.get && runtime.gateways.get('wechat');
      if (!gw || typeof gw.bridgeStatus !== 'function') return;
      const online = Boolean(gw.bridgeStatus().online);
      if (wasOnline === null) { wasOnline = online; return; }
      if (wasOnline && !online && !offlineSynced) {
        offlineSynced = true;
        runSync('offline');
      }
      if (online) { wasOnline = true; offlineSynced = false; }
      else { wasOnline = false; }
    } catch { /* ignore */ }
  }, 30000);
  if (timer && typeof timer.unref === 'function') timer.unref();
}

module.exports = { runSync, install };