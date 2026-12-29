param(
  [Parameter(Mandatory=$true)][string]$Program,
  [switch]$Network,
  [switch]$Loopback,
  [ValidateRange(0,65535)][int]$ServicePort=0,
  [switch]$Inspect
)
$ErrorActionPreference='Stop'
if (($Network -and ($Loopback -or $ServicePort)) -or ($Loopback -and $ServicePort)) {
  throw 'Choose only one relay fixture'
}
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$App=[System.Windows.Automation.AutomationElement]
$tree=[System.Windows.Automation.TreeScope]
$any=[System.Windows.Automation.Condition]::TrueCondition
$inv=[System.Windows.Automation.InvokePattern]::Pattern
$val=[System.Windows.Automation.ValuePattern]::Pattern
$tog=[System.Windows.Automation.TogglePattern]::Pattern
$procs=[Collections.Generic.List[object]]::new()

function Elements($w){
  $w.FindAll($tree::Descendants, $any)
}

function Find-Widget($w,[string]$name,[int]$seconds=8){
  $end=(Get-Date).AddSeconds($seconds)
  do {
    $condition=[System.Windows.Automation.PropertyCondition]::new($App::NameProperty,$name)
    $found=$w.FindAll($tree::Descendants,$condition)
    foreach($item in $found){
      if(!$item.Current.IsOffscreen -and $item.Current.IsEnabled){return $item}
    }
    Start-Sleep -Milliseconds 120
  } while((Get-Date) -lt $end)
  throw "Missing or disabled control: $name"
}

function Press($w,[string]$name,[int]$seconds=8){
  $element=Find-Widget $w $name $seconds
  $element.GetCurrentPattern($inv).Invoke()
  Start-Sleep -Milliseconds 320
}

function Start-TestWindow {
  if($Loopback) {
    $fixture=Join-Path $PSScriptRoot 'check_local_app.py'
    $mode=if(!$procs.Count){'--host'}else{'--join'}
    $launcher=Start-Process -FilePath $Program -ArgumentList @('-X','utf8',('"' + $fixture + '"'),$mode) -PassThru -WindowStyle Hidden
    Start-Sleep -Milliseconds 620
    $child=Get-CimInstance Win32_Process -Filter "ParentProcessId=$($launcher.Id) AND Name='python.exe'" | Select-Object -First 1
    $p=if($child){Get-Process -Id $child.ProcessId}else{$launcher}
  } else {
    $argsList=@('--isolated-session')
    if ($ServicePort) { $argsList+=@('--loopback-service',"$ServicePort") }
    $p=Start-Process -FilePath $Program -ArgumentList $argsList -PassThru -WindowStyle Hidden
  }
  $procs.Add($p)
  $filter=[System.Windows.Automation.PropertyCondition]::new($App::ProcessIdProperty,[int]$p.Id)
  $until=(Get-Date).AddSeconds(30)
  do{
    $windows=$App::RootElement.FindAll($tree::Children,$filter)
    foreach($w in $windows){
      if($w.Current.ClassName -eq 'Home' -and $w.Current.Name -like '*隔离测试*'){
        $null=Find-Widget $w '邀请另一半'
        return $w
      }
    }
    Start-Sleep -Milliseconds 220
  }while((Get-Date) -lt $until -and !$p.HasExited)
  throw 'App startup did not complete'
}

function Report-Window($w){
  Elements $w | Where-Object {!$_.Current.IsOffscreen -and $_.Current.Name} | ForEach-Object {$_.Current.ClassName+' ['+$_.Current.Name+']'}
}

function Read-Field($w,$name) {
  $field=Find-Widget $w $name
  $pattern=$null
  if ($field.TryGetCurrentPattern($val,[ref]$pattern)) { return $pattern.Current.Value }
  return $field.GetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern).DocumentRange.GetText(-1).Trim()
}
function Fill($w,$name,$data) {
  $field=Find-Widget $w $name
  $field.GetCurrentPattern($val).SetValue($data)
  Start-Sleep -Milliseconds 140
}

function Match-Control($w,[string]$pattern,[int]$seconds=8) {
  $end=(Get-Date).AddSeconds($seconds)
  do {
    foreach ($el in (Elements $w)) {
      if (!$el.Current.IsOffscreen -and $el.Current.Name -match $pattern) { return $el.Current.Name }
    }
    Start-Sleep -Milliseconds 180
  } while((Get-Date) -lt $end)
  throw "Missing UI state: $pattern"
}

function Test-ConnectionFlow($a) {
  $b=Start-TestWindow
  Press $b '邀请另一半'
  Press $b '我有邀请码'
  foreach($w in @($a,$b)){
    Press $w '更换中继'
  }
  $url=Read-Field $a 'HTTPS 中继地址'
  if ($Loopback) {
    if($url -notmatch '^http://127\.0\.0\.1:\d+$'){throw 'Not a loopback fixture'}
    Fill $b 'HTTPS 中继地址' $url
  } elseif($ServicePort) {
    if($url -cne "http://127.0.0.1:$ServicePort/pair") {throw 'Expected isolated loopback service'}
  } elseif(!$Network -or $url -ne 'https://ntfy.sh'){throw 'Public test not opted in or wrong host'}
  if ((Read-Field $b 'HTTPS 中继地址') -ne $url) { throw 'Mismatch in relay configuration' }
  foreach($w in @($a,$b)){
    Press $w '更换中继'
    $consent=Find-Widget $w '同意通过以上中继建立双人连接'
    $consent.GetCurrentPattern($tog).Toggle()
  }
  Fill $a '我的昵称' '测试甲'
  Fill $b '我的昵称' '测试乙'
  Press $a '生成一次性邀请'
  Press $a '查看邀请码'
  $code=Read-Field $a '我的一次性邀请码'
  if (!$code.StartsWith('BD1-')){throw 'Missing invitation'}
  Press $a '查看邀请码'
  Fill $b '对方的邀请码' $code
  $code=$null
  Press $b '加入配对'
  $ok='数字相同，确认配对'
  $null=Find-Widget $a $ok 48
  $null=Find-Widget $b $ok 48
  $match='^\d{4}\s+\d{4}$'
  if((Match-Control $a $match) -ne (Match-Control $b $match)){throw 'Pair check failed'}
  Press $a $ok
  Press $b $ok
  $null=Find-Widget $a '送出抱抱' 48
  $null=Find-Widget $b '送出抱抱' 48
  Write-Output 'PASS: invitation, two matching verification numbers, two confirmations'
  $data='虚构验收消息'
  Fill $a '附言' $data
  $start=Get-Date
  Press $a '送出抱抱'
  Press $b '打开来信' 48
  if ((Read-Field $b '来信内容').Trim() -ne $data){ throw 'Letter mismatch' }
  $null=Find-Widget $b '抱抱'
  Write-Output ('PASS: received original action and text in '+[math]::Round(((Get-Date)-$start).TotalSeconds,1)+' s (includes UI)')
  Press $b '再播一次'
  Press $b '回个抱抱'
  Press $a '打开来信' 48
  $null=Find-Widget $a '回抱'
  Press $a '返回信箱'
  foreach($w in @($a,$b)) {
    $null=Match-Control $w '^送出.+设备已收$' 48
  }
  Write-Output 'PASS: replay, reply, both devices acknowledged delivery'
}

function Exit-TestWindows {
  foreach($p in $procs){
    if($p.HasExited){continue}
    $filter=[System.Windows.Automation.PropertyCondition]::new($App::ProcessIdProperty,[int]$p.Id)
    $w=$App::RootElement.FindAll($tree::Children,$filter) | Where-Object {$_.Current.ClassName -eq 'Home'} | Select-Object -First 1
    if($w) {
      Press $w '偏好'
      Press $w '退出彼端'
    }
    if(!$p.WaitForExit(6000) -or (!$Loopback -and $p.ExitCode -ne 0)){throw 'Isolated application failed to exit normally'}
    Write-Output 'Clean shutdown'
  }
}

try{
  $a=Start-TestWindow
  if($Inspect){Report-Window $a}
  Press $a '小粉猩'
  Press $a '播放抱抱'
  Press $a '动作册'
  Press $a '试播'
  Fill $a '查找动作' '工作'
  $null=Match-Control $a '小粉猩.*轮换 1/1'
  $choice=Find-Widget $a '小粉猩在电脑前参与轮换'
  $choice.GetCurrentPattern($tog).Toggle()
  $null=Match-Control $a '小粉猩.*轮换 0/1'
  Press $a '恢复小粉猩「工作」默认动作'
  $null=Match-Control $a '小粉猩.*轮换 1/1'
  Fill $a '查找动作' '洗澡'
  $null=Match-Control $a '小粉猩暂无「洗澡」原片'
  Fill $a '查找动作' ''
  Write-Output 'PASS: status-only GIF, opt out, restore and missing status'
  Press $a '信箱'
  Press $a '邀请另一半'
  if($Inspect){Report-Window $a}
  Write-Output 'PASS: app, roles, preview, album, mailbox, pairing'
  if ($Loopback -or $Network -or $ServicePort) {Test-ConnectionFlow $a}
} finally {
  Exit-TestWindows
}
