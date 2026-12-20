<#
.SYNOPSIS
    Hiển thị nhanh trạng thái bàn giao AI Reach và tạo prompt chuyển AI.
.EXAMPLE
    .\scripts\handoff-status.ps1
    .\scripts\handoff-status.ps1 -Copy
    .\scripts\handoff-status.ps1 -WebPrompt -Copy
#>
param(
    [switch]$Copy,
    [switch]$WebPrompt
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$WorkspaceRoot = Split-Path -Parent $PSScriptRoot
$HandoffFile   = Join-Path $WorkspaceRoot "handoff\HANDOFF.md"
$TasksFile     = Join-Path $WorkspaceRoot "handoff\TASKS.md"
$RepoDir       = Join-Path $WorkspaceRoot "agent-reach"

function Read-Utf8Safe {
    param([string]$Path)
    if (Test-Path $Path) {
        return Get-Content -Path $Path -Raw -Encoding UTF8
    }
    return "(Không tìm thấy file: $Path)"
}

$GitStatus = "(Không tìm thấy git repo tại $RepoDir)"
$GitDiff   = ""
if (Test-Path (Join-Path $RepoDir ".git")) {
    $GitStatus = (git -C $RepoDir status -sb 2>&1) -join "`n"
    $GitDiff   = (git -C $RepoDir diff --stat 2>&1) -join "`n"
}

if ($WebPrompt) {
    $handoffContent = Read-Utf8Safe $HandoffFile
    $tasksContent   = Read-Utf8Safe $TasksFile

    $output = @"
Tôi đang tiếp tục dự án AI Reach (workspace: $WorkspaceRoot) sau khi hết quota ở AI trước.
Hãy đọc toàn bộ ngữ cảnh bên dưới, tóm tắt 3-5 dòng rồi đề xuất hoặc làm tiếp bước tiếp theo. Khi kết thúc phiên, hãy xuất ra phiên bản cập nhật mới cho HANDOFF.md để tôi lưu lại.

=== GIT STATUS (agent-reach) ===
$GitStatus
$(if ($GitDiff) { "`n=== GIT DIFF STAT ===`n$GitDiff" } else { "" })

=== handoff/HANDOFF.md ===
$handoffContent

=== handoff/TASKS.md ===
$tasksContent
"@
}
else {
    $output = @"
=== AI REACH HANDOFF SUMMARY ===
Workspace : $WorkspaceRoot
Repo Git  : $RepoDir
$GitStatus
$(if ($GitDiff) { "`nDiff stat:`n$GitDiff" } else { "Working tree: sạch (không có thay đổi chưa commit)" })

--- Prompt nhanh để dán cho AI mới (Antigravity / Codex / Claude Code) ---
Tiếp tục dự án AI Reach từ phiên trước. Hãy đọc AGENTS.md, handoff/HANDOFF.md và handoff/TASKS.md, tóm tắt ngắn trạng thái hiện tại trong 3-5 dòng rồi thực hiện ngay bước tiếp theo.
"@
}

if ($Copy) {
    if ($WebPrompt) {
        Set-Clipboard -Value $output
    }
    else {
        $cliPrompt = "Tiếp tục dự án AI Reach từ phiên trước. Hãy đọc AGENTS.md, handoff/HANDOFF.md và handoff/TASKS.md, tóm tắt ngắn trạng thái hiện tại trong 3-5 dòng rồi thực hiện ngay bước tiếp theo."
        Set-Clipboard -Value $cliPrompt
    }
    Write-Output $output
    Write-Output ""
    Write-Output "[OK] Đã copy prompt vào clipboard (Ctrl+V để dán cho AI tiếp theo)."
}
else {
    Write-Output $output
}
