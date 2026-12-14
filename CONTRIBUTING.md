# Contributing

Thank you for helping. Please write code, comments, commit messages and issues in English.

## Translations

Every language is one file in [`lms_kontrol/locales/`](lms_kontrol/locales/); the keys are the English texts.

1. Copy `en.json` to `<code>.json` (e.g. `nl.json`), translate the values, keep the keys and the `{placeholders}`.
   Set `_name` to the name of the language in that language; add ` (Beta)` if no native speaker checked it.
2. Try it: `./lms-kontrol --lang <code>`
3. Run `python3 -m unittest discover -s tests` – it checks that every file has every text and placeholder.

## Code

- Keep it small; protocol logic goes into `protocol.py` (no Qt) with a test.
- Before a pull request:

  ```sh
  ruff check . lms-kontrol
  shellcheck install.sh uninstall.sh extras/media-volume
  python3 -m unittest discover -s tests
  ```

## Bug reports

Please include your distribution, Plasma version (`plasmashell --version`), LMS version and the end of
`~/.local/state/lms-kontrol/lms-kontrol.log`.
