import canvas from "./marks/canvas.svg";
import claude from "./marks/claude_code.svg";
import jira from "./marks/jira.svg";
import linear from "./marks/linear.svg";
import notion from "./marks/notion.svg";
import obsidian from "./marks/obsidian.svg";
import spotify from "./marks/spotify.svg";
import x from "./marks/x.svg";

import circleback from "./marks/circleback.png";
import grok from "./marks/grok.png";
import manus from "./marks/manus.png";
import slack from "./marks/slack.png";

const marks = new Map(Object.entries({
  canvas,
  circleback,
  grok,
  claude_code: claude,
  jira,
  linear,
  manus,
  notion,
  obsidian,
  spotify,
  slack,
  x,
}));

export function AppStoreMark({ id, name }: { id: string; name: string }) {
  const mark = marks.get(id);

  return (
    <span className="app-store-mark" aria-hidden="true">
      {mark ? <img src={mark} alt="" width="18" height="18" /> : name.slice(0, 1).toUpperCase()}
    </span>
  );
}
