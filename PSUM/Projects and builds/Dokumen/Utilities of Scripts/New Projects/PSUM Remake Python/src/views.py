"""Original PSUM screen sections adapted for Tkinter presentation."""
import re

from .analysis import classify, thermal
from .details import battery_details
from .models import cycles
from .providers import normalize


def battery_sections(battery):
    """FullCharge / Battery Information: preserve the original section order."""
    b = battery
    details = battery_details(b)
    result = classify(b)
    if b.source != 'root/Lenovo:Lenovo_Battery':
        return [('Battery Information',{'Manufacturer':b.manufacturer,'Design Capacity (mWh)':b.design,
                 'Full Charge Capacity (mWh)':b.full,'Health Percentage':b.health,'Cycle Count':b.cycles}),
                ('Classification',{'Classification':result['label'],'Message':result['message']})]
    firmware = details.get('FirmwareVersion')
    compact = re.sub(r'[^A-Za-z0-9]','',str(firmware or ''))
    if not compact or re.fullmatch(r'0+|[Ff]+',compact):
        firmware = None
    identity = {'Manufacturer':b.manufacturer,'FRU Part Number':details.get('FRUPartNumber'),
                'Barcode':details.get('BarCode'),'Device Chemistry':details.get('DeviceChemistry',details.get('Chemistry')),
                'Firmware Version':firmware,'Manufacture Date':details.get('ManufactureDate'),'First Use Date':details.get('FirstUseDate')}
    health = {'Battery Health':details.get('BatteryHealth'),'Condition':details.get('Condition'),
              'Cycle Count':b.cycles,'Design Capacity':b.raw.get('DesignCapacity',b.design),
              'Full Charge Capacity':b.raw.get('FullChargeCapacity',b.full),
              'Design Voltage':details.get('DesignVoltage',details.get('DesignedVoltage')),'Health %':b.health}
    charge = {'Status':b.status,'Remaining Capacity':b.raw.get('RemainingCapacity',b.remaining),
              'Remaining Percentage':b.raw.get('RemainingPercentage',b.charge),'Remaining Time':b.raw.get('RemainingTime'),
              'Charge Completion':details.get('ChargeCompletionTime'),'Adapter':details.get('Adapter')}
    electrical = {'Voltage':details.get('Voltage',b.voltage),'Wattage':details.get('Wattage'),
                  'Temperature (°C)':b.temp,'Thermal State':thermal(b.temp)}
    return [('Identity',identity),('Health',health),('Charge State',charge),('Electrical',electrical),
            ('Classification',{'Classification':result['label'],'Message':result['message']})]


def comprehensive_sections(snapshot):
    """Original ComprehensiveBatteryAnalysis uses EC + ACPI, not reliability."""
    data = snapshot.data
    rows = data.get('odometer',[])
    if rows:
        raw = rows[0]
        ec = {'Cycle Count':cycles(raw.get('Battery_cycles')) or None,
              'Shock Events':raw.get('Shock_events',raw.get('ShockEvents')),
              'Thermal':raw.get('Thermal_events',raw.get('ThermalEvents'))}
    else:
        ec = {'Status':'Lenovo cycle data unavailable.'}
    sections = [('Lenovo EC Data',ec,'root/Lenovo:Lenovo_Odometer')]
    has_acpi = bool(data.get('full'))
    selected = {key:data.get(key,[]) for key in (('static','full','status','cycle') if has_acpi else ('win_battery',))}
    batteries = normalize(selected)
    label = 'ACPI Battery Capacity Data' if has_acpi else 'Windows Battery (Fallback)'
    if not batteries:
        sections.append((label,{'Status':'No ACPI battery capacity data available.'},'Windows / ACPI'))
    for b in batteries:
        classification = classify(b)
        fields = {'Battery':b.name,'Manufacturer':b.manufacturer,'Design Capacity':b.design,
                  'Full Charge Capacity':b.full,'Health Percentage':b.health,'Cycle Count':b.cycles,
                  'Charge Remaining (%)':b.charge,'Status':b.status,'Classification':classification['label'],'Message':classification['message']}
        sections.append((label,fields,b.source))
    return sections
