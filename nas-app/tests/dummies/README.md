# Agent stand-ins for the NAS app tests

`normal`, `crash` and `noterm` are tiny static Linux x86-64 programs that stand in for the SMART Sniffer agent in
`nas-app/tests/run_tests.sh`. They print "dummy agent gestartet" and then wait for a signal (`normal`), exit at once with
status 3 (`crash`) or ignore SIGTERM so that only SIGKILL stops them (`noterm`).

They are built by `make_dummies.py` from the instructions written out in that script; `python3 make_dummies.py --check`
confirms that the files here match it byte for byte.
