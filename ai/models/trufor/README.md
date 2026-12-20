# TruFor (`grip-unina/TruFor`)

- **Upstream Repository**: https://github.com/grip-unina/TruFor
- **Paper**: Guillaro et al., *TruFor: Leveraging All-Round Clues for Trustworthy Image Forgery Detection and Localization*, CVPR 2023.
- **License**: **Informational, academic, and nonprofit purposes ONLY** (Copyright © 2023 GRIP-UNINA, University of Naples Federico II). Industrial, commercial, or profit-oriented use is prohibited without explicit authorization from the rights holders.
- **Official Weights Archive**: `https://www.grip.unina.it/download/prog/TruFor/TruFor_weights.zip`
- **Official Archive MD5**: `7bee48f3476c75616c3c5721ab256ff8`
- **Local Path (git-ignored)**: `ai/models/trufor/weights/trufor.pth.tar`

## Obtaining Authorized Weights

Weights are **never** committed to Git and **never** auto-downloaded during document processing. Download explicitly using:

```powershell
python ai/scripts/download_trufor.py
```

The script verifies the official MD5 checksum before extracting into `ai/models/trufor/weights/`.
