# GM/T 0102-2020 section 6.10 cc) conformance probe

This opt-in check targets the Windows x64 SoftSDF release. It uses Python 3
and the cryptography package. Run it with the path to the release DLL:

    python conformance/check_output_status.py path/to/softsdf.dll

The probe checks the public SM4-CBC known answer first and reports the
status of calls that omit the output buffer. The expected status is
SDR_OUTARGERR (0x0100001E), as defined in GB/T 36322-2018 Annex A.
Exit status 1 with JSON observations means a conformance mismatch.
A Python exception indicates a setup or baseline failure.
