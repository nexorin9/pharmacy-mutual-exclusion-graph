"""Setup script for pharmacy-mutual-exclusion-graph"""

from setuptools import setup, find_packages

setup(
    name="pharmacy-mutual-exclusion-graph",
    version="0.1.0",
    description="药房处方互斥知识图谱检测引擎",
    author="Auto Research",
    packages=find_packages(),
    install_requires=[
        "networkx>=3.0",
        "rich>=13.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0",
            "pytest-cov>=4.0",
        ],
    },
    python_requires=">=3.8",
)