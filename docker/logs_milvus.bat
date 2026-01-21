@echo off
cd /d %~dp0
echo 查看 Milvus 日志（按 Ctrl+C 退出）
echo.
docker-compose logs -f standalone