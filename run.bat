@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo   红利比策略 · 实时模拟实盘站 启动器
echo ============================================
echo.

echo [1/2] 检查依赖 flask ...
python -c "import flask" 2>nul
if errorlevel 1 (
    echo   flask 未安装，尝试安装（可能需要联网）...
    python -m pip install flask
    if errorlevel 1 (
        echo   [警告] flask 安装失败，请手动执行: python -m pip install flask
    )
) else (
    echo   flask 已就绪
)
echo.

echo [2/2] 启动 Web 服务 ...
echo.
echo   --------------------------------------------------
echo   浏览器打开:  http://localhost:5001
echo   交易标的  :  创业板 ETF 159915
echo   红利比口径:  创业板指 399006 / 中证红利 000922
echo   每日执行  :  交易日 14:50 自动触发
echo   关闭本窗口即停止服务
echo   --------------------------------------------------
echo.

python app.py

echo.
echo 服务已退出。
pause
