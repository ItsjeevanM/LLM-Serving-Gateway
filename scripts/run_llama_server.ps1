# Start llama.cpp's llama-server on Windows. Configure via environment variables.
# VERIFY every flag against `llama-server.exe --help` for YOUR build before relying on this (see CLAUDE.md).
#
# Required:  $env:LLAMA_SERVER_BIN (path to llama-server.exe), $env:MODEL_PATH (path to .gguf)
# Optional:  $env:PARALLEL (default 4), $env:CTX_PER_SLOT (default 2048), $env:NGL (default 99), $env:PORT (default 8080)
$ErrorActionPreference = "Stop"

if (-not $env:LLAMA_SERVER_BIN) { throw "set LLAMA_SERVER_BIN" }
if (-not $env:MODEL_PATH) { throw "set MODEL_PATH" }
$parallel = if ($env:PARALLEL) { [int]$env:PARALLEL } else { 4 }
$ctxPerSlot = if ($env:CTX_PER_SLOT) { [int]$env:CTX_PER_SLOT } else { 2048 }
$ngl = if ($env:NGL) { $env:NGL } else { "99" }
$port = if ($env:PORT) { $env:PORT } else { "8080" }

# llama-server splits the total context across parallel slots, so scale -c with PARALLEL.
$ctxTotal = $ctxPerSlot * $parallel

Write-Host "Starting: $env:LLAMA_SERVER_BIN -m $env:MODEL_PATH -c $ctxTotal -np $parallel -ngl $ngl --port $port"
Write-Host "Record these flags with --server-flags when running benchmarks."
& $env:LLAMA_SERVER_BIN -m $env:MODEL_PATH -c $ctxTotal -np $parallel -ngl $ngl --host 127.0.0.1 --port $port
