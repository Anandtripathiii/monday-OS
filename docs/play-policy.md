# Google Play Policy & Sensitive Permissions Notes

**Date:** 2026-12-25

## 1. Personal Sideload vs Play Store Release
- For **personal use**, installing the signed APK directly avoids Play Store review gates while keeping all Android permission prompts explicit and user-consented.
- For any **Google Play Store** distribution, the following rules apply:

## 2. AccessibilityService API (`service-access`)
- Play policy strictly restricts `AccessibilityService` to accessibility needs unless an explicit core-functionality declaration is approved.
- **Required for Play:**
  - Prominent in-app disclosure *before* opening Android Accessibility settings explaining what data is read (focused field package/text for dictation insertion/context, never password fields) and that nothing is sold or shared.
  - Play Console Accessibility API Declaration Form + short video demonstrating user-triggered insertion/assistive use.
  - Never use `AccessibilityService` to bypass user consent, auto-click purchases, or silently change system settings without user confirmation.

## 3. Display Over Other Apps (`SYSTEM_ALERT_WINDOW`)
- Allowed for floating quick-access bubbles and interactive assistant overlays, with prominent disclosure and a clear toggle to hide/disable.
- Must respect Android 12+ untrusted touch rules (`alpha <= 0.8f` when pass-through) and hide on lock screen / secure flags (`FLAG_SECURE`).

## 4. Notification Listener, Foreground Mic & Exact Alarms
- `BIND_NOTIFICATION_LISTENER_SERVICE`: explain locally grouped notifications & voice reply; never upload raw notifications in plaintext.
- `FOREGROUND_SERVICE_MICROPHONE`: only for opt-in wake-word standby, always with an ongoing notification.
- `SCHEDULE_EXACT_ALARM`: used strictly for user-created reminders/alarms.
