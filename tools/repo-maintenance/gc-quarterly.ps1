# 季度仓库维护：压缩对象、清理无引用
# 手动执行：powershell -ExecutionPolicy Bypass -File E:\AI\WhaleGirl\tools\repo-maintenance\gc-quarterly.ps1
$repos = @('E:\AI', 'E:\AI\dsh-fish-house')
foreach ($r in $repos) {
  if (Test-Path (Join-Path $r '.git')) {
    Write-Host "== $r"
    git -C $r reflog expire --expire=now --all
    git -C $r gc --aggressive --prune=now
    git -C $r count-objects -vH
  }
}