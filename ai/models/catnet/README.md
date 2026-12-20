# CAT-Net (`mjkwon2021/CAT-Net`)

- **Upstream Repository**: https://github.com/mjkwon2021/CAT-Net
- **Papers**: Kwon et al., WACV 2021 (v1) & IJCV 2022 (v2).
- **License** (updated upstream 2026-08-05):
  - Code: **Apache License 2.0**
  - Weights & datasets (`tampCOCO`, `compRAISE`): **CC-BY 4.0** (attribution required; original third-party image copyrights remain user responsibility)
- **Local Weights Path (git-ignored)**: `ai/models/catnet/weights/CAT_full_v2.pth.tar`

## Integration Status: `BLOCKED` on Windows / Python 3.11

Upstream `mjkwon2021/CAT-Net` requires:
- Python `3.6`
- `torch==1.1.0`, `torchvision==0.3.0`, CUDA `10.0`
- `Cython`, `torch_dct`
- `git+https://github.com/dwgoon/jpegio.git` (native `libjpeg` C extension that does not build cleanly on Windows Python 3.11)
- Weights hosted on Google Drive / Baidu Pan (no checksummed direct HTTP download URL)

Because of these blockers, `CatNetAdapter` reports `status="MODEL_UNAVAILABLE"` honestly with the exact blocker description rather than fabricating results or substituting another model. It can be activated in the future inside a dedicated Linux/Conda worker microservice.
