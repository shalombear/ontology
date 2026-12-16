$ErrorActionPreference = "Stop"

$source = Join-Path $PSScriptRoot "ROG"
$output = Join-Path $PSScriptRoot "benchmark_results.md"

if (-not (Test-Path -LiteralPath $output)) {
    Set-Content -LiteralPath $output `
        -Value "# Benchmark Results" -Encoding UTF8
}

$existing = Get-Content -LiteralPath $output -Raw

$records = @(
    Get-ChildItem -LiteralPath $source -Filter "*.json" -File |
        Where-Object { $_.Name -ne "machine.json" } |
        ForEach-Object {
            Get-Content -LiteralPath $_.FullName -Raw |
                ConvertFrom-Json
        } |
        Where-Object { $_.commit_hash -and $_.results } |
        Sort-Object date
)

foreach ($record in $records) {
    $hash = $record.commit_hash

    if ($hash -notmatch '^[0-9a-f]{40}$') {
        throw "Invalid commit hash."
    }

    $shortHash = $hash.Substring(0, 7)
    $marker = "<!-- commit: $hash -->"

    if ($existing.Contains($marker)) {
        continue
    }

    $tag = git -C $PSScriptRoot tag --points-at $hash |
        Where-Object { $_ -match '^v\d+(\.\d+)*$' } |
        Select-Object -First 1

    $title = if ($tag) {
        "$tag ($shortHash)"
    } else {
        $shortHash
    }

    $metrics = @(
        $record.results.PSObject.Properties |
            Where-Object {
                $_.Name -match '^bench_crawl\.track_[a-z0-9_]+$' -and
                $_.Value[1].Count -eq 2
            }
    )

    if ($metrics.Count -eq 0) {
        continue
    }

    $seeds = @($metrics[0].Value[1][0])
    $depths = @($metrics[0].Value[1][1])

    $headers = @("Seed", "Depth")

    foreach ($metric in $metrics) {
        $headers += $metric.Name -replace '^bench_crawl\.track_', ''
    }

    $lines = @(
        ""
        "## $title"
        ""
        $marker
        ""
        ("| " + ($headers -join " | ") + " |")
        ("|---|" + ("---:|" * ($headers.Count - 1)))
    )

    $i = 0

    foreach ($seed in $seeds) {
        foreach ($depth in $depths) {
            $row = @($seed.Trim("'"), $depth)

            foreach ($metric in $metrics) {
                $value = $metric.Value[0][$i]

                if ($null -eq $value) {
                    $row += "N/A"
                } elseif ($value -is [double]) {
                    $row += "{0:F3}" -f $value
                } else {
                    $row += $value
                }
            }

            $lines += "| " + ($row -join " | ") + " |"
            $i++
        }
    }

    Add-Content -LiteralPath $output -Value $lines -Encoding UTF8

    $existing += $lines -join "`n"

    Write-Host "Recorded $title"
}