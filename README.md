# Screen Time for Omarchy

See where your time on the computer goes. Today's total sits in the bar; click it
for a card with **today, this week and this month**: headline figures and trends,
a chart by hour or by day with your average, and a breakdown by **app** and by
**website**, YouTube, GitHub and the rest included.

![Screen Time card, shown with sample data](preview.png)

## Install

```sh
omarchy plugin add https://github.com/iamsauravgc/omarchy-screentime --enable
```

Nothing else to set up: the tracker ships inside the plugin and starts with the shell.

## Use

| Action | Result |
|---|---|
| Click the bar item | Open or close the card |
| Today / Week / Month | Switch period |
| Hover a bar in the chart | That hour's or day's time |
| `Esc` | Close the card |
| `omarchy-shell shell summon io.github.iamsauravgc.screentime` | Open it from a script or keybinding |

From a terminal, `python3 ~/.config/omarchy/plugins/io.github.iamsauravgc.screentime/bin/screentime.py report`
prints the same summary.

## What is counted

Every 5 seconds the tracker notes the focused app, and in a browser (Brave,
Chrome, Chromium, Firefox, Zen, LibreWolf, Vivaldi, Edge, qutebrowser) the site
named in the tab title. Well-known sites such as YouTube, Netflix, Gmail, GitHub,
ChatGPT, Claude, Reddit and WhatsApp are recognised by name; others are named
from the end of the page title.

Time is **not** counted while the screen is locked, while the display is off,
while Omarchy's idle monitor reports you idle, or while the computer sleeps. A
playing video keeps the idle monitor awake, so watching counts.

Limits: only the focused window is counted, and a website is recognised from the
tab title, so a page whose title does not name its site lands under
"Other websites" or its own page title.

## Privacy

Everything stays on your computer, in `~/.local/share/omarchy-screentime/usage.db`
(SQLite): per day, the seconds spent per app and per site name, and per hour the
total. Page titles and URLs are never stored. The plugin makes no network
requests. Delete that file to start over.

## Requirements

Omarchy 4 (Quattro) with its shell, and the system `python3`. The tracker reads
`hyprctl` and the shell's own `lock` and `idle` status; all ship with Omarchy.

## Configure

```sh
omarchy bar move io.github.iamsauravgc.screentime --section right
```

## Remove

```sh
omarchy plugin remove io.github.iamsauravgc.screentime
rm -rf ~/.local/share/omarchy-screentime   # also delete the recorded history
```

## License

MIT
