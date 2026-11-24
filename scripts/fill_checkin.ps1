$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
Add-Type -AssemblyName System.Drawing
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$source=Join-Path $root 'Midpoint Check-in Template.docx'
$destination=Join-Path $root 'ASTROBOT Midpoint Check-in Completed.docx'
$qa=Join-Path $root 'artifacts/qa/document'
[IO.Directory]::CreateDirectory($qa) | Out-Null
$hash=(Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash

# The screenshot pair is a layout composition of actual browser captures.
$left=[Drawing.Image]::FromFile((Join-Path $root 'artifacts/screenshots/mission-1.png'))
$right=[Drawing.Image]::FromFile((Join-Path $root 'artifacts/screenshots/mission-2.png'))
$pair=[Drawing.Bitmap]::new(2900,1000)
$g=[Drawing.Graphics]::FromImage($pair)
try {
    $g.Clear([Drawing.Color]::White)
    $g.DrawImage($left,0,0,1440,1000)
    $g.DrawImage($right,1460,0,1440,1000)
    $pair.Save((Join-Path $qa 'screens.png'),[Drawing.Imaging.ImageFormat]::Png)
} finally {$g.Dispose();$pair.Dispose();$left.Dispose();$right.Dispose()}

$zip=[IO.Compression.ZipFile]::OpenRead($source)
try {
    $reader=[IO.StreamReader]::new($zip.GetEntry('word/document.xml').Open())
    [xml]$xml=$reader.ReadToEnd();$reader.Dispose()
    $ns=[Xml.XmlNamespaceManager]::new($xml.NameTable)
    $ns.AddNamespace('w','http://schemas.openxmlformats.org/wordprocessingml/2006/main')
    $ns.AddNamespace('wp','http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing')
    $ns.AddNamespace('a','http://schemas.openxmlformats.org/drawingml/2006/main')
    $paragraphs=@($xml.SelectNodes('//w:body/w:p',$ns))
    $inventory=@()
    foreach($entry in $zip.Entries){
        $s=$entry.Open();$sha=[Security.Cryptography.SHA256]::Create()
        try{$entryHash=[BitConverter]::ToString($sha.ComputeHash($s)).Replace('-','')}finally{$s.Dispose();$sha.Dispose()}
        $inventory+=@{part=$entry.FullName;bytes=$entry.Length;sha256=$entryHash;editable=$entry.FullName -in @('word/document.xml','word/media/image1.png')}
    }
    $inventory | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $qa 'package-inventory.json') -Encoding UTF8
    @"
# Template execution contract
Reference: $source
SHA256: $hash
Reference rendered with Word native page layout at artifacts/qa/template/page-1.png. One page, one section.
US Letter portrait 12240 by 15840 twips. Margins 1440 twips on all sides. Header/footer distances 720 twips. One column.
Normal: Times New Roman 12 pt black, single line spacing, 5 pt after. Title: same family/size bold, 3 pt after. Heading1: 12 pt bold, 7 pt before/3 pt after. Caption: 12 pt, 5 pt after. Preserve the title, course, author lines and four existing section headings.
No tables, headers, footers, text boxes, or content controls in the body. The existing inline image occupies body paragraph 8, caption paragraph 9.
Editable slots in word/document.xml body paragraphs: 4 implementation, 5 code, 6 optional progress estimate removed, 7 embodiment, 9 caption, 11 testing, 13 scope, 15 and 16 remaining milestones.
Retain original paragraph/run properties except removal of the placeholder FillIn character style. Bold lead-in labels remain bold. Preserve every other package part byte-for-byte.
Image deviation authorized by user: replace enclosure picture with the two live child-screen screenshots. Resize image extent to 6.5 by 2.24 inches, preserving montage aspect ratio. Update image alt text and caption.
Remaining milestones are proposed shared team actions before the next demo and before recruitment; no specific due date or individual owner was supplied.
Fidelity gates: template hash unchanged, section/style parts unchanged, only document.xml and image1.png differ, all placeholders filled/removed, final output one page, visually inspect the final Word page image.
"@ | Set-Content (Join-Path $qa 'artifact.md') -Encoding UTF8

    function Fill-Paragraph([int]$Index,[string]$Text,[bool]$HasLabel=$false) {
        $p=$paragraphs[$Index]
        $runs=$p.SelectNodes('w:r',$ns)
        if($HasLabel){
            $label=$runs.Item(0).CloneNode($true)
            $body=$runs.Item($runs.Count-1).CloneNode($true)
        }else{$body=$runs.Item(0).CloneNode($true)}
        foreach($node in @($p.ChildNodes)){if($node.LocalName -ne 'pPr'){[void]$p.RemoveChild($node)}}
        if($HasLabel){[void]$p.AppendChild($label)}
        foreach($node in @($body.ChildNodes)){if($node.LocalName -ne 'rPr'){[void]$body.RemoveChild($node)}}
        foreach($node in @($body.SelectNodes('w:rPr/w:rStyle|w:rPr/w:i|w:rPr/w:b',$ns))){[void]$node.ParentNode.RemoveChild($node)}
        $t=$xml.CreateElement('w','t',$ns.LookupNamespace('w'))
        $space=$xml.CreateAttribute('xml','space','http://www.w3.org/XML/1998/namespace');$space.Value='preserve';[void]$t.Attributes.Append($space)
        $t.InnerText=$Text
        [void]$body.AppendChild($t);[void]$p.AppendChild($body)
    }
    Fill-Paragraph 4 ' We now play both missions in the browser and simulator: decode three rhythms, then identify a fictional home planet using two investigated clues.' $true
    Fill-Paragraph 5 ' game.py handles rhythms; study.py and planets.py check planet choices, manage feedback and unaided questions, and log trials. analyze_trials.py exports per-mission accuracy, retries, disclosure, timing, and ratings.' $true
    [void]$paragraphs[6].ParentNode.RemoveChild($paragraphs[6])
    Fill-Paragraph 7 ' Children use large answer buttons, clue cards, and evidence checkboxes. Reachy supplies pulse cues and gestures; physical props remain untested.' $true
    Fill-Paragraph 9 'Figure 1. Live child-facing screens for Mission 1 and Mission 2.'
    Fill-Paragraph 11 'On November 23, we ran 24 scripted trials: three matched seeds, four response scenarios, and guided hints versus direct corrections. All 48 mission runs completed. Six intentional stops correctly left follow-ups missing. In each condition, scripted follow-up accuracy was 9/12 for Mission 1 and 6/9 for Mission 2, with three missing. These check the pipeline, not learning. All 22 automated checks passed. Two MuJoCo runs completed both missions with 120 finite joint samples; speech gestures were shortened. Browser controls and mobile layout passed. Evidence: artifacts/pilot-verified, artifacts/mujoco-final, and artifacts/screenshots.'
    Fill-Paragraph 13 'We extended the rhythm-only prototype to both missions, using fictional planet clues and one unaided question after each mission. A next pilot would compare six teams, three per condition, on matched puzzles, follow-up accuracy, and helpfulness. No children have been tested.'
    Fill-Paragraph 15 'Team, before the next demo: verify printed cards, microphone, sound, enclosure clearance, and projection on the physical robot.'
    Fill-Paragraph 16 'Team, before recruitment: rehearse the full flow, confirm duration and wording, and freeze the pilot protocol. Run commands and analysis definitions are in TESTING.md.'
    $width=5943600;$height=[int]($width*1000/2900)
    foreach($extent in $xml.SelectNodes('//wp:extent|//a:xfrm/a:ext',$ns)){$extent.SetAttribute('cx',"$width");$extent.SetAttribute('cy',"$height")}
    foreach($desc in $xml.SelectNodes('//wp:docPr',$ns)){$desc.SetAttribute('descr','Live browser screenshots of the rhythm mission and fictional planet investigation mission.');$desc.SetAttribute('name','ASTROBOT child screens')}
    $tmp=Join-Path $qa 'document.xml';$xml.Save($tmp)
    $output=[IO.Compression.ZipFile]::Open($destination,[IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach($entry in $zip.Entries){
            $new=$output.CreateEntry($entry.FullName,[IO.Compression.CompressionLevel]::Optimal)
            $target=$new.Open()
            try{
                if($entry.FullName -eq 'word/document.xml'){$bytes=[IO.File]::ReadAllBytes($tmp);$target.Write($bytes,0,$bytes.Length)}
                elseif($entry.FullName -eq 'word/media/image1.png'){$bytes=[IO.File]::ReadAllBytes((Join-Path $qa 'screens.png'));$target.Write($bytes,0,$bytes.Length)}
                else{$s=$entry.Open();try{$s.CopyTo($target)}finally{$s.Dispose()}}
            }finally{$target.Dispose()}
        }
    }finally{$output.Dispose()}
}finally{$zip.Dispose()}
if((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $hash){throw 'Reference template changed'}
Write-Output $destination
