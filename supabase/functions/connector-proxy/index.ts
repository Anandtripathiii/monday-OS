// Supabase Edge Function: connector-proxy
// Holds COMPOSIO_API_KEY as a server secret so no API key is ever shipped in the Android APK.

import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const ALLOWED_ACTIONS = new Set([
  "GMAIL_FETCH_EMAILS",
  "GMAIL_SEND_EMAIL",
  "GOOGLECALENDAR_LIST_EVENTS",
  "GOOGLECALENDAR_CREATE_EVENT",
  "SLACK_LIST_CHANNELS",
  "SLACK_SEND_MESSAGE",
  "NOTION_SEARCH",
  "LINEAR_LIST_ISSUES",
  "SPOTIFY_PLAYER_CONTROL",
]);

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") {
    return new Response(JSON.stringify({ error: "Method not allowed" }), { status: 405 });
  }

  const authHeader = req.headers.get("Authorization") ?? "";
  const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
  const supabaseAnon = Deno.env.get("SUPABASE_ANON_KEY") ?? "";
  const composioKey = Deno.env.get("COMPOSIO_API_KEY") ?? "";

  if (!supabaseUrl || !supabaseAnon) {
    return new Response(JSON.stringify({ error: "Supabase env not configured" }), { status: 500 });
  }

  const client = createClient(supabaseUrl, supabaseAnon, {
    global: { headers: { Authorization: authHeader } },
  });

  const { data: userData, error: authErr } = await client.auth.getUser();
  if (authErr || !userData?.user) {
    return new Response(JSON.stringify({ error: "Unauthorized" }), { status: 401 });
  }

  const body = await req.json().catch(() => ({}));
  const action = String(body?.action || "").trim();
  const params = body?.params ?? {};

  if (!ALLOWED_ACTIONS.has(action)) {
    return new Response(JSON.stringify({ error: `Action '${action}' is not allowlisted` }), { status: 403 });
  }
  if (!composioKey) {
    return new Response(JSON.stringify({ error: "COMPOSIO_API_KEY secret not set on server" }), { status: 500 });
  }

  const upstream = await fetch(`https://backend.composio.dev/api/v2/actions/${encodeURIComponent(action)}/execute`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-api-key": composioKey,
    },
    body: JSON.stringify({
      entityId: userData.user.id,
      input: params,
    }),
  });

  const text = await upstream.text();
  return new Response(text, {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
});
