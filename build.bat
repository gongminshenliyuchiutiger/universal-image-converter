
@echo off
echo Installing requirements...
pip install -r requirements.txt

echo Cleaning up previous builds...
rmdir /s /q build
rmdir /s /q dist
del /q *.spec

echo Building Executable...
pyinstaller --noconsole --onefile --name "any-to-png" --collect-all imageio_ffmpeg main.py

echo Build complete!
echo The executable is located in the 'dist' folder.
pause
