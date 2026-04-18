"""
应用主入口

可直接运行 python -m src.main 启动 Flask Web 服务。
"""

from src.core.config import config
from src.web.app import create_app


def main():
    """启动质控标准CSP拦截引擎 Web 服务。"""
    app = create_app()
    app.run(
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        debug=config.FLASK_DEBUG
    )


if __name__ == "__main__":
    main()
