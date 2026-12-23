# WLX-scorecard
Scorecard

## Bonus tracker
`bonus.html` shows one driver's numbers. Files in `b/` are encrypted; the key is in the driver's link and is not stored here.
To refresh, build one plaintext JSON per driver outside this repo, then run `python3 encrypt_bonus.py PLAINTEXT_DIR PRIVATE_KEYS_CSV`.
Never commit the plaintext files or the key list.
