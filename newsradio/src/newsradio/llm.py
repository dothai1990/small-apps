"""Khớp nối LLM. Xem DESIGN.md §7.3.

Mặc định TẮT: bản tin luôn phải soạn được bằng template, LLM chỉ là lớp nâng chất
lượng và không bao giờ nằm trên đường găng (DESIGN.md §3.1).

Ba nhà cung cấp, chọn bằng `config.llm.provider`:

  off      Không gọi gì. Mọi hàm trả None, phía gọi rơi về template.
  http     Endpoint kiểu OpenAI (`/chat/completions`). Dùng cho Ollama, LM Studio,
           llama.cpp, hay bất kỳ proxy nội bộ nào. KHÔNG bắt buộc khoá API — bỏ
           trống `api_key_env` là gửi không kèm Authorization.
  command  Gọi một chương trình ngoài, đẩy prompt qua stdin, đọc kết quả từ stdout.
           Đây là cách cắm một agent CLI sẵn có mà không cần khoá API.

Không dùng shell=True: tham số truyền theo danh sách để tránh diễn giải chuỗi.
"""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request

from .settings import load as load_settings


class LLMUnavailable(RuntimeError):
    """Gọi hỏng theo cách đã lường trước — phía gọi phải rơi về template."""


class LLMQuotaExhausted(LLMUnavailable):
    """Hết quota. Khác mọi lỗi khác ở chỗ THỬ LẠI VÔ ÍCH — Codex Free reset theo
    tháng, nên phải ghi cờ lại và ngừng gọi cho tới khi người dùng xoá cờ."""


# Nguyên văn Codex khi cạn ví: "You've hit your usage limit. Upgrade to Plus to
# continue using Codex, or try again at Aug 13th, 2026."
_QUOTA_MARKS = ("usage limit", "upgrade to plus", "rate limit",
                "quota exceeded", "insufficient_quota")


def looks_like_quota(text):
    low = (text or "").lower()
    return any(m in low for m in _QUOTA_MARKS)


def quota_line(text):
    for line in (text or "").splitlines():
        if looks_like_quota(line):
            return line.strip()[:220]
    return ""


_TOKENS = re.compile(r"tokens used[:\s]*([\d,]+)", re.IGNORECASE)


def parse_tokens(stderr):
    """Codex in 'tokens used  2,719' ra stderr — dùng để theo dõi ví."""
    m = _TOKENS.search(stderr or "")
    return int(m.group(1).replace(",", "")) if m else 0


def config() -> dict:
    return load_settings().get("llm", {"enabled": False, "provider": "off"})


def is_enabled(cfg: dict | None = None) -> bool:
    cfg = cfg or config()
    return bool(cfg.get("enabled")) and cfg.get("provider", "off") != "off"


def _via_http(prompt: str, cfg: dict, timeout: int) -> str:
    endpoint = cfg["http"]["base_url"].rstrip("/") + "/chat/completions"
    body = json.dumps({
        "model": cfg["http"].get("model", "local"),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": cfg["http"].get("temperature", 0.2),
        "stream": False,
    }).encode("utf-8")

    headers = {"Content-Type": "application/json"}
    key_env = cfg["http"].get("api_key_env") or ""
    if key_env and os.environ.get(key_env):
        headers["Authorization"] = f"Bearer {os.environ[key_env]}"

    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMUnavailable(f"http: {type(exc).__name__}: {exc}") from exc
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMUnavailable(f"http: trả về khác định dạng mong đợi: {data}") from exc


# Lỗi phía máy chủ, thử lại là qua. Khác hết quota ở chỗ đó.
# "Selected model is at capacity" từng làm hỏng nguyên một lượt soạn bản tin.
_RETRYABLE = ("at capacity", "try a different model", "overloaded",
              "temporarily unavailable", "timed out", "connection reset",
              "service unavailable", "internal server error")


def is_retryable(text: str) -> bool:
    low = (text or "").lower()
    return any(m in low for m in _RETRYABLE)


def tail(text: str, n: int = 400) -> str:
    """Phần CUỐI của stderr — lỗi thật nằm ở đó.

    Cắt 200 ký tự đầu thì chỉ thấy tiêu đề "OpenAI Codex v0.144.3 / workdir /
    model / provider..." và không biết gì về nguyên nhân. Đã mất một lượt chạy
    vì lỗi này.
    """
    t = (text or "").strip()
    return t[-n:] if len(t) > n else t

def _via_command(prompt: str, cfg: dict, timeout: int):
    argv = cfg["command"]["argv"]
    if not argv:
        raise LLMUnavailable("command: chưa cấu hình argv")
    attempts = max(1, int(cfg.get("retries", 3)))
    last = None
    for i in range(attempts):
        try:
            return _call_once(prompt, argv, timeout)
        except LLMQuotaExhausted:
            raise                       # thử lại vô ích, reset theo tháng
        except LLMUnavailable as exc:
            last = exc
            if not is_retryable(str(exc)) or i == attempts - 1:
                raise
            print(f"  LLM lỗi tạm thời, thử lại ({i + 1}/{attempts - 1}): "
                  f"{str(exc)[-90:]}")
            time.sleep(3 * (i + 1))
    raise last


def _call_once(prompt: str, argv: list, timeout: int):
    try:
        proc = subprocess.run(argv, input=prompt, capture_output=True, text=True,
                              timeout=timeout, encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        # Máy mới hay vấp đúng chỗ này: gói đi kèm cấu hình gọi "codex" trên PATH,
        # máy chưa cài thì phải nói rõ cách sửa chứ không chỉ báo không tìm thấy.
        raise LLMUnavailable(
            f"command: không tìm thấy '{argv[0]}' trên PATH. Cài Codex CLI, "
            f"hoặc sửa llm.command.argv[0] trong config.json thành đường dẫn đầy đủ, "
            f"hoặc đặt llm.enabled=false để soạn bằng template.") from exc
    except subprocess.TimeoutExpired as exc:
        raise LLMUnavailable(f"command: quá {timeout} giây") from exc

    err = proc.stderr or ""
    out = (proc.stdout or "").strip()
    # Xét hết quota TRƯỚC mã lỗi: Codex có thể thoát 0 mà vẫn báo cạn ví.
    if looks_like_quota(err) or looks_like_quota(out):
        raise LLMQuotaExhausted(quota_line(err) or quota_line(out) or "hết quota")
    if proc.returncode != 0:
        raise LLMUnavailable(f"command: mã lỗi {proc.returncode}: {tail(err)}")
    if not out:
        raise LLMUnavailable(f"command: stdout rỗng ({tail(err)})")
    return out, {"tokens": parse_tokens(err)}


def complete_ex(prompt: str, cfg: dict | None = None):
    """(văn bản, {tokens}) — hoặc (None, {}) nếu tắt. Ném LLMUnavailable khi hỏng."""
    cfg = cfg or config()
    if not is_enabled(cfg):
        return None, {}
    timeout = cfg.get("timeout_sec", 20)
    provider = cfg["provider"]
    if provider == "http":
        return _via_http(prompt, cfg, timeout), {}
    if provider == "command":
        return _via_command(prompt, cfg, timeout)
    raise LLMUnavailable(f"provider không hiểu được: {provider}")


def complete(prompt: str, cfg: dict | None = None) -> str | None:
    return complete_ex(prompt, cfg)[0]


def health(cfg: dict | None = None) -> dict:
    """Thử một lệnh gọi rất ngắn để UI báo trạng thái. Không bao giờ ném."""
    cfg = cfg or config()
    if not is_enabled(cfg):
        return {"ok": False, "provider": cfg.get("provider", "off"), "enabled": False,
                "detail": "LLM đang tắt — bản tin soạn bằng template"}
    try:
        out = complete("Trả lời đúng một từ: OK", cfg)
        return {"ok": True, "provider": cfg["provider"], "enabled": True,
                "detail": (out or "").strip()[:120]}
    except LLMQuotaExhausted as exc:
        return {"ok": False, "provider": cfg["provider"], "enabled": True,
                "quota_exhausted": True, "detail": str(exc)[:220]}
    except LLMUnavailable as exc:
        return {"ok": False, "provider": cfg["provider"], "enabled": True,
                "detail": str(exc)[:200]}
