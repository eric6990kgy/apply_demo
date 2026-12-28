# Run the whole pytest suite in parallel groups. Same tests as "pytest", shorter wait.
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$backend = Join-Path $PSScriptRoot '..\backend' | Resolve-Path
$py = Join-Path $backend '.venv\Scripts\python.exe'
$sweep = 'tests/test_t4_asof.py::test_no_future_data_daily_sweep'
$groups = @("$sweep[1]", "$sweep[2]", "$sweep[3]", "$sweep[4]", "tests --deselect $sweep")
$jobs = foreach ($g in $groups) {
  $log = New-TemporaryFile
  $p = Start-Process $py -ArgumentList "-m pytest -q -p no:cacheprovider $g" -WorkingDirectory $backend -NoNewWindow -PassThru -RedirectStandardOutput $log
  $null = $p.Handle
  [pscustomobject]@{ Name = $g; Proc = $p; Log = $log }
}
$failed = 0
foreach ($j in $jobs) {
  $j.Proc.WaitForExit()
  if ($j.Proc.ExitCode -ne 0) { $failed++; Get-Content $j.Log -Encoding UTF8 }
  "{0}: {1}" -f $j.Name, (Get-Content $j.Log -Encoding UTF8 | Select-Object -Last 1)
  Remove-Item $j.Log
}
exit $failed
