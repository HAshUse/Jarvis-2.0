@echo off
setlocal
set "CURL_CA_BUNDLE="
set "PYTHONIOENCODING=utf-8"
"C:\Users\Bhaskar\.local\bin\uv.exe" run --project "c:\Users\Bhaskar\Documents\Jarvis 2.0\OpenJarvis" python "c:\Users\Bhaskar\Documents\Jarvis 2.0\voice_activator.py" %*
