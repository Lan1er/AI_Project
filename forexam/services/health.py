import json
import os
from pathlib import Path
from urllib.request import ProxyHandler, build_opener


def probe():
    root = Path(os.getenv("OLLAMA_MODELS", Path.home() / ".ollama" / "models"))
    local = (root / "manifests/registry.ollama.ai/library/bge-m3/latest").is_file()
    try:
        with build_opener(ProxyHandler({})).open(
            "http://127.0.0.1:11434/api/tags", timeout=2
        ) as res:
            models = json.load(res)["models"]
        found = any(m["name"].split(":")[0] == "bge-m3" for m in models)
        return True, "可用" if found else "未列出"
    except (OSError, ValueError, KeyError, TypeError):
        return False, "已下载" if local else "待检测"
