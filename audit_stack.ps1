Write-Host "======================================================="
Write-Host "       KAAMSETU SERVER STACK AUDIT (WAMP vs XAMPP)     "
Write-Host "======================================================="

Write-Host "`n--- 1. DIRECTORY CHECK ---"
$paths = @("C:\wamp", "C:\wamp64", "D:\wamp", "D:\wamp64", "D:\Xampp", "C:\xampp")
foreach ($p in $paths) {
    if (Test-Path $p) {
        Write-Host "FOUND: $p"
    } else {
        Write-Host "NOT FOUND: $p"
    }
}

Write-Host "`n--- 2. WINDOWS SERVICES (WAMP, APACHE, MYSQL, MARIADB) ---"
Get-CimInstance Win32_Service | Where-Object { 
    $_.Name -match 'wamp|apache|mysql|mariadb' -or $_.DisplayName -match 'wamp|apache|mysql|mariadb' 
} | Select-Object Name, DisplayName, State, StartMode, PathName | Format-List

Write-Host "`n--- 3. RUNNING PROCESSES (httpd, mysqld, mariadbd, wamp) ---"
Get-Process -ErrorAction SilentlyContinue | Where-Object { 
    $_.ProcessName -match 'httpd|mysqld|mariadbd|wamp' 
} | Select-Object Id, ProcessName, Path | Format-Table -AutoSize

Write-Host "`n--- 4. LISTENING PORTS (80, 443, 8080, 4433, 3306, 3307, 3308) ---"
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { 
    $_.LocalPort -in @(80, 443, 8080, 4433, 3306, 3307, 3308) 
} | Select-Object LocalAddress, LocalPort, OwningProcess | ForEach-Object {
    $procName = (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    $procPath = (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).Path
    [PSCustomObject]@{
        LocalAddress = $_.LocalAddress
        LocalPort = $_.LocalPort
        PID = $_.OwningProcess
        ProcessName = $procName
        ExecutablePath = $procPath
    }
} | Format-Table -AutoSize

Write-Host "`n--- 5. XAMPP FILES VERIFICATION ---"
$xamppRoot = "D:\Xampp"
$checkFiles = @(
    "apache\conf\httpd.conf",
    "apache\conf\extra\httpd-ssl.conf",
    "apache\conf\extra\httpd-xampp.conf",
    "mysql\bin\my.ini",
    "phpMyAdmin\config.inc.php",
    "phpMyAdmin\index.php"
)
foreach ($f in $checkFiles) {
    $full = Join-Path $xamppRoot $f
    Write-Host "$full : $(Test-Path $full)"
}

Write-Host "`n======================================================="
Write-Host "                 END OF AUDIT REPORT                   "
Write-Host "======================================================="
