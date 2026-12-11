"""Cloud-agnostic lake and checkpoint URI helpers.

Local development uses ``/opt/project-data/<layer>``. Azure Databricks uses
one ADLS Gen2 filesystem per business layer, configured independently with
``BRONZE_BASE_URI``, ``SILVER_BASE_URI`` and ``GOLD_BASE_URI``. Each configured
URI is the root of that layer inside its filesystem (not the filesystem URI
for the whole lake). Checkpoints always use a separate URI.

``LAKE_BASE_URI`` remains a local/legacy fallback only. New cloud jobs should
set the layer-specific variables explicitly to prevent cross-layer routing.
"""

import os
from urllib.parse import urlsplit

DEFAULT_LOCAL_LAKE = "/opt/project-data"
LAYER_ENV_VARS = {
    "bronze": "BRONZE_BASE_URI",
    "silver": "SILVER_BASE_URI",
    "gold": "GOLD_BASE_URI",
    "quarantine": "QUARANTINE_BASE_URI",
}


def _strip_trailing_slash(uri):
    return str(uri).rstrip("/")


def lake_base_uri():
    """Return the generic lake root, primarily for local development."""
    return _strip_trailing_slash(os.getenv("LAKE_BASE_URI") or DEFAULT_LOCAL_LAKE)


def layer_base_uri(layer):
    """Resolve a layer root, preferring its dedicated URI over local fallback."""
    normalized = str(layer).strip("/").lower()
    if not normalized or "/" in normalized:
        raise ValueError("layer must be a single non-empty path segment")
    env_name = LAYER_ENV_VARS.get(normalized)
    configured = os.getenv(env_name) if env_name else None
    if configured:
        return _strip_trailing_slash(configured)
    generic_root = lake_base_uri()
    if is_remote_uri(generic_root):
        raise ValueError(
            f"{env_name} must be set explicitly for remote lake deployments; "
            "a shared LAKE_BASE_URI is not a safe layer default"
        )
    return generic_root + "/" + normalized


def checkpoint_base_uri():
    """Return the independent checkpoint root; cloud jobs must set it."""
    configured = os.getenv("CHECKPOINT_BASE_URI")
    if configured:
        return _strip_trailing_slash(configured)
    generic_root = lake_base_uri()
    if is_remote_uri(generic_root):
        raise ValueError(
            "CHECKPOINT_BASE_URI must be set explicitly for remote deployments"
        )
    return generic_root + "/checkpoints"


def lake_path(layer, *parts):
    """Join a layer root and child segments without corrupting URI schemes."""
    segments = [str(part).strip("/") for part in parts if str(part).strip("/")]
    return layer_base_uri(layer) + ("/" + "/".join(segments) if segments else "")


def checkpoint_path(*parts):
    segments = [str(part).strip("/") for part in parts if str(part).strip("/")]
    return checkpoint_base_uri() + ("/" + "/".join(segments) if segments else "")


def is_remote_uri(path):
    """True when ``path`` points at a remote object store rather than local disk."""
    return "://" in str(path)


def validate_bronze_stream_targets(
    bronze_uri,
    checkpoint_uri,
    storage_mode="local",
    expected_storage_account=None,
):
    """Fail closed when cloud Bronze is not routed directly to ADLS Gen2."""
    mode = str(storage_mode or "local").strip().lower()
    if mode == "local":
        return
    if mode != "azure":
        raise ValueError("BRONZE_STORAGE_MODE must be 'local' or 'azure'")

    parsed_bronze = urlsplit(str(bronze_uri or ""))
    parsed_checkpoint = urlsplit(str(checkpoint_uri or ""))
    for label, parsed in (
        ("BRONZE_BASE_URI", parsed_bronze),
        ("CHECKPOINT_BASE_URI", parsed_checkpoint),
    ):
        if parsed.scheme != "abfss" or not parsed.username or not parsed.hostname:
            raise ValueError(
                f"{label} must be a complete abfss://<filesystem>@<account>.dfs.core.windows.net/<root> URI in Azure mode"
            )
        if not parsed.hostname.endswith(".dfs.core.windows.net"):
            raise ValueError(
                f"{label} must target an ADLS Gen2 dfs.core.windows.net endpoint"
            )
        if not parsed.path or parsed.path == "/":
            raise ValueError(f"{label} must include an explicit lake root path")

    if parsed_bronze.username.lower() != "bronze":
        raise ValueError("BRONZE_BASE_URI must use the dedicated bronze filesystem")
    if parsed_checkpoint.username.lower() != "checkpoints":
        raise ValueError(
            "CHECKPOINT_BASE_URI must use the dedicated checkpoints filesystem"
        )
    if parsed_bronze.hostname.lower() != parsed_checkpoint.hostname.lower():
        raise ValueError(
            "Bronze and checkpoint URIs must target the same ADLS storage account"
        )
    if (
        expected_storage_account
        and parsed_bronze.hostname.lower()
        != f"{expected_storage_account.lower()}.dfs.core.windows.net"
    ):
        raise ValueError(
            "ADLS_ACCOUNT_NAME does not match the configured Bronze and checkpoint URIs"
        )
