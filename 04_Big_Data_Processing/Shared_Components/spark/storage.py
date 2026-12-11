"""URI-aware filesystem operations for local and Databricks Serverless lake paths.

Remote ADLS operations use the notebook-provided dbutils.fs API. Spark Connect
does not expose SparkContext/JVM, so Hadoop FileSystem access is intentionally
not used by this module.
"""

from __future__ import annotations

import json
import os
import posixpath
import uuid
from pathlib import Path
from typing import Any

_DBUTILS = None


def configure_dbutils(dbutils: Any) -> None:
    """Inject the Databricks notebook dbutils object for remote filesystem I/O."""
    global _DBUTILS
    if dbutils is None or not hasattr(dbutils, "fs"):
        raise ValueError("A Databricks dbutils.fs object is required")
    _DBUTILS = dbutils


def join_path(base: str, *parts: str) -> str:
    """Join URI/path segments without damaging a URI scheme."""
    cleaned = [str(part).strip("/") for part in parts if str(part).strip("/")]
    return (
        posixpath.join(str(base).rstrip("/"), *cleaned)
        if cleaned
        else str(base).rstrip("/")
    )


def _local_path(path: str) -> bool:
    return "://" not in str(path)


def _remote_fs():
    if _DBUTILS is None:
        raise RuntimeError(
            "Remote filesystem access requires configure_dbutils(dbutils) "
            "before starting the Serverless pipeline"
        )
    return _DBUTILS.fs


def exists(spark: Any, path: str) -> bool:
    if _local_path(path):
        return Path(path).exists()
    if spark is None:
        raise ValueError("Remote filesystem operations require a SparkSession")
    fs = _remote_fs()
    clean = str(path).rstrip("/")
    parent, name = posixpath.split(clean)
    try:
        return any(item.name.rstrip("/") == name for item in fs.ls(parent or clean))
    except Exception:
        try:
            fs.ls(clean)
            return True
        except Exception:
            return False


def ensure_directory(spark: Any, path: str) -> None:
    if _local_path(path):
        Path(path).mkdir(parents=True, exist_ok=True)
        return
    if not _remote_fs().mkdirs(str(path)):
        # mkdirs may return False when the directory already exists.
        if not exists(spark, path):
            raise OSError(f"Could not create lake directory: {path}")


def write_text_atomic(spark: Any, destination: str, content: str) -> None:
    """Publish a small text object using a same-directory temporary object.

    dbutils.fs.mv is copy/delete on cloud storage, not a transactional ADLS
    rename. Consumers must treat the final object as published only after mv
    succeeds. Existing deterministic destinations are idempotent no-ops.
    """
    if _local_path(destination):
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            return
        temp = target.with_name(f".{target.name}.tmp-{uuid.uuid4().hex}")
        try:
            with temp.open("x", encoding="utf-8") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, target)
        finally:
            if temp.exists():
                temp.unlink()
        return

    fs = _remote_fs()
    parent = posixpath.dirname(destination.rstrip("/"))
    name = posixpath.basename(destination.rstrip("/"))
    temporary = join_path(parent, f".{name}.tmp-{uuid.uuid4().hex}")
    fs.mkdirs(parent)
    if exists(spark, destination):
        return
    try:
        fs.put(temporary, content, False)
        if exists(spark, destination):
            fs.rm(temporary)
            return
        if not fs.mv(temporary, destination):
            raise OSError(f"Could not publish text object: {destination}")
    finally:
        if exists(spark, temporary):
            fs.rm(temporary)


def write_json_atomic(spark: Any, destination: str, payload: dict) -> None:
    write_text_atomic(
        spark,
        destination,
        json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str) + "\n",
    )
