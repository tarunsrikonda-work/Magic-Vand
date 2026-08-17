Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")

' Get the directory of this VBScript file
CurrentDir = FSO.GetParentFolderName(WScript.ScriptFullName)
BatchFile = CurrentDir & "\start_server.bat"

' Run the batch file in hidden mode (0 = hidden, False = don't wait for completion)
WshShell.Run Chr(34) & BatchFile & Chr(34), 0, False

Set WshShell = Nothing
Set FSO = Nothing
