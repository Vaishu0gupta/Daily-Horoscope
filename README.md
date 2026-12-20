# Daily Horoscope — Celestial Observatory

A full-stack daily horoscope web application powered by live planetary positions, Moon phase data, and the Gemini API, styled in a monochrome Celestial Observatory interface.

**Live App:** https://daily-horoscope-3jdp.onrender.com

## Features

- **Personalized daily readings:** Enter a name and date of birth (`DD/MM/YYYY`, `DD Mon YYYY`, or `YYYY-MM-DD`) to fetch a structured daily reading from the backend.
- **Full reading breakdown:** Local-time greeting, Sun sign with degree/element/modality badge, cusp boundary notice, sky highlight (*Why Today Feels This Way*), overall vibe, Morning / Afternoon / Evening flow, Career & Studies, Relationships, Energy & Focus, Watch Out For, Daily Advice, Best Window, Lucky Color swatch, and expandable sky calculations (UTC timestamp, Moon phase, retrograde status, and planetary positions).
- **Animated Celestial Observatory UI (4 views):**
  - **Reading:** Drifting starfield canvas, animated planetary orrery, 12-sign horizontal strip, animated SVG constellation card, Save to Journal, Share Reading, and Copy Summary actions.
  - **Sky Map:** Larger interactive heliocentric orrery (hover to pause), live synodic Moon phase disc with illumination readout, and the latest backend sky snapshot.
  - **Zodiac Atlas:** Interactive reference for all 12 signs with animated star patterns, elements, modalities, and ruling planets.
  - **Journal:** Browser-based reading history stored locally via `localStorage` (up to 30 saved entries).
- **Theme & accessibility:** **Observatory** dark / **Almanac** light mode toggle and `prefers-reduced-motion` support.

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn (`app.py`, `astrotalk.py`)
- **AI Generation:** Gemini API (`GEMINI_API_KEY`)
- **Frontend:** Single-file HTML, CSS, and Vanilla JavaScript (Canvas & SVG)
- **Hosting & Keep-Alive:** Render (auto-deployed from `main`) and `cron-job.org`

## Project Structure

    Daily-Horoscope/
    ├── app.py              # FastAPI server and /api/horoscope route
    ├── astrotalk.py        # Planetary & Moon phase calculations and reading generation
    ├── index.html          # Monochrome Celestial Observatory frontend
    ├── requirements.txt    # Python dependencies
    └── .gitignore          # Excludes .env and local runtime cache files

> **Note:** Keep `.env` (containing your API key) and `horoscope_cache.json` (runtime cache) local only—do not commit them to GitHub.

## API Reference

### `POST /api/horoscope`

Request body:

    {
      "name": "Alex",
      "dob": "1999-04-12"
    }

Response groups returned on `200 OK`:

- `greeting` — Personalized greeting string (adjusted to the viewer's local clock on the frontend).
- `sun` — `sign`, `degree`, `element`, `quality`, `is_cusp`.
- `reading` — `sky_highlight`, `overall_vibe`, `morning`, `afternoon`, `evening`, `career`, `relationships`, `mind_and_energy`, `watch_out_for`, `advice`, `best_window`, `lucky_color`.
- `sky` — `timestamp_utc`, `moon_phase`, `retrograde`, `planets`.

## Run Locally (Windows PowerShell)

1. Clone the repository:

        git clone https://github.com/Vaishu0gupta/Daily-Horoscope.git
        cd Daily-Horoscope

2. Create and activate a virtual environment, then install dependencies:

        python -m venv .venv
        .\.venv\Scripts\Activate.ps1
        pip install -r requirements.txt

3. Create a `.env` file in the project root and add your own Gemini API key:

        GEMINI_API_KEY=your_gemini_api_key_here

4. Start the server:

        uvicorn app:app --reload

5. Open `http://127.0.0.1:8000` in your browser.

## Deployment Notes

- Deployed on Render's free tier with `GEMINI_API_KEY` configured under **Environment** variables.
- Free Render services spin down after inactivity; a scheduled `GET` job on `cron-job.org` pings the app every 10 minutes to reduce cold-start delays.
- File-based caching (`horoscope_cache.json`) is ephemeral on Render and resets whenever the instance restarts.