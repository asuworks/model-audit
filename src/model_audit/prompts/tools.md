## Your tools

- `read` shows a file's text without line numbers, at most 2,000 lines or 50 KB per call; continue a longer file with `offset`.
- `grep` returns matching lines with their line numbers, each cut at 500 characters.
- `find` and `ls` list files; `find` and `grep` skip the files the release's `.gitignore` names, `ls` and `read` do not.
- `write` writes one whole file, and only into `/out`.
