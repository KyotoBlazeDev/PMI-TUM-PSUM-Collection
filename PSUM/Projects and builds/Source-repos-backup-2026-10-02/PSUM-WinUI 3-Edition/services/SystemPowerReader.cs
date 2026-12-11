using System.Runtime.InteropServices;
using PSUM_WinUI_3_Edition.Models;

namespace PSUM_WinUI_3_Edition.Services;

internal static class SystemPowerReader
{
    [StructLayout(LayoutKind.Sequential)]
    private struct PowerStatus
    {
        public byte AcLineStatus, BatteryFlag, BatteryLifePercent, SystemStatusFlag;
        public uint BatteryLifeTime, BatteryFullLifeTime;
    }

    [DllImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetSystemPowerStatus(out PowerStatus status);

    public static SystemPowerData? Read()
    {
        if (!OperatingSystem.IsWindows() || !GetSystemPowerStatus(out var status)) return null;
        return new(status.AcLineStatus switch { 0 => false, 1 => true, _ => null },
            status.BatteryLifePercent <= 100 ? status.BatteryLifePercent : null,
            status.BatteryLifeTime <= int.MaxValue ? (int)status.BatteryLifeTime : null);
    }
}

