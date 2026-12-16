$ErrorActionPreference = "Stop"

Push-Location $PSScriptRoot

try {
    $hash = git rev-parse HEAD

    if ($LASTEXITCODE -ne 0) {
        throw "Unable to identify Git revision."
    }

    asv run --machine ROG --set-commit-hash $hash

    if ($LASTEXITCODE -ne 0) {
        throw "Benchmark execution failed."
    }

    & .\benchmarks\results\extract_results.ps1
}
finally {
    Pop-Location
}