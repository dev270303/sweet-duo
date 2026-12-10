# Game Room

Six games for two to four people, played in the browser: Ludo, Last Card, Snakes & Ladders,
Bingo, Dots & Boxes and Tic Tac Toe. Each game works online (phone to phone), against the
computer, and most on one shared phone. No app, no account, no server of our own.

## How online play works

Phones connect directly with WebRTC. [PeerJS](https://peerjs.com) (bundled in `lib/`) uses its
free public broker only to introduce them. The host's phone is the referee.

Every room code is 5 characters and starts with its game's letter:
**T**ic Tac Toe, **B**ingo, **D**ots & Boxes, Last **C**ard, **L**udo, **S**nakes & Ladders.
That is how the code box on the home page knows where to send a friend.

## Files

| File | What's in it |
|---|---|
| `index.html` | Home page: the code box and the game shelf |
| `tictactoe.html`, `bingo.html`, `dots.html` | The classic games; their look is in `room.css` |
| `ludo.html`, `snakes.html`, `uno.html` | The bigger games (`uno.html` is Last Card) |
| `net.js` | Connections that survive dropped Wi-Fi and locked phones; room codes (`GameNet.code`) |
| `kit.js` | Sounds, confetti, the 3D dice, and rooms/turns for Ludo and Snakes |
| `social.js` | Names, avatars, chat, emoji reactions, the computer's chatter |
| `crazy.js` | CrazyGames SDK glue (does nothing on GitHub Pages) |
| `lib/peerjs.min.js` | PeerJS 1.5.4, unchanged |
| `tools/` | Build, cover and video scripts for the CrazyGames upload |

## Preview locally

```
python -m http.server 8000
```

Then open http://localhost:8000. To test online play, open the same game in two browser tabs.

## CrazyGames build

```
python tools/build_crazygames.py ludo
```

Writes `dist/crazygames/ludo/` and `dist/crazygames-ludo.zip`.
