#ifndef PSUM_WMI_H
#define PSUM_WMI_H
#include "../psum.h"
#define COBJMACROS
#include <wbemidl.h>

typedef void (*WmiRowHandler)(IWbemClassObject *row, void *context);
bool wmi_query(const wchar_t *name_space, const wchar_t *class_name,
               WmiRowHandler handler, void *context);
bool wmi_number(IWbemClassObject *row, const wchar_t *name, double *value);
bool wmi_int(IWbemClassObject *row, const wchar_t *name, int *value);
bool wmi_bool(IWbemClassObject *row, const wchar_t *name, bool *value);
bool wmi_text(IWbemClassObject *row, const wchar_t *name, wchar_t *value, size_t capacity);
#endif
