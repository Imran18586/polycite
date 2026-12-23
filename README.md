# PolyCite 1.0.0

PolyCite is a desktop reference manager. The main application is now version 1.0.0. The Word add-in keeps its own manifest version for compatibility with existing installations. The validation files describe earlier builds.

## Build PolyCite on GitHub

Use the **PolyCite** repository. Keep personal libraries and PDFs off GitHub.

### Upload in a browser

1. Extract the outer download once. Inside the PolyCite-GitHub folder, locate **packaging**, **polycite**, **tools**, **ui**, **polycite_app.py**, **requirements.txt** and **README.md**.
2. Open the repository on the default branch. Choose **Add file → Upload files**. Drag those four folders and three files into the page together, preserving their folder structure. Commit the upload. Leave the resource ZIP files inside their folders untouched.
3. In **Code → .github → workflows**, edit **main.yml**. Replace its whole contents with the provided workflow text and commit. If it is absent, use **Add file → Create new file** with the path **.github/workflows/main.yml**. Keep one active PolyCite build workflow to avoid duplicate runs. The same workflow is included in the hidden .github folder for Git users.
4. Open **Actions → Build PolyCite 1.0.0**. Select the newest run after both changes. A push to main or master starts the Windows and Mac jobs. For a manual run select **Run workflow**, choose **Windows**, **macOS** or **All**, and start the workflow. Manual runs default to Windows.
5. In the run summary, scroll to **Artifacts**. The Windows download contains Setup and the portable ZIP. The two Mac downloads contain the matching PKG and DMG. Wait for the installation checks on the intended platform to pass before distribution.

The included workflow also recognizes a single complete source folder one level below the repository root. Keep exactly one copy of the corrected project in a branch. It ignores old source ZIPs.

### If the build fails

Open the red job, then expand the first red step and read the error message. The run summary alone cannot identify the cause. When a runner can upload files after an error, it provides a diagnostics file listing the step outcomes and run link. A job stopped before packaging cannot provide an installer. After committing a correction, open the new run. Re-running an older commit uses that older source.

### GitHub Desktop or Git

Copy all contents of the extracted folder to the local repository root, including **.github/workflows/main.yml**, **.gitignore** and **.gitattributes**. Commit and push. There is no need to paste workflow text when the workflow is already committed at that path.

### Source and resources

The Python, UI, Word add-in and packaging code can be edited directly. The PDF reader font tables and Word icons are grouped in **tools/static-resources.zip**. The build verifies and restores them automatically. For local development, run **python tools/prepare_source.py** first. For historical comparisons only, extract **tools/validation.zip** into the project root to restore the optional validation folder. The validation files are not required to build or run PolyCite.

Configure **POLYCITE_UPDATE_REPO** when your release repository is ready. The build can run without this setting. This source package stays at 1.0.0. Install the new build manually when replacing another build numbered 1.0.0. The update checker only offers higher versions.

## Responsiveness changes

- The desktop bridge only exposes the three functions used by the page. Startup no longer scans native Windows controls or restores the window while the user is maximizing it.
- Resizing keeps the sorted list, batches layout changes, and preserves the current edit. Changing selections updates existing rows. Info remains available at the minimum desktop window width.
- For more than eight selected references, choose Generate bibliography for the full formatted list. This keeps large imports and Select All responsive.
- Word registration runs in the background. If the Windows desktop view fails to initialize, PolyCite attempts to open the local library in a browser. A slow operation offers Hide progress where appropriate. Hiding progress leaves the operation running. A timeout cannot confirm whether a write was committed. Check the record before retrying.
- The Windows job opens the installed GUI twice using a disposable profile. It checks the connection from the page to Python, verifies window responsiveness and tests maximize, restore and close. It fails if the app can only open the browser fallback.

## Before upgrading

Save edits in the existing application and use Back Up Library. Quit PolyCite and Word before installing the build from GitHub Actions. Verify references, notes and attachments afterwards. The usual library is in Documents/PolyCite.

Windows Setup reuses the registered installation directory, stages the new program, replaces its runtime and app folders and removes the beta shortcuts. It asks you to close a running window. It may stop the helper from that installation after you close the app. The standard library is separate from program files. Keep custom libraries outside the program directory.

The macOS .pkg installs /Applications/PolyCite.app. It retires a recognized /Applications/PolyCite Beta.app after installation. Portable folders, renamed applications, manually copied DMG installations and copies installed by another account are outside this automatic cleanup. Verify your library before removing any extra copy.

## Save and review

- Use **Save now**, Ctrl+S or Command+S to commit open reference edits, notes and PDF comments. Saving also imports pending text from Paste References. The number beside Save counts pending editors.
- The desktop close button and **Quit PolyCite** offer **Save & close**, **Save copy & close**, **Discard** or **Cancel** when edits are pending. If saving fails, PolyCite stays open. A browser tab may show its own generic leave warning. Use Quit PolyCite for the full choices. Unsaved drafts live in memory until saved.
- **Discard** drops only pending edits. Imports, newly created reference records, previously saved changes and file attachments are already in the library. A new reference may still have its initial placeholder title. Saving does not save an open Word manuscript.
- **Save a copy** makes a named ZIP in Downloads. It includes the library database, notes, highlights, settings and managed attachments. It omits saved online search keys. The ZIP is unencrypted and may contain private documents or folder names. Keep it secure.
- **Restore Backup** replaces the active library and creates a safety copy first. Only restore backups you trust. Recheck watched folders after restoring to a different computer.
- **Check references** flags missing titles, contributors, dates and journal names, possible DOI formatting errors and duplicate DOIs. Filter by issue or title and select a record to review. The checks run locally and leave the records unchanged. A missing field may be appropriate for some sources.
- **Update from DOI** fills gaps while retaining existing details. Save changes before switching to Word to cite the revised record.

## Publisher setup for automatic update notifications

1. Create or choose a public GitHub repository for installer files only, separate from private source. Use an account you control. Protect release access and keep the repository name stable.
2. In the private source repository, open **Settings → Secrets and variables → Actions → Variables → New repository variable**. Set POLYCITE_UPDATE_REPO to the public repository in owner/repository form. Rebuild to lock that channel into all distributed copies. For a local build, set the same environment variable and run python tools/configure_updates.py before packaging.
3. The supplied standalone build leaves the channel unset. On each device, **Updates → Save & check** stores the publisher's chosen public repository. Clear it to disable checks on an unlocked copy. No repository credentials are needed. No channel is taken from a restored library.
4. Publish installers as individual assets of the latest stable, public GitHub Release. For example, an upgrade from 1.0.0 uses the tag v1.0.1 and the exact filenames below. Sign before uploading. Do not attach GitHub Actions artifact ZIPs in place of installers.
   - PolyCite-1.0.1-Setup-windows.exe
   - PolyCite-1.0.1-mac-AppleSilicon.pkg
   - PolyCite-1.0.1-mac-Intel.pkg
5. For the next version, update the version strings in the application, UI, packaging scripts, installer metadata, workflow, tests and archive name together. Regenerate the interface and test upgrades from 1.0.0. A version tag alone cannot change an already built installer.

With a configured channel, the app checks at startup and every 24 hours while open. Users see an in-app notice for a newer compatible stable release. They can also check manually. Update checks contact GitHub without uploading the library. Downloads are user-approved and checked against the release asset's size and SHA-256 digest before being offered for installation. A missing digest blocks download. The user must run the installer. The release host is trusted, so these checks do not establish publisher identity independently.

The workflow does not publish releases. Windows builds are unsigned by default. For distribution, sign the Windows installer with your publisher certificate and test it. For Apple distribution, supply the MACOS_CERTIFICATE secret as a base64-encoded PKCS#12 file with both Developer ID Application and Installer identities and their keys. Set MACOS_CERTIFICATE_PWD, MACOS_SIGN_IDENTITY, MACOS_INSTALLER_IDENTITY, APPLE_ID, APPLE_TEAM_ID and APPLE_APP_PASSWORD as secrets. Leave credentials out of source control. Without identities the Mac app is ad hoc signed and its package is unsigned. Operating systems may block untrusted installers.

## Verification

Use Python 3.12 with requirements.txt installed. Run python tools/test_startup.py and python tools/test_release.py for the desktop bridge, helper, backup and update checks. The workflow also runs the existing backend and regression suites.

The optional Chromium checks use Playwright. With a fresh isolated temporary home, empty Downloads and POLYCITE_LIBRARY directories, and POLYCITE_NO_WORD=1, POLYCITE_NO_BROWSER=1 and POLYCITE_NO_HANDOFF=1, run python polycite_app.py on port 8790. From a second terminal run python tools/responsiveness.py first, then python tools/browser_check.py. Only use disposable test data. The responsiveness test adds 10,000 synthetic references in browser memory. The other test writes records and backup files in the isolated profile.

The local checks used Linux and Chromium. They cannot establish how a particular Windows installation behaves. Review the native Windows job and test with your own library before wider distribution. Verify native Mac upgrades, Word integration and live update notices separately.

## Run from source
    python -m pip install -r requirements.txt
    python polycite_app.py                     # own window (pywebview), library in Documents/PolyCite
    POLYCITE_NO_BROWSER=1 python polycite_app.py   # server only: http://127.0.0.1:8790/
    POLYCITE_LIBRARY=/some/folder ...          # use another library folder

## Layout
| Path | What it is |
|---|---|
| `polycite/store.py` | SQLite library (CSL-JSON items, folders, tags, notes, files, PDF highlights, settings) |
| `polycite/formats.py` | RIS, BibTeX/BibLaTeX, EndNote XML, EndNote tagged, PubMed/MEDLINE, CSL-JSON import; RIS, BibTeX, CSL-JSON export |
| `polycite/lookup.py` | DOI (doi.org content negotiation), ISBN (Open Library, Google Books), PubMed, arXiv, Crossref title search |
| `polycite/pdfmeta.py` | PDF recognition: DOI or arXiv ID in the first pages, otherwise the title |
| `polycite/dupes.py` | duplicate detection and merging |
| `polycite/docx.py` | Word formatter: scans placeholders (also split over runs), writes citations, footnotes and the reference list |
| `polycite/app.py` | local Flask server and desktop window (answers only requests addressed to this computer) |
| `polycite/wordaddin.py` | Word add-in set-up: localhost certificate (name-constrained authority, key discarded), trust, manifest registration, HTTPS server on port 27531, start at log-in |
| `polycite/static/word/` | the Word task pane (`taskpane.html`, `pane.js`), shared logic (`core.js`) and the ribbon's Update References command (`commands.html`) |
| `polycite/static/index.html` | the interface (built from `ui/part1.html` + `ui/part2.js` + `ui/part3.js` + `ui/part4.js`) |
| `polycite/static/vendor/` | citeproc-js (CPAL), pdf.js (Apache 2.0) |
| `polycite/data/` | CSL styles and locales (CC BY-SA 3.0), packed by `tools/build_styles.py` |
| `tools/` | style packer and tests (`test_backend.py`, `test_lookup.py`, `test_docx.py`, `test_online.py`, `test_regression.py`, `test_beta.py`) |
| `validation/` | the standard reference set and the scripts that compare PolyCite with pandoc and with the published citeproc-js (see below) |
| `packaging/` | `windows/` (launcher, NSIS installer, portable ZIP; `win_runtime.txt` lists the Python runtime packages with SHA-256), `build_app.py` + `mac_packages.sh` (Mac, PyInstaller), `app_smoke_test.py`, icons |
| `polycite/summary.py` | summaries of highlights and notes as Word or PDF |

Rebuild the interface: `cat ui/part1.html ui/part2.js ui/part3.js ui/part4.js > polycite/static/index.html`.
Update styles: clone github.com/citation-style-language/styles and /locales into vendor/, run `tools/build_styles.py`.

## Word add-in (cite while you write)
Citations are Word content controls tagged `PC_CITE:<id>:<item ids>`; the reference list is tagged `PC_BIB`. Citation data and a
copy of each cited reference are stored in the document's add-in settings, so a document can be updated on another computer.
Citations are numbered and disambiguated with citeproc-js `rebuildProcessorState`; for note styles (Word API 1.5) citations are
moved into footnotes and back when the style changes. `tools/word_test/` runs the task pane against a stand-in for Word.

Update of 5 November 2026 (Word panel 1.2.0.1):
* Font and size are chosen at the top of the panel and applied to every citation and the whole reference list at once
  (through the content-control font, so citations the user retyped get the font too). The list can use a Word paragraph style
  (Normal, Bibliography or any named style).
* "Citations in this document": every citation with Go to, Edit and Delete. The editor changes pages, prefix, suffix, form,
  order and references (with a search box) and can hold the user's own wording (`custom`).
* Hand edits are per citation and per reference entry (`refEdit`), tied to the text PolyCite generated at the time (`base`);
  the user's wording is laid over PolyCite's formatting (`transfer`). In numeric styles the number column stays automatic.
* The panel checks the document every 1.5 s (`signature`): when a citation is deleted, emptied, pasted or restored with Undo,
  the citations and the reference list are updated. Deleted citation data is kept (`gone`, last 30) for Undo.
* Manifest 1.2.0.1 with versioned panel URLs, so Word loads the new panel instead of a cached one.
  `node tools/word_test/t7.js tools/word_test` runs the tests (PolyCite running on port 8790).
* Main window: the toolbar wraps instead of scrolling sideways and folds the Library group into one menu below 1340 px;
  the details pane can be resized (drag the border, double-click to reset; `--paneW`); author rows show name fields first
  (role compact), long lists fold after 3 names; title/journal/publisher grow with their text.
* Import: `/api/import_text` and Ctrl+V anywhere (Google Scholar's BibTeX page), Paste References window; the Downloads
  watcher remembers what it has seen (`dl_seen` setting), imports files downloaded while PolyCite was closed (up to 14 days),
  can watch another folder (`watch_dir`) and has Check now (`/api/watch/check`).
* Reference list: resizable columns (drag the header edge; `pc_colW`), right-click the header to choose columns and row mode;
  automatic three-line rows (title / authors · year / journal) whenever the columns do not fit; sideways scrolling in one-line mode.
* Search Online (`polycite/online.py`, `/api/online/search`, `/api/online/add`): Semantic Scholar Graph API, OpenAlex (filter search, Bearer key) and Crossref, searched
  in parallel and merged by DOI or title; results show citations and open-access PDFs; adding fetches the full doi.org record and
  never duplicates a library item. Optional API keys (`online_keys` setting). Also in the Word panel (Add & cite).
  `tools/test_online.py` tests parsing, merging and errors offline.
* Word ribbon: own PolyCite tab (manifest 1.2.0.3, `CustomTab`): Insert Citation, Update References, Reference List Here,
  Go to Reference List, Open PolyCite (`/api/focus`); functions in `static/word/commands.html`.
* Word panel: the reference list's Word style is chosen from the document's own paragraph styles (WordApi 1.5 `getStyles`);
  formatting choices apply at once; panel actions are queued (`busy`) so a click during an automatic update is never lost.
* Find & Add: one box for searching (Semantic Scholar, OpenAlex, Crossref) and for DOIs/ISBNs/PubMed/arXiv IDs
  (`online.identifiers`, fetched exactly and pre-ticked); replaces the separate Add by DOI window.
* Word without a side panel (manifest 1.2.0.5): Insert Citation (tabs Insert citation / My citations; double-click inserts) and Style & Format open Office
  dialogs (`insert.html`, `manage.html`, `format.html`, shared `dialog.js`/`dialog.css`). A dialog cannot reach the document:
  it sends its choices with `messageParent`; `commands.html` changes the document and puts the new state on
  `/api/word/session/<t>`, which the dialog reads (`ack` = the message number). `tools/word_test/t10.js` tests all three.
  The old task pane (`taskpane.html`) stays as the add-in's default page.

Update 1.2.3 (9 November 2026), from the user's two screen recordings:
* Word keeps the PolyCite tab: since the Microsoft 365 update of 24-25 September 2026, add-ins registered under
  `WEF\Developer` no longer persist between Word sessions (office-js issue #6973); add-ins from a Trusted Add-in Catalog do.
  `wordaddin.setup_catalog` puts the manifest alone in `%LOCALAPPDATA%\PolyCite\WordCatalog`, reaches it as
  `\\localhost\C$\...` (administrative share, no question) or shares it read-only as `\\localhost\PolyCiteWord`
  (`net share`, one User Account Control prompt, only from Set up / Repair), writes `WEF\TrustedCatalogs\{CATALOG_ID}`
  (Id, Url, Flags=1 = Show in Menu) and removes the developer entry. Without a reachable catalog the developer way is kept.
  The user adds PolyCite once from Add-ins > More Add-ins > SHARED FOLDER. Remove from Word also clears Word's Wef cache.
* Documents no longer ask Word to load PolyCite: `Office.addin.setStartupBehavior(none)` (1.2.2 set `load`, which made
  Word show "ADD-IN ERROR ... inserted during development" for documents opened elsewhere). The automatic list update runs
  from the first PolyCite command of a Word session.
* Right-click menu in Word (manifest `ContextMenu` / `ContextMenuText`): PolyCite > Citation as (Author, Year) / Author (Year)
  / (Year) only, Insert Citation, Update References (`polyciteAsParen|AsNarrative|AsYear`, `setForm`, `notice.html`).
* Insert Citation window: no "My citations" tab (the older Edit & Manage button still opens it); with the cursor in a
  citation a bar changes its form and page ("Change citation", action `form`), and a form chosen while adding references
  applies to the whole citation (`insertCitation` option `form`); "Edit reference" under the details edits type, authors,
  title, journal, volume, issue, pages, publisher, edition, ISBN, DOI and URL (PUT /api/items/<id>), and the document follows.
* The window opened from the background helper is kept on top for a moment (`run_window.front`): Windows does not let it
  take the foreground, so it opened behind Word.
* `tools/word_test/t12.js` tests the right-click forms, the citation bar, reference editing and the start-up behaviour.

Update 1.2.2 (8 November 2026), from the user's screen recording:
* Windows: a quiet background helper (`PolyCite.exe --background`, `app.run_background`) serves the library and the Word add-in;
  the window is a separate process (`run_window`, talks to the helper through `/api/window/hello|ping|bye|state`). It starts at
  log-in once the Word add-in is set up (`wordaddin.ensure_ready_at_login`, Run key with `--background`; earlier versions' entry,
  which opened the whole window, is upgraded). Quit PolyCite closes the window; the helper stays for Word unless
  "Keep PolyCite ready for Word" is off (`keep_off` in status.json). Word's Open PolyCite opens a window when none is open.
  Mac and Linux keep the single-process start (`legacy_main`).
* Citations next to each other are joined: Insert Citation with the cursor right before or after a citation (only spaces
  between) adds to it (`neighbourAt`, `compareLocationWith`); Update References joins neighbours inserted separately
  (`mergeNeighbours`). Only standard (parenthetical) citations without the user's own wording; option `merge` in Style & Format.
* Manifest 1.2.2.0 with a shared runtime (`<Runtimes>`, lifetime long) and `Office.addin.setStartupBehavior(load)`: the
  command page stays loaded and checks the citations every 1.5 s (`watchTick`): a deleted, emptied or pasted citation updates
  the list without a button. One queue for buttons, windows and the check (`inQueue`).
* Word refusing a request (GeneralException, often a recovered or unsaved document): one retry, then a clear message; the
  Insert window still opens and inserting works. Unreadable footnotes stop an update instead of looking like deleted citations.
* `tools/word_test/t11.js` tests joining, the automatic update and refused requests.

Credits: CSL styles and locales (citationstyles.org, CC BY-SA 3.0), citeproc-js (Frank Bennett, CPAL), pdf.js (Mozilla,
Apache 2.0). Keep the About window credits when you distribute PolyCite.


Update 1.2.4 (17 November 2026): code review, 29 problems fixed. Each has a test in `tools/test_regression.py`
(76 checks; they fail on 1.2.3).
* Import/export (`formats.py`): LaTeX commands are read by their whole name (`\LaTeX`, `\it`, `\lambda` are no longer
  turned into Ł, ı, ł); DOIs and links are kept exactly; BibTeX keys can no longer loop for ever; people called Bank,
  Council or Office stay people; PubMed short author names; RIS book titles in BT, edited books, accession numbers,
  report numbers, export types and dates; unclear dates such as 03/05/2020 keep only the year; numeric BibTeX months;
  EndNote XML with entity definitions is refused.
* Online (`lookup.py`, `online.py`, `pdfmeta.py`, `dupes.py`): article numbers of e-only journals are kept, titles are
  cleaned, organisation authors are kept; two papers with the same title but different DOIs are no longer merged; a DOI
  found in a PDF is accepted only if its title is printed in that PDF; ISBN check digit; duplicates by DOI in any spelling.
* Word documents (`docx.py`): placeholders in footnotes, endnotes, headers and footers are formatted; `{y : y > 2020}`
  is not a citation; year letters (2020a/2020b) are resolved with the citation style in use; oversized documents are refused.
* Local server (`app.py`): every `/api/` request must carry the session secret (header `X-PolyCite-Token`, built into
  PolyCite's own pages; kept in `session.key` next to `running.json`); changes need the exact same origin; reference
  files noticed in Downloads or pasted never attach local files, imported ones only documents (PDF, Word, e-book);
  `/api/save_text` writes text types only; `/api/open_path` opens only files PolyCite saved; program files are never
  opened; malformed requests get a JSON error; folders cannot be nested into themselves; renamed styles
  (`vancouver`, `harvard1`...) still load; "recognise again" finds the PDF and fills empty fields only.
* Not changed: a citation copied on its own shows no year letter (2020a), because the letter depends on which other
  works a document cites; Zotero's quick copy behaves the same way.

## Validation (1.2.4)
    node validation/formatting/polycite_render.js . validation/refs.json <styles> <out-folder>
    PANDOC=<pandoc 3.9> python validation/formatting/compare.py <out-folder> validation/refs.json comparison.csv
    PANDOC=<pandoc 3.9> python validation/import_export/compare.py . validation/import_export comparison.csv
    PANDOC=<pandoc 3.9> python validation/import_export/export_check.py . validation/import_export export_comparison.csv
Results of the 1.2.4 run are in the `comparison.csv` files. EndNote, Zotero and Mendeley themselves were not run:
EndNote is proprietary; Zotero and Mendeley format citations with the same citeproc-js engine and CSL styles as
PolyCite, so PolyCite's output was compared with the published citeproc-js 1.4.61 package (identical) and with
pandoc's independent citation processor.

## Build
    bash packaging/windows/build_win.sh    # on Linux: Windows installer + portable ZIP (build/win-out/)
    bash packaging/mac_packages.sh && python packaging/build_app.py     # on a Mac: dist/PolyCite.app + .dmg + .pkg
    python packaging/app_smoke_test.py <program>                          # start a build and use it
Windows keeps the launcher route (`PolyCite.exe` next to `runtime\` and `app\`) because the Word add-in and the
"ready for Word" helper start PolyCite.exe there; it installs into the same folder as 1.2.4 and replaces it.
The programs are not code-signed; see build_app.py for Apple Developer ID signing.

Private: do not publish this source.
