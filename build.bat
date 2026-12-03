@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo [1/4] 필요한 패키지 설치...
python -m pip install --upgrade pip || goto :err
python -m pip install -r requirements.txt pyinstaller || goto :err

echo [2/4] exe 빌드...
python -m PyInstaller --noconfirm --clean --windowed --icon assets/icon.ico --add-data "assets;assets" --name Geodeonbar main.py || goto :err

echo [3/4] 데이터(packs.json, 아이콘) 복사...
xcopy /E /I /Y LimbusOverlay dist\Geodeonbar\LimbusOverlay >nul || goto :err

echo [4/4] 점검...
start /wait "" dist\Geodeonbar\Geodeonbar.exe --selftest
type dist\Geodeonbar\selftest.txt

echo.
echo 완료! dist\Geodeonbar\Geodeonbar.exe 를 실행하세요. (dist\Geodeonbar 폴더째로 보관/배포)
pause
exit /b 0

:err
echo.
echo 빌드 중 오류가 발생했습니다. 위 메시지를 확인하세요.
pause
exit /b 1
