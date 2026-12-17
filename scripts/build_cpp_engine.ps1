param(
    [ValidateSet("O2", "O3")]
    [string]$OptLevel = "O2",
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

$cmakeCmd = Get-Command cmake -ErrorAction SilentlyContinue
if ($cmakeCmd) {
    $buildTestsArg = if ($SkipTests) { "-DASB_BUILD_TESTS=OFF" } else { "-DASB_BUILD_TESTS=ON" }
    Write-Host "Configuring CMake build (Release, ASB_OPT_LEVEL=$OptLevel)..."
    & cmake -S cpp_engine -B cpp_engine/build -DCMAKE_BUILD_TYPE=Release "-DASB_OPT_LEVEL=$OptLevel" $buildTestsArg
    if ($LASTEXITCODE -ne 0) { throw "CMake configure failed." }

    & cmake --build cpp_engine/build --config Release --parallel
    if ($LASTEXITCODE -ne 0) { throw "CMake build failed." }

    # Normalize multi-config Visual Studio output location if built into Release/
    $msvcExe = Join-Path $RepoRoot "cpp_engine\build\Release\arabic_spell_bench_cli.exe"
    $rootExe = Join-Path $RepoRoot "cpp_engine\build\arabic_spell_bench_cli.exe"
    if ((Test-Path $msvcExe) -and -not (Test-Path $rootExe)) {
        Copy-Item $msvcExe $rootExe -Force
    }

    if (-not $SkipTests) {
        $ctestCmd = Get-Command ctest -ErrorAction SilentlyContinue
        if ($ctestCmd) {
            & ctest --test-dir cpp_engine/build -C Release --output-on-failure
            if ($LASTEXITCODE -ne 0) { throw "CTest suite failed." }
        }
    }
    Write-Host "C++17 engine build completed via CMake ($OptLevel)."
    exit 0
}

$gppCmd = Get-Command g++ -ErrorAction SilentlyContinue
if ($gppCmd) {
    $gccOpt = if ($OptLevel -eq "O3") { "-O3" } else { "-O2" }
    New-Item -ItemType Directory -Force -Path "cpp_engine\build" | Out-Null
    Write-Host "CMake not found; building standalone CLI with g++ ($gccOpt)..."
    & g++ -std=c++17 $gccOpt "-DASB_OPT_FLAGS=`"$gccOpt`"" -Wall -Wextra -Wpedantic `
        -Icpp_engine/include -Ialgorithms `
        cpp_engine/src/utf8_arabic.cpp `
        cpp_engine/src/text_normalizer.cpp `
        cpp_engine/src/edit_distance.cpp `
        cpp_engine/src/candidate_ranking.cpp `
        cpp_engine/src/dictionary_loader.cpp `
        cpp_engine/src/json_utils.cpp `
        cpp_engine/src/benchmark_runner.cpp `
        cpp_engine/src/cli.cpp `
        cpp_engine/src/main.cpp `
        algorithms/bk_tree/bk_tree_index.cpp `
        algorithms/symspell/symspell_index.cpp `
        algorithms/trie_levenshtein/trie_levenshtein_index.cpp `
        -o cpp_engine/build/arabic_spell_bench_cli.exe
    if ($LASTEXITCODE -ne 0) { throw "g++ build failed." }
    Write-Host "C++17 engine standalone binary built at cpp_engine\build\arabic_spell_bench_cli.exe ($gccOpt)."
    exit 0
}

throw "Neither CMake nor g++ was found on PATH. Install Visual Studio Build Tools + CMake, or MSYS2 MinGW-w64 g++."
