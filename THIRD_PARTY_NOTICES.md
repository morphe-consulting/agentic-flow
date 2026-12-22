# Third-party notices

This repository includes, under `workflow/`, copies of work by others, each under its own licence. Their copies keep
those licences; the MIT licence in `LICENSE` covers only Morphe Consulting's own work.

## BMAD Method and its modules (MIT)

Copied into `workflow/baseline/_bmad/`, `workflow/skills/bmad-*`, `workflow/imported-agents/bmm-*` and
`workflow/agents/bmad-*/` (the BMM subagents): BMAD Method core and BMM
(6.11.0), BMad Builder (v2.2.1), Creative Intelligence Suite (v0.3.1), Test Architect (v1.23.3) and
bmad-loop (v0.11.0), from https://github.com/bmad-code-org. Also `workflow/tests/fixtures/bmad7/`: four
files of BMAD Method 7.2.1 used only by tests (its customization resolver and two skills' settings).

BMad™, BMad Method™ and BMad Core™ are trademarks of BMad Code, LLC; their use here grants no right
to use them for any other purpose (see https://github.com/bmad-code-org/BMAD-METHOD/blob/main/TRADEMARK.md).

```
MIT License

Copyright (c) 2025 BMad Code, LLC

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

## Anthropic plugins (Apache License 2.0)

- `imported-skills/frontend-design/`: Anthropic's frontend-design skill. Its licence is in that
  folder (`LICENSE.txt`).
- `imported-agents/code-simplifier.toml`: adapted from Anthropic's code-simplifier plugin
  (https://github.com/anthropics/claude-plugins-official), Apache License 2.0
  (https://www.apache.org/licenses/LICENSE-2.0). Changed here: converted to a Codex agent file, with
  this workflow's model, effort and policy line added.
