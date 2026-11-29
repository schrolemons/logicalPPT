param([Parameter(Mandatory=$true)][string]$Deck,[Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference='Stop'
$sourcePath=(Resolve-Path -LiteralPath $Deck).Path
if([IO.Path]::GetExtension($sourcePath) -ine '.pptx'){ throw 'Expected a PowerPoint .pptx file' }
if([IO.Path]::GetFullPath($Output) -ieq $sourcePath){ throw 'Choose a separate output for geometry' }
$alreadyOpen=@(Get-Process POWERPNT -ErrorAction SilentlyContinue).Count -gt 0
$app=New-Object -ComObject PowerPoint.Application
$deckObject=$null
function Read-TextBounds($shape){
    if($shape.Type -eq 6){
        for($k=1;$k -le $shape.GroupItems.Count;$k++){Read-TextBounds $shape.GroupItems.Item($k)}
        return
    }
    if($shape.HasTable -eq -1){
        for($r=1;$r -le $shape.Table.Rows.Count;$r++){
            for($c=1;$c -le $shape.Table.Columns.Count;$c++){Read-TextBounds $shape.Table.Cell($r,$c).Shape}
        }
        return
    }
    if($shape.Visible -eq 0 -or !$shape.HasTextFrame -or !$shape.TextFrame.HasText){return}
    $range=$shape.TextFrame.TextRange
    $lineData=@()
    foreach($para in $range.Paragraphs()){
        $lastLine=$para.Lines($para.Lines().Count,1)
        $lineData+=@{count=[int]$para.Lines().Count;last=$lastLine.Text.Trim()}
    }
    [PSCustomObject]@{name=$shape.Name;text=$range.Text; box=@([double]$shape.Left,[double]$shape.Top,[double]$shape.Width,[double]$shape.Height);ink=@([double]$range.BoundLeft,[double]$range.BoundTop,[double]$range.BoundWidth,[double]$range.BoundHeight);lines=$lineData;rotation=[double]$shape.Rotation}
}
try{
    $deckObject=$app.Presentations.Open($sourcePath,-1,0,0)
    $slides=@(foreach($slide in $deckObject.Slides){
        [PSCustomObject]@{number=[int]$slide.SlideIndex;shapes=@(foreach($shape in $slide.Shapes){Read-TextBounds $shape})}
    })
    $algorithm=[Security.Cryptography.SHA256]::Create()
    $stream=[IO.File]::OpenRead($sourcePath)
    try{$digest=[BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-','').ToLowerInvariant()}
    finally{$stream.Dispose();$algorithm.Dispose()}
    $measured=@{sha256=$digest;width=[double]$deckObject.PageSetup.SlideWidth;height=[double]$deckObject.PageSetup.SlideHeight;slides=$slides}
    [IO.File]::WriteAllText([IO.Path]::GetFullPath($Output),($measured | ConvertTo-Json -Depth 10),[Text.UTF8Encoding]::new($false))
}finally{
    if($deckObject){$deckObject.Close()}
    if(!$alreadyOpen -and $app.Presentations.Count -eq 0){$app.Quit()}
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($app)
}
