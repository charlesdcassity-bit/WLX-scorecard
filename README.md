# WLX-scorecard
Scorecard

## Bonus tracker
`bonus.html` shows one driver's numbers. Files in `b/` are encrypted; the key is in the driver's link and is not stored here.
Monthly refresh: `python3 bonus_calc.py WORK_DIR AS_OF OUT_DIR` applies the bonus rules to the Motive and McLeod pulls and writes one plaintext JSON per driver (plus payroll and recap files) outside this repo. Then run `python3 encrypt_bonus.py PLAINTEXT_DIR PRIVATE_KEYS_CSV`.
Never commit the pulls, the plaintext files, the payroll or recap files, or the key list.
