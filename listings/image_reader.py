"""Reads the writing on photos with the text reader built into Windows, Arabic and English,
so nothing has to be installed. The platform runs on a Windows PC; anywhere else the reader
says it is unavailable and the photos stay unchecked."""
import base64
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

LANGUAGES = "ar-SA,en-US"
# One PowerShell start reads many photos: starting it costs more than reading one.
BATCH = 200
SECONDS_PER_PHOTO = 2

# The file names come in through the environment, never the command line, so no path is run as code.
SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await-Op($operation, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    $task.Wait(-1) | Out-Null
    $task.Result
}
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
[void][Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType = WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
$engines = @()
foreach ($tag in $env:REHLET_READ_LANGUAGES -split ',') {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($tag))
    if ($engine) { $engines += $engine }
}
if (-not $engines) { exit 3 }
$out = [System.IO.StreamWriter]::new($env:REHLET_READ_OUT, $false, [System.Text.UTF8Encoding]::new($false))
foreach ($path in [System.IO.File]::ReadAllLines($env:REHLET_READ_LIST)) {
    $record = @{ lines = @() }
    try {
        $file = Await-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
        $stream = Await-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        try {
            $decoder = Await-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Await-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            foreach ($engine in $engines) {
                $result = Await-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
                foreach ($line in $result.Lines) {
                    $left = [double]::MaxValue; $top = [double]::MaxValue; $right = 0; $bottom = 0
                    foreach ($word in $line.Words) {
                        $box = $word.BoundingRect
                        $left = [Math]::Min($left, $box.X); $top = [Math]::Min($top, $box.Y)
                        $right = [Math]::Max($right, $box.X + $box.Width); $bottom = [Math]::Max($bottom, $box.Y + $box.Height)
                    }
                    $record.lines += @{ text = $line.Text; box = @([int]$left, [int]$top, [int]$right, [int]$bottom) }
                }
            }
        } finally { $stream.Dispose() }
    } catch { $record.error = $_.Exception.GetType().Name }
    $out.WriteLine(($record | ConvertTo-Json -Compress -Depth 4))
}
$out.Close()
"""

# As -EncodedCommand takes it, so no quote in the script is lost on the way.
_ENCODED_SCRIPT = base64.b64encode(SCRIPT.encode("utf-16-le")).decode("ascii")


class ReaderUnavailable(Exception):
    pass


def read_photos(paths, workers=1):
    """The lines of writing on each photo, in the order given: [{"text", "box": (left, top,
    right, bottom)}], or None for a photo that couldn't be opened. `workers` readers run side
    by side, each a process of its own."""
    if sys.platform != "win32":
        raise ReaderUnavailable("the text reader is the one built into Windows")
    paths = list(paths)
    workers = max(min(workers, len(paths) // 20), 1)
    size = min(BATCH, -(-len(paths) // workers)) or 1
    batches = [paths[start:start + size] for start in range(0, len(paths), size)]
    if workers == 1:
        read = [_read_batch(batch) for batch in batches]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            read = list(pool.map(_read_batch, batches))
    return [lines for batch in read for lines in batch]


def _read_batch(paths):
    with tempfile.TemporaryDirectory(prefix="rehlet-read-") as folder:
        list_file, out_file = os.path.join(folder, "photos.txt"), os.path.join(folder, "lines.jsonl")
        with open(list_file, "w", encoding="utf-8") as handle:
            handle.write("\n".join(os.path.abspath(path) for path in paths))
        try:
            done = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", _ENCODED_SCRIPT],
                env={**os.environ, "REHLET_READ_LIST": list_file, "REHLET_READ_OUT": out_file,
                     "REHLET_READ_LANGUAGES": LANGUAGES},
                capture_output=True, timeout=60 + len(paths) * SECONDS_PER_PHOTO,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ReaderUnavailable(type(error).__name__) from error
        if done.returncode != 0 or not os.path.exists(out_file):
            raise ReaderUnavailable(f"reader exit {done.returncode}")
        with open(out_file, encoding="utf-8") as handle:
            records = [json.loads(line) for line in handle if line.strip()]
    if len(records) != len(paths):
        raise ReaderUnavailable("the reader stopped part-way")
    return [None if "error" in record else _lines(record) for record in records]


def _lines(record):
    lines = record.get("lines") or []
    if isinstance(lines, dict):  # PowerShell writes a list of one as the one
        lines = [lines]
    return [{"text": line["text"], "box": tuple(line["box"])} for line in lines]
