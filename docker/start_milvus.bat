@echo off
echo ========================================
echo 启动 Milvus 向量数据库
echo ========================================

cd /d %~dp0

echo.
echo [1/4] 检查 Docker 是否运行...
docker info >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker 未运行，请先启动 Docker Desktop
    pause
    exit /b 1
)
echo ✅ Docker 运行正常

echo.
echo [2/4] 启动 Milvus 服务...
docker-compose up -d

echo.
echo [3/4] 等待服务启动 (15秒)...
timeout /t 15 /nobreak >nul

echo.
echo [4/4] 检查服务状态...
docker-compose ps

echo.
echo ========================================
echo ✅ Milvus 启动完成！
echo.
echo 连接信息:
echo   - Milvus 端口: 19530
echo   - MinIO 控制台: http://localhost:9001
echo     用户名: minioadmin
echo     密码: minioadmin
echo.
echo 管理命令:
echo   - 查看日志: docker-compose logs -f
echo   - 停止服务: docker-compose down
echo   - 重启服务: docker-compose restart
echo ========================================

pause