# DemonCam Portrait

A virtual camera for Windows that **only offers portrait sizes** (720×1280 or 1080×1920).
WhatsApp, Telegram and Signal desktop see a camera called **"DemonCam Portrait"**, and
the person on the phone gets a tall, full-screen picture.

It takes its picture from:
- any webcam,
- **OBS Virtual Camera** (keep your OBS scenes and effects, and this app makes them portrait),
- or an area of your screen you drag a box around.

## Build the .exe (free, using GitHub)
1. Make a new GitHub repository and upload everything in this folder, **including the hidden `.github` folder**.
2. Open the **Actions** tab. The "Build DemonCam Portrait" job starts by itself (or press *Run workflow*).
3. When it turns green (about 5 minutes), open the run and download **DemonCamPortrait** under *Artifacts*.

## Install and use
1. Unzip it to a folder you'll keep, e.g. `C:\DemonCamPortrait`. Don't move it afterwards.
2. Double-click **Install.bat** and say Yes to the admin prompt.
3. Open **DemonCamPortrait.exe**, choose a source, and press **Start camera**.
4. **Fully close and reopen** WhatsApp / Telegram / Signal, then pick **DemonCam Portrait** as the camera.

Controls:
- **Fill (crop)** fills the whole phone screen. Use Zoom and Move to frame it.
- **Fit (blurred sides)** shows the full picture with a blurred background above and below.
- **Rotate** is for a webcam or video that is turned on its side.

To remove the camera, run **Uninstall.bat**.

## Notes
- If you feed it from OBS, OBS can stay at a normal 1920×1080 canvas. This app does the portrait part.
- Only one copy can run at a time.
- If a calling app still crops to landscape after a full restart, that app is forcing 16:9 by itself
  and nothing on the laptop can override it. Test each app.
- Built on [softcam](https://github.com/tshino/softcam) (MIT license, see softcam-LICENSE.txt).
