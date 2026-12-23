#!/bin/bash
# usage: build.sh <ExeName> <ProductName> <icon.ico> <out.exe>   builds the Windows launcher with MinGW-w64
set -e
APP=$1; PROD=$2; ICO=$3; OUT=$4; H=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d)
cp "$ICO" $T/app.ico
cat > $T/app.manifest <<EOM
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <assemblyIdentity type="win32" name="AcPublishers.PolyCite" version="1.0.0.0"/>
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
    <requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application>
    <supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility>
</assembly>
EOM
cat > $T/app.rc <<EOM
#include <winver.h>
1 ICON "app.ico"
1 24 "app.manifest"
VS_VERSION_INFO VERSIONINFO
FILEVERSION 1,0,0,0
PRODUCTVERSION 1,0,0,0
FILEOS VOS_NT_WINDOWS32
FILETYPE VFT_APP
BEGIN
  BLOCK "StringFileInfo"
  BEGIN
    BLOCK "040904B0"
    BEGIN
      VALUE "CompanyName", "Academic Consultant & Publishers (AC Publishers)"
      VALUE "FileDescription", "$PROD"
      VALUE "FileVersion", "1.0.0"
      VALUE "InternalName", "$APP"
      VALUE "OriginalFilename", "$APP.exe"
      VALUE "ProductName", "$PROD"
      VALUE "ProductVersion", "1.0.0"
      VALUE "LegalCopyright", "Academic Consultant & Publishers (AC Publishers)"
    END
  END
  BLOCK "VarFileInfo"
  BEGIN
    VALUE "Translation", 0x409, 1200
  END
END
EOM
(cd $T && x86_64-w64-mingw32-windres app.rc -O coff -o app.res)
x86_64-w64-mingw32-gcc -municode -mwindows -O2 -s -static "-DAPPNAME=L\"$APP\"" "$H/launcher.c" $T/app.res -o "$OUT" -lshell32
rm -rf $T
echo "built $OUT"
