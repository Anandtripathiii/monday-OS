# MONDAY Android — How to Install and Test

## 1. Download & Install Signed Release APK
1. Sign into GitHub and open the green CI run: `https://github.com/Anandtripathiii/monday-OS/actions/runs/51778819074` (or the latest **Build MONDAY Android APK** run).
2. Scroll to **Artifacts** at the bottom and download **`MONDAY-android-apk`**.
3. Unzip it on your phone (or PC → USB) and tap `app-release.apk` (allow **Install unknown apps** once if Android prompts).

## 2. Google Cloud Android OAuth Client (for Google Sign-In)
- **Package name:** `ai.monday.assistant`
- **Release Signing SHA-1:** `A2:9A:24:FD:A0:C0:C9:3E:CE:A1:AB:B6:3A:CD:0D:C8:DB:A5:49:85`
- **Release Signing SHA-256:** `24:CA:7B:66:92:A9:7E:03:FD:B4:57:DD:9C:5D:CB:72:B8:E9:EE:BA:72:E1:97:3C:12:F5:FE:D9:E3:F6:1C:A5`

## 3. First-Run Tests on Your Phone
1. **Pages & Local Storage:** Open **Dashboard**, **Tasks**, **Calendar**, **Notes and Files**, **Expenses**, and **History**; add a note/task and confirm it persists across app restart.
2. **Dictation Cleanup:** Open **Dictation**, edit the sample text (e.g. `umm Tuesday, sorry, Friday send my link pls`), and verify `Final` outputs `Friday send my link pls.`.
3. **Permissions & Overlays:** Open **Settings**:
   - Tap **Grant Mic & Notification Permissions** and test **Agent**.
   - Tap **Open Overlay Permission** → allow MONDAY → go to **Agent** → tap **Enable Camera Dynamic Island & Bubble**. Confirm the black cutout pill sits at the top cutout and the `M` bubble snaps to screen edges.
   - *(Optional)* Enable **MONDAY Keyboard** under **Enable MONDAY Keyboard** and **MONDAY Assistant Service** under **Open Accessibility Settings**.
