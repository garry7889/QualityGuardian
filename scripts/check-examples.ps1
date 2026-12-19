# Requires PowerShell 7. Run offline from any working directory.
#requires -Version 7.0
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Join-Path $PSScriptRoot '../examples'
function Read-ExampleJson([string]$RelativePath) {
    Get-Content -Raw -LiteralPath (Join-Path $root $RelativePath) | ConvertFrom-Json
}
$chunks = Read-ExampleJson 'knowledge/chunks.json'
$item = Read-ExampleJson 'evaluation/case.json'
$result = Read-ExampleJson 'qa/response.json'
$expected = Read-ExampleJson 'evaluation/expected.json'
$manual = Get-Content -Raw -LiteralPath (Join-Path $root 'knowledge/manual.md')
if ($item.case_id -cne $result.case_id -or $item.case_id -cne $expected.case_id) { throw 'Case mismatch' }
if ($chunks.index_version -cne $item.index_version -or $chunks.index_version -cne $result.index_version) { throw 'Index mismatch' }
foreach ($child in $chunks.children) {
    if (!$child.text -or !$manual.Contains($child.text)) { throw "Unknown source text: $($child.id)" }
}
foreach ($id in ($item.reference_chunk_ids + $result.ranked_chunk_ids + $result.citations)) {
    if ($id -cnotin $chunks.children.id) { throw "Unknown chunk: $id" }
}
foreach ($line in $result.generation_context) {
    if ($line -cnotin $chunks.children.text) { throw 'Unexpected mock context' }
}
$k = $expected.k
if ($k -ne 3) { throw 'Q1 fixture expects k=3' }
$gold = @($item.reference_chunk_ids | Sort-Object -CaseSensitive -Unique)
$top = @($result.ranked_chunk_ids | Select-Object -First $k | Sort-Object -CaseSensitive -Unique)
$hits = @($gold | Where-Object { $_ -cin $top }).Count
$recall = $hits / $gold.Count
$precision = $hits / $k
if ([math]::Abs($recall - $expected.recall) -gt 1e-10 -or [math]::Abs($precision - $expected.precision) -gt 1e-10) { throw 'Score mismatch' }
if ($expected.judge_status -ne 'not_run' -or $null -ne $expected.faithfulness -or $null -ne $expected.relevancy) { throw 'Expected unscored judge results' }
Write-Output "PASS $($item.case_id) Recall@$k=$recall Precision@$k=$precision"
