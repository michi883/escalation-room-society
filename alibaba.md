# Alibaba Cloud Deployment Proof

This file is the repository proof artifact for the Alibaba Cloud deployment review. It embeds screenshots of the deployed app and Alibaba Cloud Workbench, and links to code/config files that demonstrate Alibaba Cloud Function Compute and Qwen/DashScope API usage.

## Running Deployment

Public Alibaba Cloud Function Compute endpoint:

http://escalation-room-society.fcv3.5285681446572612.us-west-1.fc.devsapp.net

Verified on July 7, 2026:

- `GET /healthz` returned `{"ok": true}`.
- `GET /api/mode` returned live mode using `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`.
- `GET /api/providers` returned backend provider data from the deployed service.

Deployment details shown in Alibaba Cloud Workbench:

- Alibaba Cloud service: Function Compute 3.0.
- Region: `us-west-1` / US Silicon Valley.
- Function: `escalation-room-society`.
- Runtime: `custom.debian10` with Python 3.10.
- Startup command: `python3 -m uvicorn backend.api:app --host 0.0.0.0 --port 9000`.
- Trigger: anonymous HTTP trigger with a custom domain route.

## Code Files Demonstrating Alibaba Cloud Services and APIs

- [s.yaml](s.yaml): Serverless Devs / Alibaba Cloud Function Compute 3.0 deployment manifest for the backend. It declares the `us-west-1` region, `escalation-room-society` function, HTTP trigger, custom domain, runtime, startup command, and Qwen environment variables.
- [backend/qwen_client.py](backend/qwen_client.py): Qwen/DashScope client code using Alibaba Cloud Model Studio's OpenAI-compatible endpoint.
- [scripts/render_fc_manifest.py](scripts/render_fc_manifest.py): Deployment helper that reads local environment variables and renders a temporary Function Compute manifest with Qwen credentials for deployment.
- [backend/api.py](backend/api.py): FastAPI backend served by Function Compute, including `/healthz`, `/api/mode`, `/api/providers`, and the investigation streaming endpoint.

## Screenshot: Deployed App Running on Alibaba Cloud

The app is loaded from the Alibaba Cloud Function Compute custom domain and shows `LIVE - Qwen on Alibaba Cloud`.

![Deployed app running on Alibaba Cloud](home.png)

## Screenshot: Alibaba Cloud Workbench / Function Compute

The Workbench screenshot shows the deployed `escalation-room-society` Function Compute resource in `us-west-1`, including the HTTP trigger, custom domain, runtime, and startup command.

![Alibaba Cloud Function Compute Workbench showing escalation-room-society](workbench.png)
