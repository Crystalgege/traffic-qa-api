@echo off
echo ========================================
echo 重启 Milvus 服务
echo ========================================

cd /d %~dp0

echo [1/2] 停止服务...
docker-compose down

echo.
echo [2/2] 启动服务...
docker-compose up -d

echo.
echo 等待服务启动 (15秒)...
timeout /t 15 /nobreak >nul

echo.
docker-compose ps

echo.
echo ✅ 服务重启完成！
pause