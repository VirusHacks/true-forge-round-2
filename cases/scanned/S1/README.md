# Scanned-PDF Case S1

Same accounting facts and expected answers as `cases/samples/G1`, except `documents/UDYAM_V01.pdf`
is a **raster-only scanned image embedded in a PDF** (zero selectable text layer).

Purpose:
1. Exercises the TrueForge-native Vision OCR pipeline (`msme-ocr` via TrueForge Sessions API).
2. Emits `SCANNED_DOCUMENT` so the Finance-Aware Router automatically escalates `V01` to a Vision-capable tier.
3. Verifies exact parity (`Rs. 1,80,000` disallowed, `Rs. 45,302` tax effect) when an Udyam certificate arrives as a scan.
