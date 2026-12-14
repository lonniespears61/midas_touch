$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Security
[Windows.Forms.Application]::EnableVisualStyles()
$f = New-Object Windows.Forms.Form
$f.Text = 'Midas | Private Healthchecks setup'
$f.StartPosition = 'CenterScreen'
$f.ClientSize = New-Object Drawing.Size(510,170)
$f.TopMost = $true
$label = New-Object Windows.Forms.Label
$label.SetBounds(16,15,475,54)
$label.Text = "Paste the private Midas UUID ping URL here only. Windows will encrypt it for this user. Only the hc-ping.com base check URL is accepted."
$box = New-Object Windows.Forms.TextBox
$box.SetBounds(16,73,470,24)
$box.UseSystemPasswordChar = $true
$button = New-Object Windows.Forms.Button
$button.SetBounds(300,115,186,34)
$button.Text = "Save encrypted URL"
$button.Add_Click({
  if ($box.Text.Trim() -cnotmatch '\Ahttps://hc-ping\.com/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\z') {
    $label.Text = "Please use the full https://hc-ping.com/ URL with just the UUID, no suffix."
    return
  }
  try {
    $data = [Text.Encoding]::UTF8.GetBytes($box.Text.Trim())
    $sealed = [Security.Cryptography.ProtectedData]::Protect($data,$null,'CurrentUser')
    [Environment]::SetEnvironmentVariable('MIDAS_HEALTHCHECKS_URL',('dpapi:' + [Convert]::ToBase64String($sealed)),'User')
    $box.Clear()
    $f.DialogResult='OK'
  } catch { $label.Text = "Windows could not save the encrypted URL." }
})
$f.Controls.AddRange(@($label,$box,$button))
$f.AcceptButton = $button
$f.Add_Shown({$box.Focus()})
[void]$f.ShowDialog()
$f.Dispose()
