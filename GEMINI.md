RULES FOR THIS REPO
1. Work only on the task in the current prompt. No unrelated refactors.
2. Edit only the files named in the prompt. If another file must change, list it and stop to ask.
3. Never invent data (coordinates, casualty counts, ETAs, resource numbers). If input is missing or unparseable, raise a clear error or return status 'unknown' / 'unlocated'.
4. Never weaken or delete a safety check to make a test pass.
5. After each task run: pytest -q and python -m compileall . and paste both results.
6. Add type hints. No new dependency unless the prompt says so.
7. Finish every task with: files changed, tests added, what is still not done.
8. Target Python 3.14. Use the existing 3.14 virtual environment. Never upgrade, downgrade or reinstall an existing dependency. If a package does not support 3.14, stop and tell me.
