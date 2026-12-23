# PolySEM 1.0.0 verification record

The local checks used Linux, Python 3.12 and the pinned NumPy, SciPy, pandas, Flask and openpyxl versions. The native Windows and macOS runners were unavailable during source preparation.

| Check | Outcome |
| --- | --- |
| Core smoke tests | 10 passed, covering the estimators, bootstrap, interactions, higher-order models, multigroup and multilevel analysis |
| Regression tests | 18 passed, including numerical results, input validation and workbook formula handling |
| Project and cancellation tests | 8 passed, including save, restore, legacy labels and stop during bootstrapping |
| Release tests | 6 passed, including valid and invalid Excel and CSV, hand-calculated Welch statistics, Holm correction, selected exports, simulated release metadata and failed integrity checks |
| Browser integration | Passed selection and keyboard toggling on item 300, assignment, template download, error guidance, measurement display, non-response results, scoped workbooks and simulated automatic and manual notifications |
| Included numerical reference set | 1,136 compared values across 19 cases agreed within case tolerances. The reference script reports 10 additional informational values with differing model conventions separately. |
| Linux PyInstaller test build | The packaged engine started, ran PLS with 500 bootstrap samples and CB-SEM, cancelled a long run, saved and reopened a project, exported Excel, generated a report and quit |

The numerical comparisons use the supplied reference files. They do not constitute external certification of the application or validation of every future dataset. The release tests use simulated responses for the update service. No public release, signing certificate or publisher account was used.

## Before public distribution

1. Run the included GitHub Actions workflow. Review all platform logs, including the optional desktop-window checks. Verify signatures, notarization where applicable and first launch on each target OS.
2. Test a real installed beta on a disposable Windows profile and Mac. Save a project, upgrade, confirm shortcuts and old-version retirement, then reopen the project and export results. Check a clean installation too.
3. Test the published release channel from an older build. Confirm the version, filename, successful download and subsequent upgrade. Test offline use and an interrupted download.
4. Verify model choices, survey coding, response timing and missing-data assumptions for the intended research.
