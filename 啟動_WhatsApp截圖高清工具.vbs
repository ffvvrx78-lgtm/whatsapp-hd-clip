Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
appDir = fso.GetParentFolderName(WScript.ScriptFullName)
cmd = "pythonw.exe """ & appDir & "\app.py"""
If WScript.Arguments.Count > 0 Then
    cmd = cmd & " " & WScript.Arguments(0)
End If
shell.CurrentDirectory = appDir
shell.Run cmd, 0, False
