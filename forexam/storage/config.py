import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / ".local"


@dataclass(frozen=True)
class Settings:
    directory: str = str(ROOT / "data")
    dark: bool = False
    auto_index: bool = False
    endpoint: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    key_name: str = "DEEPSEEK_API_KEY"
    geometry: str = ""
    english_search: bool = True
    advanced_rag: bool = True

    def validate(self):
        url = urlsplit(self.endpoint)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
            or any(c.isspace() for c in self.endpoint)
        ):
            raise ValueError("请填写不含凭据、参数或空格的 HTTPS API 地址")
        if url.port == 0:
            raise ValueError("端口无效")
        if not self.key_name.isidentifier() or not self.model.strip():
            raise ValueError("请填写模型名称和密钥环境变量名，无需输入密钥本身")
        if not Path(self.directory).is_absolute():
            raise ValueError("请选择绝对路径")

    @property
    def configured(self):
        return bool(os.getenv(self.key_name, "").strip())


def load(path):
    if not path.exists():
        return Settings()
    options = json.loads(path.read_text(encoding="utf8"))
    if (
        options.get("endpoint", "").rstrip("/")
        in ("https://api.deepseek.com", "https://api.deepseek.com/v1")
        and options.get("model") == "deepseek-chat"
    ):
        options["model"] = "deepseek-flash"
    cfg = Settings(**options)
    cfg.validate()
    return cfg


def save(path, cfg):
    cfg.validate()
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf8"
    )
    temp.replace(path)
