# BMAD Method files used as test fixtures

The four other files in this folder are copied unchanged from BMAD Method 7.2.1,
https://github.com/bmad-code-org/BMAD-METHOD at commit 466d3822ba28eeff215d08a52500b2aa4df06cf3:

- `resolve_customization.py`, `config_utils.py`: `skills/core-tools/bmad/scripts/`
- `bmad-build-auto.customize.toml`: `skills/method/bmad-build-auto/customize.toml`
- `bmad-code-review.customize.toml`: `skills/method/bmad-code-review/customize.toml`

Two more are copied unchanged from the same repository at commit 2047f07bc848a1f92fa28790237092cf3d260427
(after BMAD Method 7.3.0), where the review settings changed shape:

- `bmad-code-review.levels.customize.toml`: `skills/method/bmad-code-review/customize.toml`
- `bmad-agent-dev.customize.toml`: `skills/method/bmad-agent-dev/customize.toml`
- `bmad-build.customize.toml`: `skills/method/bmad-build/customize.toml`

They are run and read by the tests in `workflow/tests/test_manage.py` and are not part of the workflow.

Their licence, as BMAD Method's `LICENSE` file gives it:

MIT License

Copyright (c) 2025 BMad Code, LLC

This project incorporates contributions from the open source community.
See [CONTRIBUTORS.md](CONTRIBUTORS.md) for contributor attribution.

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

TRADEMARK NOTICE:
BMad™, BMad Method™, and BMad Core™ are trademarks of BMad Code, LLC, covering all
casings and variations (including BMAD, bmad, BMadMethod, BMAD-METHOD, etc.). The use of
these trademarks in this software does not grant any rights to use the trademarks
for any other purpose. See [TRADEMARK.md](TRADEMARK.md) for detailed guidelines.
