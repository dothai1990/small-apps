' NewsRadio launcher: dọn server cũ, chạy server ẩn, mở trình duyệt.
' Chạy launch.py bằng pythonw để không hiện cửa sổ console nào.
Dim sh, fso, dir, py, pyw
dir = "D:\vibe code\newsradio"
Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

py  = "D:\Users\thaidv\AppData\Local\Programs\Python\Python310\python.exe"
pyw = "D:\Users\thaidv\AppData\Local\Programs\Python\Python310\pythonw.exe"
If Not fso.FileExists(pyw) Then pyw = py

If Not fso.FileExists(pyw) Then
    MsgBox "Không tìm thấy Python tại:" & vbCrLf & pyw & vbCrLf & vbCrLf & _
           "Sửa đường dẫn trong launch.vbs.", 16, "NewsRadio"
    WScript.Quit 1
End If

sh.CurrentDirectory = dir
' 0 = cửa sổ ẩn, True = chờ launch.py xong (nó tự mở trình duyệt rồi thoát)
sh.Run """" & pyw & """ """ & dir & "\launch.py""", 0, False
