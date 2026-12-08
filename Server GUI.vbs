Option Explicit

Dim shell, files, projectDir, pythonPath, exitCode
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
projectDir = files.GetParentFolderName(WScript.ScriptFullName)
pythonPath = files.BuildPath(projectDir, ".venv\Scripts\pythonw.exe")

If Not files.FileExists(pythonPath) Then
    MsgBox "Khong tim thay Python trong .venv. Xem muc Cai dat tren Windows trong README.md.", vbCritical, "Smart Parking - Server"
    WScript.Quit 1
End If

shell.CurrentDirectory = projectDir
On Error Resume Next
exitCode = shell.Run(Chr(34) & pythonPath & Chr(34) & " -m server.main", 1, True)
If Err.Number <> 0 Then
    MsgBox Err.Description, vbCritical, "Smart Parking - Server"
    WScript.Quit 1
End If
On Error GoTo 0

If exitCode = 3 Then
    MsgBox "Cong Server dang duoc su dung. Hay dung phien Server dang chay roi mo lai.", vbExclamation, "Smart Parking - Server"
ElseIf exitCode <> 0 Then
    MsgBox "Server dung voi ma loi " & exitCode & ". Mo Server.bat de xem chi tiet.", vbCritical, "Smart Parking - Server"
End If
WScript.Quit exitCode
