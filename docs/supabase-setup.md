# Supabase Setup Guide for MONDAY (PC + Android Sync)

## 1. Create the Supabase Project
1. Go to `https://supabase.com/dashboard` and click **New project**.
2. Choose an organization, enter project name **MONDAY**, set a strong database password, pick the closest region, and click **Create new project**.

## 2. Run the Sync Schema & RLS Migration
1. In the left sidebar, click **SQL Editor** → **New query**.
2. Open [20261225000001_monday_sync_schema.sql](file:///C:/Users/Asus/.gemini/antigravity/scratch/monday/supabase/migrations/20261225000001_monday_sync_schema.sql), paste its full contents into the SQL Editor, and click **Run**.
3. Confirm **Database → Replication** (`supabase_realtime`) shows `notes`, `tasks`, `reminders`, `calendar_events`, `expenses`, `history_sessions`, `history_messages`, `memories`, `devices`, and `commands`.

## 3. Enable Google Sign-In
1. In the left sidebar, go to **Authentication → Providers → Google** and toggle **Enable Sign in with Google** on.
2. Paste your Google Cloud **Web Client ID** and **Web Client Secret**, and click **Save**.
3. In Google Cloud Console (`APIs & Services → Credentials`), create:
   - An **Android** OAuth client with package `ai.monday.assistant` and SHA-1 `A2:9A:24:FD:A0:C0:C9:3E:CE:A1:AB:B6:3A:CD:0D:C8:DB:A5:49:85`.
   - A **Web** OAuth client (used as `google_web_client_id` in Android `Settings > Developer`).

## 4. Deploy `connector-proxy` Edge Function (Optional for Managed Apps)
1. Install the Supabase CLI (`npm i -g supabase`) and log in (`supabase login`).
2. Link your project (`supabase link --project-ref <your-project-ref>`).
3. Set your Composio key as a server-only secret:
   ```bash
   supabase secrets set COMPOSIO_API_KEY=your_composio_key
   ```
4. Deploy the function:
   ```bash
   supabase functions deploy connector-proxy
   ```

## 5. Enter Keys in the MONDAY Android App (No Rebuild Needed)
1. In Supabase Dashboard, go to **Project Settings → API** and copy:
   - **Project URL** (e.g. `https://xyz.supabase.co`)
   - **anon public** key
2. On your phone, open **MONDAY → Settings → Developer**, paste **Supabase URL**, **Supabase Anon Key**, and **Google Web Client ID**, tap **Save Encrypted**, and tap **Test Supabase** / **Test Google Sign-In**.
