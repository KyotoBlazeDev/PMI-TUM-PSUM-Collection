using System.Globalization;

namespace PSUM_WinUI_3_Edition.Services;

public static class BatteryChemistry
{
    public static string? Decode(string? raw, bool cimEnumeration = false)
    {
        string? value = raw?.Trim();
        if (string.IsNullOrEmpty(value)) return null;
        if (uint.TryParse(value, NumberStyles.Integer, CultureInfo.InvariantCulture, out uint number))
        {
            if (cimEnumeration)
                return number switch
                {
                    1 => "Other", 2 => "Unknown", 3 => "Lead acid", 4 => "Nickel-cadmium",
                    5 => "Nickel-metal hydride", 6 => "Lithium-ion", 7 => "Zinc air",
                    8 => "Lithium polymer", _ => value
                };
            char[] code = Enumerable.Range(0, 4).Select(i => (char)((number >> (8 * i)) & 255)).ToArray();
            if (code[0] != '\0' && code.All(c => c == '\0' || c is >= ' ' and <= '~'))
                value = new string(code).Split('\0')[0].Trim();
        }
        return value.ToUpperInvariant() switch
        {
            "LION" or "LI-I" or "LI-ION" or "LITHIUM-ION" => "Lithium-ion",
            "LIP" or "LI-POLY" or "LI-POLYMER" or "LITHIUM POLYMER" => "Lithium polymer",
            "PBAC" => "Lead acid", "NICD" => "Nickel-cadmium", "NIMH" => "Nickel-metal hydride",
            "NIZN" => "Nickel-zinc", "RAM" => "Rechargeable alkaline-manganese", _ => value
        };
    }
}

