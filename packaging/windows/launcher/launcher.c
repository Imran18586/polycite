/* Windows launcher for PolyCite (PolyCite.exe).
   Starts  <folder>\runtime\pythonw.exe -I -B "<folder>\app\run.py"  without a console window.
   If the program stops within the first seconds with an error, it shows a message with the end of the log file,
   so problems are never silent. Build: x86_64-w64-mingw32-gcc -municode -mwindows -O2 -DAPPNAME=L\"PolyCite\" ... */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <wchar.h>
#include <stdio.h>

#ifndef APPNAME
#define APPNAME L"PolyCite"
#endif

static void tail_log(wchar_t *out, size_t cap) {
    wchar_t path[MAX_PATH];
    out[0] = 0;
    if (FAILED(SHGetFolderPathW(NULL, CSIDL_LOCAL_APPDATA, NULL, 0, path))) return;
    wcscat_s(path, MAX_PATH, L"\\" APPNAME L"\\" APPNAME L".log");
    HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    if (h == INVALID_HANDLE_VALUE) return;
    LARGE_INTEGER sz; GetFileSizeEx(h, &sz);
    LONGLONG start = sz.QuadPart > 1500 ? sz.QuadPart - 1500 : 0;
    LARGE_INTEGER pos; pos.QuadPart = start; SetFilePointerEx(h, pos, NULL, FILE_BEGIN);
    char buf[1600]; DWORD n = 0; ReadFile(h, buf, 1500, &n, NULL); buf[n] = 0; CloseHandle(h);
    MultiByteToWideChar(CP_UTF8, 0, buf, -1, out, (int)cap);
    _snwprintf_s(out + wcslen(out), cap - wcslen(out), _TRUNCATE, L"\n\n(Full log: %s)", path);
}

int WINAPI wWinMain(HINSTANCE hi, HINSTANCE hp, PWSTR cmd, int show) {
    wchar_t dir[MAX_PATH], py[MAX_PATH], script[MAX_PATH], line[4 * MAX_PATH], msg[4096], tmp[MAX_PATH];
    GetModuleFileNameW(NULL, dir, MAX_PATH);
    wchar_t *slash = wcsrchr(dir, L'\\'); if (slash) *slash = 0;
    _snwprintf_s(py, MAX_PATH, _TRUNCATE, L"%s\\runtime\\pythonw.exe", dir);
    _snwprintf_s(script, MAX_PATH, _TRUNCATE, L"%s\\app\\run.py", dir);
    if (GetFileAttributesW(py) == INVALID_FILE_ATTRIBUTES || GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES) {
        GetTempPathW(MAX_PATH, tmp);
        BOOL inTemp = _wcsnicmp(dir, tmp, wcslen(tmp)) == 0;
        _snwprintf_s(msg, 4096, _TRUNCATE,
            L"%s cannot start because its program files are missing next to %s.exe.\n\n%s",
            APPNAME, APPNAME,
            inTemp ? L"It looks like you opened it from inside the ZIP file. Right-click the ZIP file, choose "
                     L"\"Extract All...\", then open the extracted folder and double-click the program there."
                   : L"Keep the whole folder together (the 'runtime' and 'app' folders must stay next to the program), "
                     L"or reinstall it.");
        MessageBoxW(NULL, msg, APPNAME, MB_ICONERROR | MB_OK);
        return 1;
    }
    /* pass on what Windows gave us, e.g. the path of a double-clicked file */
    _snwprintf_s(line, 4 * MAX_PATH, _TRUNCATE, L"\"%s\" -I -B \"%s\"%s%s", py, script, (cmd && cmd[0]) ? L" " : L"", cmd ? cmd : L"");
    STARTUPINFOW si; PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof si); si.cb = sizeof si; ZeroMemory(&pi, sizeof pi);
    if (!CreateProcessW(py, line, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, dir, &si, &pi)) {
        DWORD e = GetLastError();
        _snwprintf_s(msg, 4096, _TRUNCATE,
            L"%s could not be started (Windows error %lu).\n\nCheck the installation and security messages for\n%s\n"
            L"and try again. For help contact editor@acpublishers.com.", APPNAME, e, dir);
        MessageBoxW(NULL, msg, APPNAME, MB_ICONERROR | MB_OK);
        return 1;
    }
    /* Watch the first 25 seconds: a crash at start-up is reported instead of disappearing silently. */
    DWORD w = WaitForSingleObject(pi.hProcess, 25000);
    if (w == WAIT_OBJECT_0) {
        DWORD code = 0; GetExitCodeProcess(pi.hProcess, &code);
        if (code != 0) {
            wchar_t log[2200]; tail_log(log, 2200);
            _snwprintf_s(msg, 4096, _TRUNCATE,
                L"%s stopped while starting (code 0x%08lX).\n\nPlease send a screenshot of this message to "
                L"editor@acpublishers.com.\n\n%s", APPNAME, code, log[0] ? log : L"(no log was written)");
            MessageBoxW(NULL, msg, APPNAME, MB_ICONERROR | MB_OK);
        }
    }
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return 0;
}
