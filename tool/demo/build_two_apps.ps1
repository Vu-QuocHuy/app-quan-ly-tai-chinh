# Builds the two demo apps for a real phone:
#   Truoc toi uu = flavor demoBefore, FP32 models, AI flags B0
#   Sau toi uu   = flavor demoAfter,  INT8 models + V5C speech engine, AI flags B1
# -Install also installs both on the connected phone.
param(
    [string]$Config = "config/supabase.local.json",
    [string]$JavaHome = "C:\Program Files\Java\jdk-17",
    [switch]$Install,
    # Shows the AI Lab panel in the app, for the batch measurements of the report.
    [switch]$Tools
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root
if (-not (Test-Path $Config)) { throw "Missing $Config (copy config/supabase.example.json and fill it in)." }
if (-not (Test-Path "android/gradlew.bat")) { throw "Missing android/gradlew.bat: run 'flutter build apk --config-only' once." }
if (-not (Test-Path "$JavaHome/bin/java.exe")) { throw "JDK 17 not found at $JavaHome, pass -JavaHome." }
$env:JAVA_HOME = $JavaHome

$settings = Get-Content $Config -Raw -Encoding UTF8 | ConvertFrom-Json
$shared = @($settings.PSObject.Properties | ForEach-Object { "$($_.Name)=$($_.Value)" })
$shared += "APP_ENV=dev", "AI_LAB=true"
if ($Tools) { $shared += "DEMO_TOOLS=true" }

$variants = @(
    @{ Flavor = "demoBefore"; Name = "before"; Flags = "b0" },
    @{ Flavor = "demoAfter"; Name = "after"; Flags = "b1" }
)
$apks = @()
foreach ($v in $variants) {
    # One Gradle call per app: the Dart defines are different.
    $defines = $shared + "DEMO_VARIANT=$($v.Name)", "AI_FLAG_PROFILE=$($v.Flags)"
    $encoded = ($defines | ForEach-Object { [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($_)) }) -join ","
    $task = "app:assemble" + $v.Flavor.Substring(0, 1).ToUpper() + $v.Flavor.Substring(1) + "Profile"
    # Gradle patches the old APK in place and leaves holes where files were removed,
    # which inflates the size the app shows. Package from scratch every time.
    foreach ($old in "build/app/outputs/apk/$($v.Flavor)/profile", "build/app/intermediates/incremental/package$($v.Flavor)Profile") {
        if (Test-Path $old) { Remove-Item $old -Recurse -Force }
    }
    Write-Host "Building $($v.Flavor)..."
    Push-Location android
    try {
        & .\gradlew.bat $task --console=plain -q "-Dorg.gradle.jvmargs=-Xmx3G -XX:MaxMetaspaceSize=1G" "-Ptarget=lib/main.dart" "-Ptarget-platform=android-arm64" "-Pdart-defines=$encoded"
        if ($LASTEXITCODE -ne 0) { throw "Gradle failed for $($v.Flavor)." }
    } finally { Pop-Location }
    $apk = "build/app/outputs/apk/$($v.Flavor)/profile/app-$($v.Flavor)-profile.apk"
    if (-not (Test-Path $apk)) { throw "Not found: $apk" }
    $apks += $apk
}
& python tool/demo/check_apks.py $apks[0] $apks[1]
if ($LASTEXITCODE -ne 0) { throw "APK check failed: do not demo with these files." }
foreach ($apk in $apks) {
    Write-Host ("{0}  {1:N1} MB" -f $apk, ((Get-Item $apk).Length / 1e6))
    if ($Install) {
        & adb install -r $apk
        if ($LASTEXITCODE -ne 0) { throw "Install failed. On Xiaomi, accept the prompt on the phone and run again." }
    }
}
