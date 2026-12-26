#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wchar.h>
static wchar_t dir[32768], exe[32768], cmd[32768];
int WINAPI WinMain(HINSTANCE instance,HINSTANCE prev,LPSTR args,int show){
    DWORD n=GetModuleFileNameW(NULL, dir, 32768);
    if (!n || n>31900) return 2;
    wchar_t *slash=wcsrchr(dir,L'\\');
    if(!slash)return 2;
    *slash=0;
    wcscpy(exe,dir);
    wcscat(exe,L"\\runtime\\pythonw.exe");
    wcscpy(cmd,L"\"");
    wcscat(cmd,exe);
    wcscat(cmd,L"\" -B \"app\\main.py\"");
    STARTUPINFOW si={0};
    si.cb=sizeof(si);
    PROCESS_INFORMATION pi={0};
    if(!CreateProcessW(exe,cmd,NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,dir,&si,&pi)){
        MessageBoxW(NULL,L"请先完整解压压缩包，再从解压后的文件夹打开 Sevora.exe。\nPlease extract all files before starting Sevora.",L"Sevora Voice",MB_OK|MB_ICONERROR);
        return 1;
    }
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess,INFINITE);
    DWORD code=1;
    GetExitCodeProcess(pi.hProcess,&code);
    CloseHandle(pi.hProcess);
    if(code!=0 && code!=3)
        MessageBoxW(NULL,L"程序未能正常运行。请在解压目录中打开 Check.cmd 进行自检。\nRun Check.cmd in the extracted folder for diagnostics.",L"Sevora Voice",MB_OK|MB_ICONERROR);
    return code;
}
