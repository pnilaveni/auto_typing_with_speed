# Antivirus warnings and code signing

This page explains why the old `auto_typing_with_speed.exe` was sometimes flagged or deleted by
antivirus software, what changed in version 2.0.0, what to do if a release is flagged, and what
it takes to sign the executables.

**Unsigned software is not warning-free.** Even after these changes, an unsigned build can still
trigger Windows SmartScreen and some antivirus heuristics, especially in the first days after a
release. Signing helps but does not guarantee zero warnings either.

## Why the old executable was flagged

An audit of the previous `auto_typing_with_speed.exe` (SHA-256
`891349ce8d002f2544d13df7563baa954979cb629ccad428d2e541f770fdb728`, built 2024-08-09) found:

| Finding | Why it matters to antivirus software |
| --- | --- |
| PyInstaller **one-file** executable | Unpacks Python and DLLs into `%TEMP%` on every start. The same bootloader is widely reused by malware, so heuristic engines treat this pattern with suspicion. |
| **Not code-signed**, no version information, default PyInstaller icon | Nothing identifies the publisher; the file has no reputation. |
| Bundled **PyAutoGUI** with screenshot and window libraries (pyscreeze, pygetwindow, pymsgbox …) and **OpenSSL** | Screen capture + keyboard injection + network libraries in one unsigned file resembles spyware/keylogger profiles. |
| Synthetic keystrokes | Legitimate for this tool, but a behaviour that security products monitor. |
| Binary committed to Git, rebuilt by hand | No way for users to check how, or from which source, it was built. |

The executable itself requested no administrator rights (`asInvoker`) and was not UPX-packed.

## What changed in 2.0.0

- **One-folder build distributed as a ZIP** (recommended): no self-extraction, every DLL visible
  on disk, faster start-up. A one-file build is still offered for convenience.
- **No UPX**, no obfuscation, no encrypted bytecode, no packers.
- **Smaller, cleaner dependency set**: PyAutoGUI was replaced by direct calls to the documented
  Win32 `SendInput` API. No screenshot code, no OpenSSL, no networking code, and **no keyboard
  hooks** (the global hotkeys use `RegisterHotKey`, which does not observe typing).
- **Runs as the current user** (`asInvoker`); no administrator rights requested.
- **Windows version resource** (product name, version, publisher, copyright, description) and an
  application icon.
- **Built only by GitHub Actions** from tagged source, with hash-pinned dependencies, a
  repeatable build (rebuilding the same commit in the same environment gives byte-identical
  files; see [BUILDING.md](BUILDING.md#reproducibility) for the limits), SHA-256 checksums and a
  signed [build-provenance attestation](https://docs.github.com/actions/security-guides/using-artifact-attestations-to-establish-provenance-for-builds).
- **Defender scan in CI**: every build is scanned with Microsoft Defender on the GitHub runner
  (report only; nothing is excluded or suppressed).
- Optional **Authenticode signing** in the release workflow once credentials are configured.

Things this project deliberately does **not** do: antivirus exclusions, Defender policy changes,
detection evasion, packers or obfuscation. If a scanner flags a release, the fix is to report a
false positive and build reputation, not to hide from the scanner.

## One-folder vs one-file packaging

| | One-folder ZIP (recommended) | One-file EXE |
| --- | --- | --- |
| Start-up | Fast (about 1 s) | Slower: unpacks ~60 MB to `%TEMP%` every start |
| Antivirus heuristics | Fewer triggers | Self-extracting pattern is a common trigger |
| Transparency | Every DLL is visible and individually signed by its vendor where applicable | Everything hidden inside one archive |
| LGPL (Qt) compliance | Qt DLLs can be replaced by the user | Harder to replace |
| Convenience | Unzip first | Single file |
| Size | 25 MB ZIP / ~60 MB unpacked | ~25 MB |

## If Windows or your antivirus flags a release

1. Make sure the file came from
   [this repository's Releases page](https://github.com/pnilaveni/auto_typing_with_speed/releases).
2. Check its SHA-256 hash against `SHA256SUMS.txt`, and optionally run
   `gh attestation verify <file> --repo pnilaveni/auto_typing_with_speed`.
3. **SmartScreen** ("Windows protected your PC"): this is a reputation warning for new, unsigned
   (or newly signed) files. If you trust the file, click **More info → Run anyway**.
4. **Antivirus quarantine**: do not disable your antivirus or add broad exclusions. Restore the
   single file only if you have verified it, and report the false positive (below). You can also
   [build from source](BUILDING.md) yourself.

## Reporting a false positive

Maintainers (and users) can submit files for analysis. Submit the exact released file and include
the release URL and SHA-256 hash.

- **Microsoft Defender**: <https://www.microsoft.com/wdsi/filesubmission>. Choose *Software
  developer* (maintainers) or *Home customer*, select "Incorrectly detected as malware/malicious",
  and give the detection name shown in Windows Security → Protection history. Microsoft usually
  replies by email; once the detection is removed, users get the fix after the next signature
  update (`Update-MpSignature` forces it).
- **SmartScreen** reputation problems can be submitted through the same portal.
- **Other vendors** (for example McAfee, Norton, Avast/AVG, Kaspersky, Bitdefender, ESET) each
  have a false-positive form on their website. If a multi-engine scanner such as VirusTotal shows
  detections, report to each vendor that flags the file.

Uploading a file to VirusTotal shares it with security vendors and makes it downloadable by
VirusTotal subscribers. That is fine for public releases, but never upload private builds.

## Code signing (Authenticode)

Signing proves who published the file and that it has not been modified. It improves, but does
not immediately eliminate, SmartScreen warnings: since 2024, both OV and EV certificates build
SmartScreen reputation over time through downloads; EV no longer gives instant reputation.

Since June 2023, private keys for publicly trusted code-signing certificates must be stored in
hardware (a USB token or HSM) or a cloud signing service. That means a certificate cannot simply
be stored as a `.pfx` secret in GitHub; it needs a cloud signer that CI can call.

### Options (prices are approximate, December 2026; check current terms)

| Option | Approx. cost | Who can get it | Notes |
| --- | --- | --- | --- |
| **Azure Artifact Signing** (formerly Trusted Signing) | Basic **$9.99/month** (5,000 signatures) | Organizations in many countries; **individual developers in the US and Canada only** (check Microsoft's current eligibility list) | Cloud signing, short-lived certificates, works in GitHub Actions. **Already wired into `release.yml`.** Needs a paid Azure subscription and identity validation. |
| **SignPath Foundation** | Free for qualifying open-source projects | OSI-licensed open-source projects with automated, public builds | The certificate is issued to SignPath Foundation (shown as publisher). Requires a published code-signing policy and MFA for maintainers. Would need a SignPath step instead of the Azure step. |
| **OV certificate** from a public CA (DigiCert, Sectigo, SSL.com, GlobalSign …) | Roughly **$130–$530/year**, plus token or cloud-signing fees | Organizations, and individuals with some CAs | Needs a hardware token (manual signing) or the CA's cloud signing service for CI. |
| **EV certificate** | Roughly **$350–$700/year**, plus token or cloud fees | Registered organizations only | Stricter vetting; no longer an instant SmartScreen bypass. |

**Recommendation:** if you qualify, Azure Artifact Signing is the cheapest option that works with
the existing workflow. Otherwise apply to SignPath Foundation, which costs nothing but makes
SignPath Foundation the visible publisher.

### Enabling signing in the release workflow (Azure Artifact Signing)

1. Create an Artifact Signing account and complete identity validation in the Azure portal, then
   create a *Public Trust* certificate profile.
2. Create an app registration (service principal) and give it the
   **Artifact Signing Certificate Profile Signer** role on the signing account.
3. In GitHub, open **Settings → Secrets and variables → Actions** and add:
   - Secrets: `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`
   - Variables: `SIGNING_ENDPOINT` (for example `https://eus.codesigning.azure.net/`),
     `SIGNING_ACCOUNT`, `SIGNING_PROFILE`
4. Optional but recommended: add required reviewers to the `release` environment
   (**Settings → Environments → release**) so every signed release needs approval.

When those values exist, the release workflow signs `AutoTypeExpress.exe` and the portable EXE
with SHA-256 and an RFC 3161 timestamp, verifies the signatures, and only then creates the ZIP and
checksums. Without them, releases are published unsigned and the release notes say so.

Third-party DLLs in the ZIP (Python, Qt, Microsoft runtime) are left as shipped by their vendors;
many of them are already signed by their publishers.

## How to check a build yourself

```powershell
# Version information and signature of the executable
(Get-Item .\AutoTypeExpress.exe).VersionInfo | Format-List ProductName, FileVersion, CompanyName
Get-AuthenticodeSignature .\AutoTypeExpress.exe | Format-List Status, SignerCertificate

# On-demand Microsoft Defender scan (report only)
.\scripts\defender-scan.ps1 -Path .\dist
```
