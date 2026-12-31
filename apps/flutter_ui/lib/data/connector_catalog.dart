import '../models/monday_models.dart';

/// Complete 21-app catalog matching `docs/CONNECTOR_STATUS.md` truthfully.
const List<ConnectorInfo> mondayConnectorCatalog = [
  ConnectorInfo(
    id: 'google_calendar',
    name: 'Google Calendar',
    category: 'Google',
    description: 'Two-way sync events, agenda views, and reminders.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Enable Calendar API in Google Cloud, add your Android/Web OAuth client ID in Settings > Developer, and sign in. Requested scopes: calendar.events, userinfo.email.',
  ),
  ConnectorInfo(
    id: 'gmail',
    name: 'Gmail',
    category: 'Google',
    description: 'Read, search, draft, and send emails with confirmation.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Enable Gmail API in Google Cloud with gmail.readonly, gmail.compose, or gmail.send. Requires Supabase connector-proxy Edge Function for mobile OAuth.',
  ),
  ConnectorInfo(
    id: 'google_drive',
    name: 'Google Drive',
    category: 'Google',
    description: 'Search, open, and create scoped files (`drive.file`).',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Enable Drive API in Google Cloud and attach connector-proxy in Supabase.',
  ),
  ConnectorInfo(
    id: 'google_docs',
    name: 'Google Docs',
    category: 'Google',
    description: 'Read, create, and edit documents from voice commands.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Enable Docs API in Google Cloud using incremental consent via connector-proxy.',
  ),
  ConnectorInfo(
    id: 'google_tasks',
    name: 'Google Tasks',
    category: 'Google',
    description: 'Sync phone tasks with Google Tasks lists.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Enable Tasks API in Google Cloud and deploy supabase/functions/connector-proxy.',
  ),
  ConnectorInfo(
    id: 'outlook',
    name: 'Outlook / Microsoft 365',
    category: 'Google',
    description: 'Microsoft Graph mail, calendar, and contacts.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Register an Entra public client with User.Read, Mail.Read, Mail.Send, and Calendars.ReadWrite.',
  ),
  ConnectorInfo(
    id: 'slack',
    name: 'Slack',
    category: 'Comms',
    description: 'Read selected channels and post confirmed messages.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Register a Slack app in a test workspace with channels:read, channels:history, and chat:write.',
  ),
  ConnectorInfo(
    id: 'x',
    name: 'X (Twitter)',
    category: 'Comms',
    description: 'Search posts and draft tweets with confirmation.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Register an X Developer project app with PKCE and tweet.read / tweet.write scopes.',
  ),
  ConnectorInfo(
    id: 'notion',
    name: 'Notion',
    category: 'Productivity',
    description: 'Search, read, create, and update workspace pages.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Configure a Notion integration or MCP server and authorize selected test pages.',
  ),
  ConnectorInfo(
    id: 'linear',
    name: 'Linear',
    category: 'Productivity',
    description: 'Search issues and create tasks with confirmation.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Register a Linear OAuth app with read and issues:create scopes.',
  ),
  ConnectorInfo(
    id: 'jira',
    name: 'Jira',
    category: 'Productivity',
    description: 'Track sprints and update issues on a dev site.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Register an Atlassian 3LO app with read:jira-work and write:jira-work scopes.',
  ),
  ConnectorInfo(
    id: 'canvas',
    name: 'Canvas LMS',
    category: 'Productivity',
    description: 'View courses and upcoming assignment deadlines.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Request a scoped developer key from your Canvas administrator.',
  ),
  ConnectorInfo(
    id: 'obsidian',
    name: 'Obsidian',
    category: 'Productivity',
    description: 'Read, create, and append Markdown notes in a vault.',
    statusLabel: 'Via PC',
    isPcOnly: true,
    setupSteps:
        'Select your local Obsidian vault folder inside the MONDAY desktop app on your PC.',
  ),
  ConnectorInfo(
    id: 'spotify',
    name: 'Spotify',
    category: 'Comms',
    description: 'Play, pause, skip, search, and save liked tracks.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Register a Spotify developer app with PKCE playback and library scopes.',
  ),
  ConnectorInfo(
    id: 'claude_code',
    name: 'Claude Code CLI',
    category: 'AI & CLI',
    description: 'Dispatch coding tasks to your PC with confirmation.',
    statusLabel: 'Via PC',
    isPcOnly: true,
    setupSteps:
        'Install & sign into Claude Code on your Windows PC. Phone commands route securely via Supabase.',
  ),
  ConnectorInfo(
    id: 'codex_cli',
    name: 'Codex CLI',
    category: 'AI & CLI',
    description: 'Run Codex agent checks on your paired PC.',
    statusLabel: 'Via PC',
    isPcOnly: true,
    setupSteps:
        'Install & sign into Codex CLI on your Windows PC and pair devices via QR.',
  ),
  ConnectorInfo(
    id: 'composio',
    name: 'Composio Managed',
    category: 'AI & CLI',
    description: 'Managed OAuth relay for supported SaaS toolkits.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Add your Composio project API key on desktop Settings > Advanced and configure auth config IDs.',
  ),
  ConnectorInfo(
    id: 'manus',
    name: 'Manus',
    category: 'AI & CLI',
    description: 'Delegate autonomous research/web workflows.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Create a dedicated test API key in Manus Developers and verify via user.me.',
  ),
  ConnectorInfo(
    id: 'grok_bot',
    name: 'Grok Bot',
    category: 'AI & CLI',
    description: 'External xAI research and assistant route.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Requires provider API key verification and backend adapter configuration.',
  ),
  ConnectorInfo(
    id: 'circleback',
    name: 'Circleback',
    category: 'Productivity',
    description: 'Meeting notes and action-item sync.',
    statusLabel: 'Setup Needed',
    setupSteps:
        'Awaiting verified API key setup and adapter configuration.',
  ),
  ConnectorInfo(
    id: 'cue_ara',
    name: 'Cue / Ara',
    category: 'AI & CLI',
    description: 'Companion voice products without public APIs.',
    statusLabel: 'No Public API',
    hasPublicApi: false,
    setupSteps:
        'No public third-party API, SDK, CLI, or MCP server is currently documented for these products.',
  ),
];
