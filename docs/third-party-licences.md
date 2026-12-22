# Third-party review

MONDAY keeps its own interface and original application code. The catalog icon sources are listed below.

- The commercial VoiceOS product is a behavioral reference. MONDAY retains its own interface and assets.
- The VoiceOS repository lists MIT. Its separate host and worker architecture offers an architectural comparison for isolation. Replacing MONDAY's existing speech or router stack without a measured improvement would widen the migration. [VoiceOS repository](https://github.com/AjayRajan05/VoiceOS)
- OpenVoiceOS core is Apache-2.0. Its skill and plugin model could inform a future component boundary. Each optional plugin would require its own licence review. MONDAY's local speech and trained router remain in place. [OpenVoiceOS core licence](https://github.com/OpenVoiceOS/ovos-core/blob/dev/LICENSE)

The Apps catalog bundles the Canvas, Claude, Codex (OpenAI), Gmail, Google Calendar, Google Docs, Google Tasks, Jira, Linear, Notion, Obsidian, Outlook, Spotify and X icons from [Simple Icons](https://www.npmjs.com/package/simple-icons). The [CC0 license](../apps/desktop/src/features/apps/marks/LICENSE.md) covers the upstream icon collection, and the marks remain subject to their respective owners' brand rules. Only Ara and Cue retain letter fallback tiles where no standalone official brand icon asset is published.

The Google Drive connection action uses the unmodified product image published in the [Google Drive API branding guide](https://developers.google.com/workspace/drive/api/guides/branding). Google Drive is a trademark of Google LLC.

The remaining publisher-provided PNGs used for service identification were obtained from [Circleback](https://circleback.ai/apple-touch-icon.png), [Grok](https://grok.com/images/android-chrome-192x192.png), [Manus](https://manus.im/icon.png?icon.1k-e-nyr3k65n.png) and the [Slack website](https://a.slack-edge.com/9cc0056/img/icons/favicon-32.png). Each mark belongs to its respective owner.

Optional local media resolution uses `yt-dlp` ([Unlicense](https://github.com/yt-dlp/yt-dlp/blob/master/LICENSE)) strictly in metadata search mode (`--dump-single-json --flat-playlist`) to look up the top video ID for YouTube browser playback without downloading media.
