"""Configuration loading with strict secret hygiene."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env loader; only sets variables that are not already present."""
    env_path = path or (ROOT / ".env")
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_provider: str
    runtime_root: Path
    data_root: Path
    sandbox_mode: str
    execution_timeout_s: int
    max_retries: int = 2
    llm_reasoning_effort: str = ""
    browser_render_check: bool = True

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key.strip() and self.llm_base_url.strip())

    @property
    def arbitrary_code_execution_enabled(self) -> bool:
        return self.sandbox_mode == "container_verified"

    def redacted_summary(self) -> dict[str, object]:
        """Safe-to-log summary; never includes secret values."""
        return {
            "llm_configured": self.llm_configured,
            "llm_base_url": self.llm_base_url or None,
            "llm_model": self.llm_model,
            "llm_provider": self.llm_provider,
            "llm_reasoning_effort": self.llm_reasoning_effort or None,
            "sandbox_mode": self.sandbox_mode,
            "arbitrary_code_execution_enabled": self.arbitrary_code_execution_enabled,
            "execution_timeout_s": self.execution_timeout_s,
            "max_retries": self.max_retries,
            "browser_render_check": self.browser_render_check,
            "runtime_root": str(self.runtime_root),
            "data_root": str(self.data_root),
        }


def load_settings() -> Settings:
    load_dotenv()
    runtime = Path(os.environ.get("SCIFLOW_RUNTIME_ROOT", ".sciflow/runtime"))
    data = Path(os.environ.get("SCIFLOW_DATA_ROOT", "datasets/raw"))
    if not runtime.is_absolute():
        runtime = ROOT / runtime
    if not data.is_absolute():
        data = ROOT / data
    return Settings(
        llm_base_url=os.environ.get("SCIFLOW_LLM_BASE_URL", "https://api.openai.com/v1").strip(),
        llm_api_key=os.environ.get("SCIFLOW_LLM_API_KEY", "").strip(),
        llm_model=os.environ.get("SCIFLOW_LLM_MODEL", "gpt-4o-mini").strip(),
        llm_provider=os.environ.get("SCIFLOW_LLM_PROVIDER", "openai_compatible").strip(),
        llm_reasoning_effort=os.environ.get("SCIFLOW_LLM_REASONING_EFFORT", "").strip(),
        runtime_root=runtime,
        data_root=data,
        sandbox_mode=os.environ.get("SCIFLOW_SANDBOX_MODE", "fail_closed").strip(),
        execution_timeout_s=int(os.environ.get("SCIFLOW_EXECUTION_TIMEOUT_S", "20")),
        max_retries=int(os.environ.get("SCIFLOW_MAX_RETRIES", "2")),
        browser_render_check=os.environ.get("SCIFLOW_BROWSER_RENDER_CHECK", "1").strip().lower() not in {"0", "false", "no", "off"},
    )
