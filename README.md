# Magic Vand - AI — Watermark Remover Extension

Automatically removes AI watermarks, metadata, and provenance marks from images and documents downloaded from Claude, ChatGPT, Gemini, and other AI platforms.

## What it does

| Feature | Supported Types | GPU Required? |
|---|---|---|
| **Visible watermark removal** (Gemini sparkle, vendor labels) | PNG, JPG, WebP, HEIC, AVIF, TIFF, BMP | No |
| **AI metadata stripping** (C2PA, EXIF, XMP, IPTC) | All image formats + PDF + DOCX | No |
| **Invisible watermark removal** (SynthID) | Images | Yes (NVIDIA CUDA) |
| **Document cleaning** (PDF/DOCX metadata) | PDF, DOCX | No |

## Claude blogs

Word and PDF properties are cleared, and pictures inside the file are cleaned, including GIF, TIFF, and SVG. The article is not rewritten. Claude’s writing mark stays in the words. There is no Claude logo to erase. SynthID removal is only for Gemini or Veo pictures, and it needs an NVIDIA GPU.

## Setup (5 minutes)

### Step 1: Start the Server

1. Open the `server/` folder
2. Double-click **`start_server.bat`** (Windows) or run `bash start_server.sh` (Mac/Linux)
3. First run will install dependencies automatically (~2 minutes)
4. Keep the terminal window open — you'll see:
   ```
   Magic Vand - AI — Watermark Removal Server
   Server: http://localhost:5000
   Ready!
   ```

### Step 2: Install the Extension

1. Open Chrome and go to `chrome://extensions`
2. Enable **Developer mode** (toggle in top-right corner)
3. Click **"Load unpacked"**
4. Select the `clawd-extension/` folder
5. The Magic Vand - AI icon appears in your toolbar

### Step 3: Use it

- **Automatic**: Download any image from Claude/Gemini/ChatGPT — it gets cleaned automatically
- **Manual**: Right-click any image on any page → **"🧹 Remove AI Watermark"**
- **On-page**: Hover over images on AI platforms → click the 🧹 button that appears

## Sharing with Others

To share this extension:

1. Zip the **entire `Extension/`** folder (includes both `clawd-extension/` and `server/`)
2. Send the zip to the recipient
3. They follow the same Setup steps above

No Chrome Web Store publishing needed. No API keys. Everything runs locally.

## Extension Popup

Click the Magic Vand - AI icon in Chrome toolbar to:

- **Toggle auto-processing** on/off
- **Switch removal mode** (Standard / Visible Only / Metadata / Full Clean)
- **View server status** (green = connected, red = start the server)
- **See processing history** (last 10 files cleaned)

## Modes

| Mode | What it removes | Speed |
|---|---|---|
| **Standard** (default) | Visible marks + AI metadata | Fast |
| **Visible Only** | Just visible marks (sparkles, labels) | Fast |
| **Metadata** | Just AI metadata (EXIF, C2PA, XMP) | Instant |
| **Full Clean** | Visible + metadata + invisible pixel watermarks | Slow (needs GPU) |

## Troubleshooting

| Issue | Fix |
|---|---|
| Popup shows "Offline" | Start the server (double-click `start_server.bat`) |
| "Python not found" error | Install Python 3.11+ from python.org, ensure it's in PATH |
| Visible marks not removed | Run `pip install "remove-ai-watermarks[visible]"` in the server venv |
| Extension not working | Check `chrome://extensions` for errors, reload the extension |

## Project Structure

```
Extension/
├── clawd-extension/         # Chrome extension (load this in Chrome)
│   ├── manifest.json        # Extension config
│   ├── background.js        # Download interception & processing
│   ├── content.js           # On-page watermark removal buttons
│   ├── popup.html/css/js    # Extension popup UI
│   └── icons/               # Extension icons
├── server/                  # Local Python backend
│   ├── app.py               # Flask server (watermark removal API)
│   ├── requirements.txt     # Python dependencies
│   ├── start_server.bat     # Windows launcher
│   └── start_server.sh      # Mac/Linux launcher
└── remove-ai-watermarks-main/  # Base watermark removal library
```

## License

Extension wrapper: MIT. Watermark removal engine: Apache 2.0 (wiltodelta).
