#include <windows.h>
#include <shellapi.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command, int show) {
    (void)instance; (void)previous; (void)command; (void)show;
    wchar_t root[8192], python[8192], args[24576];
    const DWORD length = GetModuleFileNameW(NULL, root, 8192);
    if (length == 0 || length >= 8192) return 1;
    wchar_t *slash = wcsrchr(root, L'\\');
    if (slash == NULL) return 1;
    *slash = 0;
    int argc = 0;
    LPWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    const wchar_t *flag = argv != NULL && argc > 1 && wcscmp(argv[1], L"--select-game") == 0 ? L" --select-game" : L"";
    if (argv != NULL) LocalFree(argv);
    if (swprintf(python, 8192, L"%ls\\resources\\python\\pythonw.exe", root) < 0
            || swprintf(args, 24576, L"\"%ls\" -B \"%ls\\resources\\start.py\"%ls", python, root, flag) < 0) return 1;
    STARTUPINFOW start = { 0 };
    PROCESS_INFORMATION process = { 0 };
    start.cb = sizeof(start);
    if (!CreateProcessW(python, args, NULL, NULL, FALSE, 0, NULL, root, &start, &process)) {
        MessageBoxW(NULL, L"Extract the complete ZIP before launching the translator.",
                    L"Ravager Translator", MB_ICONERROR);
        return 1;
    }
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
