# Mew Machine

A kiosk program that adds a Mew to the party in a Game Boy Pokémon save, using a USB cartridge reader.

This is an unofficial fan project. It is not affiliated with or endorsed by Nintendo, Game Freak, Creatures or The Pokémon Company. The Mew it creates is **not an official distribution**.

## Read this first

**This program changes the save data on your cartridge. Use it at your own risk. A save can be damaged or lost.**

* **Keep a backup.** The program saves the original in `save\_backups` before writing. Copy important backups somewhere else too.
* **Don't interrupt a job.** While it is working, don't remove the cartridge, unplug the reader, close the program or turn off the PC.
* **Interrupted or failed writes are not restored automatically.** If the write itself reports an error, restore the backup by hand (see [Restoring a backup](#restoring-a-backup)). Closing the program during a job also skips its final check. If any error appears after writing has started, check the game before using the cartridge further.
* **Automatic restore is limited.** The program tries it only when the write reports success but the data read back doesn't match. The restore can also fail.
* **"Couldn't re-check" message.** The write reported success but the final check couldn't run. Open the game and confirm the save before relying on it.
* **Check your cartridge.** A weak or dead save battery can cause saves to be lost.
* **Be honest about the Mew.** Don't sell or trade it as an official event Pokémon. Tell anyone using your kiosk that it changes their save.

## Supported games

English versions only.

|Game|Status|
|-|-|
|Yellow|Tested|
|Crystal|Tested|
|Blue|Not yet tested|
|Red|Not yet tested|
|Gold|Not yet tested|
|Silver|Not yet tested|

**Known limitation:** in Gold, Silver and Crystal, Mew is added to the party but this program doesn't mark it as seen or owned in the Pokédex.

## The Mew you get

* Nickname MEW, level 5, knows only Pound
* All DVs 15
* Original trainer GF, ID 22796 (modeled on the Generation I Virtual Console event Mew)
* Gold, Silver and Crystal: holds a Bitter Berry

## What you need

* A Windows PC
* Python 3, installed with **Add python.exe to PATH** if offered
* A cartridge reader supported by FlashGBX, such as GBxCart RW, GBFlash, Joey Jr or Game Bub
* FlashGBX (`python -m pip install FlashGBX`)
* Pillow, optional, for JPG backgrounds and better picture scaling (`python -m pip install pillow`)

## First test

1. In the game, make sure there is an empty party slot, then save.
2. Connect the reader and insert the cartridge. Close the FlashGBX window if it is open.
3. Open Command Prompt in the program folder and run:

```
   python mew\_machine.py --selftest
   python mew\_machine.py --dryrun
   ```

4. The dry run reads the cartridge, backs up the save and runs the checks. It writes nothing to the cartridge. Confirm the game and party count are correct.

## Using the program

Start it with `python mew\_machine.py`, or run `MewMachine.exe`.

1. Insert the cartridge into the reader.
2. Press **START** (click, tap or press Enter).
3. Wait for the trade animation and the result message.
4. Remove the cartridge, then check the game.

The screen returns to the start 15 seconds after a result or error. If you see an error, note it before it clears.

|Key|Action|
|-|-|
|Enter|Start|
|F11|Turn full screen on or off|
|Esc|Leave full screen|

To close the program, wait until no job is running, press Esc, then close the window. Closing it requires a keyboard if it is in full screen.

## Restoring a backup

Backups are in the `save\_backups` folder next to the program you ran. Names look like `20261128-193000-Crystal.sav` (date, time, game).

1. Find the backup made just before the problem. Check that it is for the correct cartridge, especially if several people have used the kiosk.
2. Copy it somewhere safe before doing anything else.
3. Insert that cartridge and run this, using your file's path:

```
   python -m FlashGBX --cli --mode dmg --action restore-save "save\_backups\\YOUR-BACKUP.sav"
   ```

4. Open the game and check the save.

You can also restore the file using the FlashGBX window.

Don't run Mew Machine again on a damaged save before restoring it.

## Other ways to run it

|Command|What it does|
|-|-|
|`python mew\_machine.py --nogui`|Reads and **writes the cartridge** from the terminal|
|`python mew\_machine.py --dryrun`|Checks the cartridge without writing to it|
|`python mew\_machine.py --file my.sav`|Creates `my\_with\_mew.sav` without using a reader|
|`python mew\_machine.py --selftest`|Runs the built-in checks without a reader|

## Settings

The program creates `mew\_machine.ini` next to itself on first run. Restart after editing it. The script and the exe each use the ini file in their own folder.

|Section|Setting|Purpose|
|-|-|-|
|`\[device]`|`read\_command`, `write\_command`|Commands for your reader. Leave both empty for manual file mode|
|`\[device]`|`write\_input`|Answer to type if the write command asks a question|
|`\[pokemon]`|`ot\_name`, `ot\_id`|Trainer name and ID. `ot\_id = random` changes the ID for each Mew and no longer matches the event Mew|
|`\[kiosk]`|`start\_fullscreen`|`true` or `false`|
|`\[kiosk]`|`music`|`true` or `false`|

* 

