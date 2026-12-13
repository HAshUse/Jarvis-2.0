@echo off
setlocal
set "CURL_CA_BUNDLE="
"C:\Users\Bhaskar\.local\bin\uv.exe" run --project "c:\Users\Bhaskar\Desktop\Jarvis 2.0\OpenJarvis" jarvis %*
