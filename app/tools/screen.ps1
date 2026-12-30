# Prints a picture of the screen as text, to see from a log what a test was looking at.
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Get-Process | Where-Object MainWindowTitle | ForEach-Object { "WINDOW $($_.ProcessName): $($_.MainWindowTitle)" }
$s = [Windows.Forms.Screen]::PrimaryScreen.Bounds
$b = New-Object Drawing.Bitmap $s.Width, $s.Height
[Drawing.Graphics]::FromImage($b).CopyFromScreen(0, 0, 0, 0, $b.Size)
$m = New-Object IO.MemoryStream
$b.Save($m, [Drawing.Imaging.ImageFormat]::Jpeg)
"SHOT"
[Convert]::ToBase64String($m.ToArray())
