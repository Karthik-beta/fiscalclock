# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
# Parses a script from make_tmdl.py with Microsoft's TMDL serialiser
# (NuGet package Microsoft.AnalysisServices). It checks TMDL syntax, property
# names and references between objects. It does not run the Power Query step
# and it is not Power BI Desktop.
#   pwsh integrations/powerbi/validate.ps1 <script.tmdl> <folder with the DLLs>
param([Parameter(Mandatory)] [string] $Script, [Parameter(Mandatory)] [string] $Library)
$ErrorActionPreference = 'Stop'

foreach ($name in 'Core', 'Tabular.Json', 'Tabular') {
    Add-Type -Path (Join-Path $Library "Microsoft.AnalysisServices.$name.dll")
}
$model = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid())
New-Item -ItemType Directory (Join-Path $model 'tables') | Out-Null
Set-Content (Join-Path $model 'database.tmdl') "database FiscalDate`n`tcompatibilityLevel: 1600"
Set-Content (Join-Path $model 'model.tmdl') "model Model`n`tculture: en-US"
# The script is "createOrReplace", a blank line, then the table one tab deeper than in a model folder.
Get-Content $Script | Select-Object -Skip 2 | ForEach-Object { $_ -replace '^\t', '' } |
    Set-Content (Join-Path $model 'tables/FiscalDate.tmdl')

$table = [Microsoft.AnalysisServices.Tabular.TmdlSerializer]::DeserializeDatabaseFromFolder($model).Model.Tables['FiscalDate']
if ($table.DataCategory -ne 'Time' -or -not $table.Columns['date'].IsKey) { throw 'not marked as a date table' }
if (-not $table.Hierarchies.Count) { throw 'no hierarchy' }
"$Script parses: $($table.Columns.Count) columns, $($table.Hierarchies.Count) hierarchies"
