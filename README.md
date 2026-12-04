# Undervisited Radar

Ranks eligible games (<25k visits) most likely to pass 100k visits within 30 days:
detects the platform regime from established-game growth to size the shortlist
(empty on dead weeks), then scores each game on a capped 30-day projection of its
current daily rate, discounting one-day surges, fading launches and old games that
suddenly jumped, and weighting favorites/session as staying power.
Reads `/input/*.in`, writes `/input`-matching `/output/*.out` (dirs overridable via
`MAKEFUN_INPUT_DIR` / `MAKEFUN_OUTPUT_DIR`). Python 3.13, stdlib only.
