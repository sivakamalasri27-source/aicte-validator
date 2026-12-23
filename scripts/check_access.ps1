param([string]$Base = "http://127.0.0.1:8000", [string]$Other = "SYN-0010")

$user = Read-Host "Institution username"
$sec  = Read-Host "Password" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
$pw   = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)

$body = @{ username = $user; password = $pw } | ConvertTo-Json
try {
    $login = Invoke-RestMethod "$Base/auth/login" -Method Post -ContentType "application/json" -Body $body
} catch {
    Write-Host "Login failed. Check username and password (no < > brackets)."; exit 1
}
$h  = @{ Authorization = "Bearer $($login.access_token)" }
$me = Invoke-RestMethod "$Base/auth/me" -Headers $h
$own = $me.institution_id
Write-Host "Logged in as $($me.username), role $($me.role), institution $own"

function Get-Code($url) {
    try { return [int](Invoke-WebRequest $url -Headers $h -UseBasicParsing).StatusCode }
    catch { return [int]$_.Exception.Response.StatusCode }
}

"{0,-48} {1}" -f "Own application validate (expect 200)",   (Get-Code "$Base/applications/$own/validate?dataset=clean")
"{0,-48} {1}" -f "Other institution validate (expect 404)", (Get-Code "$Base/applications/$Other/validate?dataset=clean")
"{0,-48} {1}" -f "Audit log (expect 403)",                  (Get-Code "$Base/audit")
"{0,-48} {1}" -f "All applications list (expect 403)",      (Get-Code "$Base/applications?dataset=clean")
"{0,-48} {1}" -f "No token on /auth/me (expect 401)",       $(try { [int](Invoke-WebRequest "$Base/auth/me" -UseBasicParsing).StatusCode } catch { [int]$_.Exception.Response.StatusCode })