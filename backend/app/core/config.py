"""Application settings, read from environment variables / backend/.env."""

import ctypes
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = BACKEND_DIR / '.env'


def _format_env_value(value: str) -> str:
    if value == '' or any(ch.isspace() or ch in '#"\'$\\' for ch in value) or '\n' in value or '\r' in value:
        escaped = value.replace('\\', '\\\\').replace('"', '\\"').replace('\r', '').replace('\n', '\\n')
        return f'"{escaped}"'
    return value


def update_env_vars(updates: dict[str, str], env_path: Path | None = None) -> None:
    """Update or append multiple key=value pairs in `.env`, preserving other lines and Windows hidden bit."""
    target = env_path or ENV_FILE
    lines = target.read_text(encoding='utf-8').splitlines() if target.is_file() else []

    remaining = {key: f'{key}={_format_env_value(val)}' for key, val in updates.items()}
    seen: set[str] = set()
    out: list[str] = []

    for line in lines:
        stripped = line.lstrip()
        matched_key = next((k for k in remaining if stripped.startswith(f'{k}=')), None)
        if matched_key is not None:
            if matched_key not in seen:
                out.append(remaining[matched_key])
                seen.add(matched_key)
        else:
            out.append(line)

    for key, formatted in remaining.items():
        if key not in seen:
            out.append(formatted)

    target.parent.mkdir(parents=True, exist_ok=True)
    content = '\n'.join(out) + '\n'

    # Windows rejects open(..., 'w') on files with FILE_ATTRIBUTE_HIDDEN (0x02).
    # Clear the hidden bit only for the write, then restore original attributes.
    restore_attrs = None
    if os.name == 'nt' and target.exists():
        attrs = ctypes.windll.kernel32.GetFileAttributesW(str(target))
        if attrs != -1 and (attrs & 0x02):
            restore_attrs = attrs
            ctypes.windll.kernel32.SetFileAttributesW(str(target), attrs & ~0x02)
    try:
        target.write_text(content, encoding='utf-8')
    finally:
        if restore_attrs is not None:
            ctypes.windll.kernel32.SetFileAttributesW(str(target), restore_attrs)


def update_env_var(key: str, value: str, env_path: Path | None = None) -> None:
    update_env_vars({key: value}, env_path=env_path)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

    postgres_host: str = 'localhost'
    postgres_port: int = 5432
    postgres_db: str
    postgres_user: str
    postgres_password: str

    jwt_secret: str
    jwt_algorithm: str = 'HS256'
    access_token_minutes: int = 15
    refresh_token_days: int = 7

    cookie_secure: bool = False
    refresh_cookie_name: str = 'admin_panel_refresh'
    cors_origins: str = 'http://localhost:5173,http://127.0.0.1:5173'
    login_rate_limit_max: int = 5
    login_rate_limit_window_seconds: int = 60
    upload_dir: str = 'uploads'
    max_upload_mb: int = 20

    admin_username: str = 'admin'
    admin_full_name: str = 'Administrator'
    admin_email: str = ''
    admin_default_password: str

    # Active Directory / Domain (all stored in backend/.env, never in PostgreSQL)
    ad_dc_host: str = ''
    ad_dc_backup: str = ''
    ad_port: int = 636
    ad_security: str = 'ldaps'
    ad_verify_cert: bool = False
    ad_ca_cert: str = ''
    ad_timeout: int = 10
    ad_domain: str = ''
    ad_netbios: str = ''
    ad_managed_ous: str = ''
    ad_bind_user: str = ''
    ad_bind_password: str = ''
    ad_upn_suffix: str = ''
    ad_default_ou: str = ''
    ad_logon_format: str = '{first}.{last}'
    ad_password_min_length: int = 8
    ad_must_change: bool = True
    ad_enable_new: bool = True

    @property
    def database_url(self) -> str:
        """Built from parts so the password never appears in a committed file."""
        return (
            f'postgresql+psycopg://{self.postgres_user}:{self.postgres_password}'
            f'@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}'
        )

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(',') if origin.strip()]

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        return path if path.is_absolute() else BACKEND_DIR / path


settings = Settings()
