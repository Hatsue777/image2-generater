Set WshShell = CreateObject("WScript.Shell")
' 切换到脚本所在目录
WshShell.CurrentDirectory = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
' 静默启动 Python HTTP 服务器 (0=隐藏窗口)
WshShell.Run "python -m http.server 8000", 0, False
' 等待服务器就绪
WScript.Sleep 2000
' 打开浏览器
WshShell.Run "http://localhost:8000/ai-image-studio.html", 1, False
