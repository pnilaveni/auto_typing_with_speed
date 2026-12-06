# Recording a demo GIF or video

A short demo (15–30 seconds) at the top of the README helps people understand the tool quickly.

## Suggested script

1. Show AutoType Express with a short sample text (two or three lines, including an accented word
   and an emoji).
2. Choose the **Natural** preset and a 3-second start delay.
3. Click **Start typing**, then click into Notepad during the countdown.
4. Let a line or two appear, press the pause hotkey (`Ctrl+Alt+F11`; `Ctrl+Shift+F11` on Linux), then resume.
5. Let it finish and show the **Completed** status.

Use a clean desktop, hide personal information (browser tabs, notifications, file names) and turn
on Windows' *Do not disturb*.

## Recording a GIF with ScreenToGif (free, open source)

1. Install with `winget install NickeManarin.ScreenToGif`.
2. Open **Recorder**, frame AutoType Express and Notepad side by side (about 1280×720), 15 fps.
3. Record, then in the editor remove dead frames and use *Reduce frame count* if needed.
4. Save as GIF (keep it under ~8 MB so GitHub renders it quickly) to `docs/images/demo.gif`.
5. Add it to the README under the title:

   ```markdown
   <p align="center"><img src="docs/images/demo.gif" width="80%" alt="AutoType Express typing into Notepad"></p>
   ```

## Recording a video

- **Xbox Game Bar**: press `Win+Alt+R` to start and stop recording the active window. Videos are
  saved to `Videos\Captures`.
- **Snipping Tool** (Windows 11): choose the video mode and select a region.

Upload MP4 videos by dragging them into a GitHub issue, pull request or release description;
GitHub hosts them and gives you a link you can paste into the README.

## Static screenshots

`python scripts/screenshots.py` regenerates the screenshots in `docs/images/` from the real UI
without sending any keystrokes.
