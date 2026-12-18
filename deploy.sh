#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
if [ -z "$PROJECT_ID" ] || [ "$PROJECT_ID" = "(unset)" ]; then
  echo "请先设置 GCP 项目 ID，例如：gcloud config set project YOUR_PROJECT_ID"
  exit 1
fi

REGION="us-central1"
SERVICE_NAME="ai-token-radar"
SCHEDULER_JOB="daily-ai-token-radar-refresh"
SHEET_ID="1q-wmqatml6SuGOvxeb6uFxS5W43yRE6j38ufQsU2xvw"
CRON_SECRET="$(openssl rand -hex 16)"
GEMINI_API_KEY="${GEMINI_API_KEY:-}"

ENV_VARS="SHEET_ID=${SHEET_ID},CRON_SECRET=${CRON_SECRET},GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=global,GOOGLE_GENAI_USE_ENTERPRISE=true"
if [ -n "$GEMINI_API_KEY" ]; then
  ENV_VARS="${ENV_VARS},GEMINI_API_KEY=${GEMINI_API_KEY}"
fi

echo "==> 1/3 构建并重新发布 Cloud Run 服务..."
gcloud run deploy "$SERVICE_NAME" \
  --source . \
  --region "$REGION" \
  --project "$PROJECT_ID" \
  --allow-unauthenticated \
  --min-instances 0 \
  --max-instances 2 \
  --memory 512Mi \
  --set-env-vars "$ENV_VARS"

SERVICE_URL="$(gcloud run services describe "$SERVICE_NAME" --region "$REGION" --project "$PROJECT_ID" --format='value(status.url)')"

echo "==> 2/3 更新每日 Cloud Scheduler 刷新任务..."
if gcloud scheduler jobs describe "$SCHEDULER_JOB" --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud scheduler jobs update http "$SCHEDULER_JOB" \
    --location="$REGION" \
    --project="$PROJECT_ID" \
    --schedule="5 10 * * *" \
    --time-zone="Asia/Shanghai" \
    --uri="${SERVICE_URL}/api/cron-refresh" \
    --http-method=POST \
    --update-headers="X-Cron-Secret=${CRON_SECRET}"
else
  gcloud scheduler jobs create http "$SCHEDULER_JOB" \
    --location="$REGION" \
    --project="$PROJECT_ID" \
    --schedule="5 10 * * *" \
    --time-zone="Asia/Shanghai" \
    --uri="${SERVICE_URL}/api/cron-refresh" \
    --http-method=POST \
    --headers="X-Cron-Secret=${CRON_SECRET}"
fi

echo "==> 3/3 触发首次刷新同步..."
curl -sS -X POST "${SERVICE_URL}/api/cron-refresh" -H "X-Cron-Secret: ${CRON_SECRET}"
echo ""
echo "升级完成！线上地址：${SERVICE_URL}"
