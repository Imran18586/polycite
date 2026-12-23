"""PolyCite for Microsoft Word: an Office add-in served by PolyCite itself.

Word add-ins must be loaded over HTTPS, so PolyCite runs a second, local-only HTTPS server
(https://localhost:27531) with a certificate made on this computer:

* a small certificate authority that may only vouch for "localhost" and 127.0.0.1 (X.509 name constraints).
  Its private key is never written to disk: it signs the localhost certificate once and is discarded,
  so the trusted authority can never be used to sign anything else;
* the localhost server certificate, signed by it (valid 800 days; renewed automatically).

Setting up the add-in (once): make the certificates, trust the authority for the current user
(Windows asks to confirm; macOS asks for the login password), and register the add-in manifest
with Word (Windows: per-user registry key; Mac: Word's "wef" folder).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import threading
from typing import Dict, Optional

ADDIN_ID = "6f3b7d2e-91c4-4f6a-a8d5-3e2c71b0f9a4"
PORT = int(os.environ.get("POLYCITE_WORD_PORT", "27531"))
ORIGIN = f"https://localhost:{PORT}"
STATE: Dict[str, object] = {"https": False, "error": ""}
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def config_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = os.path.join(base, "PolyCite", "word-addin")
    os.makedirs(d, exist_ok=True)
    return d


def _p(name: str) -> str:
    return os.path.join(config_dir(), name)


def _status_file() -> Dict:
    try:
        with open(_p("status.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def _save_status(d: Dict) -> None:
    with open(_p("status.json"), "w", encoding="utf-8") as f:
        json.dump(d, f)


# ------------------------------------------------------------------ certificates
def cert_ok(min_days: int = 30) -> bool:
    if not (os.path.exists(_p("localhost.pem")) and os.path.exists(_p("localhost.key")) and os.path.exists(_p("ca.cer"))):
        return False
    try:
        from cryptography import x509
        with open(_p("localhost.pem"), "rb") as f:
            c = x509.load_pem_x509_certificate(f.read())
        end = c.not_valid_after_utc
        return end - dt.datetime.now(dt.timezone.utc) > dt.timedelta(days=min_days)
    except Exception:  # noqa: BLE001
        return False


def make_certs() -> str:
    """Create the name-constrained authority and the localhost certificate. Returns the authority's SHA-1 thumbprint."""
    import ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    now = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)
    stamp = now.strftime("%Y-%m-%d")
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"PolyCite Word Add-in (localhost only) {stamp}"),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PolyCite on this computer")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now).not_valid_after(now + dt.timedelta(days=820))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False,
                                       data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True,
                                       encipher_only=False, decipher_only=False), critical=True)
          .add_extension(x509.NameConstraints(permitted_subtrees=[x509.DNSName("localhost"),
                                                                  x509.IPAddress(ipaddress.ip_network("127.0.0.1/32"))],
                                              excluded_subtrees=None), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
            .issuer_name(ca_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now).not_valid_after(now + dt.timedelta(days=800))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=True,
                                         data_encipherment=False, key_agreement=False, key_cert_sign=False,
                                         crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),
                                                        x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256()))
    del ca_key  # never stored: the authority can sign nothing else
    pem = lambda c: c.public_bytes(serialization.Encoding.PEM)  # noqa: E731
    with open(_p("localhost.pem"), "wb") as f:
        f.write(pem(leaf) + pem(ca))  # full chain
    with open(_p("localhost.key"), "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                  serialization.NoEncryption()))
    try:
        os.chmod(_p("localhost.key"), 0o600)
    except OSError:
        pass
    der = ca.public_bytes(serialization.Encoding.DER)
    with open(_p("ca.cer"), "wb") as f:
        f.write(der)
    return hashlib.sha1(der).hexdigest().upper()  # noqa: S324 (certificate thumbprint, not security)


def ca_thumbprint() -> str:
    try:
        with open(_p("ca.cer"), "rb") as f:
            return hashlib.sha1(f.read()).hexdigest().upper()  # noqa: S324
    except OSError:
        return ""


def _run(cmd, timeout=180):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=_NO_WINDOW)  # noqa: S603
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def trust_ca() -> None:
    """Trust the authority for the current user. Shows the system's own confirmation."""
    ca = _p("ca.cer")
    if sys.platform == "win32":
        old = _status_file().get("trusted")
        if old and old != ca_thumbprint():
            _run(["certutil", "-user", "-delstore", "Root", old])
        code, out = _run(["certutil", "-user", "-addstore", "Root", ca])
        if code != 0:
            raise RuntimeError("Windows did not add the certificate (" + out.strip().splitlines()[-1][:160] + "). "
                               "Click Yes when Windows asks whether to install it.")
    elif sys.platform == "darwin":
        kc = os.path.expanduser("~/Library/Keychains/login.keychain-db")
        if not os.path.exists(kc):
            kc = os.path.expanduser("~/Library/Keychains/login.keychain")
        code, out = _run(["security", "add-trusted-cert", "-r", "trustRoot", "-p", "ssl", "-k", kc, ca])
        if code != 0:
            raise RuntimeError("macOS did not trust the certificate. Enter your login password when macOS asks. ("
                               + out.strip()[:160] + ")")
    else:
        raise RuntimeError("The Word add-in is available for Word on Windows and Mac.")
    st = _status_file()
    st["trusted"] = ca_thumbprint()
    _save_status(st)


def untrust_ca() -> None:
    tp = _status_file().get("trusted")
    if not tp:
        return
    if sys.platform == "win32":
        _run(["certutil", "-user", "-delstore", "Root", tp])
    elif sys.platform == "darwin":
        _run(["security", "remove-trusted-cert", _p("ca.cer")])
        _run(["security", "delete-certificate", "-Z", tp])


# ------------------------------------------------------------------ manifest
def manifest_xml() -> str:
    u = ORIGIN
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<OfficeApp xmlns="http://schemas.microsoft.com/office/appforoffice/1.1" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:bt="http://schemas.microsoft.com/office/officeappbasictypes/1.0" xmlns:ov="http://schemas.microsoft.com/office/taskpaneappversionoverrides" xsi:type="TaskPaneApp">
  <Id>{ADDIN_ID}</Id>
  <Version>1.2.4.0</Version>
  <ProviderName>AC Publishers</ProviderName>
  <DefaultLocale>en-US</DefaultLocale>
  <DisplayName DefaultValue="PolyCite"/>
  <Description DefaultValue="Cite while you write: insert citations from your PolyCite library and keep the reference list up to date."/>
  <IconUrl DefaultValue="{u}/word/icon-32.png"/>
  <HighResolutionIconUrl DefaultValue="{u}/word/icon-64.png"/>
  <SupportUrl DefaultValue="https://www.acpublishers.com/polycite/"/>
  <AppDomains>
    <AppDomain>{u}</AppDomain>
  </AppDomains>
  <Hosts>
    <Host Name="Document"/>
  </Hosts>
  <Requirements>
    <Sets DefaultMinVersion="1.1">
      <Set Name="WordApi" MinVersion="1.3"/>
    </Sets>
  </Requirements>
  <DefaultSettings>
    <SourceLocation DefaultValue="{u}/word/taskpane.html?v=20261109a"/>
  </DefaultSettings>
  <Permissions>ReadWriteDocument</Permissions>
  <VersionOverrides xmlns="http://schemas.microsoft.com/office/taskpaneappversionoverrides" xsi:type="VersionOverridesV1_0">
    <Hosts>
      <Host xsi:type="Document">
        <Runtimes>
          <Runtime resid="Commands.Url" lifetime="long"/>
        </Runtimes>
        <DesktopFormFactor>
          <GetStarted>
            <Title resid="GetStarted.Title"/>
            <Description resid="GetStarted.Description"/>
            <LearnMoreUrl resid="GetStarted.LearnMoreUrl"/>
          </GetStarted>
          <FunctionFile resid="Commands.Url"/>
          <ExtensionPoint xsi:type="PrimaryCommandSurface">
            <CustomTab id="PolyCite.Tab">
              <Group id="PolyCite.GCite">
                <Label resid="GCite.Label"/>
                <Icon>
                    <bt:Image size="16" resid="Ico.16"/>
                    <bt:Image size="32" resid="Ico.32"/>
                    <bt:Image size="80" resid="Ico.80"/>
                  </Icon>
                <Control xsi:type="Button" id="PolyCite.Insert">
                  <Label resid="Insert.Label"/>
                  <Supertip>
                    <Title resid="Insert.Label"/>
                    <Description resid="Insert.Tip"/>
                  </Supertip>
                  <Icon>
                    <bt:Image size="16" resid="Ico.16"/>
                    <bt:Image size="32" resid="Ico.32"/>
                    <bt:Image size="80" resid="Ico.80"/>
                  </Icon>
                  <Action xsi:type="ExecuteFunction">
                    <FunctionName>polyciteInsert</FunctionName>
                  </Action>
                </Control>
                <Control xsi:type="Button" id="PolyCite.Update">
                  <Label resid="Update.Label"/>
                  <Supertip>
                    <Title resid="Update.Label"/>
                    <Description resid="Update.Tip"/>
                  </Supertip>
                  <Icon>
                    <bt:Image size="16" resid="Upd.16"/>
                    <bt:Image size="32" resid="Upd.32"/>
                    <bt:Image size="80" resid="Upd.80"/>
                  </Icon>
                  <Action xsi:type="ExecuteFunction">
                    <FunctionName>polyciteUpdate</FunctionName>
                  </Action>
                </Control>
              </Group>
              <Group id="PolyCite.GStyle">
                <Label resid="GStyle.Label"/>
                <Icon>
                    <bt:Image size="16" resid="Sty.16"/>
                    <bt:Image size="32" resid="Sty.32"/>
                    <bt:Image size="80" resid="Sty.80"/>
                  </Icon>
                <Control xsi:type="Button" id="PolyCite.Format">
                  <Label resid="Format.Label"/>
                  <Supertip>
                    <Title resid="Format.Label"/>
                    <Description resid="Format.Tip"/>
                  </Supertip>
                  <Icon>
                    <bt:Image size="16" resid="Sty.16"/>
                    <bt:Image size="32" resid="Sty.32"/>
                    <bt:Image size="80" resid="Sty.80"/>
                  </Icon>
                  <Action xsi:type="ExecuteFunction">
                    <FunctionName>polyciteFormat</FunctionName>
                  </Action>
                </Control>
              </Group>
              <Group id="PolyCite.GBib">
                <Label resid="GBib.Label"/>
                <Icon>
                    <bt:Image size="16" resid="Bib.16"/>
                    <bt:Image size="32" resid="Bib.32"/>
                    <bt:Image size="80" resid="Bib.80"/>
                  </Icon>
                <Control xsi:type="Button" id="PolyCite.BibHere">
                  <Label resid="BibHere.Label"/>
                  <Supertip>
                    <Title resid="BibHere.Label"/>
                    <Description resid="BibHere.Tip"/>
                  </Supertip>
                  <Icon>
                    <bt:Image size="16" resid="Bib.16"/>
                    <bt:Image size="32" resid="Bib.32"/>
                    <bt:Image size="80" resid="Bib.80"/>
                  </Icon>
                  <Action xsi:type="ExecuteFunction">
                    <FunctionName>polyciteBibHere</FunctionName>
                  </Action>
                </Control>
                <Control xsi:type="Button" id="PolyCite.GoBib">
                  <Label resid="GoBib.Label"/>
                  <Supertip>
                    <Title resid="GoBib.Label"/>
                    <Description resid="GoBib.Tip"/>
                  </Supertip>
                  <Icon>
                    <bt:Image size="16" resid="Go.16"/>
                    <bt:Image size="32" resid="Go.32"/>
                    <bt:Image size="80" resid="Go.80"/>
                  </Icon>
                  <Action xsi:type="ExecuteFunction">
                    <FunctionName>polyciteGoBib</FunctionName>
                  </Action>
                </Control>
              </Group>
              <Group id="PolyCite.GLib">
                <Label resid="GLib.Label"/>
                <Icon>
                    <bt:Image size="16" resid="Lib.16"/>
                    <bt:Image size="32" resid="Lib.32"/>
                    <bt:Image size="80" resid="Lib.80"/>
                  </Icon>
                <Control xsi:type="Button" id="PolyCite.OpenApp">
                  <Label resid="OpenApp.Label"/>
                  <Supertip>
                    <Title resid="OpenApp.Label"/>
                    <Description resid="OpenApp.Tip"/>
                  </Supertip>
                  <Icon>
                    <bt:Image size="16" resid="Lib.16"/>
                    <bt:Image size="32" resid="Lib.32"/>
                    <bt:Image size="80" resid="Lib.80"/>
                  </Icon>
                  <Action xsi:type="ExecuteFunction">
                    <FunctionName>polyciteOpenApp</FunctionName>
                  </Action>
                </Control>
              </Group>
              <Label resid="Tab.Label"/>
            </CustomTab>
          </ExtensionPoint>
          <ExtensionPoint xsi:type="ContextMenu">
            <OfficeMenu id="ContextMenuText">
              <Control xsi:type="Menu" id="PolyCite.Ctx">
                <Label resid="Ctx.Label"/>
                <Supertip>
                  <Title resid="Ctx.Label"/>
                  <Description resid="Ctx.Tip"/>
                </Supertip>
                <Icon>
                  <bt:Image size="16" resid="Ico.16"/>
                  <bt:Image size="32" resid="Ico.32"/>
                  <bt:Image size="80" resid="Ico.80"/>
                </Icon>
                <Items>
                  <Item id="PolyCite.Ctx.Paren">
                    <Label resid="Ctx.Paren.Label"/>
                    <Supertip>
                      <Title resid="Ctx.Paren.Label"/>
                      <Description resid="Ctx.Paren.Tip"/>
                    </Supertip>
                    <Icon>
                      <bt:Image size="16" resid="Edit.16"/>
                      <bt:Image size="32" resid="Edit.32"/>
                      <bt:Image size="80" resid="Edit.80"/>
                    </Icon>
                    <Action xsi:type="ExecuteFunction">
                      <FunctionName>polyciteAsParen</FunctionName>
                    </Action>
                  </Item>
                  <Item id="PolyCite.Ctx.Narr">
                    <Label resid="Ctx.Narr.Label"/>
                    <Supertip>
                      <Title resid="Ctx.Narr.Label"/>
                      <Description resid="Ctx.Narr.Tip"/>
                    </Supertip>
                    <Icon>
                      <bt:Image size="16" resid="Edit.16"/>
                      <bt:Image size="32" resid="Edit.32"/>
                      <bt:Image size="80" resid="Edit.80"/>
                    </Icon>
                    <Action xsi:type="ExecuteFunction">
                      <FunctionName>polyciteAsNarrative</FunctionName>
                    </Action>
                  </Item>
                  <Item id="PolyCite.Ctx.Year">
                    <Label resid="Ctx.Year.Label"/>
                    <Supertip>
                      <Title resid="Ctx.Year.Label"/>
                      <Description resid="Ctx.Year.Tip"/>
                    </Supertip>
                    <Icon>
                      <bt:Image size="16" resid="Edit.16"/>
                      <bt:Image size="32" resid="Edit.32"/>
                      <bt:Image size="80" resid="Edit.80"/>
                    </Icon>
                    <Action xsi:type="ExecuteFunction">
                      <FunctionName>polyciteAsYear</FunctionName>
                    </Action>
                  </Item>
                  <Item id="PolyCite.Ctx.Insert">
                    <Label resid="Ctx.Insert.Label"/>
                    <Supertip>
                      <Title resid="Ctx.Insert.Label"/>
                      <Description resid="Ctx.Insert.Tip"/>
                    </Supertip>
                    <Icon>
                      <bt:Image size="16" resid="Ico.16"/>
                      <bt:Image size="32" resid="Ico.32"/>
                      <bt:Image size="80" resid="Ico.80"/>
                    </Icon>
                    <Action xsi:type="ExecuteFunction">
                      <FunctionName>polyciteInsert</FunctionName>
                    </Action>
                  </Item>
                  <Item id="PolyCite.Ctx.Update">
                    <Label resid="Ctx.Update.Label"/>
                    <Supertip>
                      <Title resid="Ctx.Update.Label"/>
                      <Description resid="Ctx.Update.Tip"/>
                    </Supertip>
                    <Icon>
                      <bt:Image size="16" resid="Upd.16"/>
                      <bt:Image size="32" resid="Upd.32"/>
                      <bt:Image size="80" resid="Upd.80"/>
                    </Icon>
                    <Action xsi:type="ExecuteFunction">
                      <FunctionName>polyciteUpdate</FunctionName>
                    </Action>
                  </Item>
                </Items>
              </Control>
            </OfficeMenu>
          </ExtensionPoint>
        </DesktopFormFactor>
      </Host>
    </Hosts>
    <Resources>
      <bt:Images>
        <bt:Image id="Ico.16" DefaultValue="{u}/word/icon-16.png"/>
        <bt:Image id="Ico.32" DefaultValue="{u}/word/icon-32.png"/>
        <bt:Image id="Ico.80" DefaultValue="{u}/word/icon-80.png"/>
        <bt:Image id="Upd.16" DefaultValue="{u}/word/update-16.png"/>
        <bt:Image id="Upd.32" DefaultValue="{u}/word/update-32.png"/>
        <bt:Image id="Upd.80" DefaultValue="{u}/word/update-80.png"/>
        <bt:Image id="Edit.16" DefaultValue="{u}/word/edit-16.png"/>
        <bt:Image id="Edit.32" DefaultValue="{u}/word/edit-32.png"/>
        <bt:Image id="Edit.80" DefaultValue="{u}/word/edit-80.png"/>
        <bt:Image id="Sty.16" DefaultValue="{u}/word/style-16.png"/>
        <bt:Image id="Sty.32" DefaultValue="{u}/word/style-32.png"/>
        <bt:Image id="Sty.80" DefaultValue="{u}/word/style-80.png"/>
        <bt:Image id="Bib.16" DefaultValue="{u}/word/bib-16.png"/>
        <bt:Image id="Bib.32" DefaultValue="{u}/word/bib-32.png"/>
        <bt:Image id="Bib.80" DefaultValue="{u}/word/bib-80.png"/>
        <bt:Image id="Go.16" DefaultValue="{u}/word/go-16.png"/>
        <bt:Image id="Go.32" DefaultValue="{u}/word/go-32.png"/>
        <bt:Image id="Go.80" DefaultValue="{u}/word/go-80.png"/>
        <bt:Image id="Lib.16" DefaultValue="{u}/word/lib-16.png"/>
        <bt:Image id="Lib.32" DefaultValue="{u}/word/lib-32.png"/>
        <bt:Image id="Lib.80" DefaultValue="{u}/word/lib-80.png"/>
        <bt:Image id="Icon.16x16" DefaultValue="{u}/word/icon-16.png"/>
        <bt:Image id="Icon.32x32" DefaultValue="{u}/word/icon-32.png"/>
        <bt:Image id="Icon.80x80" DefaultValue="{u}/word/icon-80.png"/>
        <bt:Image id="Upd.16x16" DefaultValue="{u}/word/update-16.png"/>
        <bt:Image id="Upd.32x32" DefaultValue="{u}/word/update-32.png"/>
        <bt:Image id="Upd.80x80" DefaultValue="{u}/word/update-80.png"/>
      </bt:Images>
      <bt:Urls>
        <bt:Url id="Commands.Url" DefaultValue="{u}/word/commands.html?v=20261109a"/>
        <bt:Url id="Taskpane.Url" DefaultValue="{u}/word/taskpane.html?v=20261109a"/>
        <bt:Url id="GetStarted.LearnMoreUrl" DefaultValue="https://www.acpublishers.com/polycite/"/>
      </bt:Urls>
      <bt:ShortStrings>
        <bt:String id="GetStarted.Title" DefaultValue="PolyCite is ready"/>
        <bt:String id="Group.Label" DefaultValue="PolyCite"/>
        <bt:String id="Tab.Label" DefaultValue="PolyCite"/>
        <bt:String id="GCite.Label" DefaultValue="Citations"/>
        <bt:String id="GBib.Label" DefaultValue="Reference List"/>
        <bt:String id="GLib.Label" DefaultValue="Library"/>
        <bt:String id="BibHere.Label" DefaultValue="Reference List Here"/>
        <bt:String id="Manage.Label" DefaultValue="Edit &amp; Manage Citations"/>
        <bt:String id="Format.Label" DefaultValue="Style &amp; Format"/>
        <bt:String id="GStyle.Label" DefaultValue="Style"/>
        <bt:String id="GoBib.Label" DefaultValue="Go to Reference List"/>
        <bt:String id="OpenApp.Label" DefaultValue="Open PolyCite"/>
        <bt:String id="Insert.Label" DefaultValue="Insert Citation"/>
        <bt:String id="Update.Label" DefaultValue="Update References"/>
        <bt:String id="Ctx.Label" DefaultValue="PolyCite"/>
        <bt:String id="Ctx.Paren.Label" DefaultValue="Citation as (Author, Year)"/>
        <bt:String id="Ctx.Narr.Label" DefaultValue="Citation as Author (Year)"/>
        <bt:String id="Ctx.Year.Label" DefaultValue="Citation as (Year) only"/>
        <bt:String id="Ctx.Insert.Label" DefaultValue="Insert Citation…"/>
        <bt:String id="Ctx.Update.Label" DefaultValue="Update References"/>
      </bt:ShortStrings>
      <bt:LongStrings>
        <bt:String id="GetStarted.Description" DefaultValue="On the PolyCite tab, click Insert Citation to cite from your PolyCite library."/>
        <bt:String id="Insert.Tip" DefaultValue="Find a reference in your PolyCite library or online, see its details and insert it at the cursor (double-click). With the cursor in a citation, change its form or add references to it."/>
        <bt:String id="Ctx.Tip" DefaultValue="Change the citation under the cursor, insert a citation or update the reference list."/>
        <bt:String id="Ctx.Paren.Tip" DefaultValue="Show this citation in brackets, e.g. (Smith, 2020): for the end of a sentence."/>
        <bt:String id="Ctx.Narr.Tip" DefaultValue="Show this citation as part of the sentence, e.g. Smith (2020) found that …"/>
        <bt:String id="Ctx.Year.Tip" DefaultValue="Show only the year, e.g. (2020), when the author is already named in the sentence."/>
        <bt:String id="Ctx.Insert.Tip" DefaultValue="Open the Insert Citation window at the cursor."/>
        <bt:String id="Ctx.Update.Tip" DefaultValue="Update all citations and the reference list in this document."/>
        <bt:String id="Manage.Tip" DefaultValue="See every citation of this document; change pages, references, the citation form or its wording, or delete citations."/>
        <bt:String id="Format.Tip" DefaultValue="Choose the citation style (10,000+), the font and size, the Word style and spacing of the reference list, or convert to plain text."/>
        <bt:String id="Update.Tip" DefaultValue="Update all citations and the reference list in this document."/>
        <bt:String id="BibHere.Tip" DefaultValue="Move the reference list to the cursor, for example above an appendix."/>
        <bt:String id="GoBib.Tip" DefaultValue="Jump to the reference list of this document."/>
        <bt:String id="OpenApp.Tip" DefaultValue="Bring the PolyCite program to the front to manage your library: search online, add PDFs, organise folders."/>
      </bt:LongStrings>
    </Resources>
  </VersionOverrides>
</OfficeApp>
'''


def write_manifest() -> str:
    p = _p("PolyCite-Word-manifest.xml")
    with open(p, "w", encoding="utf-8") as f:
        f.write(manifest_xml())
    return p


def _mac_wef() -> str:
    return os.path.expanduser("~/Library/Containers/com.microsoft.Word/Data/Documents/wef")


CATALOG_ID = "{6f3b7d2e-91c4-4f6a-a8d5-3e2c71b0f9a5}"
_WEF = r"Software\Microsoft\Office\16.0\WEF"
SHARE = "PolyCiteWord"


def catalog_dir() -> str:
    """Windows: the folder Word reads as a Trusted Add-in Catalog (it holds only PolyCite's add-in file)."""
    d = os.path.join(os.environ.get("LOCALAPPDATA") or config_dir(), "PolyCite", "WordCatalog")
    os.makedirs(d, exist_ok=True)
    return d


def _admin_share_path(d: str) -> Optional[str]:
    import ntpath
    drive, rest = ntpath.splitdrive(d)
    if len(drive) == 2 and drive[1] == ":":
        return "\\\\localhost\\" + drive[0] + "$" + rest
    return None


def _catalog_ok(url: str) -> bool:
    try:
        return bool(url) and os.path.isfile(os.path.join(url, "PolyCite.manifest.xml"))
    except OSError:
        return False


def _set_catalog_reg(url: Optional[str]) -> None:
    import winreg
    if url:
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, _WEF + "\\TrustedCatalogs\\" + CATALOG_ID)
        winreg.SetValueEx(k, "Id", 0, winreg.REG_SZ, CATALOG_ID)
        winreg.SetValueEx(k, "Url", 0, winreg.REG_SZ, url)
        winreg.SetValueEx(k, "Flags", 0, winreg.REG_DWORD, 1)  # "Show in Menu"
        winreg.CloseKey(k)
    else:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, _WEF + "\\TrustedCatalogs\\" + CATALOG_ID)
        except OSError:
            pass


def _catalog_reg() -> str:
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _WEF + "\\TrustedCatalogs\\" + CATALOG_ID)
        v, _ = winreg.QueryValueEx(k, "Url")
        winreg.CloseKey(k)
        return str(v or "")
    except OSError:
        return ""


def _set_developer(man: Optional[str]) -> None:
    import winreg
    if man:
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, _WEF + "\\Developer")
        winreg.SetValueEx(k, ADDIN_ID, 0, winreg.REG_SZ, man)
        winreg.CloseKey(k)
    else:
        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _WEF + "\\Developer", 0, winreg.KEY_SET_VALUE)
            winreg.DeleteValue(k, ADDIN_ID)
            winreg.CloseKey(k)
        except OSError:
            pass


def _make_share(d: str) -> Optional[str]:
    """Share the catalog folder read-only with this user (Windows asks once for permission: User Account Control)."""
    unc = "\\\\localhost\\" + SHARE
    if _catalog_ok(unc):
        return unc
    user = (os.environ.get("USERDOMAIN", "") + "\\" + os.environ.get("USERNAME", "")).strip("\\")
    inner = f'net share {SHARE}="{d}" /GRANT:"{user}",READ'
    ps = ("Start-Process -FilePath cmd.exe -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList "
          + "'/c " + inner.replace("'", "''") + "'")
    try:
        _run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], 300)
    except Exception as e:  # noqa: BLE001
        print("share:", e)
    return unc if _catalog_ok(unc) else None


def setup_catalog(ask: bool) -> Optional[str]:
    """Windows: offer PolyCite to Word through a Trusted Add-in Catalog. Since the Microsoft 365 update of late
    September 2026, add-ins registered the developer way (WEF\\Developer) no longer stay in Word after a restart;
    catalog add-ins do. Tries the computer's own administrative share first (no question asked); with ask=True it
    may share the folder itself (Windows asks once). Returns the catalog address, or None."""
    if sys.platform != "win32":
        return None
    d = catalog_dir()
    with open(os.path.join(d, "PolyCite.manifest.xml"), "w", encoding="utf-8") as f:
        f.write(manifest_xml())
    for name in os.listdir(d):  # Word wants one add-in file per catalog folder
        if name != "PolyCite.manifest.xml":
            try:
                os.remove(os.path.join(d, name))
            except OSError:
                pass
    url = _catalog_reg()
    if not _catalog_ok(url):
        url = ""
        adm = _admin_share_path(d)
        if adm and _catalog_ok(adm):
            url = adm
        elif ask:
            url = _make_share(d) or ""
    if not url:
        return None
    _set_catalog_reg(url)
    _set_developer(None)  # one way only: the same add-in in two places confuses Word
    st = _status_file(); st["catalog"] = url
    try:
        _save_status(st)
    except OSError:
        pass
    return url


def catalog_url() -> str:
    if sys.platform != "win32":
        return ""
    u = _catalog_reg()
    return u if _catalog_ok(u) else ""


def register(ask: bool = False) -> str:
    """Make Word load the add-in (per user). Returns a short description of what was done."""
    man = write_manifest()
    if sys.platform == "win32":
        url = None
        try:
            url = setup_catalog(ask)
        except Exception as e:  # noqa: BLE001
            print("catalog:", e)
        if not url:
            _set_developer(man)  # the earlier way still works until Word restarts
        # Older Word versions show add-ins in the legacy Edge web view, which needs a loopback exemption.
        try:
            _run(["CheckNetIsolation.exe", "LoopbackExempt", "-a", "-n=microsoft.win32webviewhost_cw5n1h2txyewy"], 30)
        except Exception:  # noqa: BLE001
            pass
        return "offered to Word as a trusted catalog" if url else "registered for Word (developer way)"
    if sys.platform == "darwin":
        d = _mac_wef()
        os.makedirs(d, exist_ok=True)
        with open(man, "rb") as a, open(os.path.join(d, "PolyCite.manifest.xml"), "wb") as b:
            b.write(a.read())
        return "copied to Word's add-in folder"
    raise RuntimeError("The Word add-in is available for Word on Windows and Mac.")


def clear_word_cache() -> bool:
    """Windows: empty Word's own copy of add-ins (Word must be closed; files in use are left)."""
    if sys.platform != "win32":
        return False
    import shutil
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Office", "16.0", "Wef")
    if not os.path.isdir(base):
        return False
    for name in os.listdir(base):
        p = os.path.join(base, name)
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except OSError:
            pass
    return True


def unregister() -> None:
    if sys.platform == "win32":
        _set_developer(None)
        _set_catalog_reg(None)
        try:
            os.remove(os.path.join(catalog_dir(), "PolyCite.manifest.xml"))
        except OSError:
            pass
        clear_word_cache()
    elif sys.platform == "darwin":
        try:
            os.remove(os.path.join(_mac_wef(), "PolyCite.manifest.xml"))
        except OSError:
            pass


def registered() -> bool:
    if sys.platform == "win32":
        if _catalog_reg():
            return True
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _WEF + "\\Developer")
            v, _ = winreg.QueryValueEx(k, ADDIN_ID)
            winreg.CloseKey(k)
            return bool(v)
        except OSError:
            return False
    if sys.platform == "darwin":
        return os.path.exists(os.path.join(_mac_wef(), "PolyCite.manifest.xml"))
    return False


# ------------------------------------------------------------------ HTTPS server
_server = None


def start_https(app) -> bool:
    """Serve the app on https://localhost:PORT (127.0.0.1 only) if certificates exist."""
    global _server
    if _server is not None:
        return True
    if not cert_ok(min_days=0):
        STATE.update(https=False, error="")
        return False
    try:
        import ssl
        from werkzeug.serving import make_server
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(_p("localhost.pem"), _p("localhost.key"))
        _server = make_server("127.0.0.1", PORT, app, threaded=True, ssl_context=ctx)
    except OSError as e:
        STATE.update(https=False, error=f"Port {PORT} is in use: is PolyCite already open? ({e})")
        return False
    except Exception as e:  # noqa: BLE001
        STATE.update(https=False, error=str(e))
        return False
    threading.Thread(target=_server.serve_forever, daemon=True).start()
    STATE.update(https=True, error="")
    return True


def stop_https() -> None:
    global _server
    if _server is not None:
        try:
            _server.shutdown()
        except Exception:  # noqa: BLE001
            pass
        _server = None
    STATE.update(https=False)


def status() -> Dict:
    st = _status_file()
    return {"platform": sys.platform, "supported": sys.platform in ("win32", "darwin"),
            "certificate": cert_ok(min_days=0), "renew_soon": not cert_ok(min_days=30),
            "trusted": bool(st.get("trusted")) and st.get("trusted") == ca_thumbprint(),
            "registered": registered(), "https": bool(STATE["https"]), "error": STATE["error"],
            "port": PORT, "url": ORIGIN + "/word/taskpane.html", "manifest": _p("PolyCite-Word-manifest.xml"),
            "autostart": autostart_on(), "keep": keep_ready(), "helper": sys.platform == "win32",
            "catalog": catalog_url()}


def install(app) -> Dict:
    """Full set-up (or repair). Raises RuntimeError with a readable message."""
    if sys.platform not in ("win32", "darwin"):
        raise RuntimeError("The Word add-in is available for Word on Windows and Mac.")
    renewed = False
    if not cert_ok(min_days=30):
        stop_https()
        make_certs()
        renewed = True
    st = _status_file()
    if renewed or st.get("trusted") != ca_thumbprint():
        trust_ca()
    register(ask=True)
    start_https(app)
    if sys.platform == "win32":  # Word needs PolyCite running: keep it ready from log-in on
        st = _status_file(); st.pop("keep_off", None); _save_status(st)
        try:
            ensure_ready_at_login()
        except Exception as e:  # noqa: BLE001
            print("start at log-in:", e)
    return status()


def remove() -> Dict:
    unregister()
    untrust_ca()
    stop_https()
    for n in ("localhost.pem", "localhost.key", "ca.cer", "status.json"):
        try:
            os.remove(_p(n))
        except OSError:
            pass
    return status()


# ------------------------------------------------------------------ start with the computer
def _launch_cmd() -> Optional[str]:
    """PolyCite.exe (Windows: next to the runtime folder) or PolyCite.app (Mac: the bundle around Python)."""
    exe = os.path.abspath(sys.executable)
    if sys.platform == "win32":
        p = os.path.join(os.path.dirname(os.path.dirname(exe)), "PolyCite.exe")
        return p if os.path.exists(p) else None
    if sys.platform == "darwin" and ".app/" in exe:
        return exe[:exe.index(".app/") + 4]
    return None


def keep_ready() -> bool:
    """Keep PolyCite ready for Word: the quiet helper starts at log-in and stays when the window closes (Windows)."""
    return sys.platform == "win32" and not _status_file().get("keep_off")


def _run_line(exe: str) -> str:
    return f'"{exe}" --background'


def ensure_ready_at_login() -> None:
    """Windows: once the Word add-in is set up, start the quiet helper at log-in (unless the user turned it off).
    Also upgrades the start entry of earlier versions, which opened the whole window at log-in."""
    if sys.platform != "win32" or not keep_ready():
        return
    exe = _launch_cmd()
    if not exe:
        return
    want = _run_line(exe)
    if _win_run_value() == want:
        return
    import winreg
    k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run")
    winreg.SetValueEx(k, "PolyCite", 0, winreg.REG_SZ, want)
    winreg.CloseKey(k)


def autostart_on() -> bool:
    if sys.platform == "win32":
        return os.path.exists(os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup",
                                           "PolyCite.lnk")) or _win_run_value() is not None
    if sys.platform == "darwin":
        return os.path.exists(os.path.expanduser("~/Library/LaunchAgents/com.acpublishers.polycite.plist"))
    return False


def _win_run_value():
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run")
        v, _ = winreg.QueryValueEx(k, "PolyCite")
        winreg.CloseKey(k)
        return v
    except OSError:
        return None


def set_autostart(on: bool) -> bool:
    exe = _launch_cmd()
    if sys.platform == "win32":
        import winreg
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run")
        if on:
            if not exe:
                raise RuntimeError("Could not find PolyCite.exe.")
            winreg.SetValueEx(k, "PolyCite", 0, winreg.REG_SZ, _run_line(exe))
        else:
            try:
                winreg.DeleteValue(k, "PolyCite")
            except OSError:
                pass
        winreg.CloseKey(k)
        st = _status_file()
        if on:
            st.pop("keep_off", None)
        else:
            st["keep_off"] = True
        try:
            _save_status(st)
        except OSError:
            pass
        return on
    if sys.platform == "darwin":
        p = os.path.expanduser("~/Library/LaunchAgents/com.acpublishers.polycite.plist")
        if on:
            app_path = exe or "/Applications/PolyCite.app"
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.acpublishers.polycite</string>
<key>ProgramArguments</key><array><string>/usr/bin/open</string><string>-g</string><string>-a</string><string>{app_path}</string></array>
<key>RunAtLoad</key><true/>
</dict></plist>
''')
        else:
            try:
                os.remove(p)
            except OSError:
                pass
        return on
    raise RuntimeError("Not available on this system.")
