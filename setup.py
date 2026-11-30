from setuptools import setup, find_packages

setup(
    name="range-provisioner",
    version="2.0.0",
    description="Cyber Range Orchestration Platform for OpenStack Heat, Swift, and Apache Guacamole",
    author="Marcus Corulli",
    packages=find_packages(),
    include_package_data=True,
    package_data={
        "": ["*.yaml", "*.yml", "*.sh"],
    },
    install_requires=[
        "openstacksdk>=4.0.0",
        "guacamole-api-wrapper>=0.1.0",
        "requests>=2.28.0",
        "pyyaml>=6.0",
        "jinja2>=3.1.0",
        "colorama>=0.4.6",
        "click>=8.0.0",
        "rich>=13.0.0",
        "pydantic>=2.5.0",
    ],
    extras_require={
        "dev": [
            "pytest>=8.0.0",
            "pytest-cov>=4.0.0",
        ]
    },
    entry_points={
        "console_scripts": [
            "range-provisioner=src.cli:cli",
            "provisioner=src.cli:cli",
        ],
    },
)