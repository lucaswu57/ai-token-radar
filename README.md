# 中国免费 Token AI 创业大赛雷达（Cloud Run + Cloud Scheduler 一键部署包）

## 架构说明
- **前端 + 后端（Cloud Run）**：Flask + Gunicorn 容器，按需缩容至 0（`min-instances=0`），完全落在 Google Cloud Run 永久免费额度内（每月 200 万次请求免费）。
- **实时数据源（Google Sheets）**：直连你已创建好的《中国免费Token AI创业大赛实时数据库》（Gemini 每天上午 10:00 自动写入最新赛事）。
  > 提示：在 Google 表格右上角点击「共享」→ 设为**“知道链接的任何人可查看”**，Cloud Run 即可免密钥实时同步最新表格行。
- **每日自动刷新（Cloud Scheduler）**：每天北京时间 10:05 自动调用 `/api/cron-refresh`，同步 Google 表格并执行服务端无头站点巡检（Cloud Scheduler 免费层含 3 个任务免费）。

## 3 步部署上线（约 2 分钟）
1. 打开 [Google Cloud Shell](https://shell.cloud.google.com/)，点击右上角菜单 **上传文件**，上传 `cloud_run_ai_token_radar.zip`。
2. 在终端依次执行：
   ```bash
   unzip cloud_run_ai_token_radar.zip && cd cloud_run_ai_token_radar
   bash deploy.sh
   ```
3. 等待构建完成，终端会输出 `https://ai-token-radar-xxxx.a.run.app` 线上访问地址，且每日 Cloud Scheduler 任务已自动生效。
