"""
实时拦截Web服务CLI命令

启动Flask Web服务器，提供医嘱实时验证API和WebSocket实时推送。
"""

import click
import sys
from pathlib import Path

# 确保项目根目录在 Python 路径中
_project_root = Path(__file__).resolve().parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


@click.command()
@click.option(
    "--host",
    default="127.0.0.1",
    help="服务器监听地址（默认：127.0.0.1）"
)
@click.option(
    "--port",
    default=5000,
    type=int,
    help="服务器监听端口（默认：5000）"
)
@click.option(
    "--debug",
    is_flag=True,
    default=False,
    help="启用调试模式"
)
def serve(host: str, port: int, debug: bool):
    """
    启动质控标准CSP拦截引擎Web服务

    提供医嘱实时验证API和WebSocket实时推送。

    示例：

        qsce serve                    # 启动服务（默认 127.0.0.1:5000）
        qsce serve --host 0.0.0.0    # 监听所有地址
        qsce serve --port 8080        # 使用8080端口
        qsce serve --debug            # 启用调试模式
    """
    try:
        from src.web.app import create_app, socketio
    except ImportError:
        click.echo("错误：无法导入 Flask 应用，请确保 src/web/app.py 已创建。", err=True)
        sys.exit(1)

    app = create_app()

    click.echo("=" * 50)
    click.echo("  质控标准CSP拦截引擎 - Web服务")
    click.echo("=" * 50)
    click.echo(f"  服务地址: http://{host}:{port}")
    click.echo(f"  调试模式: {'开启' if debug else '关闭'}")
    click.echo("-" * 50)
    click.echo("  API端点：")
    click.echo("    POST /api/verify-order  - 验证单条医嘱")
    click.echo("    POST /api/batch-verify  - 批量验证")
    click.echo("    GET  /api/rules         - 获取规则列表")
    click.echo("    GET  /health             - 健康检查")
    click.echo("-" * 50)
    click.echo("  WebSocket端点：")
    click.echo("    SocketIO /ws/verify      - 实时验证推送")
    click.echo("-" * 50)
    click.echo("  Web页面：")
    click.echo(f"    http://{host}:{port}/              - 医嘱验证表单")
    click.echo(f"    http://{host}:{port}/batch          - 批量验证")
    click.echo(f"    http://{host}:{port}/rules          - 规则库管理")
    click.echo("=" * 50)
    click.echo("")

    socketio.run(app, host=host, port=port, debug=debug)


if __name__ == "__main__":
    serve()
