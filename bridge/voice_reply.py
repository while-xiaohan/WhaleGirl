"""Automatic reply transport selection. No API keys or UI operations in policy code."""
import io
import json
import math
import os
import re
import shutil
import socket
import subprocess
import time
import uuid
import threading
import wave
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

_health_lock = threading.Lock()
_health = {}  # Per installation, in memory only. Never stores text or credentials.

# 本机占位 TTS：翻唱只把它当成「工作进程需要的启动音频」，真正的成品随后
# 由 cover_file() 替换进 <job>.wav。这里不发任何用户数据，只返回静音 WAV。
_local_tts_lock = threading.Lock()
_local_tts_server = None
_local_tts_wav = None


def _silent_wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000)
    return buf.getvalue()


class _LocalTTSHandler(BaseHTTPRequestHandler):
    def _reply(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        body = _local_tts_wav or b""
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = _reply
    do_GET = _reply

    def log_message(self, *args):
        pass


def ensure_local_tts(config, log=None):
        """Address 指向本机时，按需起一个静音 WAV 的占位 TTS 服务。

        只服务 127.0.0.1，不读取请求正文、不回显任何内容；真正的翻唱音频由
        voice_reply.deliver 在 .ready 后替换。返回 True 表示本机端口可用。
        """
        global _local_tts_server, _local_tts_wav
        address = str((config or {}).get("Address") or "")
        try:
            parts = urlsplit(address)
            host = (parts.hostname or "").lower()
            port = int(parts.port or 80)
        except (ValueError, TypeError):
            return False
        if parts.scheme != "http" or host not in ("127.0.0.1", "localhost") or not 0 < port < 65536:
            return False
        with _local_tts_lock:
            if _local_tts_server is not None:
                return True
            try:
                with socket.create_connection(("127.0.0.1", port), 0.25):
                    return True  # 已有本机服务（例如外部占位代理）
            except OSError:
                pass
            try:
                _local_tts_wav = _silent_wav()
                server = ThreadingHTTPServer(("127.0.0.1", port), _LocalTTSHandler)
            except OSError:
                return False
            thread = threading.Thread(target=server.serve_forever, name="local-tts", daemon=True)
            thread.start()
            _local_tts_server = server
            if log:
                try:
                    log("本地TTS：占位静音服务已启动 127.0.0.1:%d" % port)
                except Exception:
                    pass
            return True

LOCAL_TTS_ADDRESS = "http://127.0.0.1:8898/v1"

def _swap_cover_tts(root):
    """翻唱任务临时把 Address 指到本机静音占位，普通语音仍用原服务。

    返回原配置文件内容，deliver 结束时原样写回；不永久改用户配置。
    """
    path = os.path.join(root, "data", "voice-send.json")
    try:
        with open(path, encoding="utf-8-sig") as f:
            original = f.read()
        data = json.loads(original)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    data["Address"] = LOCAL_TTS_ADDRESS
    temp = path + ".local-tts.tmp"
    try:
        with open(temp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(temp, path)
    except OSError:
        try: os.remove(temp)
        except OSError: pass
        return None
    return original

def _restore_tts(root, original):
    if original is None:
        return
    path = os.path.join(root, "data", "voice-send.json")
    temp = path + ".restore.tmp"
    try:
        with open(temp, "w", encoding="utf-8") as f:
            f.write(original)
        os.replace(temp, path)
    except OSError:
        try: os.remove(temp)
        except OSError: pass


# 点歌插件发过来的占位语音：[[cover:单号]]。这种语音不合成，改用本地成品。
# 目录可用环境变量 WHALE_COVER_AUDIO 覆盖，默认指向本机的翻唱引擎输出。
COVER_RE = re.compile(r"\[\[cover:([A-Za-z0-9_-]{1,40})\]\]")
COVER_DIR = os.environ.get("WHALE_COVER_AUDIO") or r"E:\AI\whale-cover(翻唱)\data\audio"
COVER_SPOKEN = "嗯，这段翻唱，主人听一下，马上就好。"


def cover_file(text):
    """占位语音返回本地成品路径；不是占位语音或文件不在就返回空串。"""
    hit = COVER_RE.fullmatch(str(text or "").strip())
    if not hit:
        return ""
    key = hit.group(1)
    candidates = [os.path.join(COVER_DIR, key + ".wav")]
    # 插件发来的是订单号，成品可能是早先那一单渲染出来、由 order.source 指着的。
    order = os.path.join(os.path.dirname(COVER_DIR), "orders", key + ".json")
    try:
        with open(order, encoding="utf-8-sig") as f:
            data = json.load(f)
        for field in ("source", "audio", "output"):
            value = str((data or {}).get(field) or "").strip()
            if value.lower().endswith(".wav"):
                candidates.append(value)
    except (OSError, ValueError):
        pass
    for path in candidates:
        try:
            if os.path.getsize(path) > 1024:
                return path
        except OSError:
            continue
    return ""

def voice_text_limit(config):
    """语音回复的字数上限。

    2026-12-10：139 字合成出 34.3 秒音频、光合成就要 44 秒，直接撞上 45 秒超时。
    微信语音本来也没人听四十秒，超过这个字数就截到最近的句读，剩下的当文字说。
    """
    try:
        value = int(config.get("VoiceMaxChars", 60))
    except (TypeError, ValueError):
        value = 60
    return max(20, min(160, value))


_BREAK_CHARS = "。！？!?；;…\n"


def speakable(text, limit):
    """把一段回复压成适合当语音说的长度：在句读处收尾，不留半句话。"""
    body = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(body) <= limit:
        return body
    head = body[:limit]
    cut = max(head.rfind(ch) for ch in _BREAK_CHARS)
    if cut >= limit // 3:
        return head[:cut + 1].strip()
    for ch in "，,、 ":
        cut = head.rfind(ch)
        if cut >= limit // 2:
            return head[:cut].strip() + "。"
    return head.rstrip() + "。"


def synth_timeout(config):
    try:
        value = float(config.get("SynthTimeoutSec", 85))
        # 上限从 90 抬到 180：实测正常合成 7~30s，但冷启动/排队时能撞 85s，
        # 撞线就整条语音作废（19:17 那次就是这样）。给足时间，别一发不出来就放弃。
        return max(5.0, min(180.0, value)) if math.isfinite(value) else 85.0
    except (TypeError, ValueError):
        return 85.0

def _health_update(root, failed):
    with _health_lock:
        failures, until = _health.get(root, (0, 0))
        failures = failures + 1 if failed else 0
        _health[root] = (failures, time.monotonic() + 300 if failures >= 2 else 0)

@contextmanager
def _send_slot(lock, check):
    if lock is None:
        yield
        return
    deadline = time.monotonic() + 15
    while not lock.acquire(timeout=0.1):
        check()
        if time.monotonic() >= deadline:
            raise TimeoutError("等待微信发送通道超时，尚未开始录音")
    try:
        check()
        yield
    finally:
        lock.release()

REQUEST = re.compile(r"(?:发|来|说|讲|回复)(?:给我|个|一条|一句|句|段|一段|条|一下|点|一段话|个回复|次|一)?\s*语音|用语音(?:回|说|讲)|语音(?:回我|回复|说一句)")
NEGATIVE = re.compile(r"不要|别(?:再)?|不想|不用|不能|怎么|如何|他说|她说|有人说|关闭|取消|[\"“”‘’]")

def requested(text):
    text = str(text or "")
    return len(text) <= 500 and not NEGATIVE.search(text) and bool(REQUEST.search(text))

def read_settings(root):
    try:
        with open(os.path.join(root, "data", "voice-send.json"), encoding="utf-8-sig") as f:
            value = json.load(f)
    except FileNotFoundError:
        return {}, 'VOICE_CONFIG_MISSING'
    except (OSError, ValueError):
        return {}, 'VOICE_CONFIG_UNREADABLE'
    if not isinstance(value, dict) or type(value.get('Enabled')) is not bool:
        return value if isinstance(value, dict) else {}, 'VOICE_CONFIG_INVALID'
    return value, 'VOICE_ENABLED' if value['Enabled'] else 'VOICE_DISABLED'


def settings(root):
    return read_settings(root)[0]

def choose(config, incoming, is_group, rng, log=None, diagnostic=None):
    def decision(value, reason):
        # 配置不可读和主动关闭已在调用处记录，避免把两者再统一记成关闭。
        if diagnostic is not None and reason != 'disabled':
            diagnostic('voice', 'decision', 'ready' if value else 'skipped', 'VOICE_' + reason.upper())
        if log:
            try:
                log('[voice] stage=decision result=%s reason=%s' % ('selected' if value else 'skip', reason))
            except Exception:
                pass
        return value
    if config.get("Enabled") is not True:
        return decision(False, 'disabled')
    if config.get("Groups" if is_group else "Private", True) is not True:
        return decision(False, 'chat_type_disabled')
    if re.search(r"(?:不要|别|不用|不想|取消|关闭).{0,12}语音|语音.{0,8}(?:不要|取消|关闭)|(?:用|只要|只用).{0,3}(?:文字|文本)|(?:文字|文本)回复", str(incoming or "")):
        return decision(False, 'user_requested_text')
    if COVER_RE.search(str(incoming or "")):
        # 插件点歌的翻唱占位：必须出声，不能被语音概率砍掉。
        return decision(True, 'cover_request')
    if requested(incoming):
        return decision(True, 'explicit_voice_request')
    try:
        chance = float(config.get("Probability", 0))
    except (TypeError, ValueError):
        return decision(False, 'invalid_probability')
    if not math.isfinite(chance) or not 0 < chance <= 100:
        return decision(False, 'probability_disabled_or_invalid')
    selected = rng() < chance / 100
    return decision(selected, 'probability_hit' if selected else 'probability_miss')

def deliver(root, text, hwnd, prepare, log, allow_foreground=None, cancelled=None, outcome=None, send_lock=None, diagnostic=None):
    """Synthesize first; only touch WeChat once the worker reports ready.

    Return True once recording may have begun, including uncertain results. This
    forbids duplicate text fallback after a possible voice send.
    """
    started = time.monotonic()

    def report(stage, status, code):
        if diagnostic is not None:
            diagnostic('voice', stage, status, code, duration_ms=(time.monotonic() - started) * 1000)

    def check_cancelled():
        if settings(root).get("Enabled") is not True or (cancelled is not None and cancelled()):
            raise RuntimeError("语音测试已取消或实验开关已关闭")

    if settings(root).get("Enabled") is not True or (cancelled is not None and cancelled()):
        if outcome is not None:
            outcome.update(Status="failed", Error="语音发送未启用或已取消")
        return False
    with _health_lock:
        remaining = _health.get(root, (0, 0))[1] - time.monotonic()
    if remaining > 0:
        report('synthesis', 'skipped', 'VOICE_PROVIDER_COOLDOWN')
        log("自动语音：接口连续异常，冷却中，回退文字；剩余 %.0fs" % remaining)
        if outcome is not None:
            outcome.update(Status="failed", Error="语音接口连续异常，暂时回退文字，5 分钟后自动再试")
        return False
    cover = cover_file(text)
    if not cover and COVER_RE.fullmatch(str(text or "").strip()):
        if outcome is not None:
            outcome.update(Status="failed", Error="翻唱成品不存在")
        report('synthesis', 'failed', 'VOICE_COVER_MISSING')
        log("自动语音：占位语音对应的翻唱成品还没生成，回退文字")
        return False
    # 翻唱只需要一个能启动工作进程的占位音频，没必要消耗 BreezeBlue 额度；
    # 普通语音仍然使用配置里的真实 TTS 服务，避免把静音当成正常回复发出去。
    local_tts_original = _swap_cover_tts(root) if cover else None
    if cover:
        try:
            ensure_local_tts(settings(root), log)
        except Exception as exc:      # noqa: BLE001
            log("本地TTS：占位服务启动失败", repr(exc))
    spoken = COVER_SPOKEN if cover else text
    if not cover:
        limit = voice_text_limit(settings(root))
        trimmed = speakable(spoken, limit)
        if trimmed and trimmed != spoken:
            log("语音稿压缩：%d → %d 字（上限 %d）" % (len(spoken), len(trimmed), limit))
            spoken = trimmed
    directory = os.path.join(root, "data", "voice-send-jobs")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, uuid.uuid4().hex + ".json")
    process = None
    released = False
    synthesized = False
    stage = "合成"
    slots = ExitStack()
    try:
        with open(path, "x", encoding="utf-8") as f:
            json.dump({"Text": spoken, "Hwnd": int(hwnd)}, f, ensure_ascii=False)
        process = subprocess.Popen([os.path.join(root, "WhaleLauncher.exe"), "--voice-reply-job", path],
                                   cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        limit = synth_timeout(settings(root))
        deadline = time.monotonic() + limit
        while process.poll() is None and not os.path.exists(path + ".ready"):
            check_cancelled()
            if time.monotonic() > deadline:
                raise TimeoutError("语音合成超时（%.0fs），尚未开始录音" % limit)
            time.sleep(0.1)
        if os.path.exists(path + ".ready") and process.poll() is None:
            synthesized = True
            if cover:
                # 工作进程已把占位语音写进 <job>.json.wav、并停在等 .go 的门口；
                # 这里换成翻唱成品，它就按成品的长度播放并录进微信。
                try:
                    shutil.copyfile(cover, path + ".wav")
                except OSError as exc:
                    raise RuntimeError("翻唱成品替换失败：%s" % type(exc).__name__)
            report('synthesis', 'ready', 'VOICE_AUDIO_READY')
            _health_update(root, False)
            log("自动语音：合成准备 %.1fs（含工作进程启动与音频下载）" % (time.monotonic() - started))
            stage = "等待发送通道"
            slots.enter_context(_send_slot(send_lock, check_cancelled))
            check_cancelled()
            current = settings(root)
            if current.get("Enabled") is not True:
                raise RuntimeError("自动语音已关闭")
            # 先把前台权限放开，再切会话/置前；否则 prepare 里的 SetForegroundWindow 会被系统拦掉。
            try:
                import ctypes
                ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)
            except Exception:
                pass
            chat = prepare()
            if not chat:
                report('resolve_target', 'failed', 'VOICE_TARGET_NOT_VERIFIED')
                raise RuntimeError("无法确认目标账号或会话")
            check_cancelled()
            if allow_foreground is not None:
                allow_foreground(process.pid)
            else:
                try:
                    import ctypes
                    ctypes.windll.user32.AllowSetForegroundWindow(process.pid)
                except (ImportError, AttributeError):
                    pass
            with open(path + ".go.tmp", "x", encoding="utf-8") as f:
                json.dump({"Chat": chat}, f, ensure_ascii=False)
            os.replace(path + ".go.tmp", path + ".go")
            released = True
            stage = "录音发送"
            deadline = time.monotonic() + 75
            while process.poll() is None:
                check_cancelled()
                if time.monotonic() > deadline:
                    raise TimeoutError("语音录音发送超时")
                # A bounded wait keeps cancellation responsive without busy polling.
                try:
                    process.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    pass
        else:
            process.wait(timeout=2)
        if os.path.exists(path + ".result"):
            with open(path + ".result", encoding="utf-8-sig") as f:
                result = json.load(f)
            status = result.get("Status")
            if not synthesized and result.get("ErrorKind") in ("timeout", "network", "http"):
                _health_update(root, True)
            if "RequestMs" in result:
                log("自动语音接口：HTTP=%s 首响应=%sms 总耗时=%sms" % (
                    result.get("HttpStatus", "-"), result.get("HeadersMs", "-"), result["RequestMs"]))
            error = str(result.get("Error", ""))
            # 4.2.1 的语音工作进程在录音开始前会复核前台窗口/会话；一旦变化就直接
            # 取消。这时确认没有发出去，安全回退文字；不能像普通 uncertain 那样
            # 当作“可能已发”静默结束，否则用户只会看到一条没回应的消息。
            cancel_before_record = status == "uncertain" and "窗口或会话已变化" in error
            if outcome is not None:
                if cancel_before_record:
                    outcome.update(Status="failed", Error="窗口或会话已变化，语音未开始录音，已回退文字")
                else:
                    outcome.update(Status=status, Error=error)
            log("自动语音：", status, error)
            report('recording' if released else 'synthesis',
                   'failed' if cancel_before_record else
                   ('unconfirmed' if status in ('sent_unconfirmed', 'uncertain') else 'failed'),
                   'VOICE_WINDOW_CHANGED_TEXT_FALLBACK' if cancel_before_record else 'VOICE_WORKER_RESULT')
            if cancel_before_record:
                log("自动语音：窗口变化取消，语音未开始，回退文字")
                return False
            return status in ("sent_unconfirmed", "uncertain")
        if outcome is not None:
            outcome.update(Status="uncertain" if released else "failed", Error="未收到语音工作进程结果")
        report('recording' if released else 'synthesis',
               'unconfirmed' if released else 'failed', 'VOICE_WORKER_RESULT_MISSING')
        return released  # no result after handing over: do not repeat uncertain sends
    except Exception as exc:
        if outcome is not None:
            outcome.update(Status="uncertain" if released else "failed", Error=str(exc))
        if stage == "合成" and isinstance(exc, TimeoutError):
            _health_update(root, True)
        report({'合成': 'synthesis', '等待发送通道': 'prepare', '录音发送': 'recording'}[stage],
               'unconfirmed' if released else 'failed',
               'VOICE_TIMEOUT' if isinstance(exc, TimeoutError) else 'VOICE_OPERATION_FAILED')
        log("自动语音未完成：阶段=%s 耗时=%.1fs 原因=%s" % (stage, time.monotonic() - started, str(exc)))
        return released
    finally:
        if process is not None and process.poll() is None:
            if stage == "合成":
                # 还停在合成阶段、没进录音：直接结束工作进程是安全的，
                # 否则它会自己再耗满 90 秒，用户那边一直等不到文字回复。
                try:
                    process.terminate()
                    process.wait(timeout=3)
                except Exception:
                    pass
            else:
                # Give the worker a chance to cancel recording before it releases keys.
                try:
                    with open(path + ".cancel", "w", encoding="utf-8"):
                        pass
                    process.wait(timeout=5)
                except Exception:
                    # Never forcibly kill a worker that might be holding recording keys.
                    pass
        if process is None or process.poll() is not None:
            for suffix in ("", ".ready", ".go", ".go.tmp", ".result", ".cancel", ".claimed"):
                try:
                    os.remove(path + suffix)
                except OSError:
                    pass
        _restore_tts(root, local_tts_original)
        slots.close()
