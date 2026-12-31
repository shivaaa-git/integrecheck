# IntegriCheck

Browser-based class assignment similarity and copying-ring checker (`PDF.js`, `Tesseract.js`, and perceptual image hashing), served alongside an optional Python stdlib HTTP proxy for NVIDIA Integrate API review.

[![CI](https://github.com/shivaaa-git/integrecheck/actions/workflows/ci.yml/badge.svg)](https://github.com/shivaaa-git/integrecheck/actions/workflows/ci.yml)

**Live Demo:** https://integrecheck.onrender.com

## What Runs Where

- **In the browser (`frontend/app.js`):** Extracts text and page images from PDFs via `PDF.js`, runs client-side OCR via `Tesseract.js`, computes Normalized Jaccard + 3/5-gram shingles + stylometry metrics for text, computes `aHash` / `dHash` / `bHash` perceptual hashes across rendered pages for diagrams/scans, builds an $N \times N$ similarity heatmap (up to 50 students), clusters copying rings with BFS connected components, and exports formula-safe CSV reports. Core checks work offline without any API key.
- **In `backend/server.py` (Python stdlib `http.server`):** Serves static frontend files, adds `X-Content-Type-Options` / CSP headers, and optionally proxies `/api/analyze` requests to `integrate.api.nvidia.com` when `NVIDIA_API_KEY` is configured.

## Running Locally

```bash
git clone https://github.com/shivaaa-git/integrecheck.git
cd integrecheck

# Optional: enable /api/analyze server proxy
cp .env.example .env
export NVIDIA_API_KEY="your_nvidia_api_key"

cd backend && python3 server.py
```

Open `http://127.0.0.1:5005` and use **Load Demo Data (3 students)** or upload local files.

## Tests & Static Checks

```bash
node --check frontend/app.js
python3 -m unittest discover -s tests -v
```

## Deployment Notes

Includes [`render.yaml`](render.yaml) and [`backend/Procfile`](backend/Procfile) targeting Render (`Root Directory: backend`, start command `python3 server.py`, health check `/api/health`).

## License

MIT License. See [LICENSE](LICENSE).
