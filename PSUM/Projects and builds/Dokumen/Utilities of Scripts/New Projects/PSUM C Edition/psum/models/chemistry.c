#include "../psum.h"
#include <wchar.h>
#include <wctype.h>
#include <stdint.h>
#include <stdlib.h>

static const wchar_t *known_chemistry(const wchar_t *value) {
    if (!_wcsicmp(value,L"LION") || !_wcsicmp(value,L"Li-I") ||
        !_wcsicmp(value,L"LiOn") || !_wcsicmp(value,L"Li-Ion") ||
        !_wcsicmp(value,L"Lithium-ion")) return L"Lithium-ion";
    if (!_wcsicmp(value,L"LIP") || !_wcsicmp(value,L"LiP") ||
        !_wcsicmp(value,L"Li-Poly") || !_wcsicmp(value,L"Lithium Polymer")) return L"Lithium polymer";
    if (!_wcsicmp(value,L"PbAc")) return L"Lead acid";
    if (!_wcsicmp(value,L"NiCd")) return L"Nickel-cadmium";
    if (!_wcsicmp(value,L"NiMH")) return L"Nickel-metal hydride";
    if (!_wcsicmp(value,L"NiZn")) return L"Nickel-zinc";
    if (!_wcsicmp(value,L"RAM")) return L"Rechargeable alkaline-manganese";
    return NULL;
}

static const wchar_t *cim_chemistry(unsigned long value) {
    static const wchar_t *names[]={NULL,L"Other",L"Unknown",L"Lead acid",
        L"Nickel-cadmium",L"Nickel-metal hydride",L"Lithium-ion",L"Zinc air",
        L"Lithium polymer"};
    return value<sizeof(names)/sizeof(names[0])?names[value]:NULL;
}

bool chemistry_decode(const wchar_t *raw,bool cim_enum,wchar_t *out,size_t capacity) {
    if (!raw || !out || !capacity) return false;
    while (iswspace(*raw)) raw++;
    wchar_t value[PSUM_TEXT];
    lstrcpynW(value,raw,PSUM_TEXT);
    size_t length=wcslen(value);
    while (length && iswspace(value[length-1])) value[--length]=0;
    if (!length) return false;

    wchar_t *end=NULL;
    unsigned long number=wcstoul(value,&end,10);
    while (end && iswspace(*end)) end++;
    if (end && end!=value && !*end) {
        const wchar_t *mapped=cim_enum?cim_chemistry(number):NULL;
        if (mapped) {lstrcpynW(out,mapped,(int)capacity);return true;}
        if (!cim_enum && number<=UINT32_MAX) {
            wchar_t fourcc[5]={0};
            for (int i=0;i<4;i++) fourcc[i]=(wchar_t)((number>>(8*i))&0xff);
            bool printable=true;
            for (int i=0;i<4;i++) if (fourcc[i] && !iswprint(fourcc[i])) printable=false;
            const wchar_t *known=printable?known_chemistry(fourcc):NULL;
            if (known) {lstrcpynW(out,known,(int)capacity);return true;}
            if (printable && fourcc[0]) {lstrcpynW(out,fourcc,(int)capacity);return true;}
        }
        /* Preserve future CIM values rather than assigning the wrong chemistry. */
        lstrcpynW(out,value,(int)capacity);
        return true;
    }
    const wchar_t *known=known_chemistry(value);
    lstrcpynW(out,known?known:value,(int)capacity);
    return true;
}
