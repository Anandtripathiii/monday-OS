# MONDAY Android Platform Research

**Checked:** 2026-12-25 against current official Android Developer documentation (`developer.android.com`).

## 1. Display Cutout & Floating Windows
- `WindowManager.LayoutParams.layoutInDisplayCutoutMode`:
  - Floating windows (overlays) **must** use `LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS`. Android docs explicitly note `LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES` is **not** for floating windows.
  - On Android 15+ (API 35+), non-floating Activities targeting SDK 35+ enforce edge-to-edge and interpret `DEFAULT`/`SHORT_EDGES`/`NEVER` as `ALWAYS`.
- Read actual cutout bounds via `View.rootWindowInsets.displayCutout` (`boundingRects`, `boundingRectTop`, `safeInsetTop`) and recompute on rotation, fold/unfold, and `DisplayListener` changes.

## 2. Overlays & Android 12+ Untrusted Touches (API 31+)
- `TYPE_APPLICATION_OVERLAY` (requires `SYSTEM_ALERT_WINDOW`) is classified as an **untrusted window**:
  - When `FLAG_NOT_TOUCHABLE` is used so touches pass through, Android 12+ blocks touches if the overlay window's `alpha` exceeds `InputManager.getMaximumObscuringOpacityForTouch()` (`0.8f` by default).
  - Always keep touchable bounds restricted to the island/bubble's own rect, and set `alpha <= 0.8f` when non-touchable/pass-through on API 31+.
- `TYPE_ACCESSIBILITY_OVERLAY` (from `AccessibilityService`) is a **trusted window** and is exempt from the `0.8f` untrusted-touch restriction.
- Implementation: support both `TYPE_ACCESSIBILITY_OVERLAY` (preferred when AccessibilityService is enabled) and `TYPE_APPLICATION_OVERLAY` (fallback when `Settings.canDrawOverlays` is granted).

## 3. Android 14/15/16 Foreground Services & Live Updates
- Foreground services with microphone require `android:foregroundServiceType="microphone"` and `FOREGROUND_SERVICE_MICROPHONE`, and must be started while the app is in an eligible foreground state.
- Overlay service uses `FOREGROUND_SERVICE_SPECIAL_USE` (`android:foregroundServiceType="specialUse"`).
- **Android 16 (API 36) Live Updates (`Notification.ProgressStyle`):**
  - Requires `<uses-permission android:name="android.permission.POST_PROMOTED_NOTIFICATIONS" />`, `EXTRA_REQUEST_PROMOTED_ONGOING`, and `FLAG_ONGOING_EVENT`.
  - Allowed styles: `Standard`, `BigTextStyle`, `CallStyle`, `ProgressStyle`, `MetricStyle`. Must **not** use `RemoteViews`, `setGroupSummary`, or `setColorized(true)`.
  - Per official docs, Live Updates are strictly for ongoing user-started journeys (e.g., timer, active PC Codex/Claude task), **not** quick-access shortcuts. Check `NotificationManager.canPostPromotedNotifications()` and `Notification.hasPromotableCharacteristics()`, falling back to standard ongoing notifications on older Android versions.

## 4. Sign in with Google (Credential Manager)
- Use `androidx.credentials:credentials`, `androidx.credentials:credentials-play-services-auth`, and `com.google.android.libraries.identity.googleid:googleid` (`GetGoogleIdOption`).
- Silent returning-user flow: `setFilterByAuthorizedAccounts(true)`; interactive fallback on `NoCredentialException`: `setFilterByAuthorizedAccounts(false)` with `setServerClientId(WEB_CLIENT_ID)` and a cryptographic `nonce`.

## 5. Target SDKs
- `minSdk = 28` (Android 9, where `DisplayCutout` APIs were introduced).
- `compileSdk = 36`, `targetSdk = 36` (Android 16).
