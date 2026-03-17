# Sky Map - Vedic Astrology MCP Server

A Model Context Protocol (MCP) server for Vedic astrology calculations, deployable to free cloud platforms.

## Tools Available

- **get_birth_chart** - Calculate comprehensive Vedic birth chart (Lagna, Navamsa, dignities, aspects, yogas, dasha)
- **get_transits** - Current planetary transits overlaid on natal chart with Sade Sati detection
- **get_daily_panchanga** - Hindu calendar details (Tithi, Nakshatra, Yoga, Karana, Vara)

## Deploy to Render (Recommended - Free)

1. Push this folder to a GitHub repo
2. Go to [render.com](https://render.com) and sign up
3. Click "New" → "Web Service"
4. Connect your GitHub repo
5. Render will auto-detect `render.yaml` and configure everything
6. Click "Create Web Service"

Your MCP server will be live at: `https://sky-map-mcp.onrender.com`

## Configure Claude Android App

Once deployed, add this MCP server in Claude's settings:

```
URL: https://sky-map-mcp.onrender.com/sse
```

## Deploy to Railway (Alternative)

1. Install Railway CLI: `npm install -g @railway/cli`
2. Run: `railway login && railway init && railway up`

## Deploy to Fly.io (Alternative)

1. Install flyctl: `curl -L https://fly.io/install.sh | sh`
2. Run: `fly launch` (accept defaults)
3. Run: `fly deploy`

## Local Development

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Download ephemeris files
mkdir -p ephe
# Download seas_18.se1, semo_18.se1, sepl_18.se1, etc. from
# https://github.com/aloistr/swisseph/tree/master/ephe

# Run server
python server_http.py
```

## Files

- `server.py` - Original FastMCP server with tool definitions
- `server_http.py` - HTTP/SSE wrapper for remote deployment
- `chart_data.py` - Astrological constants and data
- `interpretive.py` - Chart interpretation logic
- `panchanga.py` - Hindu calendar calculations
- `vimsottari.py` - Dasha period calculations
- `sanskrit_names.json` - Sanskrit name mappings

## Notes

- Free tier on Render spins down after 15 mins of inactivity (cold start ~30s)
- Ephemeris files are downloaded during Docker build
- Uses Lahiri ayanamsa by default (configurable via `ayanamsa` parameter)
