"""
CLI入口模块

提供 qsce 命令行工具入口点。
"""

import click

from .verify_order import verify_order
from .batch_verify import batch_verify
from .rule_management import rule_management
from .serve import serve


@click.group()
@click.version_option(version="1.0.0", prog_name="qsce")
def main():
    """
    质控标准CSP拦截引擎（Quality Standard CSP Enforcer）

    用于验证医嘱是否违反单病种质量管理考核标准。
    """
    pass


# 注册子命令
main.add_command(verify_order)
main.add_command(batch_verify)
main.add_command(rule_management)
main.add_command(serve)


if __name__ == "__main__":
    main()
