Vale rules for `prose_check.py`. `Voices/` and `Human/` come from
https://github.com/jdkato/voices (commit b8675f9, MIT, see LICENSE and NOTICE).

Changed after a trial on 163 published posts: `Voices/ColonReveal` is left out
(about 300 false alarms on labels such as "Short answer:") and "underscore" is
allowed (it is a character people type). `House/` and `Dataset/` (sector-delta only) are our own.

Kept identical in affiliate-daily, inbox-cleaner and sector-delta.
