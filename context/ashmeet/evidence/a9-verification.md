# A9 verification

- Build: A9 implementation c623fd0, merged in 4a4621a.
- Local results: 106 dispatch, 37 operations, 9 AWS unit and 23 browser tests passed. Production build and Edge coordinator keyboard check passed.
- Reproduce: Run `python packages/dispatch/simulator.py driver-first`. Verify revision 2 locks Cab 02, the rejected proposal has no resulting revision, and revision 3 assigns Mehta to Cab 03.
- Staging evidence: Pending.
