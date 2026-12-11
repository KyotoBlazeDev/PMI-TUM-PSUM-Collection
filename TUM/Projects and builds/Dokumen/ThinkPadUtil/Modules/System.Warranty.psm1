# =============================================================================
# ThinkPad Utility Management — System.Warranty
# Warranty information via Lenovo_WarrantyInformation
# =============================================================================

function WarrantyInfo {
    Show-Header
    Write-Host "[ Warranty - Lenovo_WarrantyInformation ]"
    Write-Host ""

    if (-not (Test-LenovoNamespace)) {
        Get-LenovoNamespaceUnavailableMessage -Feature "warranty information"
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    try {
        $w = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_WarrantyInformation -ErrorAction Stop

        Write-Host "Serial : $($w.SerialNumber)"
        Write-Host "Start  : $($w.StartDate)"
        Write-Host "End    : $($w.EndDate)"
        Write-Host "Last Sync : $($w.LastUpdateTime)"
    }
    catch {
        Log-Error "root\Lenovo" "Lenovo_WarrantyInformation" $_
        Write-Host "Warranty data unavailable." -ForegroundColor Red
    }

    Read-Host "Press ENTER"
}

