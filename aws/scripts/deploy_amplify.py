"""Verify C4 Poller -> EventBridge -> Planner pipeline and deploy web/dist zip to AWS Amplify Hosting."""

import argparse
import io
import json
import time
import urllib.request
import zipfile
from pathlib import Path

import boto3


def verify_ingestion_pipeline(region: str, table_name: str) -> None:
    lam = boto3.client("lambda", region_name=region)
    ddb = boto3.resource("dynamodb", region_name=region).Table(table_name)

    res = lam.invoke(
        FunctionName="baraat-dispatch-poller-staging",
        Payload=json.dumps({"weddingId": "101", "useMock": True, "publishEvents": True}).encode("utf-8"),
    )
    poller_out = json.loads(res["Payload"].read().decode("utf-8"))
    print("POLLER:", json.dumps(poller_out))

    time.sleep(5)
    plan = ddb.get_item(Key={"PK": "WED#101", "SK": "PLAN"}, ConsistentRead=True).get("Item", {})
    print("PLAN_AFTER_EVENTBRIDGE:", {"revision": int(plan.get("revision", 0)), "activePlanId": plan.get("activePlanId")})


def build_posix_zip(dist_dir: Path) -> bytes:
    """Create a zip archive with forward-slash POSIX paths so Amplify extracts subdirectories on Linux."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(dist_dir.rglob("*")):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(dist_dir).as_posix())
    return buf.getvalue()


def deploy_amplify_zip(region: str, app_name: str, branch_name: str, zip_bytes: bytes) -> str:
    amp = boto3.client("amplify", region_name=region)
    apps = amp.list_apps().get("apps", [])
    app = next((a for a in apps if a["name"] == app_name), None)
    if not app:
        app = amp.create_app(
            name=app_name,
            platform="WEB",
            customRules=[
                {
                    "source": "</^[^.]+$|\\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json)$)([^.]+$)/>",
                    "target": "/index.html",
                    "status": "200",
                }
            ],
        )["app"]

    app_id = app["appId"]
    default_domain = app["defaultDomain"]

    branches = amp.list_branches(appId=app_id).get("branches", [])
    if not any(b["branchName"] == branch_name for b in branches):
        amp.create_branch(appId=app_id, branchName=branch_name, stage="DEVELOPMENT")

    dep = amp.create_deployment(appId=app_id, branchName=branch_name)
    req = urllib.request.Request(dep["zipUploadUrl"], data=zip_bytes, method="PUT")
    with urllib.request.urlopen(req, timeout=60) as resp:
        assert resp.status in (200, 201), f"Upload failed: {resp.status}"

    amp.start_deployment(appId=app_id, branchName=branch_name, jobId=dep["jobId"])

    preview_url = f"https://{branch_name}.{default_domain}"
    for _ in range(25):
        job = amp.get_job(appId=app_id, branchName=branch_name, jobId=dep["jobId"])["job"]["summary"]
        if job["status"] in ("SUCCEED", "FAILED", "CANCELLED"):
            print("AMPLIFY_JOB:", job["status"], preview_url)
            return preview_url
        time.sleep(3)
    print("AMPLIFY_JOB: TIMEOUT", preview_url)
    return preview_url


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="ap-southeast-2")
    parser.add_argument("--table", default="baraat-dispatch-staging")
    parser.add_argument("--app", default="baraat-dispatch-staging")
    parser.add_argument("--branch", default="staging")
    parser.add_argument("--dist", default="web/dist")
    parser.add_argument("--verify-poller", action="store_true")
    args = parser.parse_args()

    if args.verify_poller:
        verify_ingestion_pipeline(args.region, args.table)

    dist_dir = Path(args.dist)
    if dist_dir.exists():
        zip_bytes = build_posix_zip(dist_dir)
        url = deploy_amplify_zip(args.region, args.app, args.branch, zip_bytes)
        with urllib.request.urlopen(url, timeout=15) as r:
            print("AMPLIFY_HTTP_STATUS:", r.status)


if __name__ == "__main__":
    main()
