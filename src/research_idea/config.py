"""Project-local settings. Credentials are environment variable names, never values."""
from __future__ import annotations

import json
from pathlib import Path
import tomllib
from .search_scope import recent_defaults, config_scope
from .agent_models import GROUP_ROLES, PROVIDERS, REASONING_EFFORTS, TEAM_LABELS, effort_levels, grouped, validated_assignments

RESEARCH_TIMEOUT_S = 1200

DEFAULTS = {
    "backend": "codex", "model": "", "api_provider": "openai-compatible",
    "base_url": "https://api.openai.com/v1", "api_key_env": "OPENAI_API_KEY",
    "timeout_s": 180, "max_calls": 200, "max_seconds": 18000,
    "max_output_tokens": 8192, "api_max_tokens_field": "max_completion_tokens",
    "codex_bin": "codex", "codex_profile": "", "codex_fast": False, "reasoning_effort": "",
    "output_dir": "", "agent_models": {}, "agent_limits": {},
    "skill_paths": [], "skill_roots": [], "skill_max_chars": 48000, "builtin_skills": True,
    "max_candidates": 3, "max_rounds": 2, "max_papers": 6, "search_results_per_query": 20,
    "source_chars": 24000, "search_source": "arxiv", "auto_search": True, "multi_agent": True,
    "team_mode": "single", "group_max_calls": 0, "group_max_seconds": 0, "group_parallelism": 3,
    "deep_reading": True, "max_paper_read_chunks": 3, "max_followup_reads": 2,
    "search_date_mode": "rolling", "strategy_months": 12, "novelty_months": 6,
    "conference_policy": "latest",
    "search_venues": [], "fetch_full_text": True,
    "search_api_key_env": "", "constraints": "Resources unspecified; do not assume GPU access, model weights, logits, labels, or unlimited API budget.",
    **recent_defaults(),
}

PROVIDER_DEFAULTS = {
    "openai-compatible": {
        "base_url": "https://api.openai.com/v1", "api_key_env": "OPENAI_API_KEY",
    },
    "anthropic": {
        "base_url": "https://api.anthropic.com/v1", "api_key_env": "ANTHROPIC_API_KEY",
    },
}


def budget_key(cfg, key):
    return 'group_' + key if grouped(cfg) and key in {'max_calls', 'max_seconds'} else key


def limit(cfg, key):
    """0 is an explicit uncapped project budget in group mode only. Never persist infinity."""
    return cfg.get(budget_key(cfg, key), 0) or float('inf')


def limit_text(cfg, key, divisor=1):
    value = cfg.get(budget_key(cfg, key), 0)
    return f'{value / divisor:g}' if value else '∞'


def _validated_settings(supplied: dict) -> dict:
    """Resolve provider defaults only for absent keys, then validate all settings.

    Explicit endpoints and credential-variable names belong to the user. In
    particular, an empty credential-variable name is meaningful for local APIs.
    """
    unknown = set(supplied) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"Unknown configuration keys: {', '.join(sorted(unknown))}")
    data = {key: list(value) if isinstance(value, list) else value for key, value in DEFAULTS.items()}
    data.update(supplied)
    # Existing date-only projects retain their explicit window until opted in.
    if 'search_date_mode' not in supplied and any(key in supplied for key in ('search_since', 'search_until')):
        data['search_date_mode'] = 'fixed'
    if data['search_date_mode'] not in {'rolling', 'fixed'}:
        raise ValueError('search_date_mode must be rolling or fixed')
    if 'conference_policy' not in supplied and data['search_date_mode'] == 'fixed':
        data['conference_policy'] = 'window'
    if not isinstance(data['conference_policy'], str) or data['conference_policy'] not in {'latest', 'window'}:
        raise ValueError('conference_policy must be latest or window')
    for key in ('strategy_months', 'novelty_months'):
        if type(data[key]) is not int or not 1 <= data[key] <= 120:
            raise ValueError(key + ' must be an integer from 1 to 120')
    if data['novelty_months'] > data['strategy_months']:
        raise ValueError('novelty_months must not exceed strategy_months')
    for key in ("backend", "model", "api_provider", "base_url", "api_key_env",
                "api_max_tokens_field", "search_source", "search_api_key_env", "constraints",
                "codex_bin", "codex_profile", "reasoning_effort", "output_dir"):
        if not isinstance(data[key], str):
            raise ValueError(f"{key} must be a string")
    if not data["codex_bin"].strip() or "\x00" in data["codex_bin"]:
        raise ValueError("codex_bin must be a nonempty executable name or path")
    if "\x00" in data["codex_profile"]:
        raise ValueError("codex_profile must not contain a null character")
    if '\x00' in data['output_dir']:
        raise ValueError('output_dir must not contain a null character')
    for key in ("skill_paths", "skill_roots", "arxiv_categories"):
        if not isinstance(data[key], list) or any(
            not isinstance(value, str) or not value.strip() or "\x00" in value for value in data[key]
        ):
            raise ValueError(f"{key} must be a list of nonempty paths")
    if not isinstance(data["search_venues"], list) or any(
        not isinstance(value, str) or not value.strip() or "\x00" in value for value in data["search_venues"]
    ):
        raise ValueError("search_venues must be a list of nonempty venue names")
    if data["api_provider"] not in PROVIDER_DEFAULTS:
        raise ValueError("api_provider must be openai-compatible or anthropic")
    for key, value in PROVIDER_DEFAULTS[data["api_provider"]].items():
        if key not in supplied:
            data[key] = value
    if data["backend"] not in {*PROVIDERS, "demo"}:
        raise ValueError("backend must be one of " + ", ".join(PROVIDERS) + " or demo")
    from .agent_budget import validated_limits
    data['agent_limits'] = validated_limits(data['agent_limits'])
    data['agent_models'] = validated_assignments(data['agent_models'])
    if not isinstance(data['team_mode'], str) or data['team_mode'] not in TEAM_LABELS:
        raise ValueError('team_mode must be single or groups')
    if type(data['group_parallelism']) is not int or not 1 <= data['group_parallelism'] <= 5:
        raise ValueError('group_parallelism must be an integer from 1 to 5')
    for key in ('group_max_calls', 'group_max_seconds'):
        if type(data[key]) is not int or data[key] < 0:
            raise ValueError(f'{key} must be a nonnegative integer (0 means unlimited)')
    if data["reasoning_effort"] not in ("", *REASONING_EFFORTS):
        raise ValueError("reasoning_effort must be empty (inherit) or one of: " + ", ".join(REASONING_EFFORTS))
    if data["reasoning_effort"] and data["reasoning_effort"] not in effort_levels(data["backend"]):
        raise ValueError("reasoning_effort requires backend=codex or a supported Antigravity or DeepSeek effort; use --reasoning-effort inherit when switching backends")
    for key in ("timeout_s", "max_calls", "max_seconds", "max_candidates", "max_rounds",
                "max_papers", "search_results_per_query", "source_chars", "max_output_tokens", "skill_max_chars", "max_paper_read_chunks"):
        if isinstance(data[key], bool) or not isinstance(data[key], int) or data[key] <= 0:
            raise ValueError(f"{key} must be a positive integer")
    if data["search_results_per_query"] > 100:
        raise ValueError("search_results_per_query must not exceed 100")
    if data["max_candidates"] > 10 or data["max_rounds"] > 10 or data["max_papers"] > 100:
        raise ValueError("Maximum limits: 10 candidates, 10 rounds, 100 papers")
    if type(data["max_followup_reads"]) is not int or not 0 <= data["max_followup_reads"] <= 10:
        raise ValueError("max_followup_reads must be an integer from 0 to 10")
    if data["max_paper_read_chunks"] > 50:
        raise ValueError("max_paper_read_chunks must not exceed 50")
    for key in ("auto_search", "multi_agent", "builtin_skills", "fetch_full_text", "deep_reading", "codex_fast"):
        if not isinstance(data[key], bool):
            raise ValueError(f"{key} must be a boolean")
    if data["deep_reading"] and data["source_chars"] < 256:
        raise ValueError("deep_reading requires source_chars >= 256")
    config_scope(data)
    if data["search_source"] not in {"arxiv", "openalex", "hybrid"}:
        raise ValueError("search_source must be arxiv, openalex or hybrid")
    if data["search_venues"]:
        if "search_source" in supplied and data["search_source"] == "arxiv":
            raise ValueError("Venue filtering requires search_source='openalex'; arxiv does not verify conference venues")
        if data["search_source"] != "hybrid":
            data["search_source"] = "openalex"
    if data["api_max_tokens_field"] not in {"max_completion_tokens", "max_tokens"}:
        raise ValueError("api_max_tokens_field must be max_completion_tokens or max_tokens")
    return data


def load_config(project: Path) -> dict:
    path = project / "research.toml"
    supplied = {}
    if path.exists():
        with path.open("rb") as f:
            supplied = tomllib.load(f)
    settings = _validated_settings(supplied)
    # Multi-group launches are paused. Old projects stay readable, including
    # their role assignments. Never resume with unlimited or increased budgets.
    if grouped(settings):
        for key in ('max_calls', 'max_seconds'):
            cap = settings['group_' + key]
            if cap:
                settings[key] = min(settings[key], cap)
    settings['team_mode'] = 'single'
    return settings


def single_team_settings(config: dict) -> dict:
    """Only expose or inherit roles that can participate in a new study."""
    settings = dict(config)
    for key in ('agent_models', 'agent_limits'):
        settings[key] = {k: v for k, v in config[key].items() if k not in GROUP_ROLES}
    for key in ('group_max_calls', 'group_max_seconds', 'group_parallelism'):
        settings[key] = DEFAULTS[key]
    return settings


def write_config(project: Path, overrides: dict | None = None) -> None:
    settings = _validated_settings(overrides or {})
    lines = ["# Research-idea configuration. Put credentials in environment variables.",
             "# api_provider, base_url and api_key_env apply to the custom 'api' connection."]
    for key, value in settings.items():
        if key in ('agent_models', 'agent_limits'):
            continue
        if key.startswith('group_') and value == DEFAULTS[key]:
            continue
        literal = str(value).lower() if isinstance(value, bool) else json.dumps(value, ensure_ascii=False)
        lines.append(f"{key} = {literal}")
    for section in ('agent_models', 'agent_limits'):
        for role, choice in settings[section].items():
            lines.extend(['', f'[{section}.{role}]'])
            lines.extend(f'{key} = {json.dumps(value, ensure_ascii=False)}' for key, value in choice.items())
    (project / "research.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
