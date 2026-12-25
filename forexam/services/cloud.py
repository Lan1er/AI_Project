"""Bounded, cancellable OpenAI-compatible chat streaming without automatic retries."""

import asyncio
import json
from urllib.parse import urlsplit

import httpx

from ..storage.config import GEMINI_KEY, GEMINI_URL


class ChatError(Exception):
    pass


class Cancelled(Exception):
    pass


def check(stop):
    if stop.is_set():
        raise Cancelled()


def request_body(cfg, messages, max_tokens=2048):
    data = {
        "model": cfg.model,
        "messages": messages,
        "stream": True,
        "max_tokens": max_tokens,
    }
    if urlsplit(cfg.endpoint).hostname == "api.deepseek.com":
        data.update(
            thinking={"type": "disabled"}, stream_options={"include_usage": True}
        )
    if cfg.endpoint.rstrip("/") == GEMINI_URL and cfg.model == "gemini-3.1-flash-lite":
        data.update(reasoning_effort="minimal", stream_options={"include_usage": True})
    return data


async def stream(cfg, messages, emit, stop, transport=None, max_tokens=2048):
    cfg.validate()
    if (
        cfg.key_name.upper() in {GEMINI_KEY, "GEMINI_API_KEY", "GOOGLE_API_KEY"}
        and cfg.endpoint.rstrip("/") != GEMINI_URL
    ):
        raise ChatError("Gemini 密钥仅能发往 Google 官方 Gemini 兼容接口。")
    key = cfg.api_key()
    if not key:
        raise ChatError("没有找到 API 密钥，请在设置中检查环境变量名并重启程序。")
    if cfg.key_name.upper() == "DEEPSEEK_API_KEY" and (
        urlsplit(cfg.endpoint).hostname != "api.deepseek.com"
        or urlsplit(cfg.endpoint).port not in (None, 443)
    ):
        raise ChatError("DeepSeek 密钥仅能发往官方服务。其他服务请使用独立密钥。")
    check(stop)
    usage = None
    finished = False
    parts = []
    async with (
        httpx.AsyncClient(
            timeout=httpx.Timeout(60, connect=12),
            trust_env=False,
            follow_redirects=False,
            transport=transport,
        ) as http,
        http.stream(
            "POST",
            cfg.endpoint.rstrip("/") + "/chat/completions",
            json=request_body(cfg, messages, max_tokens),
            headers={"Authorization": "Bearer " + key, "Accept": "text/event-stream"},
        ) as res,
    ):
        if res.status_code != 200:
            hint = {
                400: "请核对模型名称及请求格式",
                401: "密钥无效或已失效",
                402: "账户余额不足",
                403: "没有调用权限",
                404: "请检查服务地址或模型名",
                422: "请求格式不受支持",
                429: "请求过于频繁或额度已用尽，请检查配额后重试",
            }.get(res.status_code, "服务暂不可用，请稍后重试")
            raise ChatError(f"云端请求失败（{res.status_code}），{hint}")
        async for line in res.aiter_lines():
            check(stop)
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                finished = True
                break
            frame = json.loads(payload)
            if frame.get("error"):
                raise ChatError("模型返回异常，回答未保存。")
            if frame.get("usage"):
                usage = frame["usage"].get("total_tokens")
            for choice in frame.get("choices") or []:
                text = (choice.get("delta") or {}).get("content")
                if text:
                    parts.append(text)
                    emit(text)
                reason = choice.get("finish_reason")
                if reason == "stop":
                    finished = True
                elif reason == "length":
                    raise ChatError("回答超过长度限制，请缩小提问范围。")
                elif reason:
                    raise ChatError("模型提前结束了回答，请调整问题。")
    answer = "".join(parts).strip()
    if not finished or not answer:
        raise ChatError("回答为空或网络中断，未保存本次问答。")
    return answer, usage


async def cancellable(cfg, messages, emit, stop, transport, max_tokens):
    task = asyncio.create_task(stream(cfg, messages, emit, stop, transport, max_tokens))
    try:
        while not task.done():
            check(stop)
            await asyncio.wait([task], timeout=0.12)
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def complete(cfg, messages, emit, stop, transport=None, *, max_tokens=2048):
    try:
        return asyncio.run(
            cancellable(cfg, messages, emit, stop, transport, max_tokens)
        )
    except httpx.TimeoutException:
        raise ChatError("云端响应超时，请稍后重试。") from None
    except httpx.HTTPError:
        raise ChatError("无法连接云端服务，请检查网络与 API 地址。") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ChatError("云端回复格式异常，请检查模型设置。") from None
