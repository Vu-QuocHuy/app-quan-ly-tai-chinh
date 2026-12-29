$ErrorActionPreference='Stop'
$ten=Join-Path $PSScriptRoot 'BaoCao_ToiUuAI_Finmi_Nhom12_v11'
$w=New-Object -ComObject Word.Application
$w.Visible=$false
$w.DisplayAlerts=0
try {
    $d=$w.Documents.Open("$ten.docx")
    foreach($t in $d.TablesOfContents){$t.Update()}
    foreach($t in $d.TablesOfFigures){$t.Update()}
    $null=$d.Fields.Update()
    $d.Save()
    $d.ExportAsFixedFormat("$ten.pdf",17)
    $d.Close(0)
} finally {
    $w.Quit()
}
Write-Output "Updated Word TOC and exported PDF: $ten.pdf"
