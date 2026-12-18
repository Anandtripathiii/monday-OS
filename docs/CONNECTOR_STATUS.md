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
