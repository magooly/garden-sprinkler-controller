# Garden Sprinkler Controller

Version **1.7.0**

Documentation updated **11 December 2026**.

Version 1.7.0 adds read-only Sungrow inverter monitoring with solar holds that
keep chosen appliance stations off while the inverter is not generating,
per-station current limits that stop a Tapo station after sustained
overcurrent, batched fault email notifications, and a phone-app Settings page.
Older versions cannot read the new settings formats; see the upgrade and
backup guidance below.

Version 1.6.0 added up to 24 stations with Tapo plugs, random appliance routines
and desktop freeze diagnostics and redraw improvements. Older versions cannot
read the new settings formats; see the upgrade and backup guidance below.

Version 1.5.0 added true saved 24/7 appliance routines, desktop/phone graph
dashboards, system-health views, quieter telemetry warnings, and 6-hour,
24-hour and 7-day histories with five-minute measurements (one minute for
the off-peak hot-water plug). Garden/appliance
fault isolation, off-peak reconciliation and compact phone stops are preserved.

[Read the printable user and installation guide (PDF)](README.pdf).
The guide includes a clickable contents page, numbered pages and formatted
instructions for everyday use, installation and recovery.
[Plain-text documentation](README.txt) and its [printable edition](README-text.pdf)
contain the same current reference material.

A dark-mode CustomTkinter desktop app for seven independently named sprinkler
zones plus a channel 8 master pump, with an optional second eight-channel
**Waveshare Modbus POE ETH Relay (B)** for channels 9-16 or individual
**Tapo P110M Wi-Fi plugs** for channels 9-16, expandable to 9-24.
The headless controller runs as a Linux user service, including while logged
out. The desktop app connects locally to that service; it never owns the relays.
An optional phone web interface can be reached privately over Tailscale.

## Everyday controls at a glance

| Control or status | What it means |
|---|---|
| Stations 1-8 | Seven garden zones and the automatic station 8 master pump. Garden hardware faults stop only this group when appliance outputs are configured. |
| Stations 9-16 or 9-24 | Independent appliance outputs. An ordinary plug fault affects only that station. **Run continuously - 24/7** is a saved mode with no daily OFF/ON cycle. |
| Stop Garden (1-8) | Attempts OFF only for the garden group, pump first. Current garden schedule windows are suppressed. |
| Stop Appliances | Attempts OFF for all appliance stations, including 17-24 when configured. Current appliance schedule windows are suppressed. |
| Stop Everything | Attempts OFF for both groups. An unreachable output cannot confirm OFF. |
| Retry station / RETRY STATION (OFF) | Confirms an ordinary faulted appliance OFF before clearing its fault. It does not restart a missed run. |
| Rain Pause | Stops/blocks included stations in either group. Saved exemptions remain active. |
| Show Tapo Details | Read-only measurements and clickable 6-hour/24-hour/7-day graphs; failed telemetry is a gap, not zero. |

The phone's three red stop buttons use smaller text in one compact, three-across
row. They retain separate confirmations and tap targets at least 44 CSS pixels
high. Garden and appliance health are shown separately below them.
Closing the desktop, signing out or leaving the phone page does not stop equipment.
Service shutdown/restart, restore hold and shared controller failures can still
affect both groups; they share one computer and controller service.

For appliance stations **9-16 or 9-24**, select **Run continuously - 24/7 (saved routine)** on
the desktop, or **Enable saved 24/7 routine** on the phone. This is a separate
saved scheduling mode, not a `00:00-23:59` time window. It keeps requesting ON
across midnight and weekdays without a timer or daily relay cycle. Existing
timed windows are preserved but ignored while this mode is selected. Turning
the mode off disables the routine; re-enable the timed routine separately if needed.
Existing `00:00-23:59` schedules are **not automatically converted**; explicitly
select the new mode after updating.

An enabled 24/7 routine resumes after a normal service restart, subject to Rain
Pause, restore holds, availability and faults. Start 1 / Group 1 pauses the
whole 24/7 routine; unpausing it resumes immediately (there is no next start).
Other group pause buttons are ignored/disabled in this mode. Without a random
override, **Stop**, **Stop
Appliances**, **Stop Everything**, and successful ordinary-station retry disable
the affected saved 24/7 routines. That stopped state is saved and survives a
restart. To resume, re-enable the desktop routine (or toggle 24/7 off/on), or
press **Resume 24/7 routine** on the phone. For off-peak hot water, ON remains a
request, not proof of available supply or heating; it is reconciled when the
plug becomes reachable.

For an assigned Tapo plug other than off-peak hot water, enable **Random routine**
on its desktop or phone zone page. Save the phone settings. The default daily
window is 18:00-04:00, with independently chosen ON and OFF periods of 3-15
minutes; both the window and duration range are adjustable. Random mode overrides
the saved timed or 24/7 routine without changing it; disabling random mode
restores that routine. Manual runs, Rain Pause, fault protection and safety holds
still apply.

**STOP random window**, the phone's **STOP**, **Stop Appliances** or **Stop
Everything** suppresses random switching for the current window, including
across a restart. The next daily window starts with a new random OFF period.
Without STOP, a service restart also begins a fresh OFF period rather than
resuming the previous phase. Window end turns a random ON period off; an
independently started manual run retains its own timer.

Update/restart **both services** and reopen the desktop before using this
feature. Settings use format version 11 for up to 16 zones and version 12 for
24 zones; older formats still load without changing schedules. Older application
versions cannot read these newer formats.

## Setup and launch

Requires Linux with systemd and Python **3.11 or newer**. Only the desktop app
requires Tk, CustomTkinter, and a graphical session. The service uses the
installed requirements and does not need a display.
On Debian/Ubuntu, install the Python desktop/virtual-environment prerequisites:

```sh
sudo apt install python3-tk python3-venv
```

From this folder:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p ~/.config/systemd/user
cp garden-sprinkler.service ~/.config/systemd/user/
loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable --now garden-sprinkler.service
.venv/bin/python app.py
```

Close any older, direct-hardware version of the app before starting the service.
The supplied unit expects this project at
`~/Documents/garden-sprinkler-controller`; edit its paths if installed elsewhere.
Enabling linger may require administrator approval on other machines.
Do not move/delete this project or its virtual environment while it is installed.

Useful service commands:

```sh
systemctl --user status garden-sprinkler.service
journalctl --user -u garden-sprinkler.service -n 50 --no-pager
systemctl --user restart garden-sprinkler.service
systemctl --user disable --now garden-sprinkler.service
```

### Desktop freeze diagnostics

In Linux System Monitor, the desktop process is named **SprinklerApp**, not
`python`. Its full command line still identifies `app.py`. The controller and
phone services keep their existing process names. Reopen the desktop after an
update to see the new name; do not end either service when closing a frozen desktop.

Desktop buttons skip unchanged status updates and treat their text/background
as one hover target. Moving within a button no longer repeatedly restores and
repaints its hover colour. Actual status changes, disabled-state protection and
normal hover/click feedback remain active.
Schedule fields also skip unchanged highlighting and enabled-state updates;
overlap warnings and actual state changes still update immediately.

The desktop arms a native watchdog at startup and renews it once per second
through the GUI event loop. If that heartbeat stops for 30 seconds, it writes
all Python thread stacks to `~/.config/garden-sprinkler-controller/desktop-hangs.log`.
It records one dump per stall and rearms when the interface responds again.
This also captures Python stacks when the GUI is stuck in native Tk code, but
does not identify the native C stack. A long blocking operation can also trigger
a dump; a timeout alone does not establish the cause.

The log survives closing/reopening the desktop. On startup, a log of at least
1 MiB is moved to `desktop-hangs.log.previous`, replacing the older backup.
Logs contain code paths and stack locations, not variable values. They stay local.
The watchdog never restarts the app, stops equipment, or sends hardware commands.
If the desktop freezes, wait at least 30 seconds before force-closing it so the
trace can be recorded. Reopen the desktop after updating to enable diagnostics;
no controller or phone service restart is needed.

Linger starts the user service manager at boot, without requiring a login.
The enabled service survives logout and restarts after a process failure.
Failed startup (for example the network/relay still booting) retries every
15 seconds. Runtime hardware faults latch the affected garden group or appliance
station rather than repeatedly retrying ON commands; see the independent-group
policy below for garden restart versus appliance retry.
Opening, closing, or reconnecting the desktop does not reset outputs.
To stop garden watering, use **Stop Garden (1-8)** or Rain Pause; use
**Stop Everything** for both groups, not the window close button.
After updating the project, restart the background service before reopening
the desktop so both processes use the same settings format.

The PC must remain awake. This installation does not change machine-wide sleep
or BIOS/UEFI settings. For recovery after a mains failure the PC must actually
power up again: enable "Restore on AC Power Loss"/"AC Back" in firmware if
needed. The service cannot turn on a powered-off computer.

To change relay/configuration parameters, use `systemctl --user edit
garden-sprinkler.service` and override `ExecStart` (first clear it with an empty
`ExecStart=`). The `--config`, `--host`, `--port`, `--slave-id`, and `--timeout`
arguments now belong to **service.py**, not app.py. Restart the service afterward.
For foreground diagnosis only, stop the installed service before running
`.venv/bin/python service.py`; never run a second hardware controller.
The desktop accepts `--socket` for an alternate local service endpoint.

The default is `~/.config/garden-sprinkler-controller/settings.json`. Settings
are validated and written using atomic replacement. Missing settings start with
eight disabled routines. Invalid existing settings produce an error and are
never silently overwritten.

## Optional Tapo P110M plugs on channels 9-24

This option keeps the existing Waveshare board on channels 1-8 and uses direct
local Wi-Fi control for up to sixteen P110M plugs. No Home Assistant, Zigbee hub,
or Matter controller is required. It uses the community `python-kasa` library,
not a TP-Link-supported API. P110M AU hardware 1.0 / firmware 1.2.3 is listed in
the library's [tested devices](https://python-kasa.readthedocs.io/en/latest/SUPPORTED.html#tapo-devices);
the actual arriving hardware/firmware still needs testing. Read-only energy
monitoring and local measurement history are integrated; Matter pairing is not.

**Newer TPAP firmware:** The normal dependency does not support every P110M.
P110M firmware 1.4.4 was authenticated and switched in isolated tests and the
experimental environment is in use on this installation.
It uses an unmerged experimental `python-kasa` fork, pinned in
`requirements-tapo-experimental.txt`. This fork is not a stable upstream
release. The standard `requirements.txt` remains unchanged; do not install
both requirement files into the same environment. To prepare a separate
experimental environment, run:

```sh
python3 -m venv .venv-tapo
.venv-tapo/bin/python -m pip install -r requirements-tapo-experimental.txt
```

Using it for the controller requires a systemd user-service `ExecStart`
override pointing to `.venv-tapo/bin/python` and a restart. Stopping or
restarting interrupts current watering; startup attempts OFF on every assigned
output and active saved schedules can start again. Plug operations have a
5-second overall limit plus bounded connection cleanup. Operations are
sequential and can delay other controller work; a timeout can leave the plug
state unknown and latch that appliance station's fault. No Wi-Fi software solution
guarantees OFF after network or controller failure. Test with no equipment
attached before use.

Full-system backups record service overrides but currently include only the
standard `requirements.txt`, not the experimental requirements file or virtual
environment. For recovery, separately retain the experimental requirements
file and recreate `.venv-tapo` before starting a restored service that uses it.

Prepare the slots before plugs arrive:

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tapo_plugs.py prepare
systemctl --user restart garden-sprinkler.service garden-sprinkler-phone.service
```

Reopen the desktop or refresh the phone. New channels 9-13 are named
**Tapo Plug 1** through **Tapo Plug 5**, with schedules disabled; 14-16 are spare.
All eight remain explicitly **Unassigned** until connected. Names, schedules,
Rain Pause exemptions, manual limits and reminders can be prepared now.
Unassigned channels cannot run, including from schedules, and are not reported
as successfully switched OFF. Existing channel names/settings are preserved.
Tapo mappings and a second Waveshare board cannot use channels 9-16 together.

On this installation as of 4 December 2026, T1, T2, T4 and T5 are assigned to stations 9-12;
T6, T7 and T8 to stations 13-15; T3 hot water to station 16; and T9 to
station 17. Stations 18-24 are unassigned. Assignments do not prove that a
plug is powered, connected, or physically off.

The future Shelly solar-pump feature is not operational: only standalone
temperature-decision logic exists. It does not read a Shelly or control a pump.

To add stations 17-24 to an existing Tapo installation, update both services and
the desktop, then stop the controller and run `tapo_plugs.py expand` with the
same Python environment as the controller (for example
`.venv-tapo/bin/python tapo_plugs.py expand`). Start the controller and restart
the phone service; reopen the desktop. Existing assignments, including station
16's off-peak policy, are preserved. The eight new slots are unassigned and their
new schedules disabled. Stopping interrupts active runs; startup attempts OFF
on assigned outputs and enabled schedules may start again. New 24-station
settings use format 12 and expanded Tapo assignments use format 2; older app
versions cannot read them. Create a fresh full backup after expansion.

When the plugs arrive:

1. Pair each in the Tapo app on the controller's reachable local Wi-Fi network.
   Avoid guest/client isolation. Keep native Tapo/Matter schedules and competing
   automations disabled so they do not conflict with this controller.
2. Enter the TP-Link account credentials **locally**, never in chat:

   ```sh
   .venv/bin/python tapo_plugs.py credentials
   .venv/bin/python tapo_plugs.py discover
   ```

   The password prompt is hidden. Discovery reads device information only and
   does not switch plugs. Use `discover --target <LAN-broadcast-address>` if the
   controller has multiple network interfaces. If authentication fails, check
   any third-party compatibility/local-access setting in the Tapo app. A failed
   scan does not prove a plug is absent: another device may fail or the scan may
   time out. Confirm the plug's identity before assigning it. Use the same
   Python environment as the controller (currently `.venv-tapo` on this installation).
3. Reserve each plug's IPv4 address in the router. Discovery shows its IP,
   MAC and Tapo name. Assign one unique IP/MAC to each channel, starting at 9:

   ```sh
   systemctl --user stop garden-sprinkler.service
   .venv/bin/python tapo_plugs.py assign 9 192.168.0.50 12:34:56:78:9a:bc
   .venv/bin/python tapo_plugs.py show
   systemctl --user start garden-sprinkler.service
   ```

   Replace both example identifiers with the real plug's values; repeat `assign`
   for any additional channels through 24 while stopped. Starting the controller attempts **OFF on
   every assigned output**; saved active schedules can then start. Make the
   first test with no equipment attached. MAC and P110M model checks precede
   switching, and state readback must match the request. Writes are not retried.
4. Test each real plug individually before connecting a load. Use only loads
   within its Australian electrical ratings, including motor/inrush limits.
   Appliance channels never activate the sprinkler master pump. Continuous runs on
   these independent channels do not need a pump-exclusion flag, but are blocked
   by a saved manual maximum and by Rain Pause unless exempt.

For alternate settings use `tapo_plugs.py --config /path/to/settings.json ...`
with the same path as the service. Assignments are stored in the separate
`settings.json.tapo.json`; account credentials are stored in
`settings.json.tapo-credentials.json`, owned by the current user with no
group/world access (normally mode `0600`). Both are gitignored. The built-in
full-system backup includes credentials in its encrypted archive; a manually
created full application archive may be unencrypted and must be kept private.
Ordinary status and phone responses never expose these credentials. Protect
encrypted archives and keep their passwords separately. `prepare` preserves existing assignments.
Changing credentials requires a controller restart.

Stop the service with the old plug still reachable before reassigning or using
`tapo_plugs.py unassign 9`. Removing an assignment cannot turn off a disconnected
plug. Runtime does not rediscover changed IPs automatically; use DHCP reservations.
After expansion, export a new backup: older backups contain only their original
channel count and assignments. Existing eight-channel timetable profiles
remain usable in the channels 1-8 group.

**Failure and status limits:** Stations 1-8 and appliance stations have independent hardware
fault handling. A plug switching/status-read failure faults only its station;
garden watering and other working appliances remain enabled. An unreachable
plug at startup does not prevent garden operation. OFF cannot
be guaranteed during Wi-Fi loss or loss of controller power; do not use this as
a safety interlock. Commands are bounded, sequential network operations, not
hard real-time switching. Normal status shows controller runs/last requested
state, not continuous polling of changes made by a physical button or another
app. Desktop **Read Relay Status** performs a fresh read. Verified plug state
is not proof that the connected appliance operates or that electrical power is
isolated.

## Tapo details and 24-hour graphs

**Show Tapo Details** opens a read-only table of all assigned P110M plugs on
the desktop and a separate view on the phone. It shows reported ON/OFF state,
power in watts, today's and this month's energy in kWh, voltage, current and
the reading time. Opening the view or pressing **Refresh** requests one batch
of readings; overlapping requests are combined and batches are limited to
one per ten seconds. Reads run outside the controller's switching loop.
Missing measurements are shown as unavailable, not zero. Failed refreshes
show state and measurements as Unavailable rather than displaying old values.
The timestamp remains the last successful read; recorded graph history is retained.
Telemetry failures do not stop watering. This does not
change the controller's existing fault policy for switching failures. Readings
are not proof of electrical isolation or appliance operation.

Click a plug row (or select it and press Enter) for its selected period of
**controller switching history**. Desktop opens a graph window; phone opens a
graph with Back to Tapo table. ON/OFF bands, local event times, period durations,
reasons and total recorded ON time come from the retained activity log.
Unrecorded periods, restarts and faults are Unknown until another switch event
is recorded. The log retains at most 1,000 events, so a complete day is not
guaranteed. Changes made through the physical button or Tapo app are not tracked;
this is not a historical power-usage graph. Refresh history updates the view
without reading or switching plugs.

The controller also records a snapshot from ordinary assigned plugs every
five minutes and from the off-peak hot-water plug every **60 seconds**, even
with desktop and phone closed. Sampling starts in the current time slot after
startup and runs in the telemetry worker, not the
switching loop. On the desktop, all six measurement graphs appear together in
two columns: power and voltage, current and reported state, then today's and
this month's cumulative energy counters. Each graph has its own scale and a
matching time axis for the selected period; there is no measurement dropdown. The window opens
to suit the screen and adjusts plot heights so all three rows fit without
scrolling at normal desktop sizes. Each complete panel has a thin white border
and its own dark background, with white labels. On unusually small windows,
mouse-wheel scrolling and the scrollbar remain available rather than clipping
readings or making plots unreadably small.
Graph headings sit below each plot, followed by a large bold latest recorded
value with units (or ON/OFF) and its recorded time. Failed or missing latest
samples show Unavailable, not an older value; failed history refreshes mark
retained readings stale. Scale numbers are larger, and graph axes and reading
times use 12-hour am/pm notation, including the top switching timeline.
**Recorded periods & details** opens a separate window with the switching
periods, events/reasons and a table of actual reading times; an open details
window updates when you use **Refresh history**. On the phone, all six graphs
are stacked vertically with no measurement selector. Each full-width panel
uses the same white border, distinct dark background, heading below the plot,
large recorded value and am/pm timestamp as the desktop. **Recorded periods &
details** opens a separate view for the periods, events and measurement table;
**Back to graphs** returns to the plots. Refresh history and Back to Tapo table
remain available in either view. Reload the phone page to load this layout.
These are snapshots, not interval averages; brief runs can be missed.
Use **History period** on the phone or the desktop range menu to choose
**6 hours**, **24 hours** (default), or **7 days**. Both the switching bands
and measurement plots use the selected period. The event log is still bounded
to 1,000 events: seven days of switching events are not guaranteed. Measurement
history has its own eight-day retention and missing data remains gaps.
Recorded readings show their age in minutes; that is not a live power guarantee.
Daily energy appears under **Recorded periods & details**. A full-day total
is shown only when actual readings bracket both exact local midnights, with
uninterrupted samples and a monotonic monthly counter. Missing boundaries,
counter resets (including month changes), gaps and the current partial day
show **Incomplete**. Values are never estimated by joining graph points.

### Estimated electricity costs

Each assigned plug can have its own saved **dollars per kWh ($/kWh)** rate, allowing
off-peak hot water to use a different tariff from other appliances. Open that
plug's graphs and choose **Electricity rate** on desktop, or expand
**Electricity rate for this plug** on the phone and press **Save rate**.
Enter dollars directly, for example `0.26268` for $0.26268/kWh.
Use a non-negative number, with up to six decimal places (maximum 14
characters). Blank removes the rate and hides day/month costs; an explicitly entered
`0` means a zero-cost tariff. Invalid values or save failures are reported,
and a conflicting change in another window requires refreshing before retrying.

The **Today** and **Month** energy panels show **Estimated cost: $…** beneath
the large kWh reading. At $0.30/kWh, 5 kWh costs $1.50 and 120 kWh costs
$36.00. Costs use the latest reported day/month counters, not area under graph
lines, and round to the nearest cent. Missing, failed or invalid readings show
**Estimated cost unavailable**, never an invented $0. These are usage-only
estimates: daily supply charges, tiered/time-varying tariffs and discounts are
not calculated. Changing a rate recalculates the entire reported day/month at
that rate; these two panels do not retain historical tariffs. The recorded timestamp
also applies to the cost, so it is not a live billing figure.

Rates are shared by desktop and phone, persist across restarts and follow the
plug's MAC identity rather than its name or channel. They are stored in the
original cents-based format internally; the entry fields and displayed rate
convert exactly to dollars. Existing saved rates retain their monetary value,
so an incorrectly entered old rate must be corrected explicitly, not silently
reinterpreted as dollars. Rates are stored in the
private telemetry database but are exported separately in new encrypted
full-system backups; the telemetry readings themselves remain excluded.
Older backups without rates remain supported and restore with no saved rates.
Saving a rate does not switch devices or alter routines. Restart the updated
controller and phone services once to enable the new API, then reopen the
desktop graph or reload the phone page.

**Yearly electricity** on each plug's graph keeps a permanent, calendar-year
usage tally and estimated cost, separate from the day/month estimates. The
desktop shows it in the scrollable footer and Recorded periods & details; the
phone shows current and completed years above the charts. Totals follow the
plug's MAC, survive restarts and the eight-day raw-reading retention limit,
and are included in new encrypted backups.

The tally counts increases in the monthly counter, falling back to the daily
counter when appropriate: it never adds the overlapping daily and monthly
figures together or estimates energy from watts/graph lines. Tracking begins
with the first available recorded counter baseline, not an assumed January 1.
The displayed tracking dates describe the covered part of each year, not a
projected full-year bill. Retained old readings are imported once; usage before
those readings cannot be reconstructed.

Yearly costs accumulate using the saved rate for each measured increase;
changing or clearing the rate does not rewrite earlier costs. An interval
spanning a rate change, usage without a rate, and imported historical usage
whose tariff was never recorded stay explicitly **unpriced**. The displayed
cost is then only the priced portion, not the cost of the whole year's usage.
Zero is a genuine free tariff. Costs use exact decimal arithmetic and are
rounded to cents for display, not separately at each poll. Supply charges,
tiered pricing and automatic time-of-use tariffs are excluded.

Counter resets, failures and missing boundaries mark coverage incomplete.
Where a later monthly counter recovers missed usage, its increase is retained;
across a month/year rollover only the known new daily counter is added, so
unobserved usage before the boundary may be missing. Completed years remain
visible. Restoring a backup replaces the rates, tally and its duplicate-counting
checkpoint together and clears excluded raw readings. Older backups without a
tally restore with an empty tally. Restart the updated controller once to
activate yearly recording, then reopen desktop graphs or reload the phone page.
If a Tapo read is in flight, restoration asks you to wait and retry before
changing anything. After restore, scheduled telemetry pauses until the required
controller restart so readings from old assignments cannot alter the restored tally.

For a plug configured as off-peak hot water, the voltage graph includes
**voltage-observation time band** below the plot. Red means a positive voltage
was measured; blue means 0 V was actually measured; white means no valid
voltage reading. Consecutive observations form horizontal sections, not
mixed-colour markers. Each reading covers at most its recorded polling interval;
unrecorded gaps are white. This is a sample-based estimate, not continuous
proof of supply. Hover or click
the desktop band, or tap the phone band/use its snapshot slider, to see
the nearest individual time and voltage or Unknown. A failed history refresh
marks retained desktop readings stale. The selected reading time is the actual
read time where available, otherwise the sample time. An unreachable plug may
have lost supply or network access: **Unknown never means supply OFF**, and
neither a measured voltage nor a relay state proves that the water is heating.
**Recorded periods & details** lists the start, end and duration of each
voltage/contact period in am/pm time. Unknown periods of up to two minutes are
labelled **Brief unknown**; longer ones are **Sustained unknown**. These labels
describe duration, not a diagnosis of off-peak loss. Changes can occur between
polls, and short gaps can be hard to see at seven-day zoom; use the period list
or a shorter range to inspect them. The plug must itself be powered from the
off-peak supply for these observations to reflect that supply.
White periods **longer than 10 minutes** also show their known start time
above the voltage band and the next observed voltage time below it, with
lines pointing to the boundaries. Exactly ten minutes and shorter gaps
have no chart labels. A white period already in progress at the left edge
has no invented start time; one still open at the right edge has no return
time. Labels are staggered into extra rows when necessary to avoid overlap,
and include the date on the seven-day view. Crowded charts may require
vertical scrolling. These labels use the recorded interval boundaries, not
continuous measurements, and do not diagnose the cause of missing readings.
Immediately below the voltage band, a scrollable list shows only grouped missing
or 0 V periods longer than 10 minutes and the next observed voltage, newest
first. Exactly 10 minutes and shorter periods are omitted. An interval already
present at the start of the selected range is marked as such, and a return
outside the range is not invented. These are sample times, not exact switching
times: a missing reading can also be a communication failure. Older five-minute
readings are less precise.
Missing or failed samples break the line, rather than becoming zero. Counters
can reset at day/month boundaries and are not interval consumption.
Recording cannot reconstruct earlier readings.
Existing five-minute hot-water readings retain their original cadence; they
are not turned into invented one-minute failures. Earlier quarter-hour readings
are preserved, with unrecorded intermediate slots left unknown. One-minute
recording begins after the updated controller starts. Restart the background
controller service to activate the new cadence, then reopen desktop/reload phone.
The separate private
`settings.json.tapo-samples.sqlite3` retains eight days, survives restarts and
separates readings by plug MAC. It is not currently included in full-system
backups. Sampling/storage failures are reported without latching a watering
fault; switching failures follow the independent group/station policy below.
Five-minute polling and off-peak control retries are unchanged. Identical
per-plug telemetry failures are logged on the first failure and every twelfth
repeat, with changes and recovery logged separately. Each failed scheduled
sample is still stored as a gap; reduced logging does not hide the UI warning.

### System health and recovery practice

Use **System health** on desktop or phone for a read-only snapshot of controller
response, running/installed version, restart requirement, recorded board and
station faults, storage errors, free configuration-disk space and each plug's
requested operation, last-confirmed state/time and telemetry age. The phone
also confirms that its own service responded. **Refresh health** updates this
snapshot; it does not switch outputs or probe the plugs. A board with no
recorded fault is not proof of present connectivity or electrical operation.
Unavailable monitoring and disk checks are reported explicitly.

Keep the phone listener on `127.0.0.1`, use private Tailscale HTTPS, and do not
port-forward it to the internet. Credentials and runtime databases must remain
outside Git. Preserve a complete encrypted local backup after releases and
copy it to a separate drive yourself; retain the password separately in a
trusted password manager or another secure place. A lost password cannot be
recovered. Test recovery into a private temporary directory with hardware
access disabled, never over the live installation. The manual COMPLETE archive
includes the telemetry database and environments; the application's portable
`.sprinkler-backup` has the narrower scope described below.

## Independent garden and appliance fault groups

When at least 16 outputs are configured (Tapo or a second relay board):

- **Garden, stations 1-8:** a relay/pump command or status-read failure latches
  the garden group OFF and attempts to stop only this group, pump first.
  Appliance runs and hot-water requests are not cancelled. Check the garden
  hardware and restart the controller before resuming garden operation.
- **Appliances, stations 9 and above:** a failed command or explicit status read latches
  only that station's fault, cancels its logical run and marks its history Unknown.
  A failed ON receives one safety OFF attempt, not a repeated ON. No automatic
  restart/retry is performed for ordinary plugs. Reconnection or a successful
  read alone does not clear the fault.
- **Retry station (confirm OFF)** explicitly attempts OFF. Only confirmed success
  clears an ordinary appliance's fault. The missed run is not resumed, and a
  currently active schedule window stays suppressed; use Run for a new manual
  request or wait for the next window. A service restart also attempts OFF and
  can resume active saved schedules for successfully initialized stations.
- Zone 16's explicitly enabled off-peak policy retains automatic reconciliation
  of the current request, as described below, instead of latching ordinary
  appliance faults.

Desktop and phone show garden health and individual appliance faults, without
disabling unaffected controls. **Stop Garden (1-8)** stops/suppresses only garden
outputs; **Stop Appliances** stops/suppresses all configured appliance outputs.
**Stop Everything** (the former STOP ALL) attempts OFF on both groups, even if an
output is unreachable. Failed OFF is never proof of physical isolation.
Rain Pause still applies across groups according to saved exemptions.

This is fault isolation, not two independent computers/processes: the controller,
configuration, storage and power are shared. Service restart/shutdown, restore
safety hold and shared controller/storage failures can still stop both groups.
Bounded synchronous plug operations can briefly delay the shared loop; this is
not hard real-time separation. An eight-output-only installation keeps its
original whole-garden fail-safe behaviour.

## Hot Water System on an intermittent off-peak supply

Zone 16 can explicitly opt into a device-bound off-peak policy. Only use this
after an electrician has confirmed the plug, connection and hot-water load are
suitable and automatic reconnection is acceptable. With the controller stopped,
assign its verified IP/MAC using
`.venv-tapo/bin/python tapo_plugs.py assign 16 IP MAC --off-peak`
(or the standard environment for firmware it supports).
The optional `off_peak: true` field is retained in encrypted full-system backups.
Reassigning without this option or unassigning removes the policy; it cannot be
enabled on any other zone and is not inferred from the zone name.

For this output only, switching requests are queued separately from confirmed
plug state. An unreachable plug does **not** latch a sprinkler fault or stop the
garden pump. Other appliances use individual latched faults; garden hardware
faults remain within stations 1-8. Desktop/phone status and Tapo Details show requested ON/OFF, connection
availability and the last confirmed state/time. Unknown is never presented as
confirmed OFF. Reachable and ON do not prove the heater is heating.
For isolated zone 16, **Read Relay Status** returns the background worker's
latest confirmation, not a synchronous new network read; check its confirmation
timestamp in zone status or Tapo Details.

A single background worker checks at startup, on request changes and about every
30 seconds. When reachable, it applies **only the current request**, never a queue
of missed commands. Timer/schedule expiry, Stop, Stop Appliances, Stop Everything,
a shared controller fault, restore hold and shutdown request OFF; Rain Pause still
respects the exemption. A garden-only fault or Stop Garden does not cancel the
hot-water request.
A command already in flight cannot be recalled, but a superseding OFF cancels an
unsent ON and is reconciled after an in-flight operation. Shutdown waits a bounded
time for OFF and logs explicitly if it cannot be confirmed.

The graph separates requested operation from last-confirmed ON/OFF history.
An unreachable observation starts an Unknown period; no definite loss-of-supply
time or cause is inferred. Outages can occur between checks. Last confirmation
is a historical observation, not continuous proof. The one-minute hot-water
measurement graphs remain snapshots with gaps for failed readings; other plugs
remain at five minutes.

An unpowered plug cannot receive commands. "Unavailable" could mean off-peak
supply loss, Wi-Fi trouble, credentials or firmware, not proof of any one cause.
This feature does not inspect or change the plug's independent power-restoration
setting, and cannot guarantee it stays OFF when supply first returns. Confirm
that behaviour separately before relying on unattended hot-water control.

## Optional Sungrow solar inverter and solar hold

The controller can read a Sungrow inverter over LAN Modbus TCP (for example a
WiNet-S dongle on a cabled or Wi-Fi connection). All inverter access is
read-only: the controller never writes a register to the inverter. With the
controller stopped, record the inverter once:

```sh
.venv/bin/python sungrow_inverter.py assign 192.168.0.123
.venv/bin/python sungrow_inverter.py read   # optional live check, no controller needed
```

After a service restart, the background service samples the inverter about
every 30 seconds. The phone interface gains a **Solar inverter** button that
shows the model/serial, running state, current generation, today's and
lifetime yield, string voltages/currents, grid voltage/frequency and internal
temperature, plus the time of the last successful reading. When the inverter
is unreachable, the last reading is shown with an explicit unavailable notice;
System health also gains a Sungrow row.

Optionally, appliance stations (9-24) can be **held off while the inverter is
not generating**. Add one or more stations from the command line, or directly
in the phone app's Solar inverter view:

```sh
.venv/bin/python sungrow_inverter.py gate 17 \
  --off-below 100 --off-hold 10 --resume-above 300 --resume-hold 5
.venv/bin/python sungrow_inverter.py gate 18   # each station keeps its own thresholds
```

The hold is force-off only: when generation stays below `--off-below` watts
for `--off-hold` minutes (dusk, heavy cloud, inverter shutdown), any run on
a gated station is stopped and new manual or scheduled starts are rejected
with a clear message. When generation stays above `--resume-above` watts for
`--resume-hold` minutes, the hold clears and a still-active schedule window
resumes automatically; the hold itself never requests ON. An unreadable
inverter counts as not generating, so a lost connection fails safe after the
off hold time. At startup the first reading decides the holds immediately,
before scheduling begins. Generation is measured at the inverter; it is not
household surplus, and the hold does not prove electrical isolation.

In the phone app, the Solar inverter view lists every station following the
inverter with its hold state. Signed-in users can retune thresholds, stop a
station following the inverter, or add another assigned appliance station —
all applied live, persisted for the next restart, and recorded in the
activity history. A station added while the inverter is dark is held
immediately; threshold changes never flip a hold instantly, because the hold
timers still apply. Saves are rejected if another phone changed the same
station's settings first.

The gates cannot control the isolated off-peak hot-water station, and gated
stations must have an assigned output device. Remove a station's gate with
`ungate 17`, or everything with `unassign`, while the controller is stopped.
The settings live beside the main settings file in `settings.json.sungrow.json`.

## Optional per-station current limits (Tapo stations)

Each Tapo-backed station can have a **current limit in amps**, edited on the
station's card in the phone app under **Current limit settings** (blank = off,
up to 16 A). While the station is running, the controller reads the plug's
current about every 20 seconds; two consecutive readings above the limit stop
the station and latch a station fault with the reason (for example "Stopped:
drew 12.43 A, above this station's 11 A limit"), shown on the station card and
recorded in history. **Retry station** confirms OFF before it can start again;
other stations are unaffected.

This is load supervision, not electrical protection: detection takes tens of
seconds and depends on the plug answering over the LAN. Breakers, fuses and
the plug's own protection remain the only fast overcurrent devices. The P110M
plug itself is rated 10 A — a limit above that exceeds the plug's rating. An
unreadable plug neither trips nor resets the count: unknown current is not
treated as a breach. Brief motor inrush at start-up does not trip the limit
because a single high reading is never enough. Garden stations 1-8 switch
through the Waveshare relay board, which measures nothing, so they cannot
have current limits without added metering hardware.

## Optional fault email notifications and the Settings page

The phone interface has a **Settings** button on the home page. It gathers the
user-changeable items in one place: fault email notifications, per-station
continuous reminders and current limits, and a shortcut to the solar inverter
settings. Hardware wiring (plug assignment, relay boards, the inverter address)
and all credentials deliberately stay on the controller's command line.

Fault emails cover controller faults, garden group faults and station faults —
including current-limit trips. SMTP server details are entered privately on
the controller and are never shown in, or accepted from, the web interface:

```sh
.venv/bin/python notifications.py credentials   # host, port, ssl/starttls, login, sender
.venv/bin/python notifications.py test          # send a test email now
```

Restart the controller service after saving SMTP details. Recipient addresses
(up to 10) and the on/off switch are then edited in the phone app's Settings,
applied live and recorded in history; a **Send test email** button confirms
the path end to end. Faults within a short window are batched into a single
email, and at most one email per minute is sent. A failed send is logged and
shown in Settings and System health — it never stops the controller, and
email delivery is never guaranteed, so do not rely on it as the only
indication of a fault.

## Optional phone control over Tailscale

The optional phone interface lets you check channel status, start a manual
timed run, switch a channel ON until stopped, stop an active channel, or stop all watering from a mobile
browser. It does not replace the background controller. The web server talks
to that controller over its existing private local socket and binds only to
`127.0.0.1`; it cannot be opened directly to the LAN or internet.

The home page shows at least 16 channel positions, or all 24 when configured,
in a compact three-column grid
(two columns on screens narrower than 360 CSS pixels). Each button shows a
channel number, shortened name and text status. Unconfigured positions remain
visible as unavailable. Tap a button to open a dedicated view containing only
that channel's full name, status and controls, plus **Back to all zones** and
the compact **Stop Everything / Stop Garden / Stop Appliances** row. The
phone/browser Back action returns directly to the home grid;
zone visits do not build a trail of screens. At home, press Back twice within
two seconds to leave; the first press displays a reminder that watering
continues. Waiting longer resets the exit confirmation. Leaving returns to the
previous browser page where available; it does not forcibly close a browser tab.
Selecting a channel never starts watering. Only one control panel is open at a
time, and duration/reminder drafts are retained when switching channels.
The duration picker stays open during automatic status refreshes until you
choose a time or dismiss it. Changes affecting that zone's controls (such as
a fault, Rain Pause or a run started elsewhere) still update them immediately.
After choosing a duration, tap **RUN** once to start; leaving the picker does
not rebuild the controls or interrupt the tap.
When RUN is unavailable, the zone page explains why. In particular, Rain Pause
blocks manual watering for non-exempt zones: return to **Back to all zones**
and turn Rain Pause off if watering is intended. Schedule-group pauses are
separate and do not override Rain Pause.
Channel 8 shows automatic pump status rather than independent run controls.
The zone view has four **Not Paused / Paused** schedule-group buttons matching
the desktop. Each applies to its numbered Start/Stop group across all weekdays,
not other groups, other zones or manual runs. Paused buttons are red. Unpausing
waits for the next scheduled start rather than resuming the current period.
Changes save immediately and reject stale edits from another window.
Reminder settings expand only when needed.
The three stop buttons sit **three across**, with smaller text and at least
44 CSS pixels of tap height, on both home and station pages.
**Rain Pause** and the running summary stay above the home grid.
The group-health line distinguishes garden faults from individual appliance
faults. A faulted ordinary appliance has **Retry station (confirm OFF)**; its
RUN controls are disabled until that explicit retry succeeds. Working stations
remain usable. A garden fault requires checking the hardware and restarting
the controller; appliance controls remain available.
Rain Pause changes require confirmation and preserve saved zone exemptions.
Activity history opens in its own view only when its home-page button is tapped.
Events are fetched only while requested, not automatically at sign-in. Filters,
Older/Newer and Refresh remain available; Back returns directly to the home grid.
Recording continues in the controller regardless of whether the log is open.
Backup is in an expandable section; backup opens
automatically during a restore hold so the resume control remains discoverable.

If the page ever appears plain white with basic text and no normal colours or
layout, reload it to request the stylesheet again. If it persists, check Tailscale
connectivity and the phone service before changing settings. Refreshing the page
does not stop equipment. After a phone-service restart, sign in again.

Install and sign in to Tailscale on the controller PC and Android phone using
your tailnet account. Tailscale Serve requires HTTPS certificates to be enabled
for the tailnet; its first-use flow can prompt you to enable them. Keep the
tailnet access policy restricted to people and devices you trust.

From the project folder, create the additional web password and start the
optional user service:

```sh
mkdir -p ~/.config/garden-sprinkler-controller ~/.config/systemd/user
chmod 700 ~/.config/garden-sprinkler-controller
python3 -c 'import secrets; print(secrets.token_urlsafe(36))' > ~/.config/garden-sprinkler-controller/phone-password
chmod 600 ~/.config/garden-sprinkler-controller/phone-password
cat ~/.config/garden-sprinkler-controller/phone-password
cp garden-sprinkler-phone.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now garden-sprinkler-phone.service
```

The password file must be owned by your account, have mode `0600`, and contain
at least 4 characters. A long generated password is recommended; a short PIN
is easier to guess and should only be used with trusted Tailscale devices.
After five incorrect attempts within five minutes, new sign-ins are blocked
until the failed attempts age out of that window. This limit is shared across
all phones; already signed-in sessions continue to work.
The `cat` command prints the generated password so you
can save it in a password manager and enter it on the phone; keep it private.
The web interface also requires this password even when accessed from the
tailnet.

To change it, edit `~/.config/garden-sprinkler-controller/phone-password`,
keep its permissions at `0600`, and run
`systemctl --user restart garden-sprinkler-phone.service`. This signs out
existing phone sessions without restarting the sprinkler controller.

Publish the loopback-only web server to your tailnet with Tailscale Serve:

```sh
tailscale serve --bg 8765
tailscale serve status
```

Use the HTTPS `https://<computer>.<tailnet>.ts.net` URL shown by the status
command in Chrome on the Android phone, with Tailscale connected. The browser
will ask for the phone-control password. Tailscale Serve is tailnet-only; do
not use Tailscale Funnel or configure router port forwarding for this service.

An optional **Garden Sprinklers Android launcher** provides a single home-screen
icon for checking the private page, opening Tailscale if needed, and checking
again when you return. It opens the existing controls in your normal browser;
it does not store passwords, sign in automatically or send sprinkler commands.
See [Android launcher installation and build instructions](android-launcher/README.md).

Choose **10 minutes**, **30 minutes**, **1 hour**, or **Custom**, then press
**RUN**. For Custom on phone or desktop, enter minutes (for example `30` or
`90`) or append `h` for hours (`2h`, `2.5h`, `0.5h`). Uppercase `H` and
surrounding spaces are accepted. Without `h`, the number means minutes.
The summary shows the interpretation: `2.5h` is **2 hours 30 minutes (150 minutes)**.
The result must be 1–1440 whole minutes (up to `24h`); fractional-minute
results are rejected, never rounded. Saved per-channel maximums still apply.
The default is 10 minutes.
The computer can set an optional per-channel maximum; requests above it are rejected.
**RUN UNTIL STOPPED** requires confirmation and has no automatic time limit.
While active, its button turns blue and reads **Now running until stopped**;
use the separate **STOP** button to end the run.
For channels 1-7 it is offered only when the channel's master pump exclusion
has been saved on the home computer. Independent appliance channels do not need that
exclusion. It is disabled when a manual maximum is set. The controller rejects
continuous starts that violate these requirements. Removing a primary channel's
exclusion stops its active continuous run instead of turning on the pump. Rain Pause exemption
is a separate setting and is not required unless Rain Pause is enabled.
It continues if you close the page, sign out, or disconnect your phone.
Use **STOP**, the relevant group stop, or **Stop Everything** to end it.
Per-channel master pump exclusions
and Rain Pause exemptions apply to both options: pump-excluded channels do
not start the pump, and Rain Pause stops/blocks non-exempt channels.
Manual **Until stopped** runs are not saved and do not resume after controller restart;
hardware faults stop the affected garden group or appliance station, not
unrelated outputs.
Saved schedules may independently start after a restart. If remote access
is lost, use the computer's desktop controls to stop the channel.

Restart both the controller and phone services and reopen the desktop app when
installing this change. Restarting the controller attempts to turn all outputs
off; active saved schedules may start again, but manual runs do not resume.
Choose a safe time to restart. Manual timers are disabled until the updated
controller is running. Settings saved by the updated app use version 11 or 12 and cannot
be read by an older controller. Service
protocol 2 represents continuous remaining time as JSON `null`, and older
desktop processes will report an incompatible service until reopened.
The phone's continuous button is disabled until the updated controller runs.
Channel 8's
master pump remains automatic and cannot be manually switched independently.
The phone interface is unavailable when the PC or its Tailscale connection is
offline, but this does not stop the sprinkler controller or its schedules.
To disable phone access, run `tailscale serve reset` and then
`systemctl --user disable --now garden-sprinkler-phone.service`.

## Optional second relay board (channels 9-16)

The desktop's **Channels 1-8 / Channels 9-16** selector switches between banks.
Without a second board configured, channels 9-16 are labelled **Board 2 not
configured** and cannot be run or edited. No second-board network requests are
sent, and the original board continues operating normally.

To enable them, give a second compatible eight-channel board its own IP address,
check it read-only with `.venv/bin/python waveshare_relay.py --host 192.168.0.100`
(replace this example IP with the actual address), then run:

```sh
systemctl --user edit garden-sprinkler.service
```

Add an override, retaining any existing primary-board/configuration arguments:

```ini
[Service]
ExecStart=
ExecStart=%h/Documents/garden-sprinkler-controller/.venv/bin/python %h/Documents/garden-sprinkler-controller/service.py --second-host 192.168.0.100
TimeoutStopSec=60
```

Optional arguments are `--second-port` (4196), `--second-slave-id` (1), and
`--second-timeout` (1 second). Defaults are independent of the primary board's
options. Then restart the service and reopen the desktop:

```sh
systemctl --user daemon-reload
systemctl --user restart garden-sprinkler.service
systemctl --user status garden-sprinkler.service --no-pager
```

App channels 9-16 map to physical relays 1-8 on the second board. They support
names, schedules, autosave, manual operation, and Rain Pause exemptions just
like other zones, but **never operate channel 8's master pump**. Channel 8 serves
only zones 1-7. Daily and weekly overviews include configured second-board channels.
New second-board schedules start disabled. Settings for either board count
are saved in version 11, including per-zone master pump exclusions, manual limits,
optional continuous-run reminders, appliance 24/7 routine mode and random override.

To disable the second board, stop the service while it is still reachable
(so its outputs can be switched OFF), remove its `--second-*` arguments, and
restart. Stored names and schedules for channels 9-16 are preserved but ignored
until configured again. Restoring the second board can immediately resume its
active saved schedules. Removing configuration does not switch off an unreachable
or disconnected board.

A configured board failure is **not** treated as an absent optional board:
primary-board faults stop the garden group; secondary-board command failures
fault the affected appliance station, and a failed secondary-board status read
faults stations 9-16. Neither group's hardware faults stop the other group.
Check the hardware and logs before restarting. Device ownership locks cover
both endpoints, preventing another service instance from owning either board.

## Your Waveshare relay

The supplied device-settings screenshot confirms:

| Setting | Value |
| --- | --- |
| IP address | `192.168.0.99` |
| TCP port | `4196` |
| Work mode | TCP Server |
| Transfer Protocol | None (Modbus RTU-over-TCP, **not** Modbus TCP framing) |
| Internal serial configuration | 115200, 8 data bits, no parity, 1 stop bit |

Leave the board settings unchanged. Zones 1-7 map to relays 1-7 (coil addresses
0-6). Relay 8 (coil address 7) is reserved for the master pump.

The [manufacturer's protocol documentation](https://www.waveshare.com/wiki/Modbus_POE_ETH_Relay_(B))
shows slave address **1** in its examples. A read-only status request to your
relay at `192.168.0.99:4196` confirmed that slave ID **1** responds and all eight
relays reported **OFF**. No relay write commands were sent during this check.

First run a **read-only** status check from a computer on the same LAN. This
command needs only Python, not Tk or any third-party packages:

```sh
python3 waveshare_relay.py
```

If address 1 does not respond, optionally discover a responding slave:

```sh
python3 waveshare_relay.py --discover
```

Discovery only sends function 01 (read eight coil states), tries addresses 1–247,
and stops at the first valid response. It does not send writes or change settings.
It can take several minutes if the device is not responding. Cancel with Ctrl+C.
If no address responds, check network access, relay power, and port/protocol
settings; a failed scan does not establish that the slave ID is wrong.

Open the service-connected desktop:

```sh
.venv/bin/python app.py
```

The service connects to `192.168.0.99`, port `4196`, slave ID `1`. Service startup
attempts OFF on configured outputs and verifies normal synchronous commands.
When 16 or 24 outputs are configured, an unreachable appliance faults only its station;
a garden hardware failure latches the garden group, not working appliances.
Off-peak hot-water OFF is requested and confirmed asynchronously.
Saved routines that are scheduled now can start on healthy outputs, except
zones included in Rain Pause or blocked by a restore hold.
Exempt zones can therefore energize a valve immediately on service start.
The **Read Relay Status** button queries and displays the
device-reported logical states through the service without intentionally changing
them. A failed explicit read triggers the affected group/station fault policy,
which can send safety OFF commands. This is different from the non-fault-latching
telemetry reads in Show Tapo Details. Isolated hot-water state comes from its
background worker's last confirmation, with a separate confirmation timestamp.

There is no simulation mode or direct-hardware fallback. If the service is
unavailable, the app displays an explicit error. If connection is lost while
open, it marks status unknown, disables watering controls and retries its local
connection every second. The service may still be watering while disconnected.
Request timeouts are not retried: a command may have succeeded before its reply
was lost. Status polling reconciles the result.
The local Unix socket is private to the user (mode 0600); there is no network
control listener. File locks prevent duplicate service owners using the same
configuration or relay host/port. Only one desktop app can run per Linux user,
even with a different `--socket` argument. A second launch displays an
"already running" message and exits without connecting to the controller.
The desktop lock is released automatically when its process exits, including
after a crash; the lock file may remain and should not be deleted to bypass it.
A frozen desktop still holds its lock: close that desktop process before
reopening, leaving the controller and phone services running independently.
This prevents duplicate desktops; it does not detect or repair a hang.
Saving stale edits is rejected rather than overwriting another client's changes.

The network adapter in [waveshare_relay.py](waveshare_relay.py) uses RTU CRC16,
checks response addresses, functions, CRCs, write echoes, and coil readback.
Requests use a fresh TCP connection and a bounded transaction timeout (default
1 second, configurable with `--timeout`, maximum 10). ON commands are never
retried or treated as successful after a timeout; fault handling attempts OFF
within the affected garden group or appliance station instead. Coil readback confirms the
device's reported logical state, **not** valve movement, water flow, or contact
integrity. Other programs and the board's digital inputs can change outputs;
use command-compatible, non-linkage relay modes and avoid competing controllers.

Hardware communication errors follow the garden/appliance fault policy above.
An eight-output controller stops the whole garden; with 16 or 24 outputs the groups
are isolated. The app shows affected group/station faults and uncertain output
states. Stop Everything remains available to attempt OFF commands. Requests are synchronous:
the GUI may pause during network operations; a failed all-channel OFF sequence
can take up to sixteen transaction timeouts with two boards, plus connection overhead. A successful
write also requires a separate readback transaction.

## Using the controller

- The selected channel status shows whether the output is commanded ON or OFF,
  its run source, an approximate end time for timed runs, and the next saved,
  enabled, unpaused scheduled start. The next start is a schedule prediction,
  not a guarantee: Rain Pause, STOP suppression, faults, edits or another run may
  prevent it. The phone shows the same information for each channel; schedule
  times use the controller's local time. If status cannot be obtained, the
  interfaces show the output as unknown, not OFF.
- **Activity** on the desktop and **Activity history** on the phone show recent
  controller-recorded starts, stops and reasons, including manual timers,
  schedules, Rain Pause, group stops, Stop Everything, startup, shutdown and faults. Browse older
  pages or refresh to see new events. Newest events appear first, with dates and
  times shown as DD/MM HH:MM in the controller's local time at the event.
  Channel events show their channel number and name; system-wide events are
  labelled **System**. The most recent 1,000 events persist in
  `settings.json.activity.sqlite3` beside the settings file. History begins only
  after this version starts; it cannot reconstruct earlier activity. Readback
  reflects the relay's reported logical state, not actual lamp, fan or valve
  operation. Events may be missing after a crash, device disconnect, or storage
  failure; a history warning is shown and logged if recording fails. A history
  error does not stop relay control. Standalone direct-hardware desktop mode
  does not record history; the normal background service is required.
- **Daily Schedule**, above the editor, opens a weekday table of the selected
  channel bank's configured garden periods sorted by start time. It includes live unsaved edits
  (clearly labelled), excludes the master pump, and can hide disabled routines.
  Select a row to open its relay settings. Amber warnings flag identical starts
  and overlapping periods across enabled relays; adjacent end/start times are
  not overlaps. These are advisory only and do not block saving: when two
  enabled, unpaused schedules overlap, both relays can run at the same time.
  Watering is not queued sequentially; the shared master pump runs for their
  combined demand.
  Incomplete/invalid pairs remain visible with an explicit warning and are not
  fully conflict-checked. Rain Pause and stale service status are labelled;
  the overview shows configured times, not current relay outputs.
- **Weekly Overview**, beside Daily Schedule, shows the selected bank's garden relays against
  all seven days at once. Each day cell lists all four numbered start-stop
  periods (unused periods show `--`). Bright red text and `!` flag same-start
  or overlapping periods on both affected relays; red cells flag invalid or
  incomplete pairs. Click a garden or cell to open its settings. Both windows can remain open together and update as you edit.
  Both support hiding disabled routines, label unsaved edits, and exclude the
  master pump. Comparisons are within the same weekday, not across days.
  Both overviews follow the channel-bank selector, including
  while already open, and identify the displayed bank in their summary.
  Channel numbers and navigation retain their original identities (appliances are
  not renumbered). Conflict warnings still compare all configured enabled
  garden relays, including the other bank.
- The compact opening window is 940 x 760, with a minimum size of 940 x 620.
  One **RUN ZONE / STOP THIS ZONE** button handles timed watering and stopping.
  Stop Everything, separate garden/appliance stops and Save Settings remain in the
  footer. At smaller
  heights, scroll the configuration panel to reach lower fields using the mouse
  wheel over the panel (including on Linux) or the side scrollbar;
  the watering controls and Rain Pause remain visible outside that panel.
- Select each garden zone (1-7) on the left, edit its **Relay / Garden Name** at the
  top of the settings panel (up to 40 characters); valid changes save automatically
  about one second after you stop editing.
  The custom name appears beside that relay in the left-hand list and is saved
  separately for each relay.
  The selected channel's panel also explains its master pump and Rain Pause
  settings and provides switches below the schedule. The summary marks changed exclusions
  as unsaved until applied. Appliance channels 9-24 show pump independence rather than a
  pump switch; the sidebar controls remain available.
- Enable its routine, then set up to **four independent watering windows for
  each weekday** in the daily schedule. Matching start/stop pairs use muted
  blue, green, amber, and purple backgrounds to distinguish the four windows.
  Enter each start and stop in **24-hour time**, using **HMM** or **HHMM**
  (for example **815**, **0815**, or **0600**); **HH:MM** such as **08:15**
  is also accepted. Times display in **HH:MM** format. Leave both fields blank
  to skip a window; if you enter one
  time, its matching start or stop is required. Window numbers are independent:
  enter them in any order, but do not overlap windows within one zone. Windows
  cannot cross midnight. Each **Start** heading has its own **Not Paused / Paused**
  button directly below it. **Paused** has a red background and pauses that
  numbered Start/Stop group for this zone across all weekdays, preserving its times.
  Other groups, other zones and manual runs are unaffected. Once applied, pausing
  stops a scheduled run in that group; unpausing skips the currently active
  period and waits for its next scheduled start.
  Valid changes save automatically about one second after you stop editing;
  Save Settings applies them immediately. Group pauses are saved with the
  schedules, including in backups and timetables, and survive restarts.
  There is no whole-zone pause button below RUN ZONE or on phone channel cards.
  The former `settings.json.zone-pauses.json` sidecar is no longer used.
  Restart the updated controller service and reopen the desktop after this update.
  Red borders identify the time fields for overlapping windows. Clicking a
  conflicting Stop field opens an acknowledgment popup with the conflicting groups.
  Enabled routines need at least
  one complete time window; a different weekday can have different times.
- To reuse a day's schedule, choose that weekday in the menu above the schedule
  and check **Copy selected day's times to all days**. This copies all four windows
  once; each day remains independently editable afterward.
- The zone editor opens in **one day view**, showing today's single row with all
  four Start/Stop pairs. Use the weekday dropdown to display another day.
  **See week view** displays all seven rows; **See one day view** returns to the
  selected day. Your day and view selection stay the same when switching zones
  during the current app session. Switching days or views never changes times,
  copies settings, or triggers a save; hidden days are still validated and saved.
  Switching channel banks also switches the editor to the first channel in the
  newly selected configured bank, so its schedule and run controls match the bank.
- Older version 1, 2, 3 and 4 settings are migrated in memory, preserving existing
  weekdays and times in their original windows and leaving new windows blank.
  Existing zones remain included in Rain Pause. Version 5 and 6 settings also
  load without losing either board's configuration. Master pump participation
  is unchanged by migration; version 7 settings also load with no manual limit.
  Version 8 loads with reminders disabled. Version 9 loads with 24/7 mode off;
  version 10 loads with random override off. Version 11 is written on the next save.
- Validation updates while typing. Valid edits are saved and applied
  automatically about one second after you stop editing, across **all stored zones
  and the preserved channel 8 settings**. Incomplete or invalid settings are
  not saved; fix the validation issue to resume autosaving. The **Save Settings**
  button remains available to save immediately. Closing prompts to save or
  discard any remaining unsaved changes.
- **Timetables** saves and loads named schedule profiles, such as **Summer** and
  **Winter**. Choose **Save current as...**, enter a name (1-40 characters), and
  confirm before replacing an existing profile. The window follows the
  channel-bank selector and clearly labels its group.
  Saving/loading affects only that group's eight channels; the other group's
  saved schedules, selected profile and recovery timetable remain unchanged.
  Groups can use the same profile name independently. Valid pending edits
  in the selected group are saved first; invalid edits in that group must be fixed.
  Pending edits in the other bank remain untouched (ordinary autosave still applies).
  Profiles contain the group's weekday times, routine enabled state,
  and paused-window flags. They do **not** change zone names, relay/board
  configuration, Rain Pause or pump exclusions, or global Rain Pause.
  Select a profile and choose **Load selected timetable**. After confirmation,
  settings are saved and applied immediately: scheduled relays may start or
  stop in that group, but existing manual/test runs retain their timers. The group's current timetable
  is saved automatically as **Before last load**; loading that recovery profile
  swaps it with that group's current timetable, allowing independent undo.
  The Timetable button, footer, and dialog show the selected profile and **modified** when its
  timetable has changed. Long names are shortened on the button; the dialog
  shows the full name. Normal autosave does not overwrite named profiles;
  save under the same name explicitly to update one. Preserved channel 8
  schedules and unconfigured second-board schedules are included but remain
  inactive. Switching seasons is manual, not automatic.
  Profiles are stored beside the settings file as
  `settings.json.timetables.json`; include it with the settings and Rain Pause
  files when backing up or moving computers. A missing file means no profiles;
  a corrupt file prevents startup rather than silently discarding profiles.
  Older version-1 files are read without changing their schedules: eight-channel
  profiles go into channels 1-8; sixteen-channel profiles split into both groups
  retaining their names. Profile saves use format 2, or format 3 when the
  channels 17-24 group contains profiles.
  Older app/service versions cannot read this format; update both together.
  Full-system backups cover all configured banks and include this named-profile file.
- Red indicates a commanded/confirmed energized relay, bright green an enabled
  schedule that is active at the current time, and grey no current watering
  window. A faulted garden group or ordinary appliance has a pale-red status dot.
  Isolated hot water has an amber dot while unknown or awaiting confirmation,
  red for confirmed ON and grey for confirmed OFF. Always read the status text;
  colours alone are not proof of electrical state.
  Sidebar schedule status uses the **saved/applied** routine.
- **RUN ZONE** runs the selected zone for the chosen duration, regardless
  of whether a routine is enabled. During Rain Pause it can run only for zones
  marked with **R-** in the left sidebar. Its button becomes **STOP THIS ZONE**
  whenever that zone is watering. Choose 10 minutes (default), 30 minutes, one
  hour, a custom duration from 1 to 1440 minutes, or **Until stopped**. Continuous
  operation requires confirmation, and channels 1-7 also require a saved pump
  exclusion. Independent appliance channels do not. The duration
  selector is to the left of the run button; choosing a duration does not start
  a run. For **Custom**, enter minutes or hours (for example **30** or **2.5h**)
  in the box that appears, then press
  **RUN ZONE**. A summary shows the selected duration before starting.
- **Running** on the desktop opens a live list of active channels, their source
  and approximate end time. The phone displays the list above the channels.
  The list reports controller state, not proof of physical device movement.
- **Backup** now creates an **encrypted full sprinkler-system backup**, on desktop
  and phone, rather than a settings-only JSON export. It includes all banks'
  saved settings and group pauses, all named timetables and selections, Rain Pause,
  relay connection details, Tapo assignments and credentials, the standard
  `phone-password` file beside settings, activity history, installed user service
  units/drop-ins, requirements and application source fingerprints.
  Unsaved desktop edits and active/manual runs are not included. Save edits first.
  This is application recovery, not an Ubuntu image: reinstall this repository and
  its requirements on a replacement computer; OS packages, the app executable,
  router/network settings, TLS/Tailscale configuration and unrelated OS secrets
  are not included. The separate raw telemetry readings are **not included**;
  saved electricity rates, yearly totals and their accounting checkpoints are
  exported separately into the encrypted archive.
  The device-bound hot-water `off_peak` mapping flag is included.
  The experimental requirements file and virtual environment must be retained
  or recreated separately when the controller uses `.venv-tapo`.
  - Choose a **separate backup password of 12–1024 characters**. Several unrelated
    words work well. Enter it twice; **Show password** lets you check typing.
    It is not your Tapo or phone sign-in password. Store it in a password manager
    or a safe place separate from the backup. **Lost backup passwords cannot be
    recovered.** Neither password nor unencrypted backup contents are logged.
  - Keep the `.sprinkler-backup` file on another device. Files use authenticated
    AES-256-GCM encryption with a random salt/nonce and scrypt key derivation
    (N=32768, r=8, p=1). Exported and recovery files are user-only, mode `0600`.
  - Restore asks for the original backup password, validates all sections and
    previews what will be replaced before asking for confirmation. A wrong
    password, damaged archive or stale settings revision changes nothing.
    Old unencrypted settings-only JSON exports are not full-system backups and
    are rejected with an explicit message; retain them for manual settings recovery.
  - Before applying, an encrypted **before-restore recovery backup** is saved beside
    settings. It uses the **same password as the archive being restored**.
    All outputs are stopped before changes and a separate, persistent **restore
    safety hold** blocks schedules and manual/test/continuous runs, even Rain
    Pause-exempt plugs. A partial disk/write failure leaves the hold active and
    reports a fault; use the recovery backup to recover saved configuration.
  - Restart both services and reopen the desktop after restoration:
    `systemctl --user restart garden-sprinkler.service garden-sprinkler-phone.service`.
    Restarting never clears the hold. Inspect device assignments, schedules and
    Rain Pause, then explicitly select **Backup > Resume operation after restore**
    (or **Resume operation** on the phone). Resuming may start a current schedule
    immediately. No previous manual runs/countdowns are recreated.
  - Restored relay settings are read from the `.connections.json` sidecar and
    take precedence over command-line relay connection flags. Service units are
    saved as **reference copies**, not installed or executed automatically:
    usernames, installation paths, socket paths, custom environment variables
    and ports need review on another computer. The
    `.restored-service-config/RECOVERY.txt` directory alongside settings contains
    the setup guide, unit/drop-in copies and version fingerprints. Phone credentials
    at the standard location are restored; after the phone service restarts,
    sign in with the password saved in that backup. Custom `--password-file`
    locations outside the settings directory are not collected: copy the restored
    standard password file there or adjust the service flag before restarting.
    Custom externally referenced secret files and network configuration need
    separate recovery. Backup never exports phone session cookies.
  - If the controller cannot start (or you are rebuilding on another computer),
    use the offline recovery tool after installing the app dependencies:
    `systemctl --user stop garden-sprinkler.service`, then
    `.venv/bin/python system_backup.py restore /path/to/file.sprinkler-backup --config /path/to/settings.json`.
    It prompts for the password without echoing it and requires typing `RESTORE`.
    It refuses to modify a configuration owned by a running controller and keeps
    the safety hold active. Offline disaster recovery does not create another
    before-restore archive; keep your original and the automatic recovery file.
    Use `inspect` instead of `restore` to check a backup without changing settings.
- Activity history can be filtered by channel, system events or faults; older
  years appear with the date. A lost connection means output states are unknown.
- Each channel can have an optional continuous-run reminder (1-1440 minutes),
  set below its desktop schedule or on its phone card. When a continuous run
  reaches that duration, an on-screen notice appears while the interface is open.
  The notice does **not** stop equipment or notify a closed app/page. Manual,
  test and scheduled runs do not trigger this reminder.
- Below the schedule, **Maximum manual run** optionally sets a per-channel limit
  of 1-1440 minutes; blank means no per-channel maximum. It applies to timed
  manual and test runs, not schedules. Requests exceeding it are rejected and
  Until stopped is unavailable. Adding or lowering a saved limit stops an active
  manual/test/continuous run; scheduled runs are unaffected. The limit must be
  saved before starting a manual run. Timetable profiles do not change it.
- **RAIN PAUSE** in the left sidebar stops scheduled and manual watering for
  included zones. Click **R** beside a zone number to exempt that zone; **R-**
  marks an exempt zone and turns red while Rain Pause is on. Exempt zones keep
  their schedules and can be watered manually during Rain Pause. Click **R-**
  again to include a zone. Zone exemptions save automatically with other valid
  settings. Rain Pause itself saves immediately; pending valid edits are saved
  first, and invalid edits must be fixed before enabling Rain Pause. Pause state
  survives restart. Turning it off asks for confirmation: a currently
  active saved routine may start immediately for its remaining time. Previous
  Stop This Zone/group-stop/Stop Everything suppression still applies; an interrupted manual
  run does not restart.
  Pause state is stored beside the selected settings file, with
  `.rain-pause.json` appended to its name (normally
  `settings.json.rain-pause.json`); include this file in backups.
  A missing pause file means not paused. An invalid file prevents startup;
  a settings-save failure can stop both groups, while a relay failure follows
  the garden/appliance fault policy.
- **STOP THIS ZONE**, the two **group stop** controls and **Stop Everything**
  send OFF requests immediately and suppress the affected stations' currently
  active automatic watering window(s) until they end. Group stops leave the other
  group's runs and schedule windows untouched. Network timeouts can delay OFF;
  an unreachable output is never guaranteed OFF. Later scheduled windows
  that day are unaffected. Another manual run can still be started, unless
  Rain Pause is on for that zone.
  For timed windows, suppression is not persisted: restarting the service or PC during a saved
  window starts that routine again unless Rain Pause is enabled for that zone. Closing or
  reopening the desktop does not clear suppression. Without random override, stopping
  a saved 24/7 routine disables it persistently until explicitly re-enabled. Stopping
  a random window instead preserves the saved routine and suppresses that random
  window across restarts.
- A manual watering run replaces that zone's current scheduled run; when the
  timed override ends, the timed routine does not resume in the same window.
  Random mode instead starts a new random OFF period after the manual run.
  Disabling a routine and saving stops its scheduled run, but does not cancel
  an independent manual run; use **STOP THIS ZONE** for that.

## Channel 8 master pump

Channel 8 is labelled **Master Pump**. It automatically switches ON whenever
any non-excluded garden zone (1-7) is running, whether scheduled or manually. It has
no independent schedule or watering control. Its red sidebar dot indicates
the commanded/confirmed pump ON state.

Beside each zone's Rain Pause control is a separate **P** pump control.
For channels 1-7, click it to switch between **P** (uses the pump) and
**P-** (excluded from the pump). A saved exclusion is highlighted red.
This setting autosaves independently of the Rain Pause exclusion: an excluded
zone still runs its schedule and manual watering, but does not start or keep
the pump running. If another non-excluded zone is running, the pump stays on.
Changing only the pump exclusion during a run updates pump demand without
restarting or cancelling the zone. Channel 8 and appliance channels 9-24 have no pump
exclusion control; appliance channels are already independent of the pump.

The app opens the first zone valve before starting the pump. The pump stays ON
while non-excluded zones on channels 1-7 are running and stops before their last valve closes.
Startup, Stop Garden, Stop Everything, garden fault shutdown and normal service
shutdown attempt pump OFF before the garden valves. Stop Appliances and
appliance faults do not change pump demand. Rain Pause keeps the pump on only when a
Rain Pause-exempt, pump-using zone on channels 1-7 is running.
There are no added valve-travel or pump delays;
command order is not proof that a physical valve has finished moving.
Failed garden ON commands stop the garden group and attempt its outputs OFF;
appliances are not stopped. Shared controller failures can still stop both groups.
Communication failures can prevent OFF commands from reaching the device.

The original channel 8 name and schedule are preserved in settings but ignored
in pump mode. To restore eight independent garden zones, stop the service and set
`MASTER_PUMP_CHANNEL = None` near the top of [controller.py](controller.py),
then restart the service. The nearby comment explains this switch; the original scheduling
and editing logic remains available, rather than being deleted. Restoring
eight-zone mode also restores any enabled saved channel 8 routine, which may
start immediately. Review it before restoring that mode.

Use a suitably rated pump contactor where required; do not assume the relay
contacts can handle a pump's motor starting current. Have mains wiring and
protection checked by a qualified electrician. Software does not replace
independent dry-run, pressure, overload, or emergency-stop protection.

## Timing and operational limits

The service must be running and the computer awake for schedules to run. It checks
outputs every 250 ms when idle; network operations can delay these checks.
Start/stop actions do not have real-time precision. It uses the operating system's **local time and
weekday**. Starting the service during a scheduled window runs only its remaining time;
missed windows are not replayed.

Routine runs end at their stop time or their originally calculated elapsed-time
deadline, whichever occurs first. Manual/test durations use a monotonic clock.
This prevents a backwards wall-clock adjustment from extending an active run.
Clock changes and daylight-saving transitions can shorten or skip watering; this
is not a timezone-aware scheduling service. Multiple zones may run simultaneously;
the master pump follows the combined demand of channels 1-7 only. There is no sequential queuing
or flow/pressure monitoring.

Normal service shutdown attempts OFF on all configured outputs; isolated hot water
uses its bounded shutdown reconciliation. Closing the desktop
leaves watering running. A killed service process, network
failure, sleeping computer, or frozen event loop cannot guarantee shutdown.
**Timers are software-only; they do not program a hardware auto-off or watchdog.**
Use normally-open contacts and an independently designed hardware cutoff. Test
with valve power disconnected first; verify correct channel mapping, command
mode, readback, and shutdown before connecting actual valves. Never rely on the
app alone to prevent flooding or protect a pump.

## Code layout

The UI and scheduling code use the `RelayBackend` protocol in
[controller.py](controller.py).

- [app.py](app.py): dark-mode desktop service interface.
- [service.py](service.py): sole hardware owner, headless scheduler and local IPC.
- [service_client.py](service_client.py): desktop snapshots and control requests.
- [garden-sprinkler.service](garden-sprinkler.service): boot/logout systemd user unit.
- [controller.py](controller.py): schedule engine, timed overrides, JSON persistence.
- [waveshare_relay.py](waveshare_relay.py): RTU-over-TCP adapter and read-only
  status/discovery command.
- [tapo_plugs.py](tapo_plugs.py): verified P110M transport, private setup/mapping
  and opt-in hot-water reconciliation.
- [tapo_details.py](tapo_details.py): read-only telemetry and persistent
  five-minute measurements.
- [sungrow_inverter.py](sungrow_inverter.py): read-only Sungrow Modbus TCP
  reader, generation-gate hysteresis and setup command.
- [current_guard.py](current_guard.py): per-station current supervision for
  running Tapo stations.
- [notifications.py](notifications.py): private SMTP setup and batched fault
  email notifications.
- [energy_ledger.py](energy_ledger.py): permanent yearly counter totals, tariff
  accounting and validated backup checkpoints.
- [activity_history.py](activity_history.py): bounded event history and selectable
  requested/confirmed timelines.
- [phone_server.py](phone_server.py), [phone_ui.html](phone_ui.html),
  [phone_ui.css](phone_ui.css) and [phone_ui.js](phone_ui.js): authenticated
  phone interface and compact group-stop controls.
- [system_backup.py](system_backup.py): encrypted application backup and
  fail-closed restore.
- [timetable_profiles.py](timetable_profiles.py) and
  [schedule_overview.py](schedule_overview.py): per-bank profiles and schedule views.
- [test_controller.py](test_controller.py) and
  [test_waveshare_relay.py](test_waveshare_relay.py), and
  [test_app.py](test_app.py), and [test_service.py](test_service.py): automated tests.
  GUI checks require a display and
  use mocked relay writes.
- [test_group_isolation.py](test_group_isolation.py),
  [test_tapo_hot_water.py](test_tapo_hot_water.py) and the other Tapo tests cover
  independent faults, explicit retry, hot-water reconciliation, telemetry and graphs.

## Tests

Install the selected environment's requirements first. The controller, transport,
service, Tapo, phone and backup suites below do not need a graphical display:

```sh
.venv/bin/python -m unittest -v \
  test_controller test_waveshare_relay test_service \
  test_group_isolation test_tapo_hot_water test_tapo_plugs \
  test_tapo_details test_tapo_details_service test_tapo_samples \
  test_tapo_timeline test_phone_server test_system_backup test_continuous_schedule \
  test_activity_history test_history_display test_timetable_profiles test_schedule_overview \
  test_sungrow_inverter test_current_guard test_notifications
```

Tests cover validation, configuration round-trips and failure preservation,
schedule boundaries, weekdays, exact manual/test deadlines, override
suppression, clock rollback, independent zones, and shutdown behavior. Protocol
tests cover vendor CRC examples, fragmented responses, malformed frames, device
exceptions, timeout errors, write/readback validation, and read-only discovery.
A loopback TCP server tests controller startup, manual operation, and shutdown
over real local sockets. Service tests use private local Unix sockets and fake
hardware, including logout-safe client closure, exclusive ownership, restart
state, stale-edit rejection, Rain Pause and fault latching.
Run `.venv/bin/python -m unittest -v` to include GUI checks with a display.
Tests do not contact the physical relay board.
Use `.venv-tapo/bin/python` instead when validating the experimental controller
environment. Group-isolation tests simulate unreachable appliances, failed ON/OFF
and reads, garden/pump faults, independent stop buttons, failed/successful explicit
retries, suppressed missed windows and shared-failure shutdown. UI checks cover
desktop retry and group controls; phone layout has also been checked in-browser
at 320, 360, 412 and 768 CSS pixels, with all three stop buttons on one row,
no horizontal overflow and tap heights of at least 44 CSS pixels.

Before each release, run the non-GUI suite and the desktop GUI suite with a
display, then check phone graphs/navigation at small and wide viewport sizes.
Include midnight/restart continuous-mode checks, persistent Stop, appliance
fault isolation, missing telemetry versus real zero, all history ranges,
incomplete energy totals and health-service failures. GitHub Actions runs all
Python tests with a virtual display and simulated hardware on pushes and pull
requests; physical devices are not contacted. For a release, update VERSION
and all guide formats, commit/push tested source (never private settings),
then create a complete encrypted archive with its commit identifier.
Verify decryption, all file hashes, SQLite integrity and isolated extraction;
check that the restored code can run the simulated tests without starting
services. Do not start restored controllers against real hardware.
