# Create only if absent. Never drop or overwrite an existing collection.
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$settings = @{}
Get-Content (Join-Path $projectRoot '.env') | ForEach-Object {
    if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
        $settings[$matches[1]] = $matches[2].Trim().Trim('"').Trim("'")
    }
}
$uri = $settings['MILVUS_URI']
if (-not $uri) { $uri = 'http://127.0.0.1:19530' }
$headers = @{}
if ($settings['MILVUS_TOKEN']) { $headers.Authorization = 'Bearer ' + $settings['MILVUS_TOKEN'] }
$schema = Get-Content (Join-Path $projectRoot 'config/milvus-collection.rest.json') -Raw
$database = $settings['MILVUS_DATABASE']
if (-not $database) { throw 'MILVUS_DATABASE must be explicitly configured.' }
$schemaObject = $schema | ConvertFrom-Json
$schemaObject | Add-Member -NotePropertyName dbName -NotePropertyValue $database -Force
$schema = $schemaObject | ConvertTo-Json -Depth 12
$name = ($schema | ConvertFrom-Json).collectionName
$listBody = @{dbName=$database} | ConvertTo-Json
$result = Invoke-RestMethod -Uri "$uri/v2/vectordb/collections/list" -Method Post -Headers $headers -ContentType 'application/json' -Body $listBody -TimeoutSec 20
if ($result.code -notin 0,200) { throw 'Milvus list operation failed.' }
if ($name -in $result.data) {
    Write-Output "Collection $name already exists; no schema change made."
} else {
    $result = Invoke-RestMethod -Uri "$uri/v2/vectordb/collections/create" -Method Post -Headers $headers -ContentType 'application/json' -Body $schema -TimeoutSec 30
    if ($result.code -notin 0,200) { throw 'Milvus create operation failed.' }
    Write-Output "Created $name."
}
$body = @{collectionName=$name;dbName=$database} | ConvertTo-Json
$result = Invoke-RestMethod -Uri "$uri/v2/vectordb/collections/describe" -Method Post -Headers $headers -ContentType 'application/json' -Body $body -TimeoutSec 20
if ($result.code -notin 0,200) { throw 'Milvus describe operation failed.' }
$result | ConvertTo-Json -Depth 10
