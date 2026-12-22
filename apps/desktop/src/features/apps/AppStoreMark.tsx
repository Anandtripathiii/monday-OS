import calendar from "./marks/calendar.svg";
import canvas from "./marks/canvas.svg";
import claude from "./marks/claude_code.svg";
import codex from "./marks/codex.svg";
import docs from "./marks/docs.svg";
import gmail from "./marks/gmail.svg";
import googleTasks from "./marks/google_tasks.svg";
import jira from "./marks/jira.svg";
import linear from "./marks/linear.svg";
import notion from "./marks/notion.svg";
import obsidian from "./marks/obsidian.svg";
import outlook from "./marks/outlook.svg";
import spotify from "./marks/spotify.svg";
import x from "./marks/x.svg";

import circleback from "./marks/circleback.png";
import drive from "./marks/drive.png";
import grok from "./marks/grok.png";
import manus from "./marks/manus.png";
import slack from "./marks/slack.png";

const marks = new Map(Object.entries({
  ara: "",
  cue: "",
  calendar,
  google_calendar: calendar,
  canvas,
  circleback,
  claude_code: claude,
  codex,
  docs,
  drive,
  gmail,
  google_tasks: googleTasks,
  grok,
  jira,
  linear,
  manus,
  notion,
  obsidian,
  outlook,
  slack,
  spotify,
  x,
}));

export function AppStoreMark({ id, name }: { id: string; name: string }) {
  const mark = marks.get(id);

  return (
    <span className="app-store-mark" aria-hidden="true" data-has-logo={Boolean(mark)}>
      {mark ? <img src={mark} alt="" width="20" height="20" /> : name.slice(0, 1).toUpperCase()}
    </span>
  );
}
