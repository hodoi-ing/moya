"""모야 (moya) — "wait, what is this?!"

A zero-dependency checker for the things AI coding agents invent: packages that
do not exist on npm or PyPI, Docker images that were never published, CDN
scripts that load nothing, GitHub Actions that are not repositories, and
documentation links that are dead.

The public entry point is :func:`moya.cli.main`.
"""

__version__ = "0.4.0"
__all__ = ["__version__"]
