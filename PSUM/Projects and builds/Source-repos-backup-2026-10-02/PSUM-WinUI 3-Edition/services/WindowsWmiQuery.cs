using System.Collections;
using System.Runtime.InteropServices;

namespace PSUM_WinUI_3_Edition.Services;

/// <summary>Read-only local WMI Automation adapter. Invoke on a background thread.</summary>
public sealed class WindowsWmiQuery : IWmiQuery
{
    public WmiQueryResult Query(string nameSpace, string className)
    {
        var result = new List<WmiRow>();
        object? locator = null, service = null, rows = null;
        string stage = "connect";
        try
        {
            var type = Type.GetTypeFromProgID("WbemScripting.SWbemLocator")
                ?? throw new COMException("Windows WMI Automation is unavailable.");
            locator = Activator.CreateInstance(type)!;
            service = ((dynamic)locator).ConnectServer(".", nameSpace);
            stage = "query";
            // Keep the collection rewindable: .NET's COM enumerator may call Reset.
            rows = ((dynamic)service).ExecQuery($"SELECT * FROM {className}", "WQL", 16);
            stage = "enumerate";
            foreach (object row in (IEnumerable)rows)
            {
                object? properties = null;
                try
                {
                    stage = "properties";
                    var values = new Dictionary<string, object?>();
                    properties = ((dynamic)row).Properties_;
                    foreach (object property in (IEnumerable)properties)
                    {
                        try { values[(string)((dynamic)property).Name] = ((dynamic)property).Value; }
                        finally { Release(property); }
                    }
                    result.Add(new WmiRow(values));
                    stage = "enumerate";
                }
                finally { Release(properties); Release(row); }
            }
            return new(result);
        }
        catch (COMException exception) { return new(result, $"{nameSpace}\\{className} ({stage}): 0x{exception.HResult:X8}"); }
        finally { Release(rows); Release(service); Release(locator); }
    }

    private static void Release(object? value)
    {
        if (value is not null && Marshal.IsComObject(value)) Marshal.FinalReleaseComObject(value);
    }
}

