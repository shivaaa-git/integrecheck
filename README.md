# IntegriCheck

Multi-modal class assignment similarity and copying-ring detector.

[![CI](https://github.com/shivaaa-git/integrecheck/actions/workflows/ci.yml/badge.svg)](https://github.com/shivaaa-git/integrecheck/actions/workflows/ci.yml)

**Live Demo:** https://integrecheck.onrender.com

IntegriCheck is a privacy-first, multi-modal academic integrity tool designed to compare an entire class of student assignments (PDFs, images, diagrams, circuits, handwritten math, and pasted text) in one pass. Core text, visual perceptual hashing, stylometry, heatmap generation, and cheating-ring clustering run **100% client-side in the browser**, with an optional lightweight Python backend proxy for deep semantic AI verification.

---

## Key Capabilities

- **Hybrid Multi-Modal Detection (`Hybrid`, `Visual Only`, `Text Only`)**
  - **Text Similarity:** Normalized Jaccard overlap, 3-gram & 5-gram shingling, and sentence-level similarity alignment.
  - **Visual Perceptual Hashing:** Extracts PDF pages via `PDF.js` and runs OCR via `Tesseract.js` on images, computing three complementary hashes (`aHash`, `dHash`, `bHash`) per page to catch copied diagrams, circuits, and scanned pages.
- **Class-Wide Similarity Heatmap:** Interactive $N \times N$ similarity matrix for up to 50 students with drill-down inspection.
- **Cheating Syndicate Clustering:** Graph connected-components (`BFS`) automatically isolates multi-student copying rings above the similarity threshold.
- **Stylometry Fingerprinting:** Compares vocabulary richness, average word length, and sentence length to spot paraphrased rewrites.
- **Evidence & Reporting:** Export ranked CSV reports (formula-injection safe) or print-ready Academic Integrity Evidence modals.
- **Optional Deep AI Proxy (`/api/analyze`):** Forwards suspicious pairs or class-wide summaries to NVIDIA-hosted Gemma models when `NVIDIA_API_KEY` is configured on the server.

---

## Architecture

```mermaid
flowchart LR
    U["Browser UI (PDF.js + Tesseract.js)"] -->|"100% Client-Side"| H["Hybrid Engine (NLP + aHash/dHash/bHash)"]
    H --> V["Heatmap + BFS Syndicates + Stylometry + CSV/PDF"]
    U -->|"Optional Deep Check (/api/analyze)"| B["Python HTTP Proxy (backend/server.py)"]
    B -->|"NVIDIA_API_KEY env var"| N["NVIDIA Integrate API"]
```

---

## Local Setup & Run

```bash
git clone https://github.com/shivaaa-git/integrecheck.git
cd integrecheck

# Optional: enable Deep AI checks
cp .env.example .env
export NVIDIA_API_KEY="your_nvidia_api_key"

# Start server (serves frontend + /api/* on port 5005)
cd backend && python3 server.py
```

Open `http://127.0.0.1:5005` in your browser and click **Load Demo Data (3 students)** or upload PDF/image files.

---

## Running Tests

```bash
node --check frontend/app.js
python3 -m unittest discover -s tests -v
```

---

## Render Deployment

The repository includes [`render.yaml`](render.yaml) and [`backend/Procfile`](backend/Procfile):
- **Root Directory:** `backend`
- **Start Command:** `python3 server.py`
- **Health Check:** `/api/health`
- **Environment Variable:** Set `NVIDIA_API_KEY` in the Render dashboard if you want Deep AI Check & Class-Wide Executive Report enabled (core client-side analysis works without it).

---

## Author

Developed by **Shiva** ([`@shivaaa-git`](https://github.com/shivaaa-git))


## License

MIT License. See [LICENSE](LICENSE).
