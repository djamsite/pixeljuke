<img src="web/icon.svg" width="96" alt="">

# Pixeljuke

A jukebox for your home server: your own albums, free music, radio, and clips of your games.

![A tour: the music library, free music, radio, game boxes that fly out with their clips, the big screen and the themes](docs/tour.gif)

[Watch the tour as a video (MP4)](docs/tour.mp4). The games in it are real classics that their owners made free, see [Games in the tour](#games-in-the-tour). The albums, songs and stations are made up.

## Why it was built

Pixeljuke is made by a retro enthusiast, for everybody who still hears a title screen tune and knows the game before the logo appears.

Old arcade machines had a trick. When nobody played, they played themselves: a few seconds of the game, the high scores, the lights, all to make you walk over with a coin. A collection at home has nothing like that. Hundreds of games sit in a list of file names, and the soundtracks lie in a folder somewhere else. You scroll, you cannot choose, and you close it again.

It started as one small page to bring that trick back. It played clips of the collection one after another, on a screen in the corner of the room. Again and again it showed a game that was long forgotten, and that was the fun of it. Then the soundtracks joined, then radio, then favourites and the phone. It became the page that stays open all evening.

But it was made for one house only. Pixeljuke is the fresh start that anybody can run, and it holds on to what made those machines good:

- **It invites you.** Boxes stand on a shelf with their art facing you, fly out when you rest on them, and show the game moving. No lists of file names.
- **It has things to push and turn.** Sticks, a cross, a big round knob and chunky buttons, in nine looks that nod to the machines we grew up with.
- **It glows.** Big pixels, dot letters and seven moving pictures that dance to the music.
- **The music matters as much as the games.** Game soundtracks, chiptunes, your own albums or a radio station play on while a game runs on the screen.
- **It is yours, like a cartridge on a shelf.** It runs on your own computer, only reads your folders, needs no account with us and sends nothing to its makers.
- **You bring what you have.** RomM is welcome but not needed. A folder with clips will do, and so will music alone.

Put it on the old monitor in the game room, on the TV at a retro night with friends, or on your phone. Press the big button and see what comes up.

## A look around

**Seven moving pictures follow the music**

![Sunset, fire, wave, lava, critters, bars and swirl moving with the music](docs/visuals.gif)

**Turn and push the controls, or use the keyboard**

![Pushing the source stick through the pages, turning the volume, changing the picture](docs/controls.gif)

| Your albums | Your games |
|---|---|
| ![Music library with covers and the player](docs/music.png) | ![Shelf of game boxes with scores](docs/games.png) |
| **A clip on the big screen** | **The card of a game** |
| ![A game clip with its box and facts beside it](docs/bigscreen.png) | ![A box that flew out, with clip, score and text](docs/card.png) |
| **Top 100: what you have, what you miss** | **Radio** |
| ![Top 100 with marks on the games you have](docs/top100.png) | ![Kept stations and the search](docs/radio.png) |

**Nine themes**

![All nine themes, one after another](docs/themes.gif)

**On the phone**

![Music, games and the controls on a phone](docs/phone.png)

All albums, games, stations and boxes in these pictures are made up for this page.

## What it does

- **Music**: plays the albums in your music folder. It never changes them.
- **Free music**: finds albums on the Internet Archive that carry a CC0, CC BY or CC BY-SA licence, and keeps the artist, licence and source with each album.
- **Radio**: searches the public Radio Browser list, or takes the address of a station you know.
- **Visuals**: seven moving pictures in big pixels that follow the music. Push the Picture stick, press a name beside it, or press the screen.
- **No scrolling back**: on a wide window only the list scrolls. The player and the controls stay in place, and the screen grows when you start a game (the boxes that peek out under it, or L, bring the list back).
- **Three screen sizes and full screen**: the controls at the sides shrink to make room, and clips fill the picture. Full screen has a slim bar with all keys under the picture; it hides after three seconds and comes back when you move (with YouTube it stays). Keys: W for wider, F for full screen.
- **Upload**: add albums from the browser, on a computer or a phone.
- **Games** (optional): shows your games as 3D boxes with their scores, and plays their clips and trailers. They come from your own [RomM](https://romm.app), from a folder with clips, or only from the lists of IGDB. Your music or radio plays along: a choice on the picture switches between music, video and no sound.
- **Controls**: sticks, a cross and buttons like on a game controller, for mouse, finger and keyboard, in nine themes.
- **Top 100 and missed games** (optional): the best known games of each console from IGDB, which of them you have, and trailers of the ones you miss.
- **Info cards**: rest the mouse on a game and its box flies out with the facts about it.
- **Favourites**: albums, songs and games, the same on every device.

It works on a phone too, and needs nothing but Docker or Python.

## What you need

| | |
|---|---|
| A computer that stays on | PC, NAS, mini server or a 64-bit ARM board such as the Raspberry Pi 4 |
| Docker with Compose, **or** Python 3.12 or newer | nothing else to install, no database |
| Memory | the container may use up to 512 MB |
| Disk | under 100 MB, plus what you upload (50 GB at most, you can change it) and free albums (10 GB at most) |
| A browser of the last two or three years | on every device that plays |
| Your own music | in a folder, or uploaded in the browser. To start without any, take free music or radio |

Everything else is optional: internet for free music, radio and trailers; RomM or a games folder; a free key from IGDB; a free key from YouTube. No account with us, no ads, no statistics sent home.

## Start with Docker

1. On the page of this repository press **Code**, then **Download ZIP**, and unpack it. Or use `git clone`.
2. Open `compose.yaml` and change `./music` to the folder with your albums.
3. In that folder, run `docker compose up -d --build`. The first time takes longer, because Docker fetches Python.
4. Run `docker compose logs pixeljuke` and copy the setup code.
5. Open `http://<your server>:8130`, enter the code and choose a password.

It works on PCs and on 64-bit ARM boards such as the Raspberry Pi.

**There is no ready image to download, on purpose.** Your own computer builds it from the code you see here, so you do not have to trust a file made by somebody else. The only thing it fetches is the official Python image. If you find a ready Pixeljuke image somewhere, it is not from here.

**To update**, get the new code (keep your own `compose.yaml`), then:

    docker compose build --pull
    docker compose up -d

Do this now and then without new code too: `--pull` brings the newest Python with its security fixes. Your settings, favourites and uploads stay.

## Start without Docker

Needs [Python](https://www.python.org/downloads/) 3.12 or newer, no other packages. Press **Code**, then **Download ZIP** on the page of this repository, and unpack it. On Windows, double-click `start.cmd`. Elsewhere, run `python3 -m pixeljuke`. Then open http://127.0.0.1:8130.

| Setting | Meaning | Default |
|---|---|---|
| `PIXELJUKE_MUSIC` | folder with your albums | `music` |
| `PIXELJUKE_GAMES` | folder with clips of your games, if you have no RomM | `games` |
| `PIXELJUKE_DATA` | settings, free albums and uploads | `data` |
| `PIXELJUKE_HOST` | `0.0.0.0` lets other devices in | `127.0.0.1` |
| `PIXELJUKE_PORT` | port | `8130` |
| `PIXELJUKE_UPLOAD_GB` | room for all uploads together, in GB | `50` |
| `PIXELJUKE_ROMM_HTTPS` | https address of your RomM, for pages opened over https. A secure page may not show pictures and clips from plain http | |
| `PIXELJUKE_HTTPS` | `1` when you open the page over https | off |
| `PIXELJUKE_PROXY` | addresses of your own proxy, with commas between them. Pixeljuke then sees who is behind it, so wrong passwords lock out one visitor and not all | |

## Your albums

One folder for each album. It plays mp3, ogg, opus, flac, m4a, aac and wav, as far as your browser can. Folders inside a folder become a group: `Game Boy/Some Album` shows up under Game Boy. You can change the group on the page of the album. A picture called `cover.jpg` or `cover.png` becomes the cover.

### A big collection

Do not upload it. Let Pixeljuke read the folder it is already in: in `compose.yaml`, put the place of that folder in front of `:/music:ro`, for example `/mnt/nas/music:/music:ro`. Nothing is copied, and Pixeljuke can only read it. A folder on a NAS works when the computer with Docker can open it. New music shows up within ten minutes, or at once with **Sync music** on the Music library page.

### Names and covers

Album, artist, year, song titles and discs are read from the songs themselves (ID3, FLAC, Ogg and MP4 tags). Songs without them are named after their file and folder. Folders named `Disc 1`, `CD 2` and so on become one album. A song that is there as mp3 and as flac shows once.

The cover is a picture named `cover`, `folder`, `front` or `album`, or else the one inside the songs. An album without one gets the box of its game when that game is in your collection, and a drawn cover if not. Your files are never changed: a new name that you give an album is kept in the data folder.

### From the browser

**Upload music** takes songs or a whole folder. Every folder in it with songs becomes an album, and the folder above it the group. Songs that were sent before are skipped, so you can stop and go on later with the same folder. Uploads are kept in the data folder, up to 500 MB for each song and 50 GB in all (see `PIXELJUKE_UPLOAD_GB`).

## Games

One of these three is enough, and none is needed.

| | You need | You get |
|---|---|---|
| RomM | a running RomM and a token | your games, clips, trailers, facts, favourites in RomM |
| A games folder | clips you have | your games, clips, scores and texts if there is a `gamelist.xml` |
| Only IGDB | a free key | Top 100 and more games of the consoles you pick, with trailers |

The IGDB key also adds Top 100 and Missed to the first two.

### Without RomM: a games folder

Make one folder for each console, and give the clip and the picture the same name:

    games/
      snes/
        Some Game.mp4
        Some Game.png
      My Other Console/
        videos/Another Game.mp4
        covers/Another Game.jpg

Clips are mp4, m4v or webm, pictures jpg, png or webp. Folders inside a console folder are fine, so a media folder made by another program often works as it is. Short names such as `snes`, `psx` or `megadrive` get their full name. A `gamelist.xml` in the console folder adds names, years, scores and texts. A game without a clip is not shown. No game files are needed.

In `compose.yaml`, take away the `#` in front of `./games:/games:ro` and put your folder in its place. Pixeljuke only reads it, and looks for new clips every ten minutes.

### Without RomM: only the lists

Open Settings, enter your IGDB key (see Top 100 below) and tick the consoles you like.

### With RomM

In RomM, make a Client API Token with only `roms.read`. In Pixeljuke, open Settings and enter the address and the token. Your browser loads the clips straight from RomM, so it must be able to open that address.

Hearts on games stay in Pixeljuke. In Settings you can switch on **Favourites in RomM**: your RomM then gets a collection named "Pixeljuke favourites" with these games, and what you add or remove there comes here. That needs a token with `roms.read`, `collections.read` and `collections.write`. Pixeljuke changes only this one collection. The Favorites of RomM itself stay as they are.

If you open Pixeljuke over https, give the https address of your RomM in `PIXELJUKE_ROMM_HTTPS`, because browsers block the mix. Your proxy must send `X-Forwarded-Proto`; most do. Radio stations without https then come through Pixeljuke.

Trailers that YouTube has removed are skipped and not offered again. "Read games again" in Settings gives them a new chance.

Under "Which videos" you choose where they come from: "Best quality" takes YouTube when it has the game and the clip when not, "Clips first" the other way round, and the other two stay with one source.

## Play

With RomM, the **Play** page lists every game of RomM, also those without a clip, and plays them right in the browser: with the keyboard, a game controller, or touch buttons on a phone. Your best known games come first, and the games you played last wait at the top.

The player is the one RomM itself carries (EmulatorJS). Pixeljuke brings its files and the game from your RomM, so the browser only ever talks to Pixeljuke, and the RomM token stays on the server. Nothing of the player is in this repository. The files are kept in `data/emu` after the first use.

Each game says where it runs. The browser handles the consoles up to PlayStation, Nintendo 64, DS, Saturn and PSP. GameCube, PS2, Dreamcast, Switch and the like are marked with the emulator to use on a computer or phone.

The player page relaxes the rules for scripts a little (WebAssembly and scripts the player builds itself), only on that page.

**Saves.** Save State in the player, and the game's own saves (battery, memory card), are kept in `data/saves` on the server. Start the game on another device and "Carry on" brings you back. No RomM rights beyond `roms.read` are needed.

**BIOS.** Some consoles want a BIOS file (Neo Geo, Sega CD, Saturn, PlayStation for the best results). Pixeljuke passes the one from RomM to the player when the token may read firmware: add `firmware.read` to the token.

**Big consoles on a Windows computer.** Install [RetroBat](https://www.retrobat.org) and the helper in [`tools/windows`](tools/windows):

```
powershell -ExecutionPolicy Bypass -File install.ps1 -Server https://your-pixeljuke-address
```

"Play on this PC" then gives the helper a link that works for 30 minutes and only for that game. The helper downloads the game once (to `%LOCALAPPDATA%\Pixeljuke\games`) and starts it in RetroBat. It takes games only from the address it was installed for, and needs no administrator. `install.ps1 -Remove` takes it away again.

## Lore

Lore has its own button on the dial: all your games, with a search and a console list, and "With a manual" and "Kept in Lore" to narrow them down. Each game has a Lore page (also from its card, the back of its box, and the player): what there is to read about it, in one place. Copies of one game (USA, Europe, Rev 1) share one Lore.

- **About.** The story, who made it, its kind, players, age rating, series, release date and pictures, from what RomM already knows.

- **The manual.** When RomM has the game's manual (it gets them from ScreenScraper), it opens right on the page.
- **Walkthroughs and wikis.** Lore looks the game up on StrategyWiki and Wikipedia. The page that is surely this game is kept by itself the first time you open it; for the others, "Keep" saves the page, and on StrategyWiki every chapter of a walkthrough with it, as one guide to read any time. Their text is free to share (CC BY-SA); the source stays named at the end of each guide.
- **Find more** (shown first only when no walkthrough was found). GameFAQs, Neoseeker, Zelda Dungeon and VGMaps don't allow programs to copy their guides, so Lore doesn't: it opens a search for the game there. Save a guide you like (Ctrl+S, or print it to PDF) and add the file.
- **Your own files and links.** TXT, HTML, PDF, CBZ (comics, read page by page), XLSX (shown as tables) and pictures, up to 300 MB a file; and links to wikis, maps or videos. They are kept in `data/lore`.

Pages kept from a wiki and HTML files you add are shown in a closed frame: no scripts run in them, and they can only show pictures from the wikis.

## Top 100 and missed games

With your own free key for [IGDB](https://www.igdb.com), the Games page gets two more shelves. "Top 100" shows the games of each console with the most votes on IGDB and marks the ones you have. "Missed" shows well known games that you do not have, with their trailers. Settings tells you how to get the key; RomM uses the same one. The lists are read again once a day.

## Walkthroughs from YouTube

Without a key, YouTube shows the trailers that RomM or IGDB know. With your own free key for the YouTube Data API v3, Pixeljuke looks for a video of somebody playing the game instead, sharp videos first. If there is none, you see the trailer, and without a trailer your clip. Settings shows how to get the key.

Google allows about 100 searches a day, one for most new games. What was found is kept for four weeks. YouTube itself chooses how sharp it plays, from the size of the picture and your connection, so a bigger screen helps.

## Forgot the password

    docker compose stop
    docker compose run --rm pixeljuke reset-password
    docker compose up -d

The log then shows a new setup code. Without Docker: stop it, run `python -m pixeljuke reset-password`, start it again.

## Safety

- Nothing but the sign-in page works without the password. Five wrong tries in a minute lock that address out for a minute. Behind a proxy, set `PIXELJUKE_PROXY`.
- The password is stored as a scrypt hash. The RomM token is stored in the data folder, readable only by the program, and is sent only to your RomM. The YouTube key is kept the same way and is sent only to Google, and the IGDB key only to Twitch.
- Uploads need the password too. Only music and cover pictures are accepted, the first bytes of each file are checked, and they are stored under names the program makes.
- In Docker it runs as a normal user, on a read-only system, with your music read-only.
- There is one password and one shared library. Everybody who has it can change settings, upload and delete uploads.
- Over plain http, others on the same network could read the password. That is usual at home. Anywhere else use https through a proxy.
- It is made for a home network. Do not open its port on your router. To reach it from outside, use a VPN.
- Stations that come through Pixeljuke may not lead to an address inside your network.
- The program uses no packages from others, so there is only Python itself to keep up to date. With Docker, build again with `--pull` now and then.
- Do not share the data folder: it holds your tokens and keys.

Found a hole? Please report it privately with "Report a vulnerability" on the Security page of this repository, not in an open issue.

## What it asks on the internet

- archive.org, when you search or get free music.
- radio-browser.info, when you search for a station or play one from its list.
- id.twitch.tv and api.igdb.com, only with an IGDB key: the names of your consoles are compared on this server, and for a console with another name the IGDB numbers of up to 100 of your games are sent. Your browser loads the covers from images.igdb.com.
- googleapis.com, only with a YouTube key: the name and console of the game you play, to find a walkthrough.
- The station you listen to and YouTube videos, straight from your browser. They see your address, as with any web page. Only when you use https and a station does not, its sound comes through your server.

The makers of Pixeljuke receive nothing. Pixeljuke uses YouTube API Services: by watching YouTube videos in it you agree to the [YouTube terms](https://www.youtube.com/t/terms), and the [Google privacy policy](https://policies.google.com/privacy) applies. Which video belongs to which game is kept for four weeks. Remove the key in Settings to delete the key and that list.

## Rights

Pixeljuke comes with no music, no games, no clips and no pictures of games. What you play with it is up to you, and so are the rights. This is a plain summary and not legal advice; the law differs between countries.

- **Your own music** is meant for you and your household. The program gives nobody a licence. Putting it on the internet for others, or sharing the password widely, can count as making music available to the public, and that needs the permission of the owners.
- **In a shop, bar, office, waiting room or at an event** you normally need a music licence, also for radio. In Ireland that is the Dual Music Licence (IMRO and PPI), in the UK TheMusicLicence (PPL PRS), elsewhere your local society.
- **Free music**: Pixeljuke takes only albums marked CC0, CC BY or CC BY-SA and keeps the artist, licence and source with them. It cannot check if the uploader told the truth. If you pass such music on or use it in something of your own, name the artist and the licence; with CC BY-SA, your version needs the same licence.
- **Radio**: stations pay for their own licences, and Pixeljuke cannot check that. It records nothing. Do not use it to send a station on to the public.
- **YouTube** plays in its own player, with its ads and nothing on top. Pixeljuke downloads nothing from it. A video waits while you cannot see the page, because YouTube forbids playing in the background.
- **IGDB** is free for private use. For a paid product, ask them first.
- **Clips and box pictures** belong to their owners. Keep them at home, and think of them when you share screenshots.

Names of consoles and games are trademarks of their owners and only say what a thing is. Pixeljuke is not connected with or approved by any of them, nor by RomM, IGDB, Twitch, YouTube, the Internet Archive or Radio Browser.

### Games in the tour

The clips and boxes in the tour were recorded from these games, which their owners made free (freeware). They come from ScummVM's [free downloads](https://www.scummvm.org/games/):

- Beneath a Steel Sky (1994), Revolution Software
- Flight of the Amazon Queen (1995), Interactive Binary Illusions
- Lure of the Temptress (1992), Revolution Software
- Dreamweb (1994), Creative Reality
- Drascula: The Vampire Strikes Back (1996), Alcachofa Soft

The games stay the property of their owners. The boxes are made from the games' own title screens and scenes, not from the original box art.

The fonts Saira and Doto come with it under the SIL Open Font License, see `web/fonts/OFL.txt`.

## Licence

MIT, see `LICENSE`.

## Tests

    python -m unittest
