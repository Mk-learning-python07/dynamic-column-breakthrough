Deliberately broken files for testing the data upload (file handling).
None of these should ever crash the app; each has an expected message.

exp-bad-time-cells.csv
  8 rows, 3 of them with an unreadable time cell ("n/a", empty, "#REF!").
  Loading it should keep 5 points and say 3 row(s) were skipped.

exp-units-sccm-kelvin.csv
  A clean 2026.09v4 units test (not broken). Headers: time, y_out,
  "q_out [SCCM]", "T1 [K]", and "T2" with NO unit, whose values are in degF.
  The header units win over the unit settings: q_out 1500-2000 SCCM reads as
  1.5-2.0 SLPM, T1 295.15 K as 22.0 C. T2 follows the "T unit" setting (Experimental Validation tab):
  on degC it reads 71.6 C (wrong, on purpose); switch it to degF and it
  re-converts to 22.0 C without re-uploading.
