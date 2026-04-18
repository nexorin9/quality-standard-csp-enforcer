"""
质控标准CSP实时拦截引擎

将单病种质量管理考核标准中的禁止类条款建模为CSP约束，
在医嘱开立时实时返回是否违反约束。
"""

from setuptools import setup, find_packages

setup(
    name="quality-standard-csp-enforcer",
    version="0.1.0",
    description="单病种质控标准CSP实时拦截引擎",
    long_description=open("README.md", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    author="",
    author_email="",
    url="",
    packages=find_packages(),
    include_package_data=True,
    install_requires=[
        "python-constraint>=1.4.0",
        "click>=8.0.0",
        "flask>=2.3.0",
        "pandas>=2.0.0",
        "jsonschema>=4.17.0",
    ],
    entry_points={
        "console_scripts": [
            "qsce=src.cli.__main__:main",
        ],
    },
    python_requires=">=3.9",
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Healthcare Industry",
        "Topic :: Scientific/Engineering :: Medical Science Apps.",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
)
