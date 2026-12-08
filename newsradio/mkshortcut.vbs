Dim sh, lnk, here
Set sh = CreateObject("WScript.Shell")
here = "D:\vibe code\newsradio"
Set lnk = sh.CreateShortcut(here & "\NewsRadio.lnk")
lnk.TargetPath       = "wscript.exe"
lnk.Arguments        = """" & here & "\launch.vbs"""
lnk.WorkingDirectory = here
lnk.IconLocation     = "shell32.dll,138"
lnk.Description      = "NewsRadio - quet tin, soan ban tin, nghe thu"
lnk.Save
WScript.Echo "Saved: " & here & "\NewsRadio.lnk"
