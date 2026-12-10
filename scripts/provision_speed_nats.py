"""Provision and verify JetStream stores for SATA-Speed on a 3-node NATS cluster.

Runs once as an operational command (outside the Speed/Serving app lifecycle).
Never updates, purges, deletes, or recreates existing streams/buckets on mismatch.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import json
import os
import sys
import time
from typing import Any

import nats
from nats.js import api
from nats.js.errors import NotFoundError


DEFAULT_URLS = "nats://nats-a:4222,nats://nats-b:4222,nats://nats-c:4222"


@dataclass(frozen=True)
class ExpectedStreamSpec:
    stream_name: str
    kind: str  # "stream" | "kv"
    bucket_name: str | None
    subjects: tuple[str, ...]
    storage: api.StorageType
    num_replicas: int
    retention: api.RetentionPolicy
    max_age_sec: float  # 0.0 means no TTL
    discard: api.DiscardPolicy
    max_msg_size: int
    max_bytes: int
    max_msgs_per_subject: int  # -1 for unlimited, 1 for KV history=1
    allow_direct: bool | None = None


STORE_SPECS: tuple[ExpectedStreamSpec, ...] = (
    ExpectedStreamSpec(
        stream_name="SPEED_GPS",
        kind="stream",
        bucket_name=None,
        subjects=("speed.gps.*",),
        storage=api.StorageType.FILE,
        num_replicas=3,
        retention=api.RetentionPolicy.LIMITS,
        max_age_sec=3600.0,
        discard=api.DiscardPolicy.NEW,
        max_msg_size=1_048_576,  # 1 MiB
        max_bytes=536_870_912,  # 512 MiB
        max_msgs_per_subject=-1,
        allow_direct=None,
    ),
    ExpectedStreamSpec(
        stream_name="KV_SPEED_INCIDENTS",
        kind="kv",
        bucket_name="SPEED_INCIDENTS",
        subjects=("$KV.SPEED_INCIDENTS.>",),
        storage=api.StorageType.FILE,
        num_replicas=3,
        retention=api.RetentionPolicy.LIMITS,
        max_age_sec=0.0,  # no TTL
        discard=api.DiscardPolicy.NEW,
        max_msg_size=1_048_576,  # 1 MiB
        max_bytes=16_777_216,  # 16 MiB
        max_msgs_per_subject=1,
        allow_direct=True,
    ),
    ExpectedStreamSpec(
        stream_name="KV_SPEED_WORKERS",
        kind="kv",
        bucket_name="SPEED_WORKERS",
        subjects=("$KV.SPEED_WORKERS.>",),
        storage=api.StorageType.FILE,
        num_replicas=3,
        retention=api.RetentionPolicy.LIMITS,
        max_age_sec=20.0,  # 20s TTL managed by broker
        discard=api.DiscardPolicy.NEW,
        max_msg_size=65_536,  # 64 KiB
        max_bytes=16_777_216,  # 16 MiB
        max_msgs_per_subject=1,
        allow_direct=True,
    ),
)


def _norm_enum(value: Any) -> str:
    if hasattr(value, "value"):
        return str(value.value)
    return str(value)


def _norm_seconds(value: float | int | None) -> float:
    if value is None:
        return 0.0
    return float(value)


def _diff_stream_config(spec: ExpectedStreamSpec, actual: api.StreamConfig) -> list[str]:
    mismatches: list[str] = []

    actual_subjects = tuple(actual.subjects or ())
    if actual_subjects != spec.subjects:
        mismatches.append(f"subjects: expected {list(spec.subjects)!r}, got {list(actual_subjects)!r}")

    if _norm_enum(actual.storage) != _norm_enum(spec.storage):
        mismatches.append(f"storage: expected {_norm_enum(spec.storage)!r}, got {_norm_enum(actual.storage)!r}")

    if actual.num_replicas != spec.num_replicas:
        mismatches.append(f"num_replicas: expected {spec.num_replicas}, got {actual.num_replicas}")

    if _norm_enum(actual.retention) != _norm_enum(spec.retention):
        mismatches.append(f"retention: expected {_norm_enum(spec.retention)!r}, got {_norm_enum(actual.retention)!r}")

    actual_max_age = _norm_seconds(actual.max_age)
    if abs(actual_max_age - spec.max_age_sec) > 1e-6:
        mismatches.append(f"max_age: expected {spec.max_age_sec}s, got {actual_max_age}s")

    if _norm_enum(actual.discard) != _norm_enum(spec.discard):
        mismatches.append(f"discard: expected {_norm_enum(spec.discard)!r}, got {_norm_enum(actual.discard)!r}")

    if actual.max_msg_size != spec.max_msg_size:
        mismatches.append(f"max_msg_size: expected {spec.max_msg_size}, got {actual.max_msg_size}")

    if actual.max_bytes != spec.max_bytes:
        mismatches.append(f"max_bytes: expected {spec.max_bytes}, got {actual.max_bytes}")

    if actual.max_msgs_per_subject != spec.max_msgs_per_subject:
        mismatches.append(
            f"max_msgs_per_subject: expected {spec.max_msgs_per_subject}, got {actual.max_msgs_per_subject}"
        )

    if spec.allow_direct is not None and bool(actual.allow_direct) != spec.allow_direct:
        mismatches.append(f"allow_direct: expected {spec.allow_direct}, got {actual.allow_direct}")

    return mismatches


def _check_stream_health(
    spec: ExpectedStreamSpec,
    info: api.StreamInfo,
    require_all_replicas: bool = False,
) -> list[str]:
    cluster = info.cluster
    if cluster is None or not cluster.leader:
        return [f"{spec.stream_name}: cluster/leader unavailable (cluster={cluster!r})"]

    replicas = cluster.replicas or []
    current_followers = sum(1 for peer in replicas if peer.current and not peer.offline)
    current_voters = 1 + current_followers
    required_voters = spec.num_replicas if require_all_replicas else (spec.num_replicas // 2) + 1
    if current_voters < required_voters:
        replica_states = [
            f"{peer.name}:current={peer.current}:offline={peer.offline}:lag={peer.lag}" for peer in replicas
        ]
        return [
            f"{spec.stream_name}: insufficient healthy replicas "
            f"(leader={cluster.leader}, current_voters={current_voters}, "
            f"required_voters={required_voters}, replicas={replica_states})"
        ]
    return []


def _summarize_stream(spec: ExpectedStreamSpec, info: api.StreamInfo, action: str) -> dict[str, Any]:
    cluster = info.cluster
    replicas = []
    if cluster and cluster.replicas:
        for peer in cluster.replicas:
            replicas.append(
                {
                    "name": peer.name,
                    "current": peer.current,
                    "offline": peer.offline,
                    "lag": peer.lag,
                }
            )
    return {
        "name": info.config.name,
        "kind": spec.kind,
        "action": action,
        "created": info.created.isoformat() if info.created else None,
        "leader": cluster.leader if cluster else None,
        "replicas": replicas,
        "messages": info.state.messages,
        "bytes": info.state.bytes,
        "config": {
            "storage": _norm_enum(info.config.storage),
            "num_replicas": info.config.num_replicas,
            "retention": _norm_enum(info.config.retention),
            "max_age_sec": _norm_seconds(info.config.max_age),
            "discard": _norm_enum(info.config.discard),
            "subjects": list(info.config.subjects or ()),
            "max_msg_size": info.config.max_msg_size,
            "max_bytes": info.config.max_bytes,
            "max_msgs_per_subject": info.config.max_msgs_per_subject,
            "allow_direct": info.config.allow_direct,
        },
    }


async def _create_store(js: Any, spec: ExpectedStreamSpec) -> None:
    if spec.kind == "stream":
        cfg = api.StreamConfig(
            name=spec.stream_name,
            subjects=list(spec.subjects),
            retention=spec.retention,
            max_age=spec.max_age_sec,
            discard=spec.discard,
            storage=spec.storage,
            num_replicas=spec.num_replicas,
            max_msg_size=spec.max_msg_size,
            max_bytes=spec.max_bytes,
            max_msgs_per_subject=spec.max_msgs_per_subject,
        )
        await js.add_stream(cfg)
        return

    assert spec.bucket_name is not None
    kv_cfg = api.KeyValueConfig(
        bucket=spec.bucket_name,
        history=spec.max_msgs_per_subject,
        ttl=spec.max_age_sec if spec.max_age_sec > 0 else None,
        storage=spec.storage,
        replicas=spec.num_replicas,
        max_value_size=spec.max_msg_size,
        max_bytes=spec.max_bytes,
        direct=bool(spec.allow_direct),
    )
    await js.create_key_value(kv_cfg)


async def _wait_for_stream_health(
    js: Any,
    spec: ExpectedStreamSpec,
    require_all_replicas: bool,
    wait_sec: float,
) -> api.StreamInfo:
    deadline = time.monotonic() + wait_sec
    info = await js.stream_info(spec.stream_name)
    while _check_stream_health(spec, info, require_all_replicas=require_all_replicas) and time.monotonic() < deadline:
        await asyncio.sleep(0.2)
        info = await js.stream_info(spec.stream_name)
    return info


async def provision_and_verify(
    urls: list[str],
    user: str | None,
    password: str | None,
    verify_only: bool,
    timeout: float,
    require_all_replicas: bool = False,
) -> tuple[int, dict[str, Any]]:
    connect_kwargs: dict[str, Any] = {
        "servers": urls,
        "connect_timeout": min(timeout, 2.0),
        "allow_reconnect": True,
        "max_reconnect_attempts": 2,
        "reconnect_time_wait": 0.5,
    }
    if user:
        connect_kwargs["user"] = user
    if password:
        connect_kwargs["password"] = password

    nc = await nats.connect(**connect_kwargs)
    try:
        js = nc.jetstream(timeout=timeout)
        results: list[dict[str, Any]] = []
        errors: list[str] = []

        for spec in STORE_SPECS:
            action = "verified"
            try:
                info = await js.stream_info(spec.stream_name)
            except NotFoundError:
                if verify_only:
                    errors.append(f"{spec.stream_name}: missing in verify-only mode")
                    continue
                await _create_store(js, spec)
                info = await _wait_for_stream_health(
                    js,
                    spec,
                    require_all_replicas=require_all_replicas,
                    wait_sec=min(timeout, 5.0),
                )
                action = "created"

            mismatches = _diff_stream_config(spec, info.config)
            if mismatches:
                errors.append(f"{spec.stream_name}: config mismatch: {'; '.join(mismatches)}")
            errors.extend(_check_stream_health(spec, info, require_all_replicas=require_all_replicas))
            results.append(_summarize_stream(spec, info, action))

        payload = {
            "connected_url": nc.connected_url.geturl() if nc.connected_url else None,
            "verify_only": verify_only,
            "require_all_replicas": require_all_replicas,
            "stores": results,
            "errors": errors,
        }
        return (1 if errors else 0), payload
    finally:
        await nc.close()


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Provision and verify SATA-Speed NATS JetStream stores.")
    parser.add_argument(
        "--urls",
        default=os.environ.get("SPEED_NATS_URLS", DEFAULT_URLS),
        help="Comma-separated NATS seed URLs (env: SPEED_NATS_URLS)",
    )
    parser.add_argument(
        "--user",
        default=os.environ.get("SPEED_NATS_PROVISION_USER") or os.environ.get("SPEED_NATS_USER"),
        help="NATS provision username (env: SPEED_NATS_PROVISION_USER)",
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("SPEED_NATS_PROVISION_PASSWORD") or os.environ.get("SPEED_NATS_PASSWORD"),
        help="NATS provision password (env: SPEED_NATS_PROVISION_PASSWORD)",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify existing streams/buckets without creating missing ones.",
    )
    parser.add_argument(
        "--require-all-replicas",
        action="store_true",
        help="Require all configured replicas (3/3) to be current and online instead of quorum (2/3).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="JetStream request timeout in seconds (default: 10.0).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    urls = [u.strip() for u in str(args.urls).split(",") if u.strip()]
    if not urls:
        print(json.dumps({"errors": ["No NATS seed URLs provided"]}), file=sys.stderr)
        return 2

    try:
        code, payload = asyncio.run(
            provision_and_verify(
                urls=urls,
                user=args.user,
                password=args.password,
                verify_only=args.verify_only,
                timeout=args.timeout,
                require_all_replicas=args.require_all_replicas,
            )
        )
    except Exception as exc:
        print(json.dumps({"errors": [f"{type(exc).__name__}: {exc}"]}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(payload, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
