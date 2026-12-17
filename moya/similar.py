"""Typosquatting hints — "did you mean …?" when a name does not exist.

An AI that invents a package usually invents a *near miss* of a real one:
``requests3``, ``reqeusts``, ``python-dotenvv``.  For a beginner the useful
part is not "not found" but the real name that was probably meant, so this
module keeps a short hand-curated list of popular packages per ecosystem and
finds the closest ones with a Damerau-Levenshtein (optimal string alignment)
distance.

Two rules:

* Only ever called for a name that is **confirmed missing**, so the hint can
  never accuse a real package of being a typo.
* A hint is a question (``Did you mean …?``), never a verdict.
"""

from __future__ import annotations

# Popular PyPI distributions (the *distribution* name, as written in
# requirements.txt / pyproject.toml — not the import name).
POPULAR_PYPI: tuple[str, ...] = (
    "requests",
    "urllib3",
    "certifi",
    "charset-normalizer",
    "idna",
    "setuptools",
    "wheel",
    "pip",
    "packaging",
    "six",
    "python-dateutil",
    "pyyaml",
    "numpy",
    "pandas",
    "scipy",
    "matplotlib",
    "seaborn",
    "scikit-learn",
    "tensorflow",
    "torch",
    "transformers",
    "openai",
    "anthropic",
    "langchain",
    "tqdm",
    "rich",
    "click",
    "typer",
    "flask",
    "django",
    "fastapi",
    "uvicorn",
    "gunicorn",
    "starlette",
    "pydantic",
    "sqlalchemy",
    "alembic",
    "psycopg2-binary",
    "pymongo",
    "redis",
    "boto3",
    "botocore",
    "httpx",
    "aiohttp",
    "beautifulsoup4",
    "lxml",
    "scrapy",
    "selenium",
    "playwright",
    "pytest",
    "pytest-asyncio",
    "coverage",
    "black",
    "ruff",
    "flake8",
    "isort",
    "mypy",
    "pylint",
    "pre-commit",
    "twine",
    "build",
    "virtualenv",
    "pipenv",
    "poetry",
    "hatch",
    "nox",
    "tox",
    "jinja2",
    "markupsafe",
    "werkzeug",
    "pillow",
    "opencv-python",
    "moviepy",
    "pydub",
    "librosa",
    "plotly",
    "streamlit",
    "gradio",
    "djangorestframework",
    "xlsxwriter",
    "openpyxl",
    "python-docx",
    "python-pptx",
    "pypdf",
    "pdfplumber",
    "reportlab",
    "cryptography",
    "pyjwt",
    "passlib",
    "bcrypt",
    "python-dotenv",
    "loguru",
    "sentry-sdk",
    "celery",
    "rq",
    "paramiko",
    "docker",
    "kubernetes",
    "python-telegram-bot",
    "discord.py",
    "tweepy",
    "slack-sdk",
    "stripe",
    "pygithub",
    "gitpython",
    "attrs",
    "typing-extensions",
    "tomli",
    "orjson",
    "msgpack",
    "protobuf",
    "grpcio",
    "websockets",
    "python-socketio",
    "asyncpg",
    "elasticsearch",
    "prometheus-client",
    "python-multipart",
    "email-validator",
    "marshmallow",
    "jsonschema",
    "tenacity",
    "cachetools",
    "pytz",
    "arrow",
    "humanize",
    "faker",
    "hypothesis",
    "freezegun",
    "responses",
    "python-slugify",
    "pymupdf",
    "mysqlclient",
    "pywin32",
    "pyzmq",
    "httplib2",
    "graphql-core",
    "aiosqlite",
    "motor",
)

# Popular npm packages (as written in package.json / import statements).
POPULAR_NPM: tuple[str, ...] = (
    "react",
    "react-dom",
    "next",
    "vue",
    "nuxt",
    "svelte",
    "express",
    "koa",
    "fastify",
    "axios",
    "node-fetch",
    "lodash",
    "lodash-es",
    "underscore",
    "ramda",
    "moment",
    "dayjs",
    "date-fns",
    "chalk",
    "debug",
    "dotenv",
    "commander",
    "yargs",
    "inquirer",
    "ora",
    "fs-extra",
    "glob",
    "minimatch",
    "semver",
    "uuid",
    "nanoid",
    "classnames",
    "clsx",
    "styled-components",
    "tailwindcss",
    "postcss",
    "autoprefixer",
    "sass",
    "less",
    "webpack",
    "vite",
    "rollup",
    "esbuild",
    "typescript",
    "ts-node",
    "tsx",
    "eslint",
    "prettier",
    "jest",
    "vitest",
    "mocha",
    "chai",
    "sinon",
    "cypress",
    "puppeteer",
    "three",
    "d3",
    "chart.js",
    "recharts",
    "redux",
    "mobx",
    "zustand",
    "react-router-dom",
    "react-hook-form",
    "formik",
    "yup",
    "zod",
    "joi",
    "mongoose",
    "sequelize",
    "typeorm",
    "knex",
    "pg",
    "mysql2",
    "sqlite3",
    "ioredis",
    "socket.io",
    "ws",
    "jsonwebtoken",
    "bcryptjs",
    "passport",
    "cors",
    "helmet",
    "morgan",
    "body-parser",
    "multer",
    "nodemailer",
    "sharp",
    "marked",
    "markdown-it",
    "highlight.js",
    "dompurify",
    "cheerio",
    "jsdom",
    "papaparse",
    "exceljs",
    "archiver",
    "js-yaml",
    "ajv",
    "minimist",
    "rimraf",
    "concurrently",
    "nodemon",
    "pm2",
    "serve",
    "http-server",
    "swr",
    "jotai",
    "framer-motion",
    "@babel/core",
    "@babel/preset-env",
    "@reduxjs/toolkit",
    "@prisma/client",
    "@tanstack/react-query",
    "@angular/core",
    "@nestjs/core",
    "@sveltejs/kit",
    "@playwright/test",
    "@storybook/react",
    "@emotion/react",
    "@types/node",
    "@types/react",
    "@types/express",
)

POPULAR: dict[str, tuple[str, ...]] = {"pypi": POPULAR_PYPI, "npm": POPULAR_NPM}

#: No real package name is longer than this; a longer one is not worth the
#: edit-distance work (and keeps the hint engine linear-time in practice).
MAX_NAME_LENGTH = 64


def osa_distance(left: str, right: str) -> int:
    """Damerau-Levenshtein distance (optimal string alignment).

    Counts an insertion, deletion, substitution or a swap of two neighbouring
    characters as one edit, which is exactly how a typo happens.
    """

    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)

    rows = len(left) + 1
    columns = len(right) + 1
    table = [[0] * columns for _ in range(rows)]
    for row in range(rows):
        table[row][0] = row
    for column in range(columns):
        table[0][column] = column

    for row in range(1, rows):
        for column in range(1, columns):
            cost = 0 if left[row - 1] == right[column - 1] else 1
            table[row][column] = min(
                table[row - 1][column] + 1,  # deleted a character
                table[row][column - 1] + 1,  # inserted a character
                table[row - 1][column - 1] + cost,  # replaced a character
            )
            if (
                row > 1
                and column > 1
                and left[row - 1] == right[column - 2]
                and left[row - 2] == right[column - 1]
            ):
                table[row][column] = min(table[row][column], table[row - 2][column - 2] + 1)
    return table[len(left)][len(right)]


def _pairs(target: str, popular: str) -> list[tuple[str, str]]:
    """What to measure: the whole name, plus the part after a scope on both sides."""

    pairs = [(target, popular)]
    if "/" in target and "/" in popular:
        pairs.append((target.rsplit("/", 1)[1], popular.rsplit("/", 1)[1]))
    return pairs


def _allowed_distance(name: str) -> int:
    """How far a name may be from a real one before a hint would be noise."""

    core = name.rsplit("/", 1)[-1]
    if len(core) <= 2:
        return 0
    if len(core) == 3:
        return 1
    return 2


def similar_names(name: str, ecosystem: str, limit: int = 2) -> list[tuple[int, str]]:
    """Popular names close to ``name``, nearest first (distance, name)."""

    table = POPULAR.get(ecosystem.strip().lower())
    target = name.strip().lower()
    if not table or not target or len(target) > MAX_NAME_LENGTH:
        return []
    allowed = _allowed_distance(target)
    if allowed <= 0:
        return []

    scored: list[tuple[int, int, str]] = []
    for rank, popular in enumerate(table):
        lowered = popular.lower()
        if lowered == target:
            continue
        distance = min(
            osa_distance(left, right) for left, right in _pairs(target, lowered)
        )
        if 0 < distance <= allowed:
            scored.append((distance, rank, popular))
    scored.sort()
    return [(distance, popular) for distance, _rank, popular in scored[:limit]]


def suggest(name: str, ecosystem: str, limit: int = 2) -> list[str]:
    """``["requests"]`` for ``reqeusts`` — empty when nothing is close."""

    return [popular for _distance, popular in similar_names(name, ecosystem, limit=limit)]
