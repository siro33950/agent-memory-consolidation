from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).parent.parent

_config: dict | None = None


def load_config() -> dict:
    global _config
    if _config is None:
        with open(PROJECT_ROOT / "config.yaml") as f:
            _config = yaml.safe_load(f)
    return _config


def vault_root() -> Path:
    return Path(load_config()["vault"]["root"])


def daily_dir() -> Path:
    return vault_root() / load_config()["vault"]["daily_dir"]


def literature_dir() -> Path:
    return vault_root() / load_config()["vault"]["literature_dir"]


def permanent_dir() -> Path:
    return vault_root() / load_config()["vault"]["permanent_dir"]


def structure_dir() -> Path:
    return vault_root() / load_config()["vault"]["structure_dir"]


def state_dir() -> Path:
    d = PROJECT_ROOT / "data" / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d


def prompts_dir() -> Path:
    return PROJECT_ROOT / "prompts"
