param(
 [Parameter(Mandatory=$true)][string]$Library,
 [ValidateSet('init','add','revise','prepare','draft','preview','rollback','release')][string]$Action='prepare',
 [string]$File,
 [string]$SourceId,
 [string]$Pages,
 [ValidateSet('off','auto')][string]$Ocr='off',
 [string]$CourseId='course-draft',
 [string]$Title='资料整理草稿',
 [string]$Package
)
$ErrorActionPreference='Stop'
$taskRoot=Split-Path $PSScriptRoot -Parent
$taskBundled=Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$taskPython=if(Test-Path -LiteralPath $taskBundled){$taskBundled}else{(Get-Command python -ErrorAction Stop).Source}
$taskLib=[IO.Path]::GetFullPath($Library)
$taskReport=Join-Path $taskLib ('last-'+$Action+'.json')
if($Action -in 'preview','rollback','release'){
 $taskArgs=@('-X','utf8',(Join-Path $PSScriptRoot 'platform.py'))
 if($Action -eq 'preview'){
  if(!$Package){$Package=Join-Path $taskLib 'curated\course'}
  $taskArgs+=@('course-preview','--package',$Package,'--out',(Join-Path $taskLib 'preview'),'--report',$taskReport)
 }elseif($Action -eq 'rollback'){$taskArgs+=@('course-rollback','--out',(Join-Path $taskLib 'preview'),'--report',$taskReport)}
 else{
  if(!$Package){$Package=Join-Path $taskLib 'curated\course'}
  $taskArgs+=@('release-build','--site','course-atlas','--package',$Package,'--out',(Join-Path $taskLib 'release-candidate'),'--report',$taskReport)
 }
}else{
 $taskArgs=@('-X','utf8',(Join-Path $PSScriptRoot 'materials.py'),'--report',$taskReport,$Action,'--library',$taskLib)
 if($Action -in 'add','revise'){
  if(!$File){throw '请用 -File 指定PDF、PPTX或DOCX文件。'}
  if(!$SourceId){
   $taskPath=[IO.Path]::GetFullPath($File).ToLowerInvariant()
   $taskHasher=[Security.Cryptography.SHA256]::Create()
   $taskHash=[BitConverter]::ToString($taskHasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($taskPath))).Replace('-','').ToLowerInvariant()
   $SourceId='file:'+$taskHash.Substring(0,24)
  }
  $taskArgs+=@('--file',$File,'--source-id',$SourceId)
  if($Action -eq 'add'){
   if($Pages){$taskArgs+=@('--pages',$Pages)}
   $taskArgs+=@('--ocr',$Ocr)
  }
 }elseif($Action -eq 'draft'){$taskArgs+=@('--course-id',$CourseId,'--title',$Title,'--out',(Join-Path $taskLib 'curated\course'))}
}
& $taskPython @taskArgs
$taskCode=$LASTEXITCODE
if($taskCode -eq 3){Write-Host '发布检查被容量或授权门禁阻断，请查看报告。未部署、未推送。'}
elseif($taskCode -ne 0){Write-Host '处理未完成，请查看报告中的错误。已有原始资料不会被删除。'}
elseif($Action -eq 'prepare'){Write-Host '已处理新增/变化的来源。只把 ai-batches/index.json 中 pending 的资料包交给AI；工具不会自动调用AI。'}
elseif($Action -eq 'preview'){Write-Host ('本地预览入口：'+(Join-Path $taskLib 'preview\index.html'))}
exit $taskCode
