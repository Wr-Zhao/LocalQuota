Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
entryScript = baseDir & "\run.pyw"

pythonw = ""
If fso.FileExists(baseDir & "\runtime\pythonw.exe") Then
    pythonw = baseDir & "\runtime\pythonw.exe"
ElseIf fso.FileExists("D:\Anaconda3\pythonw.exe") Then
    pythonw = "D:\Anaconda3\pythonw.exe"
Else
    On Error Resume Next
    Set execObj = shell.Exec("where.exe pythonw.exe")
    Do While Not execObj.StdOut.AtEndOfStream
        candidate = Trim(execObj.StdOut.ReadLine)
        If InStr(LCase(candidate), "windowsapps") = 0 And fso.FileExists(candidate) Then
            pythonw = candidate
            Exit Do
        End If
    Loop
    On Error GoTo 0
End If

If pythonw = "" Then
    MsgBox "Python runtime missing. Extract the complete LocalQuota Windows ZIP and try again.", vbCritical, "LocalQuota"
    WScript.Quit 1
End If

shell.Run """" & pythonw & """ """ & entryScript & """", 0, False
