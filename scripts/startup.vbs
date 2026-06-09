' Amars AI Assistant - Windows Startup Script
' Launches the assistant silently at login using the virtual environment
' Resolves paths relative to this script's location (scripts\ folder)
Set fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")
Dim scriptDir, projectDir, cmd
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
projectDir = fso.GetParentFolderName(scriptDir)
cmd = """" & projectDir & "\.venv\Scripts\amar-assist.exe"" start"
WshShell.CurrentDirectory = projectDir
WshShell.Run cmd, 0, False
