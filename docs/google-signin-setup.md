# Google Sign-In Setup for MONDAY (Desktop OAuth 2.0 + PKCE)

This setup configures the primary MONDAY desktop account sign-in (`openid`, `email`, `profile`).
Workspace connectors (Gmail, Google Calendar, Google Drive, Google Docs, Google Tasks) remain separate
and ask for their own permissions incrementally only when you connect each app.

## 1. Create a Google Cloud Project

1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (for example, `MONDAY Desktop`) and select it.

## 2. Configure the OAuth Consent Screen

1. Go to **APIs & Services > OAuth consent screen**.
2. Choose **User type: External** and click **Create**.
3. Set App name to **MONDAY**.
4. Enter your own Google email address for **User support email** and **Developer contact information**.
5. Under **Scopes**, add only these basic sign-in scopes:
   - `openid`
   - `email`
   - `profile`
   *(Do not add Gmail, Calendar, or Drive scopes here; connectors request those later.)*
6. Under **Audience / Publishing status**, keep the app in **Testing**.
7. Under **Test users**, add your own Google account email (and any other test accounts that will sign in).

## 3. Create a Desktop App OAuth Client

1. Go to **APIs & Services > Credentials > Create credentials > OAuth client ID**.
2. Set **Application type** to **Desktop app** (required for loopback `http://127.0.0.1:<port>/callback` + PKCE).
3. Click **Create**, then copy the **Client ID** and **Client Secret**.
4. Open MONDAY **Settings > Advanced > Connectors > Google sign-in**, paste the **Client ID** and **Client Secret**, save, and click **Test**.
   - The Client ID is stored locally in `connectors/connectors.config.json` (git-ignored).
   - The Client Secret is stored in **Windows Credential Manager** under `MONDAY/google_signin/client_secret`.

## 4. About Testing Mode & Publishing Later

- **Unverified app warning:** While your Google Cloud app is in **Testing** mode, Google shows a *"Google hasn't verified this app"* screen during sign-in. Click **Continue** when signing in with a listed test user. Only accounts explicitly added under **Test users** can sign in while in Testing mode.
- **Refresh token expiry (sensitive scopes):** In Testing mode, Google expires refresh tokens after 7 days for apps requesting sensitive or restricted scopes. Plain account sign-in (`openid email profile`) does not store or rely on refresh tokens at all.
- **Publishing later (not required now):** To make sign-in available to any Google user without the Testing warning, switch the consent screen from **Testing** to **In production** and submit Google's OAuth app verification (privacy policy URL, homepage ownership verification, and brand verification).
