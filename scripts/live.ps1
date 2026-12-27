# Abre en el navegador lo que ve YOLO: la camara del dron con recuadros y porcentajes.
# Uso, con una mision -Vision o -React en marcha: .\scripts\live.ps1
# Muestra las imagenes que se van guardando (como mucho una por segundo, y solo si detecta algo).
. "$PSScriptRoot\_common.ps1"
$mission = Get-ChildItem data -Directory -Filter 'mission-*' | Sort-Object Name | Select-Object -Last 1
if (-not $mission) { Write-Host 'ERROR: no hay ninguna mision. Lanza antes patrol.ps1 -React' -ForegroundColor Red; exit 1 }
$last = Get-ChildItem "$($mission.FullName)\frames" -Filter '*.jpg' -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
$first = if ($last) { [int]$last.BaseName } else { 1 }
$html = @'
<!doctype html><meta charset="utf-8"><title>Lo que ve el dron</title>
<style>body{margin:0;background:#111;color:#ddd;font:16px sans-serif;text-align:center}img{max-width:100%;max-height:92vh}</style>
<p id="t">Esperando la primera deteccion...</p><img id="i">
<script>
let n = __FIRST__;
function next() {
  const probe = new Image();
  probe.onload = () => {
    document.getElementById('i').src = probe.src;
    document.getElementById('t').textContent = 'Lo que ve el dron: imagen ' + n + ', ' + new Date().toLocaleTimeString();
    n++; setTimeout(next, 300);
  };
  probe.onerror = () => setTimeout(next, 300);
  probe.src = 'frames/' + String(n).padStart(4, '0') + '.jpg?' + Date.now();
}
next();
</script>
'@.Replace('__FIRST__', "$first")
$page = "$($mission.FullName)\live.html"
[IO.File]::WriteAllText($page, $html, (New-Object Text.UTF8Encoding $false))
Start-Process $page
Write-Host "Visor abierto: $($mission.Name)" -ForegroundColor Green
