# Third-party notices

## jigjoy-ai/seshka (MIT)

This project is inspired by, and reuses design assets from, the macOS app
[seshka](https://github.com/jigjoy-ai/seshka) by [JigJoy](https://jigjoy.ai).

Reused under the MIT License:

- Matryoshka / nest icons in `src/seshka/gui/icons/`
  (from `design/color/open.svg` and `design/color/closed.svg` upstream)
- Concepts for leftover detection (`CLAUDECODE`, session grouping, idle
  session handling), reimplemented for Linux; not a line-for-line copy of
  the Swift sources
- Concepts from upstream's own Linux port (`Sources/Seshka/Linux`, added
  upstream after this project started): the background `watch`/`seshka
  service` daemon, the history/cleanup-log audit trail, resumable ended
  sessions, Codex (`CODEX_THREAD_ID`) session detection, and the `disk`
  command's worktree/scratch/cache scan — reimplemented in Python against
  the same behavior, not translated from the Swift source line by line
- Concepts from the macOS app's GUI features (Mac-specific implementation
  not reused): the Disk and History tabs, the Claude Code plugin that marks
  a session ended, keeping the machine awake while a session works (here
  via `systemd-inhibit` instead of macOS's IOKit), the first-run tour, the
  background update check, and the shareable "week in numbers" image

Upstream license text:

```
MIT License

Copyright (c) 2026 JigJoy

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
