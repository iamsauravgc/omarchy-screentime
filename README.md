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
| Apps / Websites / Categories | Switch what the list shows |
| Icon beside an app or site | Move it to the next category (right-click: back) |
| Hourglass beside an app or site (Today) | Set, step or remove a daily limit |
| Print receipt (Today, Week) | Save the period as a receipt picture and copy it |
| `Esc` | Close the card |
| `omarchy-shell shell summon io.github.iamsauravgc.screentime` | Open it from a script or keybinding |

## Daily limits

On the **Today** tab, each app and website has an hourglass at the end of its row.
Click it to set a daily limit and keep clicking to step through 15m, 30m, 1h, 2h
and 3h; right-click steps back and middle-click removes the limit. A row with a
limit shows `used / limit` with a progress line, and when you reach it you get
a notification (once per day per limit) and the bar item takes the theme's
alert colour until midnight.

Limits can also be set from a terminal:

```sh
T=~/.config/omarchy/plugins/io.github.iamsauravgc.screentime/bin/screentime.py
python3 $T limit site YouTube 1h
python3 $T limit app Discord 45m
python3 $T limit site YouTube off
python3 $T limits
```

Names are the ones the card shows.

## Categories

Every app and website counts as one of **Work, Learning, Social,
Entertainment, Communication** or **Other**. The **Categories** switch above the
list shows how your time splits between them, for today, the week or the month.

Common apps and sites are sorted for you (GitHub and the terminal under Work,
YouTube under Entertainment, Discord under Communication, and so on). To move
one, click the small icon beside it in the Apps or Websites list: each click
steps to the next category, right-click steps back. Browsers have no category of
their own; their time is split by the website on screen.

From a terminal:

```sh
python3 $T category site YouTube learning
python3 $T category app Discord social
python3 $T categories
```

## Print a receipt

<img src="receipt.png" alt="A screen time receipt, shown with sample data" width="360">

**Print receipt**, at the bottom of the Today and Week tabs, turns the period into
a picture: your apps and websites as the items, the total, and a barcode made of
the hours you were at the screen. Time in a browser is listed by website, so the
lines add up to the total. If you went over a daily limit, it is stamped on.

The picture is saved in your Pictures folder and copied to the clipboard, ready
to paste. It is drawn on your computer and is not sent anywhere. Click **With
names** beside the button to switch to **Names hidden**, which lists only
categories. Private windows stay under "Other websites", as on the card.

No button after updating from an older version? Run `omarchy restart shell` once.

## Pickups and breaks

The card shows how many times you came back to the screen today (**pickups**),
your **longest stretch without a break**, and how long it has been since your
last one. A break is at least a few minutes away: screen locked, idle, display
off or asleep.

The **break reminder** (switch on the Today tab, on by default) sends a
notification after 50 minutes at the screen without a break, and again every
50 minutes after that until you take one. Change the time or turn it off from
a terminal:

```sh
python3 $T break 30m
python3 $T break off
```

## Weekly report

Every Sunday from 8 pm you get one notification summarising the week: total,
change from the week before, daily average, and your top apps and websites. If
the computer was off then, it arrives the next time you use it. Turn it off with
the switch at the bottom of the **Week** tab, or `python3 $T weekly off`.

From a terminal, `python3 ~/.config/omarchy/plugins/io.github.iamsauravgc.screentime/bin/screentime.py report`
prints the same summary.

## What is counted

Every 5 seconds the tracker notes the focused app (an Omarchy web app, such as
Discord or Google Maps, under the name its launcher has), and in a browser (Brave,
Chrome, Chromium, Firefox, Zen, LibreWolf, Vivaldi, Edge, qutebrowser) the site
named in the tab title. Well-known sites such as YouTube, Netflix, Gmail, GitHub,
ChatGPT, Claude, Reddit and WhatsApp are recognised by name; others are named
from the end of the page title.

Time is **not** counted while the screen is locked, while the display is off,
while you are idle (even with Stay Awake enabled), or while the computer sleeps.
A playing video keeps the idle monitor awake, so watching counts.

Limits: only the focused window is counted, and a website is recognised from the
tab title, so a page whose title does not name its site lands under
"Other websites" or its own page title.

## Privacy

Everything stays on your computer, in `~/.local/share/omarchy-screentime/usage.db`
(SQLite): per day, the seconds spent per app and per site name, and per hour the
total and how many pickups and the longest stretch, plus your limits, the categories you picked and which notifications have been sent. Page titles and URLs are never stored. The plugin makes no network
requests. The folder and file are readable only by your user account (folder 0700,
file 0600), and older history is locked down the same way when the tracker starts.
Delete that file to start over.

**Private browsing.** Time in a private or incognito window still counts toward
your total, but always under "Other websites", never under the name of the site.
Brave, Chrome, Chromium, Vivaldi and Edge do not label private windows, so the
plugin checks the browser's own saved session: these browsers save every normal
tab there and never a private one, so a page missing from it is private, however
its window was opened (Ctrl+Shift+N, "Open link in private window", or the
command line). The session is only searched for the title on screen; nothing
from it is stored. Firefox's private windows are recognised by their title. A
new normal window's first few seconds may count under "Other websites" until
the browser saves it, and a private page with the same title as a normal tab
is counted by name.

To erase a website that is already in the history (its time moves to "Other
websites" and the name is wiped from the file):

```sh
python3 ~/.config/omarchy/plugins/io.github.iamsauravgc.screentime/bin/screentime.py forget "Site name"
```

## Requirements

Omarchy 4 (Quattro) with its shell, and the system `python3`. The tracker reads
`hyprctl` and the shell's own `lock` and `idle` status, and sends notifications
with `busctl`; receipts are copied with `wl-copy`. All ship with Omarchy.

## Configure

```sh
omarchy bar move io.github.iamsauravgc.screentime --section right
```

## Remove

```sh
omarchy plugin remove io.github.iamsauravgc.screentime
rm -rf ~/.local/share/omarchy-screentime   # also delete the recorded history
```

## Changelog

- **1.4.0**: print today or this week as a receipt: a picture saved in Pictures and copied to the clipboard, with or without app and website names.
- **1.3.2**: private windows opened straight onto a page ("Open link in private window", or after a browser restart) are now recognised too, using the browser's saved session.
- **1.3.1**: private and incognito windows are never recorded by site name (their time counts under "Other websites"); `forget` erases a website from the history for good.
- **1.3.0**: categories (Work, Learning, Social, Entertainment, Communication, Other) with a Categories view, and one click to move an app or site; away time is no longer counted while Stay Awake is on (thanks @aniTheDude).
- **1.2.1**: the history folder and file are readable only by your user account.
- **1.2.0**: Omarchy web apps listed by name, daily pickups and longest stretch, break reminder, a more compact card.
- **1.1.0**: daily limits per app or site, and a Sunday weekly report.
- **1.0.0**: first release.

## License

MIT. The receipt's fonts, Martian Mono and Familjen Grotesk, are under the SIL Open
Font License (see `fonts/`); they are cut down to the characters and weights used.
