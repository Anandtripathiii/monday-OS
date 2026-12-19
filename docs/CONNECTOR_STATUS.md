# MONDAY connector status

The current code contains the Google Calendar desktop authorization path and a connector catalog. The desktop callback and catalog status were verified with a mocked exchange. The rest of the connector registrations and live provider tests remain pending.

| Provider | Setup needed before a live test |
| --- | --- |
| Google Calendar | Enable Calendar API in a Google Cloud project, configure the consent screen, add the test account, and create a Desktop app OAuth client. The existing path requests calendar.events and userinfo.email. [Google desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app) |
| Gmail, Drive, Docs, Tasks | Enable each API and register its requested scopes independently when its adapter exists. Gmail read and compose access can require restricted-scope review. [Gmail scope classifications](https://developers.google.com/workspace/gmail/api/auth/scopes) |
| Outlook | Register an Entra desktop/public client and configure its redirect and delegated Graph permissions for the implemented actions. [Microsoft application types](https://learn.microsoft.com/entra/identity-platform/v2-app-types) |
| Slack | Register a Slack app with its callback and workspace installation settings. Start with a test workspace. Use the applicable channel access scopes and chat:write for posting. [Slack OAuth and distribution](https://docs.slack.dev/authentication/installing-with-oauth/) |
| Spotify | Register an app with its exact redirect URL and authorize a test account. Request playback or library permissions only for supported actions. [Spotify desktop PKCE](https://developer.spotify.com/personal/documentation/web-api/concepts/authorization-code-pkce-flow) |
| Notion | Choose between the Notion MCP and public integration surfaces for the implemented adapter. Authorize only the required pages in a test workspace. [Notion authorization](https://developers.notion.com/guides/authorization/overview) |
| Linear | Register a Linear OAuth app with its callback. Start with a test workspace and choose read/write scopes by action. [Linear OAuth and PKCE](https://linear.app/developers/oauth-2-0-authentication) |
| Jira | Register an Atlassian 3LO integration and add the callback and operation-specific scopes. Test on a development site. [Jira 3LO](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/) |
| X | Register a project app, enable user authentication with the callback, and select scopes and API access for the chosen endpoints. [X PKCE](https://docs.x.com/fundamentals/authentication/oauth-2-0/authorization-code) |
| Canvas | Ask the school's Canvas administrator for a developer key scoped to the required course and assignment routes. [Canvas developer keys](https://www.sso.canvaslms.com/doc/api/file.developer_keys.html) |

Obsidian vault tools, CLI integrations, MCP and custom API execution still require implementation. Manus, Cue, Grok Bot, Circleback and Ara require provider-by-provider API confirmation and adapters. A provider registration by itself will not enable any pending adapter.

## Calendar desktop-test setup

1. In Google Cloud, select a test project and enable Google Calendar API.
2. Configure the OAuth consent screen. Enter the MONDAY app name, support email and developer contact. If using an external Testing audience, add only the test Google account as a test user.
3. Under OAuth clients, create a Desktop app client named MONDAY Test. Configure the PUBLIC client ID in the environment of the backend before startup as MONDAY_GOOGLE_DESKTOP_CLIENT_ID. The existing callback is http://127.0.0.1:<random-port>/callback. The current code requests https://www.googleapis.com/auth/calendar.events and https://www.googleapis.com/auth/userinfo.email. The integration still needs encrypted token migration before a real account is used in this branch. [Google desktop setup](https://developers.google.com/identity/protocols/oauth2/native-app) · [Calendar scope definitions](https://developers.google.com/workspace/calendar/api/auth)

## Permission candidates for pending integrations

- Gmail: gmail.readonly for reading and search, gmail.compose for draft management and sending, and gmail.send for send-only access. Request the narrowest combination the finished adapter needs. Restricted Gmail access can require verification. [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)
- Microsoft Entra: create MONDAY Test with the account type covering the intended mailbox. Under Authentication register a desktop redirect that matches the adapter and under API permissions select delegated Graph scopes. Candidate scopes are User.Read, Mail.Read or Mail.ReadWrite, Mail.Send, Calendars.ReadWrite and Contacts.Read. Tenant policy can require admin approval. [Graph permissions](https://learn.microsoft.com/en-us/graph/permissions-reference)
- Slack: create MONDAY Test in a test workspace, enter the exact redirect under OAuth & Permissions, and use channels:read and channels:history for selected public channels and chat:write for posting where installed. Request private channel scopes only if the adapter actually offers private channel access. [Slack scopes](https://docs.slack.dev/reference/scopes/)
- Spotify: in the app dashboard enter the test app name, description, and exact registered loopback redirect. Playback needs playback-state and playback-control permissions, and library or playlist permissions are separate. Candidate scopes include user-read-playback-state, user-modify-playback-state, user-library-read, user-library-modify and playlist-read-private. [Spotify scopes](https://developer.spotify.com/personal/documentation/web-api/concepts/scopes)
- Notion: create a test connection or use the official MCP adapter once implemented. For a published integration enter its exact OAuth callback, enable only read/insert/update content as appropriate and authorize test pages. [Notion authorization](https://developers.notion.com/guides/authorization/overview)
- Linear: create the OAuth app in a test workspace, enter the exact callback, and choose read plus issues:create for create-only issue access or write for updates where needed. [Linear OAuth scopes](https://linear.app/developers/oauth-2-0-authentication)
- Jira: create the 3LO app, enable the Jira API, set its exact callback, and use read:jira-work and write:jira-work only for the implemented operations. Add offline_access only when refresh is implemented. [Jira 3LO](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/)
- X: set the app name, applicable app type and exact callback in the X Developer Console. For the relevant endpoints, candidate scopes include tweet.read, users.read, tweet.write and like.write. Add offline.access only for refresh. [X scopes](https://docs.x.com/fundamentals/authentication/oauth-2-0/authorization-code)
- Gemini: create a test authorization key in Google AI Studio only after deciding whether the app should send prompt content and any history to Google. The proposed Credential Manager integration was blocked by automatic review. [Gemini key setup](https://aistudio.google.com/docs/api-key)

## Managed service review

The documented Composio flow is per-user authorization. MONDAY would need to create a stable local user ID, open a Connect Link in the system browser, and check the returned account state. Composio stores and refreshes the linked provider credentials against that user ID. The UI must disclose that custody, and MONDAY must keep the explicit confirmation boundary around any write. No live accounts were provisioned. [Authentication](https://docs.composio.dev/docs/authentication)

The published Hobby plan is free with 100,000 monthly tool calls, including up to 20,000 on managed apps. Pro is listed at $29 per month, and provider quotas apply independently. Published organization API limits are 2,000 requests per minute on Hobby and 10,000 on Pro. Actual toolkit coverage, consent branding and per-provider permissions require verification for the chosen auth config. [Platform pricing](https://composio.dev/pricing/platform) · [Rate limits](https://docs.composio.dev/reference/rate-limits)
