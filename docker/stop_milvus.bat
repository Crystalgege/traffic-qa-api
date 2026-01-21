@echo off
echo ========================================
echo 停止 Milvus 服务
echo ========================================

cd /d %~dp0

echo 正在停止服务...
docker-compose down

echo.
echo ✅ 服务已停止
echo.
pause