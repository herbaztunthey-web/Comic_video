# PiscartSynergy AI Comic Studio
**Version 1.0 — local Python motion-comic editor for Windows**

A self-contained studio for assembling original cinematic motion comics from scene artwork, timed captions, imported character dialogue, music and sound effects. The editor runs in Edge or Chrome on your own computer using Python and FFmpeg. No Flask installation, account, cloud service, paid API key or watermark is required by the editor itself.

The **AI-assisted** features build storyboard prompts and import ChatGPT-generated scene plans. You create or obtain the artwork and audio separately. This is a motion-comic editor, not a local image generator, voice cloning tool, music generator, lip-sync engine or full 3D animation system.

## 1. Quick start on Windows

1. Install Python 3.12 or 3.13 (64-bit recommended) from https://www.python.org/downloads/windows/. During installation enable **Add python.exe to PATH** and install the Python launcher if offered.
2. Install VS Code from https://code.visualstudio.com/download. In Extensions (Ctrl+Shift+X), install Microsoft's **Python** extension; the included debug configuration also uses the Python Debugger extension.
3. Right-click the downloaded ZIP in File Explorer, select **Extract All**, and choose a folder such as `C:\Projects`. Open the extracted `PiscartSynergy_AI_Comic_Studio` folder (the folder containing `app.py`).
4. Double-click `start_studio.bat`. On first launch it creates a private virtual environment and installs Pillow and imageio-ffmpeg. Internet access is required for the dependency installation. The browser should open automatically.
5. If the browser does not open, enter **http://127.0.0.1:8765** in Edge or Chrome.
6. The example **The Forbidden Forest** opens with seven scenes, timed captions and premixed audio. Select **Render 12s preview**, then play or download the preview. Choose **Export MP4** to produce the complete 180-second episode.

Keep the console open while using the studio. Press Ctrl+C in that console to stop the local server.

## 2. Manual setup in VS Code (recommended for learning)

With the extracted folder open in VS Code, choose **Terminal > New Terminal**. In the PowerShell terminal, run each line individually:

```powershell
py --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --open
```

If you installed Python 3.13, use `py -3.13 -m venv .venv` instead. If the launcher is unavailable but `python --version` works, use `python -m venv .venv`.

These explicit interpreter commands avoid needing to change PowerShell's execution policy. To select the environment in VS Code, press Ctrl+Shift+P, choose **Python: Select Interpreter**, and select the `.venv\Scripts\python.exe` interpreter. After installation you can launch again with only:

```powershell
.\.venv\Scripts\python.exe app.py --open
```

Alternatively, select **Run and Debug > Launch Comic Studio** and press F5. If prompted, install the Python Debugger extension.

## 3. What is in the package?

| File or directory | Purpose |
|---|---|
| `app.py` | Python localhost web server, media uploads, projects, export jobs and download routes |
| `engine.py` | Timeline validation, caption artwork, camera animation, FFmpeg rendering and audio mixing |
| `static/index.html` | Studio layout |
| `static/studio.css` | Responsive dark-themed editor styling |
| `static/studio.js` | Scene editor, playback preview, timeline, prompt generation and job controls |
| `demo/` | Editable seven-scene project from your earlier *The Secret of the Last Light* Episode 4, including six scene images and seven premixed audio excerpts |
| `requirements.txt` | Python dependency list |
| `start_studio.bat` | Windows first-run installer and launcher |
| `.vscode/` | VS Code settings and debug configuration |
| `tests/` | Automated validation tests |
| `data/` | Created on first launch: imported media, saved project JSON, video exports and temporary render work |

The demo audio excerpts already contain dialogue, music and effects from the earlier episode. They are there to demonstrate the workflow, not to serve as separate clean voice tracks. For your own episodes, import clean voice audio and a separate soundtrack.

## 4. Create a new three-minute cinematic episode

### A. Plan the story

1. Click **New**. Enter the series name, episode title and number.
2. Type the story premise and character reference notes. Include stable design descriptions, wardrobe, hair, colors, species, and personality.
3. Click **Build AI storyboard prompt**, then copy the generated prompt.
4. Paste it into ChatGPT and ask for the JSON response. The prompt specifies a 180-second scene plan.
5. Back in the studio, click **Import AI scene JSON**, paste the returned JSON (without explanatory prose), and choose **Import scenes**. This replaces the current scene timeline, so save an existing project before importing.
6. The scene tiles now contain scene names, durations, camera motions, image prompts and timed dialogue cues.

### B. Create the visual assets

Select a scene, expand **Image generation prompt**, and click **Copy image prompt**. Use it with your preferred image-generation feature alongside your original character reference images. Download each image and click **Upload** under **Scene artwork**. PNG, JPEG and WebP are supported. Use portrait 9:16 artwork for best results.

Select a camera move: Push in, Pull out, Pan left, Pan right, Pan up, or Still. **Fill frame / crop** fills the portrait frame, while **Keep full image** avoids cropping and uses a still frame. Toggle **Fade at scene edges** to soften cuts. You can add title and end cards; a card with no image is a full-duration text card, while a card over an image lasts for the first six seconds.

### C. Add voiceovers, captions and sound

Each scene supports one imported **Voiceover / dialogue** track and one imported **Sound effect** track. For multi-character conversations, prepare a single audio track per scene containing the complete performance and pauses. You may record your own narration or import separately produced speech. Import only audio that you own or are authorized to use.

The **Dialogue & captions** fields are independent of audio. Use **+ Cue** and fill in the speaker, start, end and caption text. Cue times are relative to that scene, not the whole episode. For example, if a scene is 30 seconds, a cue numbered 8 to 13 appears five seconds within that scene. Avoid overlapping cues. Caption timing must be reviewed against the imported speech. Captions are burned into the exported video.

Upload an optional soundtrack in the left panel. Use the **Music level** slider to reduce music under dialogue. Loop imported music if it is shorter than the episode. **Lower music under voice tracks** reduces music during voice-containing scene intervals; it is not speech-recognition-based ducking. Audio offsets control when scene voice or effects begin, and gain controls set their levels.

### D. Check the timing

- The final timeline must equal **180 seconds / 03:00**.
- Use the scene duration field, **+ Scene**, **Duplicate**, **Move** and **Delete** to build the timeline.
- **Fit to 3 min** proportionally adjusts scene and caption durations, as well as offsets. It does NOT stretch imported speech or audio, so check every cue and clip afterward.
- Click a scene tile and use the scrubber or Play for a quick approximate scene preview. The browser preview does not reproduce every rendering and soundtrack detail.
- **Render 12s preview** creates a real 480p MP4 of the first twelve seconds of the episode. Use this to confirm rendering works before the full export.
- Click **Save project** before exporting.

### E. Export

1. Select **720p HD** for normal production (recommended for a Windows PC with 8 GB RAM). Choose **480p draft** for faster tests or **1080p Full HD** if your PC can handle it.
2. Click **Export MP4**. Wait until the progress bar reports ready. Keep the app running.
3. Play the exported file, then click **Download MP4**.
4. The export also remains under `data\outputs\`. The download button uses a filename derived from your episode title; files in the internal output folder use unique IDs.

Final output: portrait 9:16, H.264 video at 24 fps, AAC stereo audio, MP4. The full timeline must be 180 seconds. Rendering time varies with PC performance, image complexity and resolution; 1080p is more demanding.

## 5. Save and reuse a project

- **Save project** saves the editable project metadata locally; imported images and audio remain in `data\media`.
- **Saved projects** reopens a previously saved project.
- **Save JSON** downloads the editable settings as JSON, not the underlying media files.
- **Open JSON** imports that JSON. Its referenced assets must still exist in the same studio installation.
- For a complete backup or transfer, copy the whole project folder (including `data\projects`, `data\media` and the `demo` folder). The virtual environment can be recreated on another PC.
- The app does not upload art, audio or projects to a cloud service.

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| Python not recognized | Reopen VS Code after installation. Try `py --version` or `python --version`. |
| Dependencies missing | Run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` again. |
| FFmpeg missing | imageio-ffmpeg normally supplies the executable. Reinstall dependencies if needed. If you have a separate FFmpeg installation, set `$env:COMIC_FFMPEG = "C:\ffmpeg\bin\ffmpeg.exe"` before running the app. Use a build with H.264/libx264, AAC, zoompan and overlay support. |
| Port already in use | Run `.\.venv\Scripts\python.exe app.py --port 8766 --open` and open localhost on port 8766. |
| Export refuses to start | Check 03:00 duration, missing scene images/card text, and cue times. |
| Export failed | Read the error in the job bar and the relevant `data\work\<job-id>\render.log`. Check disk space, media format and FFmpeg. |
| Slow rendering | Use 480p for testing, 720p for final work, and close unnecessary programs. Leave a few GB of disk space for temporary files and output. |
| Captions not matching dialogue | Adjust cue start and end manually, or replace the voice track with one aligned to the planned timing. |
| No sound | Confirm an audio file is imported, its volume is not zero, and its offset is within the scene. The studio never creates speech just from caption text. |

## 7. Validation and limitations

Tested in the development environment: eight automated unit tests, local HTTP API upload/save/load/preview with soundtrack mix and byte-range serving, JavaScript syntax validation, and a full 720×1280 demo render with exactly 180.000 seconds of video and audio. The 12-second preview was also verified. Windows-specific execution and an interactive browser end-to-end test remain to be confirmed on your own PC. The browser preview is approximate; review the rendered MP4 before publishing.

Run the unit tests yourself:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

This application is for local single-user operation. Do not expose the development server to the internet. Python packages and FFmpeg have their own licensing terms. Assets generated elsewhere may have their own usage terms.

