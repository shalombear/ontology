$ErrorActionPreference = "Stop"

Push-Location $PSScriptRoot

try {

    $status = git status --porcelain

    if ($LASTEXITCODE -ne 0) {
        throw "Unable to determine Git working tree status."
    }

    if ($status) {
        throw "Git working tree is not clean. Commit changes before benchmarking."
}
    $hash = git rev-parse HEAD

    if ($LASTEXITCODE -ne 0) {
        throw "Unable to identify Git revision."
    }

    asv --verbose run --show-stderr --machine ROG --set-commit-hash $hash

    if ($LASTEXITCODE -ne 0) {
        throw "Benchmark execution failed."
    }

    & .\benchmarks\results\extract_results.ps1
}
finally {
    Pop-Location
}