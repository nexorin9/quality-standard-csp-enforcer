"""
配置管理模块

从环境变量加载配置，支持 .env 文件。
"""

import os
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
    HAS_DOTENV = True
except ImportError:
    HAS_DOTENV = False


class Config:
    """
    应用配置类

    从环境变量加载配置，支持以下配置项：
    - LOG_LEVEL: 日志级别
    - FLASK_HOST: Flask 监听地址
    - FLASK_PORT: Flask 监听端口
    - FLASK_DEBUG: Flask Debug 模式
    - RULE_FILE_PATH: 规则库文件路径
    - DATA_DIR: 数据目录
    - WEBHOOK_URL: Webhook 告警 URL
    - WEBHOOK_RETRY: Webhook 重试次数
    - CACHE_TTL: 批量验证缓存有效期 (秒)
    """

    _instance: Optional["Config"] = None
    _loaded: bool = False

    def __new__(cls) -> "Config":
        """单例模式，确保配置只加载一次"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not Config._loaded:
            self._load_env()
            self._load_config()
            Config._loaded = True

    def _load_env(self) -> None:
        """加载 .env 文件（如果存在）"""
        if not HAS_DOTENV:
            return

        # 尝试从多个位置加载 .env 文件
        env_paths = [
            Path(".env"),
            Path(__file__).parent.parent.parent / ".env",  # 项目根目录
        ]

        for env_path in env_paths:
            if env_path.exists():
                load_dotenv(env_path)
                break

    def _load_config(self) -> None:
        """从环境变量加载配置"""
        # 日志级别
        self.LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
        if self.LOG_LEVEL not in ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]:
            self.LOG_LEVEL = "INFO"

        # Flask 配置
        self.FLASK_HOST = os.environ.get("FLASK_HOST", "127.0.0.1")
        self.FLASK_PORT = int(os.environ.get("FLASK_PORT", "5000"))
        self.FLASK_DEBUG = os.environ.get("FLASK_DEBUG", "false").lower() in ("true", "1", "yes")

        # 规则库文件路径
        self.RULE_FILE_PATH = os.environ.get("RULE_FILE_PATH", "rules/single_disease_qc_rules.json")

        # 数据目录
        self.DATA_DIR = os.environ.get("DATA_DIR", "data")

        # Webhook 配置
        self.WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")
        self.WEBHOOK_RETRY = int(os.environ.get("WEBHOOK_RETRY", "3"))
        if self.WEBHOOK_RETRY < 0:
            self.WEBHOOK_RETRY = 0

        # 缓存配置
        self.CACHE_TTL = int(os.environ.get("CACHE_TTL", "300"))
        if self.CACHE_TTL < 0:
            self.CACHE_TTL = 300

    @classmethod
    def reset(cls) -> None:
        """重置配置（用于测试）"""
        cls._instance = None
        cls._loaded = False

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """获取配置值（支持直接访问环境变量）"""
        return os.environ.get(key, default)

    def is_debug(self) -> bool:
        """是否 Debug 模式"""
        return self.FLASK_DEBUG

    def is_webhook_enabled(self) -> bool:
        """是否启用了 Webhook"""
        return bool(self.WEBHOOK_URL)

    def get_rule_file_path(self, base_dir: Optional[Path] = None) -> Path:
        """获取规则库文件完整路径"""
        rule_path = Path(self.RULE_FILE_PATH)
        if rule_path.is_absolute():
            return rule_path
        if base_dir is None:
            base_dir = Path(__file__).parent.parent.parent
        return base_dir / rule_path

    def get_data_dir(self, base_dir: Optional[Path] = None) -> Path:
        """获取数据目录完整路径"""
        data_path = Path(self.DATA_DIR)
        if data_path.is_absolute():
            return data_path
        if base_dir is None:
            base_dir = Path(__file__).parent.parent.parent
        return base_dir / data_path

    def to_dict(self) -> dict:
        """导出配置为字典（不含敏感信息）"""
        return {
            "LOG_LEVEL": self.LOG_LEVEL,
            "FLASK_HOST": self.FLASK_HOST,
            "FLASK_PORT": self.FLASK_PORT,
            "FLASK_DEBUG": self.FLASK_DEBUG,
            "RULE_FILE_PATH": self.RULE_FILE_PATH,
            "DATA_DIR": self.DATA_DIR,
            "WEBHOOK_URL": "***" if self.WEBHOOK_URL else "",
            "WEBHOOK_RETRY": self.WEBHOOK_RETRY,
            "CACHE_TTL": self.CACHE_TTL,
        }


# 全局配置实例
config = Config()
