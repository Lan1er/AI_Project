"""Use the installed Ollama model. Never pull a model or stop a user's service."""

import atexit
import json
import math
import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

MODEL = "bge-m3:latest"
DIM = 1024
BASE = "http://127.0.0.1:11434"
_owned = None


def _request(route, body=None, timeout=2):
    payload = None if body is None else json.dumps(body).encode()
    req = Request(
        BASE + "/api/" + route,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with build_opener(ProxyHandler({})).open(req, timeout=timeout) as response:
        return json.load(response)


@atexit.register
def shutdown():
    global _owned
    if _owned is not None and _owned.poll() is None:
        _owned.terminate()
        _owned.wait(timeout=10)
    _owned = None


def ensure():
    global _owned
    try:
        tags = _request("tags")
    except HTTPError as exc:
        raise RuntimeError("本机 11434 端口未返回 Ollama 模型列表") from exc
    except (URLError, TimeoutError):
        exe = shutil.which("ollama")
        root = Path(os.getenv("OLLAMA_MODELS", Path.home() / ".ollama" / "models"))
        if (
            not exe
            or not (
                root / "manifests/registry.ollama.ai/library/bge-m3/latest"
            ).is_file()
        ):
            raise RuntimeError("未找到本地 BGE-M3，请检查 Ollama 和 OLLAMA_MODELS")
        if _owned is None or _owned.poll() is not None:
            env = dict(
                os.environ,
                OLLAMA_HOST=BASE,
                OLLAMA_NO_CLOUD="1",
                OLLAMA_NOPRUNE="1",
                OLLAMA_NUM_PARALLEL="1",
            )
            _owned = subprocess.Popen(
                [exe, "serve"],
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            )
        for _ in range(30):
            time.sleep(0.3)
            try:
                tags = _request("tags")
                break
            except OSError:
                if _owned.poll() is not None:
                    raise RuntimeError(
                        "本地 Ollama 启动失败，请检查端口 11434"
                    ) from None
        else:
            raise RuntimeError("等待 Ollama 超时，请启动后重试")
    for item in tags["models"]:
        if item["name"] == MODEL:
            return item["digest"]
    raise RuntimeError("Ollama 未列出 bge-m3:latest，请检查本地模型目录")


class LocalModel:
    def __init__(self):
        self.digest = ensure()

    def embed(self, texts):
        try:
            result = _request(
                "embed",
                {"model": MODEL, "input": texts, "truncate": False, "keep_alive": "2m"},
                timeout=180,
            )
        except OSError as exc:
            raise RuntimeError(f"BGE-M3 请求失败，请检查 Ollama 服务。{exc}") from exc
        vectors = result["embeddings"]
        if len(vectors) != len(texts) or any(
            len(v) != DIM or not all(map(math.isfinite, v)) or not any(v)
            for v in vectors
        ):
            raise ValueError("BGE-M3 返回的向量无效，应为 1024 维")
        return vectors
